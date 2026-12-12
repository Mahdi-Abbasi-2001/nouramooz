import io
import os

from PIL import Image

# Past-paper sites stamp a light grey watermark across the page. Anything lighter than a level is
# turned white before reading. Tesseract still drops the odd line, and different lines at different
# levels, so each page is read twice and the parser merges the two readings.
WATERMARK_LEVELS = (120, 180)

# Questions are read several at a time; Tesseract's own threading then makes them fight for cores.
os.environ.setdefault("OMP_THREAD_LIMIT", "1")


class TesseractOCR:
    name = "tesseract"

    def read(self, image_png: bytes) -> str:
        import pytesseract

        page = Image.open(io.BytesIO(image_png)).convert("L")
        readings = []
        for label, level in zip("AB", WATERMARK_LEVELS, strict=True):
            img = page.point(lambda p, lv=level: 255 if p > lv else p)
            # --psm 6 reads each line across the page; the default splits two-column options apart
            text = pytesseract.image_to_string(img, lang="fas+eng", config="--psm 6")
            readings.append(f"[reading {label}]\n{text}")
        return "\n".join(readings)
