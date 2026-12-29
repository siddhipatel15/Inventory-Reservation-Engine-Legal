"""Transactional outbox relay with leases, exponential backoff, DLQ, dedup, and replay."""

from __future__ import annotations

import json
import random
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger, request_id_var
from app.core.redis_client import get_redis_client
from app.models.enterprise import DeadLetterEvent, ProcessedEvent
from app.models.enums import OutboxStatus
from app.models.outbox_event import OutboxEvent
from app.monitoring.metrics import OUTBOX_BACKLOG_GAUGE, REDIS_ERRORS_TOTAL
from app.utils.datetime_utils import utc_now

logger = get_logger(__name__)


class OutboxService:
    """Enqueues outbox events in-transaction and publishes batches reliably (at-least-once)."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def enqueue(
        self,
        *,
        event_type: str,
        aggregate_type: str,
        aggregate_id: str | uuid.UUID,
        payload: dict[str, Any],
        event_schema_version: str = "1.0",
        correlation_id: str | None = None,
    ) -> OutboxEvent:
        now = utc_now()
        event = OutboxEvent(
            event_type=event_type,
            aggregate_type=aggregate_type,
            aggregate_id=str(aggregate_id),
            payload=payload,
            event_schema_version=event_schema_version,
            correlation_id=correlation_id or request_id_var.get(),
            processing_status=OutboxStatus.PENDING.value,
            retry_count=0,
            next_attempt_at=now,
        )
        self.db.add(event)
        self.db.flush()
        return event

    def record_consumer_processed(self, *, consumer_name: str, event_id: str) -> bool:
        """Atomically record consumer deduplication. Returns False if already processed."""
        try:
            self.db.add(ProcessedEvent(consumer_name=consumer_name, event_id=event_id))
            self.db.flush()
            return True
        except IntegrityError:
            self.db.rollback()
            return False

    def count_backlog(self) -> int:
        count = int(
            self.db.execute(
                select(func.count(OutboxEvent.id)).where(
                    OutboxEvent.published_at.is_(None),
                    OutboxEvent.processing_status != OutboxStatus.DEAD_LETTER.value,
                )
            ).scalar_one()
        )
        OUTBOX_BACKLOG_GAUGE.set(count)
        return count

    def publish_pending_batch(self, *, batch_size: int | None = None) -> dict[str, int]:
        """Claim and publish ready outbox events using FOR UPDATE SKIP LOCKED + lease recovery."""
        settings = get_settings()
        effective_batch = batch_size or settings.outbox_batch_size
        now = utc_now()
        lease_until = now + timedelta(seconds=60)
        channel = settings.redis_events_channel

        stmt = (
            select(OutboxEvent)
            .where(
                OutboxEvent.published_at.is_(None),
                OutboxEvent.processing_status != OutboxStatus.DEAD_LETTER.value,
                OutboxEvent.next_attempt_at <= now,
                (OutboxEvent.lease_until.is_(None)) | (OutboxEvent.lease_until <= now),
            )
            .order_by(OutboxEvent.next_attempt_at.asc(), OutboxEvent.created_at.asc())
            .limit(effective_batch)
            .with_for_update(skip_locked=True)
        )
        events = list(self.db.execute(stmt).scalars().all())
        if not events:
            self.count_backlog()
            return {"processed": 0, "published": 0, "failed": 0, "dead_lettered": 0}

        for ev in events:
            ev.processing_status = OutboxStatus.PROCESSING.value
            ev.lease_until = lease_until

        published = 0
        failed = 0
        dead_lettered = 0
        redis_client = None
        try:
            redis_client = get_redis_client()
        except Exception as exc:
            REDIS_ERRORS_TOTAL.labels(operation="outbox_publish").inc()
            logger.warning("Redis unavailable for outbox relay: %s", type(exc).__name__)

        for event in events:
            envelope = json.dumps(
                {
                    "event_id": str(event.id),
                    "event_type": event.event_type,
                    "event_schema_version": event.event_schema_version,
                    "correlation_id": event.correlation_id,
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
                event.processing_status = OutboxStatus.PUBLISHED.value
                event.lease_until = None
                event.last_error = None
                published += 1
            except Exception as exc:
                REDIS_ERRORS_TOTAL.labels(operation="outbox_publish").inc()
                event.retry_count += 1
                event.lease_until = None
                event.last_error = str(exc)[:490]
                if event.retry_count >= settings.outbox_max_retries:
                    event.processing_status = OutboxStatus.DEAD_LETTER.value
                    self.db.add(
                        DeadLetterEvent(
                            original_event_id=str(event.id),
                            event_type=event.event_type,
                            aggregate_type=event.aggregate_type,
                            aggregate_id=event.aggregate_id,
                            payload=event.payload,
                            attempt_count=event.retry_count,
                            error_message=event.last_error,
                        )
                    )
                    dead_lettered += 1
                else:
                    event.processing_status = OutboxStatus.PENDING.value
                    jitter = random.uniform(0.0, 2.0)
                    backoff = min(300.0, float(2 ** min(event.retry_count, 8))) + jitter
                    event.next_attempt_at = utc_now() + timedelta(seconds=backoff)
                failed += 1

        self.db.commit()
        self.count_backlog()
        return {
            "processed": len(events),
            "published": published,
            "failed": failed,
            "dead_lettered": dead_lettered,
        }

    def replay_dead_letter(self, dlq_id: uuid.UUID) -> OutboxEvent | None:
        dlq = self.db.execute(
            select(DeadLetterEvent).where(DeadLetterEvent.id == dlq_id).with_for_update()
        ).scalar_one_or_none()
        if dlq is None:
            return None
        replayed = self.enqueue(
            event_type=dlq.event_type,
            aggregate_type=dlq.aggregate_type,
            aggregate_id=dlq.aggregate_id,
            payload=dlq.payload,
        )
        dlq.replayed_at = utc_now()
        self.db.commit()
        return replayed
