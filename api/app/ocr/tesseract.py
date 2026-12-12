import io

from PIL import Image


class TesseractOCR:
    name = "tesseract"

    def read(self, image_png: bytes) -> str:
        import pytesseract

        return pytesseract.image_to_string(Image.open(io.BytesIO(image_png)), lang="fas+eng")
