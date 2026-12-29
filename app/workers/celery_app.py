"""Celery application and Beat schedule configuration."""

from __future__ import annotations

from celery import Celery

from app.core.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()
configure_logging(settings.log_level)

celery_app = Celery(
    "inventory_reservation_engine",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "app.workers.expiry_tasks",
        "app.workers.reconciliation_tasks",
        "app.workers.outbox_tasks",
        "app.workers.v3_tasks",
    ],
)

celery_app.conf.update(
    timezone="UTC",
    enable_utc=True,
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_ignore_result=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "release-expired-reservations-periodic": {
            "task": "release_expired_reservations",
            "schedule": float(settings.expiry_scan_interval_seconds),
        },
        "reconcile-inventory-periodic": {
            "task": "reconcile_inventory_periodic",
            "schedule": float(settings.reconciliation_interval_seconds),
        },
        "publish-outbox-events-periodic": {
            "task": "publish_outbox_events",
            "schedule": float(settings.outbox_poll_interval_seconds),
        },
        "purge-expired-idempotency-records": {
            "task": "purge_expired_idempotency_records",
            "schedule": 3600.0,
        },
        "expire-waitlist-offers-periodic": {
            "task": "expire_waitlist_offers",
            "schedule": 60.0,
        },
    },
)
