from ..llm.client import get_llm
from ..llm.prompts import OCR_PROMPT


class VisionLLMOCR:
    name = "vision_llm"

    def read(self, image_png: bytes) -> str:
        return get_llm().vision_text(image_png, OCR_PROMPT)
