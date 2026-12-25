"""Transactional outbox service providing reliable at-least-once event publishing."""

from __future__ import annotations

import json
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.redis_client import get_redis_client
from app.models.outbox_event import OutboxEvent
from app.monitoring.metrics import OUTBOX_BACKLOG_GAUGE, REDIS_ERRORS_TOTAL
from app.utils.datetime_utils import utc_now

logger = get_logger(__name__)


class OutboxService:
    """Enqueues outbox events in-transaction and publishes batches to Redis Pub/Sub."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def enqueue(
        self,
        *,
        event_type: str,
        aggregate_type: str,
        aggregate_id: str | uuid.UUID,
        payload: dict[str, Any],
    ) -> OutboxEvent:
        """Persist an unpublished event inside the caller's PostgreSQL transaction."""
        now = utc_now()
        event = OutboxEvent(
            event_type=event_type,
            aggregate_type=aggregate_type,
            aggregate_id=str(aggregate_id),
            payload=payload,
            retry_count=0,
            next_attempt_at=now,
        )
        self.db.add(event)
        self.db.flush()
        return event

    def count_backlog(self) -> int:
        count = int(
            self.db.execute(
                select(func.count(OutboxEvent.id)).where(OutboxEvent.published_at.is_(None))
            ).scalar_one()
        )
        OUTBOX_BACKLOG_GAUGE.set(count)
        return count

    def publish_pending_batch(self, *, batch_size: int | None = None) -> dict[str, int]:
        """Claim and publish ready outbox events using FOR UPDATE SKIP LOCKED."""
        settings = get_settings()
        effective_batch = batch_size or settings.outbox_batch_size
        now = utc_now()
        channel = settings.redis_events_channel

        stmt = (
            select(OutboxEvent)
            .where(
                OutboxEvent.published_at.is_(None),
                OutboxEvent.next_attempt_at <= now,
                OutboxEvent.retry_count < settings.outbox_max_retries,
            )
            .order_by(OutboxEvent.next_attempt_at.asc(), OutboxEvent.created_at.asc())
            .limit(effective_batch)
            .with_for_update(skip_locked=True)
        )
        events = list(self.db.execute(stmt).scalars().all())
        if not events:
            self.count_backlog()
            return {"processed": 0, "published": 0, "failed": 0}

        published = 0
        failed = 0
        redis_client = None
        try:
            redis_client = get_redis_client()
        except Exception as exc:
            REDIS_ERRORS_TOTAL.labels(operation="outbox_publish").inc()
            logger.warning(
                "Unable to obtain Redis client for outbox publishing",
                extra={"operation": "outbox_publish", "error_code": type(exc).__name__},
            )

        for event in events:
            envelope = json.dumps(
                {
                    "event_id": str(event.id),
                    "event_type": event.event_type,
                    "aggregate_type": event.aggregate_type,
                    "aggregate_id": event.aggregate_id,
                    "payload": event.payload,
                    "created_at": event.created_at.isoformat() if event.created_at else None,
                },
                ensure_ascii=False,
            )
            try:
                if redis_client is None:
                    raise ConnectionError("Redis client unavailable")
                redis_client.publish(channel, envelope)
                event.published_at = utc_now()
                event.last_error = None
                published += 1
            except Exception as exc:
                REDIS_ERRORS_TOTAL.labels(operation="outbox_publish").inc()
                event.retry_count += 1
                backoff_seconds = min(300, 2 ** min(event.retry_count, 8))
                event.next_attempt_at = utc_now() + timedelta(seconds=backoff_seconds)
                event.last_error = str(exc)[:490]
                failed += 1

        self.db.commit()
        self.count_backlog()
        return {"processed": len(events), "published": published, "failed": failed}
