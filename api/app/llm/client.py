"""Single OpenAI-compatible client. Any provider reachable from Iran works via LLM_BASE_URL."""
import base64
import json
import re
from typing import Protocol

from ..config import get_settings


class LLM(Protocol):
    def chat_json(self, system: str, user: str) -> dict: ...
    def vision_text(self, image_png: bytes, prompt: str) -> str: ...
    def embed(self, texts: list[str]) -> list[list[float]]: ...


def extract_json(text: str) -> dict:
    """Pull the first JSON object out of a model reply (handles ```json fences)."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("No JSON object in model reply")
    return json.loads(text[start : end + 1])


class OpenAICompatLLM:
    def __init__(self):
        from openai import OpenAI

        s = get_settings()
        if not s.llm_base_url:
            raise RuntimeError("LLM_BASE_URL is not configured")
        self.s = s
        self.client = OpenAI(base_url=s.llm_base_url, api_key=s.llm_api_key or "none", timeout=120)

    def chat_json(self, system: str, user: str) -> dict:
        r = self.client.chat.completions.create(
            model=self.s.llm_model,
            temperature=0,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        )
        return extract_json(r.choices[0].message.content or "")

    def vision_text(self, image_png: bytes, prompt: str) -> str:
        b64 = base64.b64encode(image_png).decode()
        r = self.client.chat.completions.create(
            model=self.s.llm_vision_model or self.s.llm_model,
            temperature=0,
            messages=[{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
            ]}],
        )
        return r.choices[0].message.content or ""

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), 64):
            r = self.client.embeddings.create(model=self.s.embedding_model, input=texts[i : i + 64])
            out.extend(d.embedding for d in r.data)
        return out


_llm: LLM | None = None


def get_llm() -> LLM:
    global _llm
    if _llm is None:
        _llm = OpenAICompatLLM()
    return _llm


def set_llm(llm: LLM | None) -> None:
    """Tests inject a fake here."""
    global _llm
    _llm = llm
