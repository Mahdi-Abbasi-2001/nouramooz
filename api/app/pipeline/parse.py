"""Turn OCR text into validated question records."""
from pydantic import BaseModel, Field, ValidationError, field_validator

from ..llm.client import LLM
from ..llm.prompts import PARSE_SYSTEM

PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")


class ParsedQuestion(BaseModel):
    number: int | None = None
    page: int | None = None
    text: str = Field(min_length=3)
    options: list[str] = Field(default_factory=list)
    correct_index: int | None = None

    @field_validator("correct_index")
    @classmethod
    def _range(cls, v):
        return v if v is None or 0 <= v <= 3 else None


class ParsedPaper(BaseModel):
    course_code: str | None = None
    course_title: str | None = None
    term: str | None = None
    questions: list[ParsedQuestion] = Field(default_factory=list)

    @field_validator("questions", mode="before")
    @classmethod
    def _drop_unusable(cls, items):
        """One garbled question must not throw away the whole paper."""
        if not isinstance(items, list):
            return items
        good = []
        for item in items:
            try:
                good.append(ParsedQuestion.model_validate(item))
            except ValidationError:
                continue
        return good


def normalize_code(code: str | None) -> str | None:
    if not code:
        return None
    return code.translate(PERSIAN_DIGITS).strip()


def question_confidence(q: ParsedQuestion) -> float:
    """Heuristic confidence so admin review can start with the shakiest items."""
    c = 1.0
    if len(q.options) != 4:
        c -= 0.4
    if q.correct_index is None:
        c -= 0.2
    if len(q.text) < 12:
        c -= 0.2
    if any(len(o.strip()) == 0 for o in q.options):
        c -= 0.2
    filled = [" ".join(o.split()) for o in q.options if o.strip()]
    if len(set(filled)) < len(filled):
        c -= 0.4  # two identical options usually means a lost line was filled in by copying
    return max(c, 0.05)


def parse_paper(llm: LLM, ocr_text: str, retries: int = 2) -> ParsedPaper:
    last: Exception | None = None
    for _ in range(retries + 1):
        try:
            data = llm.chat_json(PARSE_SYSTEM, ocr_text)
            paper = ParsedPaper.model_validate(data)
            paper.course_code = normalize_code(paper.course_code)
            return paper
        except (ValidationError, ValueError) as e:
            last = e
    raise ValueError(f"Could not parse paper: {last}")
