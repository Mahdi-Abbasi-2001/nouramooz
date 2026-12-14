"""Database models. Embeddings are stored as JSON lists so the base runs on SQLite and Postgres."""
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


class Course(Base):
    __tablename__ = "course"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)  # canonical code
    title: Mapped[str] = mapped_column(String(200))
    exam_question_count: Mapped[int] = mapped_column(Integer, default=30)
    exam_minutes: Mapped[int] = mapped_column(Integer, default=60)
    topics: Mapped[list["Topic"]] = relationship(back_populates="course")


class CourseAlias(Base):
    """PNU course codes change between years; every alias maps to one canonical course."""
    __tablename__ = "course_alias"
    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("course.id"))
    alias_code: Mapped[str] = mapped_column(String(32), unique=True)


class Topic(Base):
    __tablename__ = "topic"
    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("course.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    chapter: Mapped[str] = mapped_column(String(100), default="")
    course: Mapped[Course] = relationship(back_populates="topics")


class Paper(Base):
    __tablename__ = "paper"
    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int | None] = mapped_column(ForeignKey("course.id"), nullable=True)
    term: Mapped[str] = mapped_column(String(32), default="")  # e.g. "14031"
    source: Mapped[str] = mapped_column(String(300), default="")
    file_path: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(20), default="uploaded")  # uploaded|processing|parsed|failed
    error: Mapped[str] = mapped_column(Text, default="")
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("user.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    pages: Mapped[list["Page"]] = relationship(back_populates="paper")


class Page(Base):
    __tablename__ = "page"
    id: Mapped[int] = mapped_column(primary_key=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("paper.id"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    image_path: Mapped[str] = mapped_column(String(500))
    ocr_text: Mapped[str] = mapped_column(Text, default="")
    paper: Mapped[Paper] = relationship(back_populates="pages")


class RepeatGroup(Base):
    __tablename__ = "repeat_group"
    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("course.id"), index=True)


class Question(Base):
    __tablename__ = "question"
    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int | None] = mapped_column(ForeignKey("course.id"), index=True, nullable=True)
    paper_id: Mapped[int | None] = mapped_column(ForeignKey("paper.id"), nullable=True)
    page_id: Mapped[int | None] = mapped_column(ForeignKey("page.id"), nullable=True)
    term: Mapped[str] = mapped_column(String(32), default="")
    number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text: Mapped[str] = mapped_column(Text)
    options: Mapped[list] = mapped_column(JSON, default=list)  # list of 4 strings
    correct_index: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 0..3
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|approved|rejected
    embedding: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    repeat_group_id: Mapped[int | None] = mapped_column(ForeignKey("repeat_group.id"), nullable=True, index=True)
    topic_id: Mapped[int | None] = mapped_column(ForeignKey("topic.id"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    explanation: Mapped["Explanation | None"] = relationship(back_populates="question", uselist=False)


class Explanation(Base):
    __tablename__ = "explanation"
    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("question.id"), unique=True)
    text: Mapped[str] = mapped_column(Text)
    citation: Mapped[str] = mapped_column(String(300), default="")  # e.g. "کتاب درسی، ص ۴۲"
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft|approved|flagged
    question: Mapped[Question] = relationship(back_populates="explanation")


class User(Base):
    __tablename__ = "user"
    id: Mapped[int] = mapped_column(primary_key=True)
    phone: Mapped[str] = mapped_column(String(20), unique=True)
    nickname: Mapped[str] = mapped_column(String(60), default="")
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    bale_chat_id: Mapped[str | None] = mapped_column(String(40), nullable=True, unique=True)
    link_code: Mapped[str | None] = mapped_column(String(12), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Enrollment(Base):
    """A student follows a course and (optionally) has an exam date."""
    __tablename__ = "enrollment"
    __table_args__ = (UniqueConstraint("user_id", "course_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("course.id"))
    exam_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ExamAttempt(Base):
    __tablename__ = "exam_attempt"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("course.id"))
    kind: Mapped[str] = mapped_column(String(20), default="mock")  # mock|practice|quick
    question_ids: Mapped[list] = mapped_column(JSON, default=list)
    minutes: Mapped[int] = mapped_column(Integer, default=60)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)


class Answer(Base):
    __tablename__ = "answer"
    __table_args__ = (UniqueConstraint("attempt_id", "question_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("exam_attempt.id"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("question.id"))
    chosen_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_correct: Mapped[bool] = mapped_column(Boolean, default=False)
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ReviewCard(Base):
    __tablename__ = "review_card"
    __table_args__ = (UniqueConstraint("user_id", "question_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("question.id"))
    course_id: Mapped[int] = mapped_column(ForeignKey("course.id"), index=True)
    fsrs_state: Mapped[dict] = mapped_column(JSON, default=dict)
    due: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    reps: Mapped[int] = mapped_column(Integer, default=0)
    lapses: Mapped[int] = mapped_column(Integer, default=0)


class QuestionReport(Base):
    """'Report a mistake' button on every question."""
    __tablename__ = "question_report"
    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("question.id"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("user.id"), nullable=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Event(Base):
    __tablename__ = "event"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("user.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(60), index=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


class BookChunk(Base):
    """Textbook passages used to ground explanations and to cite page numbers."""
    __tablename__ = "book_chunk"
    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("course.id"), index=True)
    page: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)


class CoachSetting(Base):
    __tablename__ = "coach_setting"
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), primary_key=True)
    minutes: Mapped[int] = mapped_column(Integer, default=15)


class StudyPlan(Base):
    """One plan per student, course and day. `items` holds what to do and why."""
    __tablename__ = "study_plan"
    __table_args__ = (UniqueConstraint("user_id", "course_id", "day"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("course.id"))
    day: Mapped[str] = mapped_column(String(10))  # Tehran date, YYYY-MM-DD
    source: Mapped[str] = mapped_column(String(10), default="rules")  # rules | agent (later)
    items: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AgentOptIn(Base):
    """Students who asked the coach agent to plan for them (a row means yes)."""
    __tablename__ = "agent_opt_in"
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), primary_key=True)


class AgentRun(Base):
    """Every agent run, so an admin can inspect any decision."""
    __tablename__ = "agent_run"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("course.id"))
    day: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10), default="running")  # running|ok|failed|unused
    note: Mapped[str] = mapped_column(Text, default="")
    trace: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Teacher(Base):
    """A user an admin made a teacher."""
    __tablename__ = "teacher"
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), primary_key=True)


class ClassRoom(Base):
    """A teacher's class for ONE course: joining shares only that course's activity."""
    __tablename__ = "classroom"
    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("course.id"))
    title: Mapped[str] = mapped_column(String(120))
    code: Mapped[str] = mapped_column(String(12), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ClassMember(Base):
    __tablename__ = "class_member"
    __table_args__ = (UniqueConstraint("class_id", "user_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classroom.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Ticket(Base):
    """A student's or teacher's request to the admins, e.g. to add a course's past papers."""
    __tablename__ = "ticket"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    course_name: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(10), default="open")  # open | done | rejected
    reply: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Assignment(Base):
    """An exam a teacher sets for a class. The questions are fixed, so results are comparable."""
    __tablename__ = "assignment"
    id: Mapped[int] = mapped_column(primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classroom.id"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    question_ids: Mapped[list] = mapped_column(JSON, default=list)
    minutes: Mapped[int] = mapped_column(Integer)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AssignmentAttempt(Base):
    """One attempt per student."""
    __tablename__ = "assignment_attempt"
    __table_args__ = (UniqueConstraint("assignment_id", "user_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("assignment.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("exam_attempt.id"))


class Job(Base):
    """Parsing one uploaded file in the background, with progress the admin can follow."""
    __tablename__ = "job"
    id: Mapped[int] = mapped_column(primary_key=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("paper.id"), index=True)
    file_name: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(String(10), default="queued")  # queued|running|done|failed|cancelled
    total_exams: Mapped[int] = mapped_column(Integer, default=0)
    done_exams: Mapped[int] = mapped_column(Integer, default=0)
    added: Mapped[int] = mapped_column(Integer, default=0)
    skipped: Mapped[int] = mapped_column(Integer, default=0)  # already in the bank
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# ---------- learning: lessons and the tutor ----------
class Lesson(Base):
    """A short study note for one topic. Students only see it once an admin publishes it."""
    __tablename__ = "lesson"
    topic_id: Mapped[int] = mapped_column(ForeignKey("topic.id"), primary_key=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    points: Mapped[list] = mapped_column(JSON, default=list)
    pitfalls: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(12), default="draft")  # draft|published
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class TutorMessage(Base):
    __tablename__ = "tutor_message"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("course.id"), index=True)
    role: Mapped[str] = mapped_column(String(8))  # student|tutor
    text: Mapped[str] = mapped_column(Text)
    grounded: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


# ---------- community: topic questions, announcements ----------
class Post(Base):
    """A question on a topic (parent_id empty) or an answer to one."""
    __tablename__ = "post"
    id: Mapped[int] = mapped_column(primary_key=True)
    topic_id: Mapped[int] = mapped_column(Integer, index=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("course.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("post.id"), nullable=True, index=True)
    text: Mapped[str] = mapped_column(Text)
    hidden: Mapped[bool] = mapped_column(Boolean, default=False)
    accepted: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PostReport(Base):
    __tablename__ = "post_report"
    __table_args__ = (UniqueConstraint("post_id", "user_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("post.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"))
    reason: Mapped[str] = mapped_column(String(200), default="")
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)


class Announcement(Base):
    __tablename__ = "announcement"
    id: Mapped[int] = mapped_column(primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classroom.id"), index=True)
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


# ---------- Bale reminders ----------
class ReminderPref(Base):
    __tablename__ = "reminder_pref"
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), primary_key=True)
    daily: Mapped[bool] = mapped_column(Boolean, default=True)
    hour: Mapped[int] = mapped_column(Integer, default=18)  # Tehran time
    classes: Mapped[bool] = mapped_column(Boolean, default=True)  # assignments and announcements
    replies: Mapped[bool] = mapped_column(Boolean, default=True)  # answers to my questions


class GroupSummaryOff(Base):
    """Students who turned the daily study-group summary off (a row means off)."""
    __tablename__ = "group_summary_off"
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), primary_key=True)


class SentNotice(Base):
    """What has already been sent, so nobody gets the same message twice."""
    __tablename__ = "sent_notice"
    __table_args__ = (UniqueConstraint("user_id", "key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    key: Mapped[str] = mapped_column(String(60))
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


# ---------- study groups and shared notes ----------
class StudyGroup(Base):
    __tablename__ = "study_group"
    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("course.id"), index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("user.id"))
    name: Mapped[str] = mapped_column(String(80))
    about: Mapped[str] = mapped_column(String(300), default="")
    code: Mapped[str] = mapped_column(String(12), unique=True)
    private: Mapped[bool] = mapped_column(Boolean, default=False)  # joinable by code only
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class GroupMember(Base):
    __tablename__ = "group_member"
    __table_args__ = (UniqueConstraint("group_id", "user_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("study_group.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class GroupMessage(Base):
    __tablename__ = "group_message"
    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("study_group.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    text: Mapped[str] = mapped_column(Text)
    hidden: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Note(Base):
    """A student's own words on a topic, for everyone or for one study group. Text only."""
    __tablename__ = "note"
    id: Mapped[int] = mapped_column(primary_key=True)
    topic_id: Mapped[int] = mapped_column(Integer, index=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("course.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    group_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(Text)
    hidden: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class NoteVote(Base):
    __tablename__ = "note_vote"
    __table_args__ = (UniqueConstraint("note_id", "user_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    note_id: Mapped[int] = mapped_column(ForeignKey("note.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"))


class ContentReport(Base):
    """Reports on notes and group messages (posts have their own table)."""
    __tablename__ = "content_report"
    __table_args__ = (UniqueConstraint("kind", "ref_id", "user_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(10))  # note|message
    ref_id: Mapped[int] = mapped_column(Integer)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"))
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)


class BookJob(Base):
    """Reading one uploaded textbook in the background."""
    __tablename__ = "book_job"
    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("course.id"), index=True)
    file_name: Mapped[str] = mapped_column(String(300), default="")
    file_path: Mapped[str] = mapped_column(String(500))
    first_page: Mapped[int] = mapped_column(Integer, default=1)  # PDF page that is the book's page 1
    force_ocr: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(10), default="queued")  # queued|running|done|failed|cancelled
    total_pages: Mapped[int] = mapped_column(Integer, default=0)
    done_pages: Mapped[int] = mapped_column(Integer, default=0)
    ocr_pages: Mapped[int] = mapped_column(Integer, default=0)
    empty_pages: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# ---------- motivation ----------
class LeaderboardOptIn(Base):
    """Students who agreed to appear on course leaderboards, by nickname."""
    __tablename__ = "leaderboard_opt_in"
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), primary_key=True)


# ---------- descriptive questions and answer-key votes ----------
class Essay(Base):
    __tablename__ = "essay"
    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("course.id"), index=True)
    topic_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text: Mapped[str] = mapped_column(Text)
    model_answer: Mapped[str] = mapped_column(Text)
    points: Mapped[int] = mapped_column(Integer, default=2)
    status: Mapped[str] = mapped_column(String(10), default="draft")  # draft|published


class EssayAnswer(Base):
    __tablename__ = "essay_answer"
    id: Mapped[int] = mapped_column(primary_key=True)
    essay_id: Mapped[int] = mapped_column(Integer, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    text: Mapped[str] = mapped_column(Text)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)  # None: not graded
    feedback: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class KeyVote(Base):
    """A student's guess at the answer of a question that has no key."""
    __tablename__ = "key_vote"
    __table_args__ = (UniqueConstraint("question_id", "user_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("question.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"))
    choice: Mapped[int] = mapped_column(Integer)


class Feedback(Base):
    """What users say about the app itself."""
    __tablename__ = "feedback"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    text: Mapped[str] = mapped_column(Text)
    page: Mapped[str] = mapped_column(String(100), default="")
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


# ---------- login codes (survive restarts and work with several API processes) ----------
class LoginCode(Base):
    __tablename__ = "login_code"
    phone: Mapped[str] = mapped_column(String(20), primary_key=True)
    code: Mapped[str] = mapped_column(String(64))
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    wrong: Mapped[int] = mapped_column(Integer, default=0)


class LoginRequest(Base):
    __tablename__ = "login_request"
    id: Mapped[int] = mapped_column(primary_key=True)
    phone: Mapped[str] = mapped_column(String(20), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
