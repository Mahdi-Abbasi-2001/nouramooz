from typing import Protocol


class OCREngine(Protocol):
    name: str

    def read(self, image_png: bytes) -> str: ...
