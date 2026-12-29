# Scalability Report & Architecture Characteristics (V4.0)

## Stateless Horizontal Scaling
- FastAPI API instances are stateless; JWT + database-backed sessions allow running multiple instances behind Nginx.
- Redis serves rate limiting, read cache, Pub/Sub fan-out, and Celery broker queues.

## Concurrency & Contention Controls
- Core reservation and budget commitment paths use `SELECT ... FOR UPDATE` on PostgreSQL rows in deterministic lock order.
- Outbox event relay uses `FOR UPDATE SKIP LOCKED` with lease recovery to support multiple concurrent worker replicas.
- `CircuitBreaker` (`app/resilience/circuit_breaker.py`) shields API workers from slow/failing external AI endpoints.

## Known Bottlenecks & Unmeasured Metrics
- Single-row contention on extremely hot SKUs/budgets under high write bursts requires load testing in a live PostgreSQL environment.
- Locust throughput, p95/p99 latency, and DB query plans are **not** measured in this sandbox (no Docker/PostgreSQL/Locust).
