"""Administrator-only user management endpoints."""

from __future__ import annotations

import math
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_language, require_permission
from app.core.exceptions import DuplicateEmail, UserNotFound
from app.i18n.translator import translator
from app.models.enums import AuditOutcome
from app.models.user import User
from app.schemas.common import ApiResponse, PaginatedData, PaginationMeta
from app.schemas.platform import UserCreate, UserResponse, UserUpdate
from app.security.password_hashing import hash_password
from app.services.audit_service import AuditService
from app.utils.datetime_utils import utc_now

router = APIRouter(prefix="/users", tags=["Administration"])


@router.get("", response_model=ApiResponse[PaginatedData[UserResponse]], summary="List users")
def list_users(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _admin: User = Depends(require_permission("users:read")),
) -> ApiResponse[PaginatedData[UserResponse]]:
    total = int(db.execute(select(func.count(User.id))).scalar_one())
    rows = list(
        db.execute(
            select(User)
            .order_by(User.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return ApiResponse(
        success=True,
        code="USERS_LISTED",
        message=translator.translate("user.listed", language=language),
        data=PaginatedData(
            items=[UserResponse.model_validate(u) for u in rows],
            pagination=PaginationMeta(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=math.ceil(total / page_size) if total > 0 else 0,
            ),
        ),
    )


@router.post(
    "",
    response_model=ApiResponse[UserResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create user",
)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    admin: User = Depends(require_permission("users:write")),
) -> ApiResponse[UserResponse]:
    user = User(
        full_name=payload.full_name.strip(),
        email=payload.email.strip().lower(),
        password_hash=hash_password(payload.password),
        role=payload.role,
        preferred_language=payload.preferred_language,
        is_active=True,
    )
    try:
        db.add(user)
        db.flush()
        AuditService(db).record(
            action="user.created",
            resource_type="user",
            resource_id=user.id,
            actor_id=admin.id,
            outcome=AuditOutcome.SUCCESS,
            metadata={"role": user.role, "email": user.email},
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DuplicateEmail(details={"email": payload.email}) from exc

    return ApiResponse(
        success=True,
        code="USER_CREATED",
        message=translator.translate("user.created", language=language),
        data=UserResponse.model_validate(user),
    )


@router.patch("/{user_id}", response_model=ApiResponse[UserResponse], summary="Update user")
def update_user(
    user_id: uuid.UUID,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    admin: User = Depends(require_permission("users:write")),
) -> ApiResponse[UserResponse]:
    user = db.get(User, user_id)
    if user is None:
        raise UserNotFound(details={"user_id": str(user_id)})

    changed: list[str] = []
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
        changed.append("full_name")
    if payload.role is not None:
        user.role = payload.role
        changed.append("role")
    if payload.preferred_language is not None:
        user.preferred_language = payload.preferred_language
        changed.append("preferred_language")
    if payload.is_active is not None:
        user.is_active = payload.is_active
        changed.append("is_active")
    user.updated_at = utc_now()

    AuditService(db).record(
        action="user.updated",
        resource_type="user",
        resource_id=user.id,
        actor_id=admin.id,
        outcome=AuditOutcome.SUCCESS,
        metadata={"changed_fields": changed, "role": user.role, "is_active": user.is_active},
    )
    db.commit()
    return ApiResponse(
        success=True,
        code="USER_UPDATED",
        message=translator.translate("user.updated", language=language),
        data=UserResponse.model_validate(user),
    )
