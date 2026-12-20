from datetime import datetime, timedelta, timezone
from typing import Any

from jose import JWTError, jwt
import bcrypt
import hashlib

from app.core.config import get_settings

ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    digest = hashlib.sha256(password.encode()).hexdigest().encode()
    return "sha256:" + bcrypt.hashpw(digest, bcrypt.gensalt()).decode()


def verify_password(plain_password: str, hashed_password: str) -> bool:
    if hashed_password.startswith("sha256:"):
        raw = hashlib.sha256(plain_password.encode()).hexdigest().encode()
        return bcrypt.checkpw(raw, hashed_password[7:].encode())
    return bcrypt.checkpw(plain_password.encode()[:72], hashed_password.encode())


def create_access_token(subject: str, extra: dict[str, Any] | None = None) -> str:
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload: dict[str, Any] = {"sub": subject, "exp": expire}
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any] | None:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None
