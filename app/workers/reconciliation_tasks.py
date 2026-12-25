"""Periodic Celery task running inventory reconciliation checks."""

from __future__ import annotations

import time
from typing import Any

from sqlalchemy.exc import OperationalError

from app.core.database import get_session_factory
from app.core.logging import get_logger
from app.monitoring.metrics import CELERY_TASK_DURATION_SECONDS, CELERY_TASK_FAILURES_TOTAL
from app.services.reconciliation_service import ReconciliationService
from app.workers.celery_app import celery_app

logger = get_logger(__name__)


@celery_app.task(
    name="reconcile_inventory_periodic",
    bind=True,
    autoretry_for=(OperationalError,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
)
def reconcile_inventory_periodic(self: Any) -> dict[str, Any]:
    start = time.perf_counter()
    session = get_session_factory()()
    try:
        report = ReconciliationService(session).run_reconciliation(actor_id=None)
        logger.info(
            "Periodic inventory reconciliation completed",
            extra={
                "operation": "reconcile_inventory_periodic",
                "outcome": "completed",
                "processed_count": report["products_checked"],
                "failed_count": report["discrepancy_count"],
            },
        )
        return report
    except Exception:
        session.rollback()
        CELERY_TASK_FAILURES_TOTAL.labels(task_name="reconcile_inventory_periodic").inc()
        raise
    finally:
        CELERY_TASK_DURATION_SECONDS.labels(task_name="reconcile_inventory_periodic").observe(
            time.perf_counter() - start
        )
        session.close()
