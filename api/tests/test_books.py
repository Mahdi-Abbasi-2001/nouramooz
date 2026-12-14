import pymupdf
import pytest
from test_roles import approved_course

from app import tutor
from app.db import SessionLocal
from app.llm import client as llm_client
from app.models import BookChunk
from app.pipeline import book

LINE = "This is a sample page about the history of management and the people in it."


def pdf(*pages):
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_textbox((40, 40, 550, 800), text, fontsize=11)
    return doc.tobytes()


def upload(client, admin, cid, data, **form):
    return client.post(f"/admin/courses/{cid}/book/file", headers=admin,
                       files={"file": ("book.pdf", data, "application/pdf")}, data=form)


@pytest.fixture
def cid(client, admin, fresh_db):
    return approved_course(client, admin)


def test_scrambled_text_is_not_trusted():
    assert book.usable("این متن درباره مدیریت است و در آن از رهبری و تیم که مهم است سخن می‌رود")
    assert not book.usable("تسا تیریدم هرابرد نتم نیا دور یم نخس مهم یربهر زا نآ رد و هک")
    assert not book.usable("کم")
    assert all(len(p) <= book.PASSAGE for p in book.passages("word " * 1000 + "\n" + "x " * 900))


def test_upload_uses_printed_page_numbers_and_can_be_corrected(client, admin, student, cid, monkeypatch):
    seen = []
    monkeypatch.setattr(book, "ocr_page", lambda png: seen.append(png) or "")
    job = upload(client, admin, cid, pdf("cover", LINE + " one", "", LINE + " three"), first_page=2).json()
    assert job["status"] == "done" and (job["total_pages"], job["empty_pages"]) == (3, 1) and not seen
    url = f"/admin/courses/{cid}/book"
    assert client.get(url, headers=admin).json()["pages"] == [1, 3]
    assert client.get(f"{url}/pages/3", headers=admin).json()["text"].endswith("three")
    assert client.put(f"{url}/pages/3", headers=admin, json={"text": "corrected " + LINE}).status_code == 200
    assert client.get(f"{url}/pages/3", headers=admin).json()["text"].startswith("corrected")
    for method, path in (("get", url), ("get", f"{url}/pages/1"), ("delete", url), ("get", "/admin/book-jobs")):
        assert client.request(method, path, headers=student).status_code == 403
    assert client.delete(url, headers=admin).json()["removed"] == 2


def test_ocr_fallback_failure_keeps_the_old_book(client, admin, cid, monkeypatch):
    client.post(f"/admin/courses/{cid}/book", headers=admin, json=["old " + LINE])
    monkeypatch.setattr(book, "ocr_page", lambda png: LINE + " scanned")
    job = upload(client, admin, cid, pdf("x"), force_ocr=True).json()
    assert job["status"] == "done" and job["ocr_pages"] == 1
    monkeypatch.setattr(book, "ocr_page", lambda png: "")
    bad = upload(client, admin, cid, pdf("y"), force_ocr=True).json()
    assert bad["status"] == "failed" and "No readable text" in bad["error"]
    text = client.get(f"/admin/courses/{cid}/book/pages/1", headers=admin).json()["text"]
    assert text.endswith("scanned")
    assert upload(client, admin, cid, b"not a pdf").status_code == 422
    assert upload(client, admin, cid, pdf("x"), first_page=9).status_code == 422


def test_tutor_cites_only_pages_it_was_shown(client, admin, cid):
    class Model:
        def __init__(self, page):
            self.page = page

        def embed(self, texts):
            return [llm_client.local_embedding(t) for t in texts]

        def chat_json(self, system, user):
            assert "[page 3]" in user
            return {"answer": "جواب", "grounded": True, "page": self.page}

    llm_client.set_llm(Model(3))
    client.post(f"/admin/courses/{cid}/book", headers=admin, json=["", "", LINE])
    db = SessionLocal()
    assert db.query(BookChunk).count() == 1
    assert tutor.answer(db, Model(3), cid, "management?", [])[0] == "جواب\n(کتاب درسی، ص ۳)"
    assert tutor.answer(db, Model(77), cid, "management?", [])[0] == "جواب"
    db.close()


def test_backwards_persian_text_is_caught_by_comparing_with_ocr(monkeypatch):
    right = "این متن درباره مدیریت است و در آن از رهبری و تیم که مهم است سخن می‌رود"
    backwards = " ".join(reversed(right.split()))
    monkeypatch.setattr(book, "ocr_page", lambda png: right)
    monkeypatch.setattr(book, "_render", lambda page: b"")
    for layer, trusted in ((right, True), (backwards, False)):
        monkeypatch.setattr(book, "_layer", lambda page, text=layer: text)
        assert book.layer_trusted([None], range(1)) is trusted
