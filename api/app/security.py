from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt

from .config import get_settings


def create_token(user_id: int) -> str:
    s = get_settings()
    exp = datetime.now(timezone.utc) + timedelta(minutes=s.jwt_expire_minutes)
    return jwt.encode({"sub": str(user_id), "exp": exp}, s.jwt_secret, algorithm="HS256")


def decode_token(token: str) -> int | None:
    try:
        payload = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
        return int(payload["sub"])
    except (JWTError, KeyError, ValueError):
        return None


def normalize_phone(phone: str) -> str:
    """Accept Persian/Arabic digits and +98/98/0 prefixes; return 09xxxxxxxxx."""
    trans = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    p = phone.translate(trans).replace(" ", "").replace("-", "")
    if p.startswith("+98"):
        p = "0" + p[3:]
    elif p.startswith("98") and len(p) == 12:
        p = "0" + p[2:]
    elif len(p) == 10 and p.startswith("9"):
        p = "0" + p
    return p
