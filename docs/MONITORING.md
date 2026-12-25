# Monitoring & Alerting Guide

- **Metrics endpoint:** `GET /metrics` (restricted via `X-Metrics-Key` / disabled externally by Nginx).
- **Low-cardinality Prometheus metrics (`app/monitoring/metrics.py`):**
  - `ire_http_requests_total{method,route,status_code}`
  - `ire_http_request_duration_seconds{method,route}`
  - `ire_reservations_total{operation,outcome}`
  - `ire_reservation_conflicts_total{reason}`
  - `ire_idempotency_replays_total{operation}`
  - `ire_redis_errors_total{operation}`
  - `ire_celery_task_duration_seconds{task_name}`
  - `ire_celery_task_failures_total{task_name}`
  - `ire_expiry_processing_delay_seconds`
  - `ire_outbox_backlog_count`
  - `ire_reconciliation_discrepancies_count`
- **Prometheus config:** `monitoring/prometheus/prometheus.yml` scrapes `api-1:8000` and `api-2:8000` every 15s.
- **Alert rules:** `monitoring/prometheus/alerts.yml` (`ApiInstanceDown`, `HighServerErrorRate`, `OutboxBacklogGrowing`, `ReconciliationDiscrepancyDetected`, `RedisErrorsDetected`).
- **Grafana:** Auto-provisioned datasource (`monitoring/grafana/provisioning/datasources/prometheus.yml`) and dashboard (`monitoring/grafana/dashboards/overview.json`), bound to `127.0.0.1:3000`.
- **Celery worker metrics:** Add `celery-exporter` or multiprocess `PROMETHEUS_MULTIPROC_DIR` when deploying multi-process workers at scale.
