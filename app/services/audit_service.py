"""Append-only audit logging service with strict metadata sanitization."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.logging import request_id_var
from app.models.audit_log import AuditLog
from app.models.enums import AuditOutcome

_FORBIDDEN_KEY_SUBSTRINGS = (
    "password",
    "secret",
    "token",
    "authorization",
    "cookie",
    "credential",
    "api_key",
    "hash",
)


def sanitize_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    """Strip sensitive keys recursively before persisting audit metadata."""
    if not metadata:
        return {}
    clean: dict[str, Any] = {}
    for key, value in metadata.items():
        lowered = str(key).lower()
        if any(bad in lowered for bad in _FORBIDDEN_KEY_SUBSTRINGS):
            clean[key] = "[REDACTED]"
        elif isinstance(value, dict):
            clean[key] = sanitize_metadata(value)
        elif isinstance(value, list):
            clean[key] = [
                sanitize_metadata(item) if isinstance(item, dict) else item for item in value[:50]
            ]
        elif isinstance(value, (str, int, float, bool)) or value is None:
            clean[key] = value
        else:
            clean[key] = str(value)
    return clean


class AuditService:
    """Records and queries immutable security/administrative audit logs."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def record(
        self,
        *,
        action: str,
        resource_type: str,
        resource_id: str | uuid.UUID | None = None,
        actor_id: uuid.UUID | None = None,
        outcome: AuditOutcome | str = AuditOutcome.SUCCESS,
        metadata: dict[str, Any] | None = None,
        request_id: str | None = None,
    ) -> AuditLog:
        """Append an audit log row inside the caller's active transaction."""
        entry = AuditLog(
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id is not None else None,
            outcome=outcome.value if isinstance(outcome, AuditOutcome) else str(outcome),
            request_id=request_id or request_id_var.get(),
            sanitized_metadata=sanitize_metadata(metadata),
        )
        self.db.add(entry)
        self.db.flush()
        return entry

    def record_isolated(
        self,
        *,
        action: str,
        resource_type: str,
        resource_id: str | uuid.UUID | None = None,
        actor_id: uuid.UUID | None = None,
        outcome: AuditOutcome | str = AuditOutcome.FAILURE,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Persist an audit row and commit (used for rejected/failed auth attempts)."""
        self.record(
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            actor_id=actor_id,
            outcome=outcome,
            metadata=metadata,
        )
        self.db.commit()

    def list_logs(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        actor_id: uuid.UUID | None = None,
        action: str | None = None,
        resource_type: str | None = None,
        outcome: str | None = None,
    ) -> tuple[list[AuditLog], int]:
        filters = []
        if actor_id is not None:
            filters.append(AuditLog.actor_id == actor_id)
        if action:
            filters.append(AuditLog.action == action.strip())
        if resource_type:
            filters.append(AuditLog.resource_type == resource_type.strip())
        if outcome:
            filters.append(AuditLog.outcome == outcome.strip().upper())

        count_stmt = select(func.count(AuditLog.id))
        items_stmt = select(AuditLog)
        if filters:
            count_stmt = count_stmt.where(*filters)
            items_stmt = items_stmt.where(*filters)

        total = int(self.db.execute(count_stmt).scalar_one())
        items_stmt = (
            items_stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(self.db.execute(items_stmt).scalars().all()), total
