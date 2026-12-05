import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from argon2.low_level import Type

from app.core.config import settings


def _hasher() -> PasswordHasher:
    if settings.environment == "test":
        return PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1, hash_len=16, type=Type.ID)
    return PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2, hash_len=32, type=Type.ID)


def hash_password(password: str) -> str:
    return _hasher().hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher().verify(password_hash, password)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def _encode(payload: dict) -> str:
    token = jwt.encode(payload, settings.jwt_secret, algorithm="HS256")
    if isinstance(token, bytes):
        return token.decode("utf-8")
    return token


def create_access_token(user_id: str, role: str) -> str:
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=settings.jwt_access_minutes)
    return _encode(
        {
            "sub": user_id,
            "role": role,
            "type": "access",
            "iat": int(now.timestamp()),
            "exp": int(exp.timestamp()),
        }
    )


def create_ws_ticket(user_id: str, role: str) -> str:
    now = datetime.now(timezone.utc)
    exp = now + timedelta(seconds=60)
    return _encode(
        {
            "sub": user_id,
            "role": role,
            "type": "ws",
            "iat": int(now.timestamp()),
            "exp": int(exp.timestamp()),
        }
    )


def decode_token(token: str, expected_type: str) -> dict:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise ValueError("invalid token") from exc
    if payload.get("type") != expected_type:
        raise ValueError("invalid token type")
    return payload
