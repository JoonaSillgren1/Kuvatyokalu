# Kuvatyökalu – kuvien WebP-pienennys

![Kuvatyökalun kuvake](icon.ico)

Helppokäyttöinen Windows-sovellus kuvien tiedostokoon pienentämiseen ja WebP-muotoon muuntamiseen. Sopii esimerkiksi verkkosivujen kuvien optimointiin.

## [Lataa uusin versio Windowsille](https://github.com/JoonaSillgren1/Kuvatyokalu/releases/latest)

Avaa julkaisun **Assets**-osio ja lataa **Kuvatyokalu-Windows.zip**. Jos ZIP-pakettia ei ole tarjolla, lataa erikseen **Kuvatyokalu.exe** ja **LUE_MINUT.txt**. GitHubin automaattinen Source code -paketti ei ole käyttövalmis Windows-sovellus.

## Käyttöönotto

1. Pura ladattu ZIP-paketti.
2. Käynnistä `Kuvatyokalu.exe`.
3. Lue mukana tuleva [käyttöohje](LUE_MINUT.txt).

Pythonia, erillistä asennusta tai GitHub-tunnusta ei tarvita valmiin Windows-version käyttämiseen.

## Ominaisuudet

- Kuvien ja kansioiden vetäminen suoraan käsittelylistalle.
- Yksittäisten kuvien tai kokonaisten kansioiden käsittely.
- Valittava tavoitekoko 10–10 000 kt per kuva.
- Automaattinen pakkauslaadun ja tarvittaessa pikselimittojen säätö.
- JPG/JPEG-, PNG-, BMP-, TIFF-, WebP-, HEIC/HEIF- ja AVIF-kuvien muunnos.
- Alkuperäisten kuvien säilyttäminen ja läpinäkyvyyden tuki.
- Kuvien käsittely paikallisesti ilman internetyhteyttä.

Tavoitekoko ei ole ehdoton enimmäiskokotakuu. Tarkista muunnoksen lopputulos ennen käyttöä.

## Käyttö

1. Vedä kuvat tai kansiot suoraan käsittelylistalle, tai käytä valintapainikkeita.
2. Anna tavoitekoko kilotavuina (esimerkiksi 200 kt).
3. Tarkista tallennuskansio.
4. Valitse **Muunna WebP-kuviksi**.

Lisätietoja: [LUE_MINUT.txt](LUE_MINUT.txt).

## Kehittäjälle

Sovellus on toteutettu Pythonilla ja Tkinterillä. Kuvankäsittely hyödyntää Pillow- ja pillow-heif-kirjastoja. Vetämistä ja pudottamista varten käytetään tkinterdnd2-kirjastoa.

Lähdekoodista käynnistäminen Windowsissa: asenna Python 3, suorita `ASENNA.bat` (myös päivitettäessä riippuvuuksia) ja käynnistä `KAYNNISTA.bat`. GitHub Actionsin **Build Windows EXE** rakentaa ja paketoi itsenäisen Windows-version.
