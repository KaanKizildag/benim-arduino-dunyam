"""
Argon2id password/PIN hashing, JWT session tokens, and cookie helpers.
"""

from datetime import datetime, timedelta, timezone
import re
import secrets
from typing import Any, Dict, Optional

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Response
import jwt

from app.config import (
    COOKIE_SECURE,
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    get_jwt_secret_key,
)

_hasher = PasswordHasher(time_cost=2, memory_cost=32768, parallelism=2)
PIN_REGEX = re.compile(r"^\d{4,6}$")


def hash_secret(secret: str) -> str:
    return _hasher.hash(secret)


def verify_secret(secret: str, secret_hash: Optional[str]) -> bool:
    if not secret or not secret_hash:
        return False
    try:
        return _hasher.verify(secret_hash, secret)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def validate_pin_format(pin: str) -> bool:
    return bool(pin and PIN_REGEX.match(pin.strip()))


def generate_random_pin(digits: int = 4) -> str:
    lower = 10 ** (digits - 1)
    upper = (10 ** digits) - 1
    return str(secrets.randbelow(upper - lower + 1) + lower)


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def generate_join_code(length: int = 6) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(length))


def create_jwt_token(
    user_id: str,
    session_id: str,
    role: str,
    institution_id: Optional[str],
    ttl_seconds: int = SESSION_TTL_SECONDS,
) -> tuple[str, datetime]:
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=ttl_seconds)
    payload: Dict[str, Any] = {
        "sub": user_id,
        "sid": session_id,
        "role": role,
        "inst": institution_id,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, get_jwt_secret_key(), algorithm="HS256")
    return token, expires_at


def decode_jwt_token(token: str) -> Optional[Dict[str, Any]]:
    if not token:
        return None
    try:
        return jwt.decode(token, get_jwt_secret_key(), algorithms=["HS256"])
    except Exception:
        return None


def set_auth_cookies(response: Response, jwt_token: str, csrf_token: str, max_age: int = SESSION_TTL_SECONDS) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=jwt_token,
        max_age=max_age,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=max_age,
        httponly=False,
        secure=COOKIE_SECURE,
        samesite="lax",
        path="/",
    )


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/", samesite="lax")
    response.delete_cookie(key=CSRF_COOKIE_NAME, path="/", samesite="lax")
