from __future__ import annotations

import ctypes
import io
import os
import queue
import threading
from dataclasses import dataclass
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

from PIL import Image, ImageOps

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
except ImportError:
    TkinterDnD = None
    DND_FILES = "DND_Files"

try:
    import pillow_heif

    pillow_heif.register_heif_opener()
except ImportError:
    pass


APP_NAME = "Kuvien WebP-pienennys"
SUPPORTED = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp", ".heic", ".heif", ".avif"}


def collect_dropped_images(paths: list[Path], include_subfolders: bool) -> list[Path]:
    """Collect supported existing images from files and folders without duplicates."""
    images: list[Path] = []
    seen: set[str] = set()

    def add(candidate: Path) -> None:
        if candidate.suffix.lower() not in SUPPORTED:
            return
        try:
            if not candidate.is_file():
                return
            key = os.path.normcase(str(candidate.resolve()))
        except (OSError, RuntimeError):
            return
        if key not in seen:
            seen.add(key)
            images.append(candidate)

    for path in paths:
        try:
            if path.is_dir():
                entries = path.rglob("*") if include_subfolders else path.glob("*")
                for entry in entries:
                    add(entry)
            else:
                add(path)
        except OSError:
            continue
    return images


@dataclass
class ConversionResult:
    source: Path
    output: Path | None
    original_bytes: int
    output_bytes: int
    width: int
    height: int
    quality: int
    error: str | None = None


def human_size(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} kt"
    return f"{size / (1024 * 1024):.1f} Mt"


def unique_output_path(folder: Path, source: Path) -> Path:
    candidate = folder / f"{source.stem}.webp"
    counter = 2
    while candidate.exists():
        candidate = folder / f"{source.stem}_{counter}.webp"
        counter += 1
    return candidate


def prepare_image(source: Path) -> Image.Image:
    with Image.open(source) as opened:
        image = ImageOps.exif_transpose(opened)
        if getattr(image, "is_animated", False):
            image.seek(0)
        image.load()
        if image.mode in ("RGBA", "LA") or "transparency" in image.info:
            return image.convert("RGBA")
        return image.convert("RGB")


def encode_webp(image: Image.Image, quality: int) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="WEBP", quality=quality, method=6, exact=True)
    return buffer.getvalue()


def fit_to_target(image: Image.Image, target_bytes: int, min_quality: int = 25) -> tuple[bytes, int, int, int]:
    """Find the highest practical quality under target; shrink dimensions only if needed."""
    working = image
    best_data: bytes | None = None
    best_quality = min_quality

    for _ in range(24):
        low, high = min_quality, 95
        round_best: tuple[bytes, int] | None = None

        while low <= high:
            quality = (low + high) // 2
            data = encode_webp(working, quality)
            if len(data) <= target_bytes:
                round_best = (data, quality)
                low = quality + 1
            else:
                high = quality - 1

        if round_best is not None:
            best_data, best_quality = round_best
            break

        min_data = encode_webp(working, min_quality)
        if len(min_data) <= target_bytes:
            best_data, best_quality = min_data, min_quality
            break

        ratio = max(0.72, min(0.92, (target_bytes / len(min_data)) ** 0.5 * 0.94))
        new_width = max(64, int(working.width * ratio))
        new_height = max(64, int(working.height * ratio))
        if (new_width, new_height) == working.size:
            break
        working = working.resize((new_width, new_height), Image.Resampling.LANCZOS)

    if best_data is None:
        best_data = encode_webp(working, min_quality)

    return best_data, working.width, working.height, best_quality


def convert_one(source: Path, output_folder: Path, target_kb: int) -> ConversionResult:
    original_size = source.stat().st_size
    try:
        image = prepare_image(source)
        data, width, height, quality = fit_to_target(image, target_kb * 1024)
        output = unique_output_path(output_folder, source)
        output.write_bytes(data)
        return ConversionResult(source, output, original_size, len(data), width, height, quality)
    except Exception as exc:
        return ConversionResult(source, None, original_size, 0, 0, 0, 0, str(exc))


class WebPApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_NAME)
        icon_path = Path(__file__).resolve().with_name("icon.ico")
        if os.name == "nt" and icon_path.is_file():
            try:
                self.iconbitmap(default=str(icon_path))
            except tk.TclError:
                pass  # An unavailable icon must not prevent startup.
        self.withdraw()  # Measure the layout before showing the window.
        self.dnd_available = False
        if TkinterDnD is not None:
            try:
                TkinterDnD.require(self)
                self.dnd_available = True
            except (RuntimeError, tk.TclError, OSError, AttributeError):
                pass  # Keep manual file selection available if TkDnD fails to load.
        self.configure(bg="#111827")

        self.files: list[Path] = []
        self.events: queue.Queue = queue.Queue()
        self.cancel_event = threading.Event()
        self.worker: threading.Thread | None = None

        self.target_kb = tk.StringVar(value="200")
        self.output_folder = tk.StringVar(value="")
        self.include_subfolders = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="Valitse kuvat tai kokonainen kansio.")

        self._configure_style()
        self._build_ui()
        self.after(100, self._poll_events)

    def _configure_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background="#111827")
        style.configure("Card.TFrame", background="#1f2937")
        style.configure("TLabel", background="#111827", foreground="#e5e7eb", font=("Segoe UI", 10))
        style.configure("Title.TLabel", font=("Segoe UI Semibold", 22), foreground="#ffffff")
        style.configure("Sub.TLabel", foreground="#9ca3af")
        style.configure("Card.TLabel", background="#1f2937", foreground="#f3f4f6")
        style.configure("TButton", font=("Segoe UI Semibold", 10), padding=(14, 9))
        style.configure("Accent.TButton", background="#f59e0b", foreground="#111827")
        style.map("Accent.TButton", background=[("active", "#fbbf24"), ("disabled", "#4b5563")])
        style.configure("Treeview", rowheight=max(29, tkfont.Font(self, font=("Segoe UI", 9)).metrics("linespace") + 10), font=("Segoe UI", 9), background="#f9fafb", fieldbackground="#f9fafb")
        style.configure("Treeview.Heading", font=("Segoe UI Semibold", 9))
        style.configure("Horizontal.TProgressbar", troughcolor="#374151", background="#f59e0b")

    def _build_ui(self) -> None:
        root = ttk.Frame(self, padding=16)
        root.pack(fill="both", expand=True)

        # Reserve the footer first. The list must never push the buttons out
        # of the window, even when the available height becomes very small.
        footer = ttk.Frame(root)
        footer.pack(side="bottom", fill="x")

        self.progress = ttk.Progressbar(footer, mode="determinate")
        self.progress.pack(fill="x", pady=(0, 6))
        ttk.Label(footer, textvariable=self.status, style="Sub.TLabel", width=1).pack(fill="x")

        actions = ttk.Frame(footer)
        actions.pack(fill="x", pady=(10, 0))
        actions.columnconfigure(1, weight=1)
        remove_button = ttk.Button(actions, text="Poista valitut", command=self.remove_selected)
        remove_button.grid(row=0, column=0, sticky="w")
        self.cancel_button = ttk.Button(actions, text="Peruuta", command=self.cancel, state="disabled")
        self.cancel_button.grid(row=0, column=2, padx=(8, 8))
        self.convert_button = ttk.Button(actions, text="Muunna WebP-kuviksi", style="Accent.TButton", command=self.start)
        self.convert_button.grid(row=0, column=3, sticky="e")

        def reflow_actions(event: tk.Event) -> None:
            required = (
                remove_button.winfo_reqwidth() + self.cancel_button.winfo_reqwidth()
                + self.convert_button.winfo_reqwidth() + 16
            )
            if event.width < required:
                self.convert_button.grid(row=1, column=0, columnspan=4, sticky="ew", pady=(6, 0))
            else:
                self.convert_button.grid(row=0, column=3, columnspan=1, sticky="e", pady=0)

        actions.bind("<Configure>", reflow_actions)

        header = ttk.Frame(root)
        header.pack(side="top", fill="x", pady=(0, 12))
        title = ttk.Label(header, text="Kuvien WebP-pienennys", style="Title.TLabel")
        title.pack(anchor="w")
        subtitle = ttk.Label(
            header,
            text="Muunna kuvat tavoitekokoon – alkuperäiset kuvat säilyvät.",
            style="Sub.TLabel",
            wraplength=600,
        )
        subtitle.pack(anchor="w", fill="x", pady=(4, 0))
        header.bind("<Configure>", lambda event: subtitle.configure(wraplength=max(1, event.width)))

        controls = ttk.Frame(root, style="Card.TFrame", padding=12)
        controls.pack(side="top", fill="x")

        top = ttk.Frame(controls, style="Card.TFrame")
        top.pack(fill="x")
        ttk.Button(top, text="Valitse kuvat", command=self.select_files).pack(side="left")
        ttk.Button(top, text="Valitse kansio", command=self.select_folder).pack(side="left", padx=8)
        ttk.Button(top, text="Tyhjennä lista", command=self.clear_files).pack(side="left")

        options = ttk.Frame(controls, style="Card.TFrame")
        options.pack(fill="x", pady=(10, 0))
        target = ttk.Frame(options, style="Card.TFrame")
        target.grid(row=0, column=0, sticky="w")
        ttk.Label(target, text="Tavoitekoko:", style="Card.TLabel").pack(side="left", padx=(0, 8))
        ttk.Entry(target, width=6, textvariable=self.target_kb).pack(side="left")
        ttk.Label(target, text="kt / kuva", style="Card.TLabel").pack(side="left", padx=(6, 0))
        self.subfolder_check = ttk.Checkbutton(
            options, text="Etsi kuvat myös alikansioista", variable=self.include_subfolders
        )
        self.subfolder_check.grid(row=0, column=1, sticky="w", padx=(16, 0))

        def reflow_options(event: tk.Event) -> None:
            if event.width < target.winfo_reqwidth() + self.subfolder_check.winfo_reqwidth() + 16:
                self.subfolder_check.grid(row=1, column=0, columnspan=2, sticky="w", padx=0, pady=(6, 0))
            else:
                self.subfolder_check.grid(row=0, column=1, columnspan=1, sticky="w", padx=(16, 0), pady=0)

        options.bind("<Configure>", reflow_options)

        output = ttk.Frame(controls, style="Card.TFrame")
        output.pack(fill="x", pady=(10, 0))
        ttk.Label(output, text="Tallennuskansio:", style="Card.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Entry(output, width=10, textvariable=self.output_folder).grid(row=0, column=1, padx=8, sticky="ew")
        output.columnconfigure(1, weight=1)
        ttk.Button(output, text="Selaa", command=self.choose_output).grid(row=0, column=2, sticky="e")

        # Only the central list grows/shrinks. Allow horizontal scrolling
        # when columns cannot fit at the active DPI or window width.
        table_frame = ttk.Frame(root)
        table_frame.pack(side="top", fill="both", expand=True, pady=(12, 8))
        table_frame.rowconfigure(1, weight=1)
        table_frame.columnconfigure(0, weight=1)
        columns = ("name", "format", "size", "result")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings", selectmode="extended", height=5)
        self.tree.heading("name", text="Tiedosto")
        self.tree.heading("format", text="Muoto")
        self.tree.heading("size", text="Alkuperäinen koko")
        self.tree.heading("result", text="Tulos")
        self.tree.column("name", width=290, minwidth=100, anchor="w")
        self.tree.column("format", width=75, minwidth=55, anchor="center")
        self.tree.column("size", width=145, minwidth=100, anchor="e")
        self.tree.column("result", width=210, minwidth=120, anchor="w")
        scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        hscroll = ttk.Scrollbar(table_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=scroll.set, xscrollcommand=hscroll.set)
        drop_hint = ttk.Label(
            table_frame,
            text="Vedä ja pudota kuvia tai kansioita listalle"
            if self.dnd_available else "Valitse kuvat tai kansio yläosan painikkeilla.",
            style="Sub.TLabel",
        )
        drop_hint.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        self.tree.grid(row=1, column=0, sticky="nsew")
        scroll.grid(row=1, column=1, sticky="ns")
        hscroll.grid(row=2, column=0, sticky="ew")

        if self.dnd_available:
            try:
                for widget in (self.tree, drop_hint):
                    widget.drop_target_register(DND_FILES)
                    widget.dnd_bind("<<DropEnter>>", self._drop_action)
                    widget.dnd_bind("<<DropPosition>>", self._drop_action)
                    widget.dnd_bind("<<Drop>>", self._on_drop)
            except (RuntimeError, tk.TclError, AttributeError):
                self.dnd_available = False
                drop_hint.configure(text="Vetäminen ei ole käytettävissä – käytä valintapainikkeita.")

        self.update_idletasks()
        # Prefer the usable desktop area, excluding the Windows taskbar.
        work_width, work_height = self.winfo_screenwidth(), self.winfo_screenheight()
        if os.name == "nt":
            try:
                from ctypes import wintypes

                area = wintypes.RECT()
                if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(area), 0):
                    work_width = area.right - area.left
                    work_height = area.bottom - area.top
            except (AttributeError, OSError):
                pass

        max_width = max(1, min(self.winfo_screenwidth(), work_width) - 32)
        max_height = max(1, min(self.winfo_screenheight(), work_height) - 56)
        min_width = max(
            top.winfo_reqwidth() + 24, output.winfo_reqwidth() + 24,
            target.winfo_reqwidth() + 24, self.subfolder_check.winfo_reqwidth() + 24,
            remove_button.winfo_reqwidth() + self.cancel_button.winfo_reqwidth() + 16,
            self.convert_button.winfo_reqwidth(), title.winfo_reqwidth(),
        ) + 32
        min_height = header.winfo_reqheight() + controls.winfo_reqheight() + footer.winfo_reqheight() + 100
        min_width = min(min_width, max_width)
        min_height = min(min_height, max_height)
        self.minsize(min_width, min_height)
        self.geometry(f"{min(max(940, min_width), max_width)}x{min(max(680, min_height), max_height)}")
        self.deiconify()

    def _drop_action(self, event: object) -> str:
        # Never move the original files, or change the list during a conversion.
        return "copy" if self.dnd_available and not self.convert_button.instate(["disabled"]) else "refuse_drop"

    def _on_drop(self, event: object) -> str:
        if self._drop_action(event) != "copy":
            return "refuse_drop"
        try:
            paths = [Path(value) for value in self.tk.splitlist(event.data) if value]
        except (tk.TclError, TypeError, ValueError):
            self.status.set("Tiedostoja ei voitu lisätä. Käytä valintapainiketta.")
            return "refuse_drop"

        images = collect_dropped_images(paths, self.include_subfolders.get())
        if not images:
            self.status.set("Pudotus ei sisältänyt tuettuja kuvatiedostoja.")
            return "refuse_drop"

        previous_count = len(self.files)
        has_output = bool(self.output_folder.get().strip())
        self._add_files(images)
        added = len(self.files) - previous_count

        if added and not has_output and len(paths) == 1 and paths[0].is_dir():
            self.output_folder.set(str(paths[0] / "WebP_pienennetty"))

        if added:
            self.status.set(f"{added} kuvaa lisätty. Yhteensä {len(self.files)} kuvaa valittu.")
        else:
            self.status.set("Pudotetut kuvat ovat jo käsittelylistalla.")
        return "copy"

    def _add_files(self, paths: list[Path]) -> None:
        existing = {str(path.resolve()).lower() for path in self.files}
        for path in paths:
            if path.suffix.lower() in SUPPORTED and str(path.resolve()).lower() not in existing:
                self.files.append(path)
                existing.add(str(path.resolve()).lower())
        self.files.sort(key=lambda p: p.name.lower())
        self._refresh_table()
        self._set_default_output()

    def select_files(self) -> None:
        paths = filedialog.askopenfilenames(
            title="Valitse muunnettavat kuvat",
            filetypes=[("Kuvat", "*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp *.heic *.heif *.avif"), ("Kaikki", "*.*")],
        )
        self._add_files([Path(path) for path in paths])

    def select_folder(self) -> None:
        selected = filedialog.askdirectory(title="Valitse kuvakansio")
        if not selected:
            return
        folder = Path(selected)
        iterator = folder.rglob("*") if self.include_subfolders.get() else folder.glob("*")
        self._add_files([path for path in iterator if path.is_file()])
        self.output_folder.set(str(folder / "WebP_pienennetty"))

    def choose_output(self) -> None:
        selected = filedialog.askdirectory(title="Valitse tallennuskansio")
        if selected:
            self.output_folder.set(selected)

    def _set_default_output(self) -> None:
        if self.files and not self.output_folder.get().strip():
            self.output_folder.set(str(self.files[0].parent / "WebP_pienennetty"))

    def _refresh_table(self) -> None:
        self.tree.delete(*self.tree.get_children())
        for index, path in enumerate(self.files):
            try:
                size = human_size(path.stat().st_size)
            except OSError:
                size = "–"
            self.tree.insert("", "end", iid=str(index), values=(path.name, path.suffix.upper().lstrip("."), size, "Odottaa"))
        self.status.set(f"{len(self.files)} kuvaa valittu.")

    def remove_selected(self) -> None:
        selected = {int(item) for item in self.tree.selection()}
        self.files = [path for index, path in enumerate(self.files) if index not in selected]
        self._refresh_table()

    def clear_files(self) -> None:
        self.files.clear()
        self.output_folder.set("")
        self._refresh_table()

    def _validate(self) -> tuple[int, Path] | None:
        if not self.files:
            messagebox.showinfo(APP_NAME, "Valitse ensin vähintään yksi kuva.")
            return None
        try:
            target = int(self.target_kb.get())
            if target < 10 or target > 10000:
                raise ValueError
        except ValueError:
            messagebox.showerror(APP_NAME, "Tavoitekoon tulee olla kokonaisluku väliltä 10–10 000 kt.")
            return None
        folder_text = self.output_folder.get().strip()
        if not folder_text:
            messagebox.showerror(APP_NAME, "Valitse tallennuskansio.")
            return None
        return target, Path(folder_text)

    def start(self) -> None:
        validated = self._validate()
        if validated is None:
            return
        target, output = validated
        try:
            output.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"Tallennuskansiota ei voitu luoda:\n{exc}")
            return

        self.cancel_event.clear()
        self.convert_button.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.progress.configure(maximum=len(self.files), value=0)
        for item in self.tree.get_children():
            values = list(self.tree.item(item, "values"))
            values[3] = "Odottaa"
            self.tree.item(item, values=values)
        self.status.set("Muunnetaan kuvia…")
        self.worker = threading.Thread(target=self._work, args=(list(self.files), output, target), daemon=True)
        self.worker.start()

    def _work(self, files: list[Path], output: Path, target: int) -> None:
        results: list[ConversionResult] = []
        for index, source in enumerate(files):
            if self.cancel_event.is_set():
                break
            result = convert_one(source, output, target)
            results.append(result)
            self.events.put(("result", index, result))
        self.events.put(("done", results, output, self.cancel_event.is_set()))

    def _poll_events(self) -> None:
        try:
            while True:
                event = self.events.get_nowait()
                if event[0] == "result":
                    _, index, result = event
                    values = list(self.tree.item(str(index), "values"))
                    if result.error:
                        values[3] = f"Virhe: {result.error[:45]}"
                    else:
                        values[3] = f"{human_size(result.output_bytes)} · {result.width}×{result.height} · Q{result.quality}"
                    self.tree.item(str(index), values=values)
                    self.progress.configure(value=index + 1)
                    self.status.set(f"Käsitelty {index + 1}/{len(self.files)}: {result.source.name}")
                elif event[0] == "done":
                    _, results, output, cancelled = event
                    self._finish(results, output, cancelled)
        except queue.Empty:
            pass
        self.after(100, self._poll_events)

    def _finish(self, results: list[ConversionResult], output: Path, cancelled: bool) -> None:
        self.convert_button.configure(state="normal")
        self.cancel_button.configure(state="disabled")
        successes = [item for item in results if not item.error]
        failures = [item for item in results if item.error]
        original = sum(item.original_bytes for item in successes)
        converted = sum(item.output_bytes for item in successes)
        saved_pct = (1 - converted / original) * 100 if original else 0
        if cancelled:
            title = "Muunnos peruutettu"
        else:
            title = "Muunnos valmis"
        self.status.set(f"Valmis: {len(successes)} onnistui, {len(failures)} epäonnistui.")
        message = (
            f"{len(successes)} kuvaa tallennettiin.\n"
            f"Koko yhteensä: {human_size(original)} → {human_size(converted)} ({saved_pct:.0f} % pienempi)\n\n"
            f"Tallennuskansio:\n{output}"
        )
        if failures:
            message += f"\n\n{len(failures)} kuvaa ei voitu käsitellä. Katso virhe listasta."
        if messagebox.askyesno(title, message + "\n\nAvataanko tallennuskansio?"):
            os.startfile(output)  # type: ignore[attr-defined]

    def cancel(self) -> None:
        self.cancel_event.set()
        self.cancel_button.configure(state="disabled")
        self.status.set("Peruutetaan nykyisen kuvan jälkeen…")


if __name__ == "__main__":
    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Kuvatyokalu.WebP")
        except (AttributeError, OSError):
            pass
    WebPApp().mainloop()

