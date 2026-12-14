"""Single OpenAI-compatible client. Any provider reachable from Iran works via LLM_BASE_URL."""
import base64
import json
import math
import re
import zlib
from typing import Protocol

from ..config import get_settings


class LLM(Protocol):
    def chat_json(self, system: str, user: str) -> dict: ...
    def vision_text(self, image_png: bytes, prompt: str) -> str: ...
    def chat_tools(self, messages: list[dict], tools: list[dict]) -> dict: ...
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


_LETTERS = str.maketrans("يكۀة۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩\u200c", "یکهه01234567890123456789 ")


def local_embedding(text: str, size: int = 512) -> list[float]:
    """Character-trigram vector, computed on this machine. Good at spotting the same question
    printed again (OCR noise, Arabic/Persian letter variants); it does not understand paraphrases."""
    t = " ".join(text.translate(_LETTERS).lower().split())
    v = [0.0] * size
    for i in range(max(len(t) - 2, 1)):
        v[zlib.crc32(t[i : i + 3].encode()) % size] += 1.0
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [round(x / norm, 5) for x in v]


class OpenAICompatLLM:
    def __init__(self):
        from openai import OpenAI

        s = get_settings()
        if not s.llm_base_url:
            raise RuntimeError("LLM_BASE_URL is not configured")
        self.s = s
        self.client = OpenAI(base_url=s.llm_base_url, api_key=s.llm_api_key or "none", timeout=120)

    def _extra_body(self) -> dict:
        # DeepSeek "thinks" by default, which can use the whole reply budget before any answer.
        # Extraction and classification don't need it. Other providers may reject the field.
        return {"thinking": {"type": "disabled"}} if "deepseek" in self.s.llm_base_url else {}

    def chat_json(self, system: str, user: str) -> dict:
        r = self.client.chat.completions.create(
            model=self.s.llm_model,
            temperature=0,
            max_tokens=8192,  # a whole paper of questions comes back in one reply
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            extra_body=self._extra_body(),
        )
        if r.choices[0].finish_reason == "length":
            raise ValueError("The model's reply was cut off at the token limit")
        return extract_json(r.choices[0].message.content or "")

    def chat_tools(self, messages: list[dict], tools: list[dict]) -> dict:
        """One step of a tool-using conversation; returns the assistant message."""
        r = self.client.chat.completions.create(
            model=self.s.llm_model, temperature=0.2, max_tokens=1500, messages=messages, tools=tools,
            timeout=40, extra_body=self._extra_body())
        return r.choices[0].message.model_dump(exclude_none=True)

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
        if self.s.embedding_model in ("", "local"):  # providers like DeepSeek have no embeddings
            return [local_embedding(t) for t in texts]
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
