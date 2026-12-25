"""Outbox event publishing and idempotency retention cleanup tasks."""

from __future__ import annotations

import time
from typing import Any

from app.core.database import get_session_factory
from app.core.logging import get_logger
from app.monitoring.metrics import CELERY_TASK_DURATION_SECONDS, CELERY_TASK_FAILURES_TOTAL
from app.services.idempotency_service import IdempotencyService
from app.services.outbox_service import OutboxService
from app.workers.celery_app import celery_app

logger = get_logger(__name__)


@celery_app.task(name="publish_outbox_events")
def publish_outbox_events() -> dict[str, int]:
    """Claim and publish unpublished outbox events to Redis Pub/Sub."""
    start = time.perf_counter()
    session = get_session_factory()()
    try:
        result = OutboxService(session).publish_pending_batch()
        if result["processed"] > 0:
            logger.info(
                "Outbox publish batch completed",
                extra={
                    "operation": "publish_outbox_events",
                    "processed_count": result["processed"],
                    "published_count": result["published"],
                    "failed_count": result["failed"],
                },
            )
        return result
    except Exception:
        session.rollback()
        CELERY_TASK_FAILURES_TOTAL.labels(task_name="publish_outbox_events").inc()
        raise
    finally:
        CELERY_TASK_DURATION_SECONDS.labels(task_name="publish_outbox_events").observe(
            time.perf_counter() - start
        )
        session.close()


@celery_app.task(name="purge_expired_idempotency_records")
def purge_expired_idempotency_records() -> dict[str, int]:
    """Remove expired idempotency records past retention policy."""
    session = get_session_factory()()
    try:
        deleted = IdempotencyService(session).purge_expired()
        return {"deleted_count": deleted}
    except Exception:
        session.rollback()
        CELERY_TASK_FAILURES_TOTAL.labels(task_name="purge_expired_idempotency_records").inc()
        raise
    finally:
        session.close()


def run_outbox_publisher_loop(poll_interval_seconds: int = 5) -> None:
    """Dedicated standalone outbox worker entrypoint for Docker Compose."""
    from app.core.config import get_settings

    settings = get_settings()
    interval = poll_interval_seconds or settings.outbox_poll_interval_seconds
    logger.info("Starting dedicated outbox publisher loop (interval=%ss)", interval)
    while True:
        try:
            publish_outbox_events()
        except Exception as exc:
            logger.error(
                "Outbox publisher iteration failed",
                extra={"operation": "outbox_loop", "error_code": type(exc).__name__},
            )
        time.sleep(interval)


if __name__ == "__main__":
    run_outbox_publisher_loop()
