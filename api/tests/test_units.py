from datetime import datetime, timedelta, timezone

from app.llm.client import extract_json, local_embedding
from app.pipeline.dedupe import cosine
from app.pipeline.ingest import OCR_CONFIDENCE_CAP, _confidence
from app.pipeline.parse import ParsedPaper, ParsedQuestion, normalize_code, question_confidence
from app.security import normalize_phone
from app.srs import fsrs_wrapper as srs


def test_extract_json_handles_fences_and_noise():
    assert extract_json('here you go ```json\n{"a": 1}\n``` thanks') == {"a": 1}
    assert extract_json('{"a": {"b": 2}}') == {"a": {"b": 2}}


def test_normalize_phone_variants():
    assert normalize_phone("۰۹۱۲۱۲۳۴۵۶۷") == "09121234567"
    assert normalize_phone("+989121234567") == "09121234567"
    assert normalize_phone("9121234567") == "09121234567"


def test_course_code_digits_and_confidence():
    assert normalize_code("۱۲۱۳۰۰۴") == "1213004"
    good = ParsedQuestion(text="کدام گزینه درست است؟", options=["a", "b", "c", "d"], correct_index=1)
    shaky = ParsedQuestion(text="کوتاه", options=["a", "b"], correct_index=None)
    assert question_confidence(good) == 1.0
    assert question_confidence(shaky) < 0.5


def test_cosine():
    assert abs(cosine([1, 0], [1, 0]) - 1) < 1e-9
    assert abs(cosine([1, 0], [0, 1])) < 1e-9


def test_fsrs_wrong_answer_comes_back_sooner_than_right_answer():
    state, _ = srs.new_card_state()
    good_state, good_due = srs.review(state, "good")
    again_state, again_due = srs.review(state, "again")
    assert again_due <= good_due
    # recall probability drops over time
    later = datetime.now(timezone.utc) + timedelta(days=30)
    assert srs.retrievability(good_state, later) < srs.retrievability(good_state)


def test_local_embedding_matches_reprints_not_other_questions():
    a = local_embedding("کدام گزینه زمان حال کامل است؟ | She goes | She has gone")
    reprint = local_embedding("كدام گزينه زمان حال كامل است ؟ | She goes | She has gone")
    other = local_embedding("پایتخت ایران کدام شهر است؟ | تهران | شیراز")
    assert cosine(a, reprint) > 0.92
    assert cosine(a, other) < 0.6


def test_tesseract_questions_are_flagged_for_review():
    good = ParsedQuestion(text="کدام گزینه درست است؟", options=["a", "b", "c", "d"], correct_index=1)

    class Ocr:
        name = "tesseract"

    assert _confidence(good, Ocr()) == OCR_CONFIDENCE_CAP


def test_one_garbled_question_does_not_lose_the_paper():
    paper = ParsedPaper.model_validate({"questions": [
        {"text": "کدام گزینه درست است؟", "options": ["a", "b", "c", "d"]}, {"text": "", "options": []}]})
    assert len(paper.questions) == 1


def test_identical_options_are_flagged():
    q = ParsedQuestion(text="کدام گزینه درست است؟", options=["a", "b", "c", "b"], correct_index=0)
    assert question_confidence(q) <= 0.6


def test_exam_date_gives_the_term_and_narrow_key_tables_are_read():
    from PIL import Image, ImageDraw

    from app.pipeline import answer_key, ingest

    assert ingest.term_of_date(1405, 6) == "14043" and ingest.term_of_date(1403, 10) == "14031"
    assert ingest.term_of_date(1404, 3) == "14032"
    page = Image.new("RGB", (1400, 2000), "white")
    d = ImageDraw.Draw(page)
    shapes = [(48, 29), (26, 26), (22, 27), (16, 21)] * 3  # الف ب ج د as blocks of those proportions
    for i, (w, h) in enumerate(shapes):
        top = 200 + i * 60
        d.rectangle((900, top, 1210, top + 60), outline="black", width=2)
        d.line((1000, top, 1000, top + 60), fill="black", width=2)
        d.line((1124, top, 1124, top + 60), fill="black", width=2)
        d.rectangle((1062 - w // 2, top + 30 - h // 2, 1062 - w // 2 + w - 1, top + 30 - h // 2 + h - 1), fill="black")
    assert answer_key.narrow_table(page) is not None
    assert answer_key.is_key_page(page) and answer_key.read_key(page) == [0, 1, 2, 3] * 3
