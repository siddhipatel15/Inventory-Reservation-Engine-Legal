"""Authentication endpoints: login, refresh (cookie + CSRF), logout, me, change-password."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.dependencies import get_current_user, get_language
from app.core.exceptions import (
    AccountInactive,
    InvalidCredentials,
    PermissionDenied,
    TokenInvalid,
)
from app.i18n.translator import translator
from app.models.enums import AuditOutcome
from app.models.user import RefreshToken, User
from app.schemas.common import ApiResponse
from app.schemas.platform import ChangePasswordRequest, LoginRequest, TokenResponse, UserResponse
from app.security.authentication import (
    CSRF_COOKIE_NAME,
    CSRF_HEADER_NAME,
    REFRESH_COOKIE_NAME,
    create_access_token,
    generate_csrf_token,
    generate_refresh_token,
    hash_token,
)
from app.security.password_hashing import hash_password, needs_rehash, verify_password
from app.security.rate_limiter import check_rate_limit, get_client_ip
from app.services.audit_service import AuditService
from app.utils.datetime_utils import ensure_utc, utc_now

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _set_auth_cookies(
    response: Response,
    *,
    raw_refresh: str,
    csrf_token: str,
    settings: Settings,
) -> None:
    max_age = settings.refresh_token_expire_days * 86400
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_refresh,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,  # type: ignore[arg-type]
        max_age=max_age,
        path="/api/v1/auth",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,  # type: ignore[arg-type]
        max_age=max_age,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(key=REFRESH_COOKIE_NAME, path="/api/v1/auth")
    response.delete_cookie(key=CSRF_COOKIE_NAME, path="/")


def _verify_csrf(request: Request) -> None:
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
    header_token = request.headers.get(CSRF_HEADER_NAME)
    if not cookie_token or not header_token or cookie_token != header_token:
        raise PermissionDenied(code="CSRF_INVALID", message_key="auth.csrf_invalid")


@router.post("/login", response_model=ApiResponse[TokenResponse], summary="Authenticate user")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[TokenResponse]:
    client_ip = get_client_ip(request)
    email_norm = payload.email.strip().lower()
    check_rate_limit(
        bucket="login",
        identifier=f"{client_ip}:{email_norm}",
        limit=settings.login_rate_limit,
        window_seconds=settings.login_rate_limit_window_seconds,
        fail_closed=True,
    )

    audit = AuditService(db)
    user = db.execute(select(User).where(User.email == email_norm)).scalar_one_or_none()
    if user is None or not verify_password(user.password_hash, payload.password):
        audit.record_isolated(
            action="auth.login_failed",
            resource_type="user",
            resource_id=user.id if user else None,
            actor_id=user.id if user else None,
            outcome=AuditOutcome.FAILURE,
            metadata={"email": email_norm},
        )
        raise InvalidCredentials()

    if not user.is_active:
        audit.record_isolated(
            action="auth.login_inactive",
            resource_type="user",
            resource_id=user.id,
            actor_id=user.id,
            outcome=AuditOutcome.DENIED,
        )
        raise AccountInactive()

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)

    access_token, expires_in = create_access_token(
        user_id=user.id, role=user.role, email=user.email
    )
    raw_refresh, refresh_hash = generate_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=refresh_hash,
            expires_at=utc_now() + timedelta(days=settings.refresh_token_expire_days),
        )
    )
    audit.record(
        action="auth.login_success",
        resource_type="user",
        resource_id=user.id,
        actor_id=user.id,
        outcome=AuditOutcome.SUCCESS,
    )
    db.commit()

    csrf_token = generate_csrf_token()
    _set_auth_cookies(response, raw_refresh=raw_refresh, csrf_token=csrf_token, settings=settings)

    return ApiResponse(
        success=True,
        code="LOGIN_SUCCESS",
        message=translator.translate("auth.login_success", language=language),
        data=TokenResponse(
            access_token=access_token,
            expires_in=expires_in,
            user=UserResponse.model_validate(user),
        ),
    )


@router.post("/refresh", response_model=ApiResponse[TokenResponse], summary="Rotate refresh token")
def refresh_token(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[TokenResponse]:
    _verify_csrf(request)
    raw_cookie = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_cookie:
        raise TokenInvalid()

    token_hash = hash_token(raw_cookie)
    stored = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
    ).scalar_one_or_none()
    now = utc_now()
    if stored is None or stored.revoked_at is not None or ensure_utc(stored.expires_at) <= now:
        raise TokenInvalid()

    user = db.get(User, stored.user_id)
    if user is None or not user.is_active:
        raise AccountInactive()

    stored.revoked_at = now
    new_raw, new_hash = generate_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=new_hash,
            expires_at=now + timedelta(days=settings.refresh_token_expire_days),
        )
    )
    access_token, expires_in = create_access_token(
        user_id=user.id, role=user.role, email=user.email
    )
    db.commit()

    csrf_token = generate_csrf_token()
    _set_auth_cookies(response, raw_refresh=new_raw, csrf_token=csrf_token, settings=settings)

    return ApiResponse(
        success=True,
        code="TOKEN_REFRESHED",
        message=translator.translate("auth.token_refreshed", language=language),
        data=TokenResponse(
            access_token=access_token,
            expires_in=expires_in,
            user=UserResponse.model_validate(user),
        ),
    )


@router.post("/logout", response_model=ApiResponse[dict[str, bool]], summary="Logout user")
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
) -> ApiResponse[dict[str, bool]]:
    raw_cookie = request.cookies.get(REFRESH_COOKIE_NAME)
    if raw_cookie:
        stored = db.execute(
            select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_cookie))
        ).scalar_one_or_none()
        if stored is not None and stored.revoked_at is None:
            stored.revoked_at = utc_now()
            db.commit()
    _clear_auth_cookies(response)
    return ApiResponse(
        success=True,
        code="LOGOUT_SUCCESS",
        message=translator.translate("auth.logout_success", language=language),
        data={"logged_out": True},
    )


@router.get("/me", response_model=ApiResponse[UserResponse], summary="Get current user profile")
def me(
    current_user: User = Depends(get_current_user),
    language: str = Depends(get_language),
) -> ApiResponse[UserResponse]:
    return ApiResponse(
        success=True,
        code="PROFILE_RETRIEVED",
        message=translator.translate("auth.profile_retrieved", language=language),
        data=UserResponse.model_validate(current_user),
    )


@router.post(
    "/change-password",
    response_model=ApiResponse[dict[str, bool]],
    summary="Change authenticated user password",
)
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
) -> ApiResponse[dict[str, bool]]:
    if not verify_password(current_user.password_hash, payload.current_password):
        raise InvalidCredentials()

    current_user.password_hash = hash_password(payload.new_password)
    current_user.updated_at = utc_now()
    # Revoke active refresh tokens on password change.
    tokens = list(
        db.execute(
            select(RefreshToken).where(
                RefreshToken.user_id == current_user.id,
                RefreshToken.revoked_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    now = utc_now()
    for t in tokens:
        t.revoked_at = now

    AuditService(db).record(
        action="auth.password_changed",
        resource_type="user",
        resource_id=current_user.id,
        actor_id=current_user.id,
        outcome=AuditOutcome.SUCCESS,
    )
    db.commit()
    return ApiResponse(
        success=True,
        code="PASSWORD_CHANGED",
        message=translator.translate("auth.password_changed", language=language),
        data={"changed": True},
    )
