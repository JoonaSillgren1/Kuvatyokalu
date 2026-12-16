import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from kuvatyokalu import WebPApp, collect_dropped_images


class DropTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.folder = self.root / "Kuvat ja ääkköset"
        self.folder.mkdir()
        self.first = self.folder / "kuva yksi.JPG"
        self.second = self.folder / "kuva kaksi.png"
        self.nested = self.folder / "alikansio"
        self.nested.mkdir()
        self.third = self.nested / "kolmas.heic"
        for path in (self.first, self.second, self.third, self.folder / "ohje.txt"):
            path.touch()

    def test_multiple_and_unsupported(self):
        self.assertEqual(collect_dropped_images(
            [self.first, self.second, self.first, self.folder / "ohje.txt", self.root / "missing.jpg"], True
        ), [self.first, self.second])

    def test_folders_respect_subfolder_option(self):
        self.assertEqual(set(collect_dropped_images([self.folder], False)), {self.first, self.second})
        self.assertEqual(set(collect_dropped_images([self.folder], True)), {self.first, self.second, self.third})

    def test_tcl_drop_handles_spaces_and_duplicates(self):
        tcl = tk.Tcl()
        paths = tcl.tk.splitlist("{" + str(self.first) + "} {" + str(self.second) + "} {" + str(self.first) + "}")
        self.assertEqual(collect_dropped_images([Path(p) for p in paths], True), [self.first, self.second])

    def test_drop_callback_and_existing_output(self):
        tcl = tk.Tcl()
        app = SimpleNamespace(
            dnd_available=True,
            convert_button=Mock(),
            tk=tcl.tk,
            include_subfolders=Mock(),
            output_folder=Mock(),
            status=Mock(),
            files=[],
        )
        app.convert_button.instate.return_value = False
        app.include_subfolders.get.return_value = True
        app.output_folder.get.return_value = "existing-output"
        app._drop_action = lambda e: WebPApp._drop_action(app, e)
        app._add_files = lambda images: app.files.extend(p for p in images if p not in app.files)
        event = SimpleNamespace(data="{" + str(self.folder) + "}")
        self.assertEqual(WebPApp._on_drop(app, event), "copy")
        self.assertEqual(set(app.files), {self.first, self.second, self.third})
        app.output_folder.set.assert_not_called()
        self.assertEqual(WebPApp._on_drop(app, event), "copy")
        self.assertEqual(len(app.files), 3)
        app.convert_button.instate.return_value = True
        self.assertEqual(WebPApp._on_drop(app, event), "refuse_drop")
        self.assertEqual(len(app.files), 3)

    def test_unsupported_drop(self):
        app = SimpleNamespace(
            dnd_available=True, convert_button=Mock(), tk=tk.Tcl().tk,
            include_subfolders=Mock(), status=Mock(), _add_files=Mock(),
        )
        app.convert_button.instate.return_value = False
        app.include_subfolders.get.return_value = True
        app._drop_action = lambda e: WebPApp._drop_action(app, e)
        event = SimpleNamespace(data="{" + str(self.folder / "ohje.txt") + "}")
        self.assertEqual(WebPApp._on_drop(app, event), "refuse_drop")
        app._add_files.assert_not_called()


if __name__ == "__main__":
    unittest.main()
