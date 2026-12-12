from ..config import get_settings
from .base import OCREngine


def get_engine(name: str | None = None) -> OCREngine:
    name = name or get_settings().ocr_engine
    if name == "tesseract":
        from .tesseract import TesseractOCR
        return TesseractOCR()
    from .vision_llm import VisionLLMOCR
    return VisionLLMOCR()
