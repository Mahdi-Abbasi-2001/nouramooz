import hmac
import logging
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import services
from ..config import get_settings
from ..db import get_db
from ..deps import current_user
from ..events import log_event
from ..models import LoginCode, LoginRequest, Teacher, User, now
from ..schemas import OTPRequest, OTPVerify, TokenOut
from ..security import create_token, normalize_phone

router = APIRouter(prefix="/auth", tags=["auth"])
log = logging.getLogger("nouramooz")
OTP_SECONDS, OTP_TRIES, OTP_PER_HOUR = 300, 5, 5


def _hash(phone: str, code: str) -> str:
    """Codes are not stored as written; the secret keeps the five digits from being guessed offline."""
    return hmac.new(get_settings().jwt_secret.encode(), f"{phone}:{code}".encode(), "sha256").hexdigest()


def send_sms(phone: str, code: str) -> None:
    """Hook for an Iranian SMS provider (Kavenegar, Melipayamak, ...). Until then: the server log."""
    log.warning("OTP for %s is %s (no SMS provider yet)", phone, code)


def _privileged(db: Session, phone: str) -> bool:
    user = db.scalar(select(User).where(User.phone == phone))
    return phone in get_settings().admin_phone_set or bool(
        user and (user.is_admin or db.get(Teacher, user.id)))


@router.post("/request-otp")
def request_otp(body: OTPRequest, db: Session = Depends(get_db)):
    phone = normalize_phone(body.phone)
    if not (phone.startswith("09") and len(phone) == 11 and phone.isdigit()):
        raise HTTPException(422, "Enter a valid mobile number like 09123456789")
    s = get_settings()
    if not s.dev_mode:  # otherwise asking for new codes would give unlimited guesses
        hour_ago = now() - timedelta(hours=1)
        db.execute(delete(LoginRequest).where(LoginRequest.at < hour_ago))
        if db.scalar(select(func.count(LoginRequest.id)).where(LoginRequest.phone == phone)) >= OTP_PER_HOUR:
            raise HTTPException(429, "Too many codes requested; try again later")
        db.add(LoginRequest(phone=phone))
    code = s.dev_otp_code or f"{secrets.randbelow(100000):05d}"
    db.merge(LoginCode(phone=phone, code=_hash(phone, code),
                       expires=now() + timedelta(seconds=OTP_SECONDS), wrong=0))
    db.commit()
    send_sms(phone, code)
    if s.mock_sms and not _privileged(db, phone):
        return {"sent": True, "code": code}
    return {"sent": True}


@router.post("/verify", response_model=TokenOut)
def verify(body: OTPVerify, db: Session = Depends(get_db)):
    phone = normalize_phone(body.phone)
    guess = body.code.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
    saved = db.get(LoginCode, phone)
    if (not saved or services.aware(saved.expires) < now()
            or not hmac.compare_digest(saved.code, _hash(phone, guess))):
        if saved:
            saved.wrong += 1
            if saved.wrong >= OTP_TRIES:
                db.delete(saved)
            db.commit()
        raise HTTPException(401, "That code isn't right")
    db.delete(saved)
    user = db.scalar(select(User).where(User.phone == phone))
    if not user:
        s = get_settings()
        if s.mock_sms and phone not in s.admin_phone_set and db.scalar(
                select(func.count(User.id)).where(User.created_at >= now() - timedelta(days=1))
        ) >= s.new_accounts_per_day:
            db.commit()
            raise HTTPException(429, "Too many new accounts today")
        user = User(phone=phone, is_admin=phone in get_settings().admin_phone_set)
        db.add(user)
        db.flush()
    log_event(db, user.id, "login")
    db.commit()
    return TokenOut(token=create_token(user.id), is_admin=user.is_admin)


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"id": user.id, "phone": user.phone, "nickname": user.nickname,
            "is_admin": user.is_admin, "is_teacher": db.get(Teacher, user.id) is not None,
            "bale_linked": bool(user.bale_chat_id)}


@router.post("/bale-link-code")
def bale_link_code(user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.link_code = secrets.token_hex(3).upper()
    db.commit()
    return {"code": user.link_code}


# --- used by the Bale bot service (shared secret, not a user token) ---
def bot_auth(x_bot_secret: str = Header(default="")):
    if not secrets.compare_digest(x_bot_secret.encode(), get_settings().bot_secret.encode()):
        raise HTTPException(403, "Bad bot secret")


@router.post("/bot/link", dependencies=[Depends(bot_auth)])
def bot_link(chat_id: str, code: str, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.link_code == code.upper()))
    if not user:
        raise HTTPException(404, "Unknown code")
    # one chat, one account: linking it again moves it here
    for other in db.scalars(select(User).where(User.bale_chat_id == chat_id, User.id != user.id)):
        other.bale_chat_id = None
    db.flush()
    user.bale_chat_id, user.link_code = chat_id, None
    db.commit()
    return {"ok": True}


@router.post("/bot/token", dependencies=[Depends(bot_auth)])
def bot_token(chat_id: str, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.bale_chat_id == chat_id))
    if not user:
        raise HTTPException(404, "Not linked")
    return {"token": create_token(user.id)}
