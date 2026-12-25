# Architecture Guide — Inventory Reservation Engine (Legal)

## 1. Upgraded System Architecture

The application is a **modular monolith** with horizontally scalable stateless FastAPI instances and separate background workers sharing PostgreSQL 16 (authoritative state) and Redis 7 (broker, cache, rate limiter, Pub/Sub).

```mermaid
flowchart TD
    U[Inventory Users] --> N[Nginx Reverse Proxy]
    N --> F[React Frontend]
    N --> A1[FastAPI Instance 1]
    N --> A2[FastAPI Instance 2]

    A1 --> DB[(PostgreSQL 16)]
    A2 --> DB
    A1 --> R[(Redis 7)]
    A2 --> R

    B[Celery Beat] --> R
    R --> W[Celery Workers]
    W --> DB

    O[Transactional Outbox Worker] --> DB
    O --> R
    R --> E[SSE Real-time Events]
    E --> F

    P[Prometheus] --> A1
    P --> A2
    P --> W
    G[Grafana] --> P

    CI[GitHub Actions] -. Build and Deploy .-> N
```

## 2. Module Responsibilities

| Package | Responsibility |
|---|---|
| `app/main.py` | FastAPI app factory, OpenAPI config, CORS, middleware stack, metrics & router mounting |
| `app/core/` | Pydantic Settings validation, SQLAlchemy engine/pool/timeouts, Redis client, typed exceptions, centralized error handlers, structured JSON logging with secret redaction |
| `app/security/` | Argon2id password hashing, PyJWT access/refresh tokens, RBAC policy & ownership helpers, Redis Lua atomic rate limiter |
| `app/middleware/` | `RequestIDMiddleware`, `LanguageMiddleware`, `SecurityHeadersMiddleware`, `BodySizeLimitMiddleware`, `MetricsMiddleware` |
| `app/monitoring/` | Low-cardinality Prometheus counters, histograms, gauges, multiprocess registry support |
| `app/i18n/` | UTF-8 locale catalogs (`en`, `hi`, `gu`), `Accept-Language` & user-preference negotiation |
| `app/models/` | SQLAlchemy 2.x models with PostgreSQL `CHECK`, `UNIQUE`, `FK`, composite & partial indexes |
| `app/schemas/` | Strict Pydantic v2 input/output contracts |
| `app/repositories/` | Pure SQLAlchemy data access and `SELECT ... FOR UPDATE` helpers |
| `app/services/` | Transactional domain workflows: inventory, reservation, bulk, order, idempotency, reconciliation, notification, analytics, outbox, audit, cache |
| `app/api/v1/` | Sync REST routers + authenticated SSE `/events` endpoint + `/metrics` |
| `app/workers/` | Celery app, Beat schedule, expiry task, reconciliation task, outbox publisher task, notification cleanup |
| `frontend/` | React + TypeScript + Vite + Tailwind CSS + Recharts + TanStack Query + i18next dashboard |
| `nginx/` | Reverse proxy, upstream load balancing (`api-1`, `api-2`), SSE proxy config, security headers |
| `monitoring/` | Prometheus scrape/alert configs, provisioned Grafana datasources & dashboards |

## 3. Data Flow Principles

1. **PostgreSQL is authoritative.** Redis cache, Pub/Sub, and frontend state never approve stock mutations.
2. **Same-transaction reliability.** Every stock mutation commits the inventory update, reservation change, `inventory_transactions` ledger row, `idempotency_records` entry, `audit_logs` record, and `outbox_events` row atomically.
3. **Outbox publishes asynchronously.** The outbox worker polls unpublished events using `FOR UPDATE SKIP LOCKED`, publishes to Redis Pub/Sub (at-least-once delivery), and updates `published_at`.
4. **Real-time recovery.** The React dashboard consumes SSE updates as invalidation hints and refetches authoritative state via TanStack Query upon reconnect.

## 4. Connection Budget Calculation (Planning Scenario)

Assuming `DB_POOL_SIZE=10`, `DB_MAX_OVERFLOW=5` (max 15 connections per process):

| Component | Instances | Max Connections / Instance | Total Max |
|---|---:|---:|---:|
| FastAPI (`api-1`, `api-2`) | 2 | 15 | 30 |
| Celery Worker (`concurrency=2`) | 1 | 10 | 10 |
| Outbox Worker | 1 | 5 | 5 |
| Alembic Migrate (ephemeral) | 1 | 2 | 2 |
| Monitoring / Admin reserve | — | — | 13 |
| **Total planned ceiling** | | | **60** |

PostgreSQL default `max_connections = 100`, leaving 40 connections of headroom. Note: planning assumptions are estimates (not measured benchmarks).

## 5. Additional Diagrams

See [`docs/diagrams/`](diagrams/):
- [`er_diagram.md`](diagrams/er_diagram.md)
- [`reservation_sequence.md`](diagrams/reservation_sequence.md)
- [`concurrent_reservation_flow.md`](diagrams/concurrent_reservation_flow.md)
- [`reservation_state_machine.md`](diagrams/reservation_state_machine.md)
- [`expiry_workflow.md`](diagrams/expiry_workflow.md)
- [`auth_authorization_flow.md`](diagrams/auth_authorization_flow.md)
- [`idempotency_workflow.md`](diagrams/idempotency_workflow.md)
- [`outbox_workflow.md`](diagrams/outbox_workflow.md)
- [`deployment_monitoring.md`](diagrams/deployment_monitoring.md)
