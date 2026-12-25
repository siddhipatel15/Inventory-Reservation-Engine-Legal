"""Shared FastAPI dependency providers including JWT auth and RBAC enforcement."""

from __future__ import annotations

import uuid
from collections.abc import Callable

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import AccountInactive, AuthenticationRequired, TokenInvalid
from app.models.user import User
from app.security.authentication import decode_access_token
from app.security.authorization import ensure_permission
from app.services.inventory_service import InventoryService
from app.services.order_service import OrderService
from app.services.reservation_service import ReservationService

_bearer_scheme = HTTPBearer(auto_error=False)


def get_language(request: Request) -> str:
    """Return the negotiated response language attached by middleware."""
    return getattr(request.state, "language", get_settings().default_language)


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Authenticate caller via Bearer JWT and verify the account is active."""
    token: str | None = None
    if credentials is not None and credentials.scheme.lower() == "bearer":
        token = credentials.credentials
    else:
        # Allow query token ONLY for SSE EventSource clients (browsers cannot set headers on EventSource).
        if request.url.path.endswith("/events"):
            token = request.query_params.get("access_token")

    if not token:
        raise AuthenticationRequired()

    payload = decode_access_token(token)
    user_id = uuid.UUID(str(payload["sub"]))
    user = db.get(User, user_id)
    if user is None:
        raise TokenInvalid()
    if not user.is_active:
        raise AccountInactive()

    # If client did not send explicit Accept-Language, respect authenticated user preference.
    if not request.headers.get("Accept-Language"):
        request.state.language = user.preferred_language
    request.state.current_user_id = user.id
    return user


def require_permission(permission: str) -> Callable[..., User]:
    """Dependency factory enforcing deny-by-default RBAC permission checks."""

    def _checker(user: User = Depends(get_current_user)) -> User:
        ensure_permission(user.role, permission)
        return user

    return _checker


def get_inventory_service(db: Session = Depends(get_db)) -> InventoryService:
    return InventoryService(db)


def get_order_service(db: Session = Depends(get_db)) -> OrderService:
    return OrderService(db)


def get_reservation_service(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReservationService:
    return ReservationService(
        db=db,
        ttl_seconds=settings.reservation_ttl_seconds,
        max_retries=settings.max_lock_retries,
        retry_base_delay_seconds=settings.retry_base_delay_seconds,
    )
