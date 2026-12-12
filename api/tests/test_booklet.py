"""Booklets: several exams in one file, each followed by an answer-key table. Uses drawn pages."""
import io

from PIL import Image, ImageDraw

from app.pipeline import answer_key
from app.pipeline.ingest import Block, apply_key, parse_blocks, split_exams
from app.pipeline.parse import ParsedQuestion

# letter shapes as (width, height, has_dot): alef wide, be wide-low, jim tall, dal short
SHAPES = {0: (64, 31, False), 1: (38, 26, False), 2: (25, 31, False), 3: (19, 21, False)}


def key_page(answers):
    img = Image.new("L", (1000, 1500), 255)
    d = ImageDraw.Draw(img)
    for i in range(len(answers) + 1):
        d.line([(200, 150 + i * 80), (800, 150 + i * 80)], fill=120, width=3)
    for i, a in enumerate(answers):
        w, h, _ = SHAPES[a]
        x, y = 330, 150 + i * 80 + 20
        d.rectangle([x, y, x + w - 1, y + h - 1], fill=0)
    return img


def test_reads_rows_and_letters_from_a_drawn_table():
    answers = [0, 1, 2, 3, 0, 3, 2, 1, 0, 2]
    img = key_page(answers)
    assert answer_key.is_key_page(img)
    assert answer_key.read_key(img) == answers


def test_question_page_is_not_a_key_page():
    img = Image.new("L", (1000, 1500), 255)
    ImageDraw.Draw(img).line([(100, 100), (900, 100)], fill=0, width=3)
    assert not answer_key.is_key_page(img)


def test_split_and_apply_key(tmp_path, monkeypatch):
    monkeypatch.setattr(answer_key, "read_header", lambda img: ("1211661", "14032"))
    blank = Image.new("L", (1000, 1500), 255)
    paths = []
    for i, img in enumerate([blank, blank, key_page([0, 1, 2, 3, 0, 1, 2, 3, 0, 1]), blank]):
        p = tmp_path / f"{i}.png"
        img.save(p)
        paths.append(p)
    exams = split_exams(paths)
    assert [len(e.pages) for e in exams] == [2, 1]
    assert exams[0].term == "14032" and exams[0].key[:4] == [0, 1, 2, 3] and exams[1].key is None


def question(n, text):
    return ParsedQuestion(number=n, text=text, correct_index=3)


def test_complete_exam_is_matched_in_order():
    qs = [question(n, "سؤال آزمایشی") for n in (1, 1, 9)]  # numbering garbled, order right
    apply_key(qs, [0, 1, 2])
    assert [q.correct_index for q in qs] == [0, 1, 2]


def test_renumbered_questions_after_a_gap_get_no_answer():
    ocr = "۱۰۱۰(۱) پایتخت ایران کدام شهر است؟\n۱۰۱۰(۳) بلندترین قله کشور کدام است؟"
    # the parser lost question 2 and renumbered question 3 as 2
    qs = [question(1, "پایتخت ایران کدام شهر است؟"), question(2, "بلندترین قله کشور کدام است؟")]
    apply_key(qs, [0, 1, 2], ocr)
    assert [q.correct_index for q in qs] == [0, None]
    qs[1].number = 3
    apply_key(qs, [0, 1, 2], ocr)
    assert [q.correct_index for q in qs] == [0, 2]


def test_every_block_becomes_a_question_even_if_the_model_skips_it():
    class Silent:
        def chat_json(self, system, user):
            return {"questions": [{"number": 1, "text": "سؤال اول چیست؟", "options": ["a", "b", "c", "d"]}]}

    class Ocr:
        name = "tesseract"

        def read(self, png):
            return "متن خام"

    buf = io.BytesIO()
    Image.new("L", (10, 10), 255).save(buf, "PNG")
    blocks = [Block(1, 3, "a", buf.getvalue()), Block(2, 3, "متن خام سؤال دوم", buf.getvalue())]
    out = parse_blocks(Silent(), blocks, Ocr())
    assert [q.number for q in out] == [1, 2] and out[1].text == "متن خام سؤال دوم" and out[1].page == 3
