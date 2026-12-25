"""Product category management endpoints with safe Redis read-caching."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_language, require_permission
from app.core.exceptions import CategoryNotFound, DuplicateCategory
from app.i18n.translator import translator
from app.models.category import Category
from app.models.enums import AuditOutcome
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.platform import CategoryCreate, CategoryResponse, CategoryUpdate
from app.services.audit_service import AuditService
from app.services.cache_service import cache_delete_prefix, cache_get_json, cache_set_json
from app.utils.datetime_utils import utc_now

router = APIRouter(prefix="/categories", tags=["Categories"])


@router.get("", response_model=ApiResponse[list[CategoryResponse]], summary="List categories")
def list_categories(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("categories:read")),
) -> ApiResponse[list[CategoryResponse]]:
    cached = cache_get_json("categories:all")
    if cached is not None:
        return ApiResponse(
            success=True,
            code="CATEGORIES_LISTED",
            message=translator.translate("category.listed", language=language),
            data=[CategoryResponse.model_validate(row) for row in cached],
        )

    rows = list(db.execute(select(Category).order_by(Category.name.asc())).scalars().all())
    serialized = [CategoryResponse.model_validate(r).model_dump(mode="json") for r in rows]
    cache_set_json("categories:all", serialized)
    return ApiResponse(
        success=True,
        code="CATEGORIES_LISTED",
        message=translator.translate("category.listed", language=language),
        data=[CategoryResponse.model_validate(r) for r in rows],
    )


@router.post(
    "",
    response_model=ApiResponse[CategoryResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create category",
)
def create_category(
    payload: CategoryCreate,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("categories:write")),
) -> ApiResponse[CategoryResponse]:
    cat = Category(name=payload.name.strip(), description=payload.description)
    try:
        db.add(cat)
        db.flush()
        AuditService(db).record(
            action="category.created",
            resource_type="category",
            resource_id=cat.id,
            actor_id=user.id,
            outcome=AuditOutcome.SUCCESS,
            metadata={"name": cat.name},
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DuplicateCategory(details={"name": payload.name}) from exc
    cache_delete_prefix("categories:")
    return ApiResponse(
        success=True,
        code="CATEGORY_CREATED",
        message=translator.translate("category.created", language=language),
        data=CategoryResponse.model_validate(cat),
    )


@router.patch(
    "/{category_id}",
    response_model=ApiResponse[CategoryResponse],
    summary="Update category",
)
def update_category(
    category_id: uuid.UUID,
    payload: CategoryUpdate,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("categories:write")),
) -> ApiResponse[CategoryResponse]:
    cat = db.get(Category, category_id)
    if cat is None:
        raise CategoryNotFound(details={"category_id": str(category_id)})
    if payload.name is not None:
        cat.name = payload.name.strip()
    if "description" in payload.model_fields_set:
        cat.description = payload.description
    cat.updated_at = utc_now()
    try:
        AuditService(db).record(
            action="category.updated",
            resource_type="category",
            resource_id=cat.id,
            actor_id=user.id,
            outcome=AuditOutcome.SUCCESS,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DuplicateCategory(details={"name": payload.name}) from exc
    cache_delete_prefix("categories:")
    return ApiResponse(
        success=True,
        code="CATEGORY_UPDATED",
        message=translator.translate("category.updated", language=language),
        data=CategoryResponse.model_validate(cat),
    )
