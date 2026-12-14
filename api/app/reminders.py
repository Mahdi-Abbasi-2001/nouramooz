"""Which Bale messages are due right now. The bot sends them and reports back what got through."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import coach, services
from .coach import TEHRAN, fa
from .config import get_settings
from .models import (
    Announcement,
    Answer,
    Assignment,
    AssignmentAttempt,
    ClassMember,
    ClassRoom,
    CoachSetting,
    Course,
    Enrollment,
    ExamAttempt,
    GroupMember,
    GroupMessage,
    GroupSummaryOff,
    Post,
    Question,
    ReminderPref,
    ReviewCard,
    SentNotice,
    StudyGroup,
    StudyPlan,
    Teacher,
    Topic,
    User,
)

QUIET_FROM, QUIET_UNTIL = 22, 8  # nothing is sent at night, Tehran time
EXAM_WINDOW_DAYS = 14
FRIDAY = 4  # datetime.weekday()
FRESH = timedelta(days=2)  # older news isn't news; stops a flood when someone first links


def prefs(db: Session, user_id: int) -> ReminderPref:
    return db.get(ReminderPref, user_id) or ReminderPref(user_id=user_id, daily=True, hour=18,
                                                         classes=True, replies=True)


def groups_on(db: Session, user_id: int) -> bool:
    return db.get(GroupSummaryOff, user_id) is None


def set_groups(db: Session, user_id: int, on: bool) -> None:
    row = db.get(GroupSummaryOff, user_id)
    if on and row:
        db.delete(row)
    elif not on and not row:
        db.add(GroupSummaryOff(user_id=user_id))


def _short(text: str, limit: int = 300) -> str:
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def _plan_lines(db: Session, user_id: int) -> list[str]:
    """Today's practice for each course: the saved plan (maybe the coach's), else the rule-based one."""
    lines = []
    for e in db.scalars(select(Enrollment).where(Enrollment.user_id == user_id)):
        saved = db.scalar(select(StudyPlan).where(
            StudyPlan.user_id == user_id, StudyPlan.course_id == e.course_id, StudyPlan.day == coach.today()))
        setting = db.get(CoachSetting, user_id)
        items = saved.items if saved else coach.build_items(
            db, user_id, e.course_id, setting.minutes if setting else coach.DEFAULT_MINUTES)
        course = db.get(Course, e.course_id).title
        lines += [f"• {course}: {i['title']} ({fa(i['count'])} سؤال)" for i in items
                  if i["type"] == "practice" and i.get("status", "pending") == "pending"]
    return lines[:5]


def _week_summary(db: Session, teacher_id: int, now: datetime, web: str) -> str | None:
    """Fridays: what each of the teacher's classes did this week, in that class's course only."""
    since = now - timedelta(days=7)
    blocks = []
    for room in db.scalars(select(ClassRoom).where(ClassRoom.teacher_id == teacher_id).order_by(ClassRoom.id)):
        members = list(db.scalars(select(ClassMember.user_id).where(ClassMember.class_id == room.id)))
        if not members:
            continue
        rows = db.execute(
            select(ExamAttempt.user_id, Answer.is_correct, Topic.title)
            .join(Answer, Answer.attempt_id == ExamAttempt.id).join(Question, Question.id == Answer.question_id)
            .outerjoin(Topic, Topic.id == Question.topic_id)
            .where(ExamAttempt.user_id.in_(members), ExamAttempt.course_id == room.course_id,
                   Answer.chosen_index.is_not(None), Answer.answered_at >= since)).all()
        block = f"• {room.title}: {fa(len({r[0] for r in rows}))} از {fa(len(members))} دانشجو فعال بودند"
        if rows:
            block += f"، {fa(len(rows))} پاسخ، دقت {fa(round(100 * sum(r[1] for r in rows) / len(rows)))}٪"
            topics: dict[str, list[bool]] = {}
            for _, ok, title in rows:
                if title:
                    topics.setdefault(title, []).append(bool(ok))
            if topics:
                weakest = min(topics, key=lambda t: sum(topics[t]) / len(topics[t]))
                block += f"\n  بیشترین اشتباه: {weakest}"
        blocks.append(block)
    return "📊 خلاصه هفته کلاس‌ها\n" + "\n".join(blocks) + f"\n{web}/teacher" if blocks else None


def _daily(db: Session, user: User, now: datetime) -> str | None:
    due = db.scalar(select(func.count(ReviewCard.id)).where(
        ReviewCard.user_id == user.id, ReviewCard.due <= now))
    exams = [services.aware(e.exam_date) for e in db.scalars(select(Enrollment).where(
        Enrollment.user_id == user.id, Enrollment.exam_date.is_not(None)))]
    days = min(((d - now).days for d in exams if d >= now), default=None)
    plan = _plan_lines(db, user.id)
    if not due and not plan and (days is None or days > EXAM_WINDOW_DAYS):
        return None
    lines = []
    if days is not None and days <= EXAM_WINDOW_DAYS:
        lines.append(f"⏳ {fa(days)} روز تا امتحان مانده.")
    if due:
        lines.append(f"🔁 {fa(due)} کارت برای مرور امروز داری. /review")
    elif not plan:
        lines.append("امروز یک آزمون کوتاه بده. /quick")
    if plan:
        lines += ["📋 برنامه امروز:", *plan]
    return "\n".join(lines)


def _class_news(db: Session, user: User, now: datetime, web: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    rows = db.execute(select(ClassMember, ClassRoom).join(ClassRoom, ClassRoom.id == ClassMember.class_id)
                      .where(ClassMember.user_id == user.id)).all()
    for member, room in rows:
        since = max(now - FRESH, services.aware(member.joined_at))
        for a in db.scalars(select(Announcement).where(Announcement.class_id == room.id)):
            if services.aware(a.created_at) >= since:
                out.append((f"announce:{a.id}", f"📣 {room.title}\n{_short(a.text)}"))
        for a in db.scalars(select(Assignment).where(Assignment.class_id == room.id)):
            due = services.aware(a.due_at)
            if due <= now:
                continue
            submitted = db.scalar(
                select(ExamAttempt.finished_at)
                .join(AssignmentAttempt, AssignmentAttempt.attempt_id == ExamAttempt.id)
                .where(AssignmentAttempt.assignment_id == a.id, AssignmentAttempt.user_id == user.id))
            if submitted:
                continue
            if due - now <= timedelta(days=1):
                hours = max(1, int((due - now).total_seconds() // 3600))
                out.append((f"assign-due:{a.id}",
                            f"⏰ کمتر از {fa(hours + 1)} ساعت تا مهلت «{a.title}» ({room.title}) مانده.\n{web}/dashboard"))
            elif services.aware(a.created_at) >= now - FRESH:
                local = due.astimezone(TEHRAN)
                out.append((f"assign-new:{a.id}",
                            f"📝 تکلیف جدید در {room.title}: «{a.title}»\n{fa(len(a.question_ids))} سؤال، "
                            f"{fa(a.minutes)} دقیقه. مهلت تا ساعت {fa(local.strftime('%H:%M'))}، "
                            f"{fa((local.date() - now.astimezone(TEHRAN).date()).days)} روز دیگر.\n{web}/dashboard"))
    return out


def _replies(db: Session, user: User, now: datetime, web: str) -> list[tuple[str, str]]:
    mine = {p.id: p for p in db.scalars(select(Post).where(
        Post.user_id == user.id, Post.parent_id.is_(None), Post.hidden.is_(False)))}
    if not mine:
        return []
    answers = db.scalars(select(Post).where(Post.parent_id.in_(mine), Post.hidden.is_(False),
                                            Post.user_id != user.id))
    return [(f"reply:{a.id}", f"💬 به سؤالت جواب دادند:\n{_short(a.text)}\n{web}/topics/{a.topic_id}")
            for a in answers if services.aware(a.created_at) >= now - FRESH]


def _group_summary(db: Session, user: User, local: datetime, hour: int, web: str) -> str | None:
    """Others' messages in the 24 hours up to today's reminder hour. Later ones wait for tomorrow."""
    until = local.replace(hour=hour, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    lines = []
    rows = db.execute(select(GroupMember, StudyGroup).join(StudyGroup, StudyGroup.id == GroupMember.group_id)
                      .where(GroupMember.user_id == user.id).order_by(StudyGroup.id)).all()
    for member, group in rows:
        since = max(until - timedelta(days=1), services.aware(member.joined_at))
        times = db.scalars(select(GroupMessage.created_at).where(
            GroupMessage.group_id == group.id, GroupMessage.user_id != user.id,
            GroupMessage.hidden.is_(False)))
        count = sum(since < services.aware(t) <= until for t in times)
        if count:
            lines.append(f"• {group.name}: {fa(count)} پیام تازه")
    return "👥 گروه‌های مطالعه\n" + "\n".join(lines) + f"\n{web}/groups" if lines else None


def pending(db: Session, now: datetime) -> list[dict]:
    local = now.astimezone(TEHRAN)
    if not QUIET_UNTIL <= local.hour < QUIET_FROM:
        return []
    web = get_settings().web_base_url
    out = []
    for user in db.scalars(select(User).where(User.bale_chat_id.is_not(None))):
        p = prefs(db, user.id)
        notices: list[tuple[str, str]] = []
        if p.classes:
            notices += _class_news(db, user, now, web)
        if p.replies:
            notices += _replies(db, user, now, web)
        if p.daily and local.hour >= p.hour and (text := _daily(db, user, now)):
            notices.append((f"daily:{local.date().isoformat()}", text))
        if (local.hour >= p.hour and groups_on(db, user.id)
                and (text := _group_summary(db, user, local, p.hour, web))):
            notices.append((f"groups:{local.date().isoformat()}", text))
        if (p.classes and local.weekday() == FRIDAY and local.hour >= p.hour and db.get(Teacher, user.id)
                and (text := _week_summary(db, user.id, now, web))):
            notices.append((f"week:{local.date().isoformat()}", text))
        if not notices:
            continue
        sent = set(db.scalars(select(SentNotice.key).where(SentNotice.user_id == user.id)))
        out += [{"chat_id": user.bale_chat_id, "key": key, "text": text}
                for key, text in notices if key not in sent]
    return out


def mark_sent(db: Session, chat_id: str, key: str) -> None:
    user = db.scalar(select(User).where(User.bale_chat_id == chat_id))
    if user and not db.scalar(select(SentNotice).where(SentNotice.user_id == user.id,
                                                       SentNotice.key == key)):
        db.add(SentNotice(user_id=user.id, key=key))
