"""Low-cardinality Prometheus metrics definitions."""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS_TOTAL = Counter(
    "ire_http_requests_total",
    "Total HTTP requests handled by the API.",
    ["method", "route", "status_code"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "ire_http_request_duration_seconds",
    "HTTP request latency distribution in seconds.",
    ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

RESERVATIONS_TOTAL = Counter(
    "ire_reservations_total",
    "Reservation lifecycle operations by outcome.",
    ["operation", "outcome"],
)

RESERVATION_CONFLICTS_TOTAL = Counter(
    "ire_reservation_conflicts_total",
    "Reservation conflicts (insufficient stock, idempotency, state).",
    ["reason"],
)

IDEMPOTENCY_REPLAYS_TOTAL = Counter(
    "ire_idempotency_replays_total",
    "Durable idempotency replays served without re-executing business logic.",
    ["operation"],
)

REDIS_ERRORS_TOTAL = Counter(
    "ire_redis_errors_total",
    "Redis errors encountered by subsystem.",
    ["operation"],
)

CELERY_TASK_DURATION_SECONDS = Histogram(
    "ire_celery_task_duration_seconds",
    "Execution duration of Celery background tasks.",
    ["task_name"],
)

CELERY_TASK_FAILURES_TOTAL = Counter(
    "ire_celery_task_failures_total",
    "Failed Celery background task invocations.",
    ["task_name"],
)

EXPIRY_PROCESSING_DELAY_SECONDS = Histogram(
    "ire_expiry_processing_delay_seconds",
    "Delay between reservation expires_at and actual release.",
    buckets=(1, 5, 15, 30, 60, 120, 300, 600),
)

OUTBOX_BACKLOG_GAUGE = Gauge(
    "ire_outbox_backlog_count",
    "Number of unpublished outbox events waiting for delivery.",
)

RECONCILIATION_DISCREPANCIES_GAUGE = Gauge(
    "ire_reconciliation_discrepancies_count",
    "Number of inventory discrepancies detected in the latest reconciliation run.",
)
