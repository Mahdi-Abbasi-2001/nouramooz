"""How accurate is the question bank? A person checks a random sample; this scores it.

    python -m scripts.accuracy export 100     # writes ../data/gold/sample.json
    # open the file, compare each item with the original paper, fix "text", "options" or "answer" (1-4)
    # where they are wrong, and set "checked": true
    python -m scripts.accuracy score

The file holds question text: it stays out of git.
"""
import json
import random
import sys
import unicodedata
from pathlib import Path

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Course, Question

GOLD = Path(__file__).resolve().parent.parent.parent / "data" / "gold" / "sample.json"


def _same(a: str, b: str) -> bool:
    def norm(s):
        return "".join(unicodedata.normalize("NFKC", s).replace("ي", "ی").replace("ك", "ک").replace("‌", "").split())
    return norm(a) == norm(b)


def item(q: Question, course: str) -> dict:
    fields = {"text": q.text, "options": list(q.options),
              "answer": None if q.correct_index is None else q.correct_index + 1}
    return {"id": q.id, "course": course, "term": q.term, "number": q.number, "checked": False, **fields,
            "parsed": fields}


def score(items: list[dict]) -> dict:
    checked = [i for i in items if i.get("checked")]
    if not checked:
        return {"checked": 0}
    text = sum(_same(i["text"], i["parsed"]["text"]) for i in checked)
    options = sum(len(i["options"]) == len(i["parsed"]["options"])
                  and all(map(_same, i["options"], i["parsed"]["options"])) for i in checked)
    key = sum(i["answer"] == i["parsed"]["answer"] for i in checked)
    n = len(checked)
    return {"checked": n, "text_correct": round(text / n, 3), "options_correct": round(options / n, 3),
            "answer_key_correct": round(key / n, 3)}


def main(argv: list[str]) -> None:
    if argv[:1] == ["score"]:
        print(json.dumps(score(json.loads(GOLD.read_text(encoding="utf-8"))), indent=1))
        return
    if argv[:1] != ["export"]:
        raise SystemExit(__doc__)
    if GOLD.exists():
        raise SystemExit(f"{GOLD} exists; move it away first so checked work isn't lost")
    db = SessionLocal()
    pool = db.scalars(select(Question).where(Question.status == "approved", Question.paper_id.is_not(None))).all()
    sample = random.sample(pool, min(int(argv[1]) if len(argv) > 1 else 100, len(pool)))
    items = [item(q, db.get(Course, q.course_id).title) for q in sorted(sample, key=lambda q: (q.paper_id, q.id))]
    GOLD.parent.mkdir(parents=True, exist_ok=True)
    GOLD.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(items)} questions written to {GOLD}")


if __name__ == "__main__":
    main(sys.argv[1:])
