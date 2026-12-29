# Inventory Reservation Engine — Legal (v4.0)

A production-oriented, concurrency-safe enterprise inventory reservation, intelligence, automation, and resilience platform for a mid-size corporate law firm, built with **FastAPI, SQLAlchemy 2.x, PostgreSQL 16, Alembic, Redis 7, Celery, Celery Beat, React, TypeScript, Vite, Tailwind CSS, Nginx, Prometheus, and Grafana**.

Upgrades the baseline internship project (`e72a979`) incrementally through V2.0, V3.0, and **V4.0** (branch `feature/v4-intelligence-platform`) while preserving all original requirements, PostgreSQL row-level locking guarantees, automatic reservation expiry, and **English (`en`), Hindi (`hi`), and Gujarati (`gu`)** localization.

## V4.0 Enterprise Additions

- **Budgets, Assets, Returns & Offline Sync (`app/api/v1/v4_enterprise.py`):** `Decimal` departmental budgets with `SELECT ... FOR UPDATE` overspend protection, serialized asset lifecycle state machine, return inspection with damaged-stock quarantine, and user-scoped IndexedDB offline draft queue (`frontend/src/offline/queue.ts`) with optimistic version conflict reporting.
- **Advisory Intelligence & Simulation (`app/api/v1/v4_intelligence.py`):** Explainable Z-score/IQR anomaly detection, heuristic stockout risk (`is_calibrated_probability=False`), safety-stock-protecting warehouse allocation, supplier risk with insufficient-data guard (`< 3` orders), isolated seeded what-if simulator, and declarative allowlisted workflow automation with DFS cycle detection.
- **Security, Integrations & Resilience (`app/api/v1/v4_security_ops.py`):** SHA-256 hashed scoped API keys (shown once), HMAC-SHA256 signed SSRF-safe webhooks, RFC 6238 TOTP MFA with replay guard and recovery codes, active session revocation, tamper-evident SHA-256 audit hash chaining, backup records, and circuit breakers.
- **Documentation & Verification:** See [V4_RELEASE_NOTES.md](docs/V4_RELEASE_NOTES.md), [V4_REQUIREMENTS_MATRIX.md](docs/V4_REQUIREMENTS_MATRIX.md), [AI_EVALUATION_REPORT.md](docs/AI_EVALUATION_REPORT.md), [AI_LIMITATIONS.md](docs/AI_LIMITATIONS.md), [DISASTER_RECOVERY.md](docs/DISASTER_RECOVERY.md), and [RETROSPECTIVE.md](docs/RETROSPECTIVE.md).

---

## Key Capabilities

- **Concurrency-safe reservation engine:** PostgreSQL `SELECT ... FOR UPDATE` with deterministic sorted UUID lock ordering (`Inventory[] -> Order -> Reservation`), `CHECK` constraints, `lock_timeout`/`statement_timeout`, and bounded deadlock/serialization retries.
- **Complete reservation lifecycle:** Single, **bulk atomic**, optional policy-gated **partial**, confirm, cancel, bounded extend, and automatic Celery Beat expiry.
- **Durable idempotency:** PostgreSQL-backed `idempotency_records` scoped by `(actor_scope, operation, idempotency_key)` with canonical SHA-256 request verification and TTL retention.
- **Inventory & catalog management:** Products, categories, suppliers, soft deactivation, low-stock thresholds, immutable `inventory_transactions` ledger, deduplicated notifications, and reconciliation reports.
- **Security & RBAC:** Argon2id password hashing, short-lived JWT access tokens + rotating HttpOnly refresh cookies + CSRF validation, deny-by-default RBAC (`ADMIN`, `INVENTORY_MANAGER`, `STAFF`), fail-closed Redis Lua rate limiting, strict CORS, security headers, body limits, secret redaction, and append-only `audit_logs`.
- **Distributed reliability & real-time updates:** Transactional outbox (`FOR UPDATE SKIP LOCKED`), Redis Pub/Sub, authenticated SSE `/api/v1/events` stream, and Redis read-through caching.
- **Modern multilingual dashboard (`frontend/`):** 14 API-connected pages, light/dark modes, Recharts analytics, live reservation countdowns, SSE auto-reconnect, and full `en`/`hi`/`gu` translations.
- **Observability & DevOps:** Dual FastAPI instances (`api-1`, `api-2`) behind Nginx, Prometheus `/metrics`, provisioned Grafana dashboard & alerts, Docker Compose (`dev`/`prod`/`test`), Locust load tests, and GitHub Actions CI + security workflows.

## Architecture

```mermaid
flowchart TD
    U[Inventory Users] --> N[Nginx Reverse Proxy]
    N --> F[React Frontend]
    N --> A1[FastAPI api-1]
    N --> A2[FastAPI api-2]
    A1 --> DB[(PostgreSQL 16)]
    A2 --> DB
    A1 --> R[(Redis 7)]
    A2 --> R
    B[Celery Beat] --> R
    R --> W[Celery Worker]
    W --> DB
    O[Outbox Worker] --> DB
    O --> R
    R --> E[SSE /api/v1/events]
    E --> F
    P[Prometheus] --> A1
    P --> A2
    G[Grafana] --> P
```

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and [`docs/diagrams/`](docs/diagrams/) for all 9 Mermaid diagrams.

---

## Quick Start (Docker Compose)

```bash
cp .env.example .env
# Edit .env with strong random values for POSTGRES_PASSWORD, JWT_SECRET_KEY, GRAFANA_ADMIN_PASSWORD, METRICS_API_KEY
docker compose up --build -d
docker compose exec api-1 python scripts/seed_data.py
```

PowerShell equivalent:

```powershell
Copy-Item .env.example .env
docker compose up --build -d
docker compose exec api-1 python scripts/seed_data.py
```

Access:
- **Web Dashboard:** `http://localhost:8080`
- **Swagger UI (dev only):** `http://localhost:8080/docs`
- **Health / Readiness:** `http://localhost:8080/health`, `http://localhost:8080/ready`
- **Prometheus:** `http://127.0.0.1:9090`
- **Grafana:** `http://127.0.0.1:3000`

> To create synthetic demo login accounts when seeding, explicitly set `DEMO_SEED_ENABLED=true` plus strong `DEMO_ADMIN_PASSWORD`, `DEMO_MANAGER_PASSWORD`, and `DEMO_STAFF_PASSWORD` values in your local `.env` (never in production).

---

## Automated Testing

```bash
# Start isolated PostgreSQL + Redis test services
docker compose -f docker-compose.test.yml up -d postgres-test redis-test celery-worker-test

# Backend tests + coverage + reports
pytest -v --cov=app --cov-report=term-missing --junitxml=reports/test-results.xml --html=reports/test-report.html --self-contained-html

# Concurrency tests only (real PostgreSQL)
pytest -v tests/integration/test_concurrency.py tests/concurrency/

# Frontend unit & localization parity tests
cd frontend && npm install && npm run test && npm run build
```

## Verification Evidence

- **Preserved baseline report (`e72a979`):** [`reports/baseline/test-results.xml`](reports/baseline/test-results.xml) — **75 passed, 0 failed, 87.76% coverage** (executed against PostgreSQL 16 + Redis 7 + Celery 5.4.0 on `2026-12-22T11:03:07Z`).
- **Upgraded v2.0 static verification (executed in sandbox):** **108 Python files** AST-parsed cleanly; **88 backend** and **180 frontend** localization keys verified across `en`, `hi`, and `gu` with zero missing or empty values; JSON configs validated.
- **Pending in full Docker/CI environment:** Re-running live Pytest/PostgreSQL/Celery, Vitest/Playwright, Bandit/pip-audit/Gitleaks/Trivy, and Locust benchmarks (Docker, Node, PostgreSQL, Redis, and pip dependencies are not installed in this sandbox).

---

## Documentation Index

| Document | Contents |
|---|---|
| [`docs/EXISTING_PROJECT_REVIEW.md`](docs/EXISTING_PROJECT_REVIEW.md) | Baseline audit and gap analysis |
| [`docs/UPGRADE_PLAN.md`](docs/UPGRADE_PLAN.md) | Classification matrix & compatibility decisions |
| [`docs/REQUIREMENTS_MATRIX.md`](docs/REQUIREMENTS_MATRIX.md) | Traceability matrix for internship & v2.0 requirements |
| [`docs/DESIGN.md`](docs/DESIGN.md) | Updated system design document |
| [`docs/DATABASE_DESIGN.md`](docs/DATABASE_DESIGN.md) | Schema, constraints, indexes, and migration strategy |
| [`docs/CONCURRENCY.md`](docs/CONCURRENCY.md) | Locking strategy comparison & algorithms |
| [`docs/SECURITY.md`](docs/SECURITY.md) | Auth, RBAC matrix, and OWASP Top 10 controls |
| [`docs/LOCALIZATION.md`](docs/LOCALIZATION.md) | `en`, `hi`, `gu` localization strategy |
| [`docs/MONITORING.md`](docs/MONITORING.md) | Prometheus metrics, Grafana & alert rules |
| [`docs/PERFORMANCE_REPORT.md`](docs/PERFORMANCE_REPORT.md) | Capacity planning & Locust execution guide |
| [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) | Local & production deployment steps |
| [`docs/ROLLBACK_PLAN.md`](docs/ROLLBACK_PLAN.md) | Rollback triggers & safe procedure |
| [`docs/BACKUP_RECOVERY.md`](docs/BACKUP_RECOVERY.md) | PostgreSQL backup & restore procedures |
| [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md) | 5-minute presentation script |
| [`docs/UPGRADE_SUMMARY.md`](docs/UPGRADE_SUMMARY.md) | Final engineering summary & verification status |
| [`docs/SUBMISSION.md`](docs/SUBMISSION.md) | Internship submission instructions |
