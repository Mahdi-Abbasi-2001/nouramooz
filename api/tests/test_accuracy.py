from app.models import Question
from scripts.accuracy import item, score


def test_only_checked_items_count_and_letter_variants_are_equal():
    q = Question(id=1, term="14021", number=1, text="متن يک", options=["الف", "ب", "ج", "د"], correct_index=1)
    good, bad, unchecked = item(q, "درس"), item(q, "درس"), item(q, "درس")
    good.update(checked=True, text="متن یک")
    bad.update(checked=True, answer=3)
    assert score([good, bad, unchecked]) == {"checked": 2, "text_correct": 1.0, "options_correct": 1.0,
                                             "answer_key_correct": 0.5}
