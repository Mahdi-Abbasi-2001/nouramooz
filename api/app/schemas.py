from datetime import datetime

from pydantic import BaseModel, Field


class OTPRequest(BaseModel):
    phone: str


class OTPVerify(BaseModel):
    phone: str
    code: str


class TokenOut(BaseModel):
    token: str
    is_admin: bool


class QuestionOut(BaseModel):
    """Student-facing question: never includes the correct answer."""
    id: int
    number: int | None
    text: str
    options: list[str]
    term: str
    topic_id: int | None
    repeat_count: int = 1  # how many terms this question (or its twins) appeared in


class QuestionAdmin(BaseModel):
    id: int
    course_id: int | None
    paper_id: int | None
    page_id: int | None
    term: str
    number: int | None
    text: str
    options: list[str]
    correct_index: int | None
    confidence: float
    status: str
    topic_id: int | None
    repeat_group_id: int | None
    model_config = {"from_attributes": True}


class QuestionPatch(BaseModel):
    text: str | None = None
    options: list[str] | None = None
    correct_index: int | None = None
    topic_id: int | None = None
    course_id: int | None = None
    term: str | None = None
    status: str | None = None


class CourseIn(BaseModel):
    code: str
    title: str
    exam_question_count: int = 30
    exam_minutes: int = 60


class TopicIn(BaseModel):
    title: str
    chapter: str = ""


class ExamCreate(BaseModel):
    course_id: int
    kind: str = Field(default="mock", pattern="^(mock|practice|quick)$")
    topic_id: int | None = None
    repeated_only: bool = False
    term: str | None = None
    count: int | None = None


class AnswerIn(BaseModel):
    question_id: int
    chosen_index: int | None


class ReviewAnswer(BaseModel):
    chosen_index: int


class EnrollIn(BaseModel):
    exam_date: datetime | None = None


class ReportIn(BaseModel):
    reason: str = ""


class QuestionNew(BaseModel):
    course_id: int
    text: str = Field(min_length=3)
    options: list[str] = Field(min_length=4, max_length=4)
    correct_index: int = Field(ge=0, le=3)
    term: str = ""
    topic_id: int | None = None
