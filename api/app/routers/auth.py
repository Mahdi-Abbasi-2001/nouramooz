import logging
import secrets
import time

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import current_user
from ..events import log_event
from ..models import Teacher, User
from ..schemas import OTPRequest, OTPVerify, TokenOut
from ..security import create_token, normalize_phone

router = APIRouter(prefix="/auth", tags=["auth"])
log = logging.getLogger("nouramooz")
# base build: in-memory; replace with Redis + SMS provider for launch
_otps: dict[str, tuple[str, float, int]] = {}  # phone -> code, expiry, wrong guesses
_requests: dict[str, list[float]] = {}
OTP_SECONDS, OTP_TRIES, OTP_PER_HOUR = 300, 5, 5


def send_sms(phone: str, code: str) -> None:
    """Hook for an Iranian SMS provider (Kavenegar, Melipayamak, ...). Until then: the server log."""
    log.warning("OTP for %s is %s (no SMS provider yet)", phone, code)


@router.post("/request-otp")
def request_otp(body: OTPRequest):
    phone = normalize_phone(body.phone)
    if not (phone.startswith("09") and len(phone) == 11 and phone.isdigit()):
        raise HTTPException(422, "Enter a valid mobile number like 09123456789")
    s = get_settings()
    if not s.dev_mode:  # otherwise asking for new codes would give unlimited guesses
        recent = [t for t in _requests.get(phone, []) if t > time.time() - 3600]
        if len(recent) >= OTP_PER_HOUR:
            raise HTTPException(429, "Too many codes requested; try again later")
        _requests[phone] = [*recent, time.time()]
    code = s.dev_otp_code or f"{secrets.randbelow(100000):05d}"
    _otps[phone] = (code, time.time() + OTP_SECONDS, 0)
    send_sms(phone, code)
    return {"sent": True}


@router.post("/verify", response_model=TokenOut)
def verify(body: OTPVerify, db: Session = Depends(get_db)):
    phone = normalize_phone(body.phone)
    code, expires, wrong = _otps.get(phone, ("", 0.0, 0))
    guess = body.code.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
    if time.time() > expires or not secrets.compare_digest(guess.encode(), code.encode()):
        if wrong + 1 >= OTP_TRIES:
            _otps.pop(phone, None)
        elif phone in _otps:
            _otps[phone] = (code, expires, wrong + 1)
        raise HTTPException(401, "That code isn't right")
    _otps.pop(phone, None)
    user = db.scalar(select(User).where(User.phone == phone))
    if not user:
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
