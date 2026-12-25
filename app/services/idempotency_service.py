"""Durable PostgreSQL-backed idempotency service scoped by actor and operation."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import IdempotencyConflict
from app.models.idempotency import IdempotencyRecord
from app.monitoring.metrics import IDEMPOTENCY_REPLAYS_TOTAL, RESERVATION_CONFLICTS_TOTAL
from app.utils.datetime_utils import utc_now


def canonical_payload_hash(payload: dict[str, Any]) -> str:
    """Compute a deterministic SHA-256 hash of a normalized JSON payload."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def actor_scope_for(user_id: uuid.UUID | None) -> str:
    return str(user_id) if user_id is not None else "anonymous"


class IdempotencyService:
    """Manages actor+operation scoped idempotency records inside PostgreSQL."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def lookup(
        self,
        *,
        user_id: uuid.UUID | None,
        operation: str,
        idempotency_key: str,
        request_hash: str,
    ) -> IdempotencyRecord | None:
        """Return matching non-expired record on replay, or raise 409 on payload mismatch."""
        scope = actor_scope_for(user_id)
        now = utc_now()
        stmt = (
            select(IdempotencyRecord)
            .where(
                IdempotencyRecord.actor_scope == scope,
                IdempotencyRecord.operation == operation,
                IdempotencyRecord.idempotency_key == idempotency_key,
                IdempotencyRecord.expires_at > now,
            )
            .execution_options(populate_existing=True)
        )
        record = self.db.execute(stmt).scalar_one_or_none()
        if record is None:
            return None
        if record.request_hash != request_hash:
            RESERVATION_CONFLICTS_TOTAL.labels(reason="idempotency_conflict").inc()
            raise IdempotencyConflict(
                details={"idempotency_key": idempotency_key, "operation": operation}
            )
        IDEMPOTENCY_REPLAYS_TOTAL.labels(operation=operation).inc()
        return record

    def save(
        self,
        *,
        user_id: uuid.UUID | None,
        operation: str,
        idempotency_key: str,
        request_hash: str,
        response_status: int,
        response_body: dict[str, Any],
        resource_id: uuid.UUID | None = None,
    ) -> IdempotencyRecord:
        """Persist idempotency record in the caller's active transaction."""
        settings = get_settings()
        record = IdempotencyRecord(
            user_id=user_id,
            actor_scope=actor_scope_for(user_id),
            operation=operation,
            idempotency_key=idempotency_key,
            request_hash=request_hash,
            response_status=response_status,
            response_body=response_body,
            resource_id=resource_id,
            expires_at=utc_now() + timedelta(hours=settings.idempotency_retention_hours),
        )
        self.db.add(record)
        self.db.flush()
        return record

    def purge_expired(self) -> int:
        """Delete expired idempotency records beyond retention window."""
        result = self.db.execute(
            delete(IdempotencyRecord).where(IdempotencyRecord.expires_at <= utc_now())
        )
        self.db.commit()
        return int(result.rowcount or 0)
