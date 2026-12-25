"""JWT access/refresh token creation, verification, and hashing helpers."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import timedelta
from typing import Any

import jwt

from app.core.config import get_settings
from app.core.exceptions import TokenInvalid
from app.utils.datetime_utils import utc_now

REFRESH_COOKIE_NAME = "ire_refresh_token"
CSRF_COOKIE_NAME = "ire_csrf_token"
CSRF_HEADER_NAME = "X-CSRF-Token"


def create_access_token(
    *,
    user_id: uuid.UUID,
    role: str,
    email: str,
) -> tuple[str, int]:
    """Create a signed short-lived JWT access token. Returns (token, expires_in_seconds)."""
    settings = get_settings()
    now = utc_now()
    expires_delta = timedelta(minutes=settings.access_token_expire_minutes)
    exp = now + expires_delta
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "email": email,
        "type": "access",
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "jti": str(uuid.uuid4()),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, int(expires_delta.total_seconds())


def decode_access_token(token: str) -> dict[str, Any]:
    """Validate signature, algorithm, issuer, audience, expiry, and subject."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={"require": ["exp", "sub", "iss", "aud"]},
        )
    except jwt.PyJWTError as exc:
        raise TokenInvalid() from exc

    if payload.get("type") != "access":
        raise TokenInvalid()
    try:
        uuid.UUID(str(payload["sub"]))
    except (KeyError, ValueError) as exc:
        raise TokenInvalid() from exc
    return payload


def generate_refresh_token() -> tuple[str, str]:
    """Generate a high-entropy opaque refresh token and its SHA-256 digest."""
    raw = secrets.token_urlsafe(48)
    return raw, hash_token(raw)


def hash_token(raw_token: str) -> str:
    """Return SHA-256 hex digest of an opaque token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_csrf_token() -> str:
    """Generate a CSRF double-submit cookie token."""
    return secrets.token_urlsafe(24)
