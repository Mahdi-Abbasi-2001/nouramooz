import hashlib
import io
import os
import tempfile

import numpy as np
import pytest
from PIL import Image

_tmp = tempfile.mkdtemp()
os.environ.update({
    "DEV_MODE": "true",
    "DATABASE_URL": f"sqlite:///{_tmp}/test.db", "UPLOAD_DIR": f"{_tmp}/uploads",
    "JOBS_INLINE": "true", "JOBS_SYNC": "true", "DEV_OTP_CODE": "12345", "ADMIN_PHONES": "09120000000",
    "OCR_ENGINE": "vision_llm", "LLM_BASE_URL": "http://fake",
})

from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.llm import client as llm_client  # noqa: E402
from app.main import app  # noqa: E402


class FakeLLM:
    """Deterministic stand-in: embeddings from character trigrams, canned JSON for each prompt."""
    papers: dict[str, dict] = {}

    def chat_json(self, system: str, user: str) -> dict:
        if "extract multiple-choice" in system:
            key = "A" if "TERM_A" in user else "B"
            return self.papers[key]
        if "classifies" in system or "classify" in system:
            return {"topic_id": 1, "confidence": 0.9}
        if "tutor" in system:
            return {"explanation": "چون گزینه درست با متن کتاب می‌خواند.", "cited_page": 12}
        raise AssertionError("unexpected prompt")

    def vision_text(self, image_png: bytes, prompt: str) -> str:
        return "TERM_A" if hashlib.md5(image_png).hexdigest() in FakeLLM.term_a_images else "TERM_B"

    term_a_images: set[str] = set()

    def embed(self, texts):
        out = []
        for t in texts:
            v = np.zeros(256)
            for i in range(len(t) - 2):
                v[hash(t[i:i + 3]) % 256] += 1
            out.append((v / (np.linalg.norm(v) or 1)).tolist())
        return out


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    llm = FakeLLM()
    llm_client.set_llm(llm)
    yield llm
    llm_client.set_llm(None)


@pytest.fixture
def client():
    return TestClient(app)


def login(client, phone):
    client.post("/auth/request-otp", json={"phone": phone})
    r = client.post("/auth/verify", json={"phone": phone, "code": "12345"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture
def admin(client):
    return login(client, "09120000000")


@pytest.fixture
def student(client):
    return login(client, "09121111111")


def png_bytes(color: int) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (40, 40), (color, color, color)).save(buf, "PNG")
    return buf.getvalue()
