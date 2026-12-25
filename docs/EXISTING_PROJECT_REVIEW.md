# Existing Project Review — Inventory Reservation Engine (Legal)

> **Baseline Commit SHA:** `e72a979715d888e4162f66b2f039729dc1d24c00`  
> **Baseline Branch:** `main` (`origin/main` -> `https://github.com/siddhipatel15/Inventory-Reservation-Engine-Legal.git`)  
> **Upgrade Branch:** `feature/inventory-engine-upgrade`  
> **Baseline Reports Preserved:** `reports/baseline/test-results.xml`, `reports/baseline/coverage.xml`, `reports/baseline/test-report.html`

---

## 1. Existing Architecture & Technology Stack

The baseline project is a clean, modular, synchronous **FastAPI + SQLAlchemy 2.x + PostgreSQL 16 + Redis 7 + Celery 5.4** backend API with Docker Compose and GitHub Actions CI.

| Area | Baseline Implementation |
|---|---|
| Runtime | Python 3.12 (`Dockerfile`), FastAPI `0.115.11`, Uvicorn `0.34.0` |
| Database | PostgreSQL 16 Alpine, SQLAlchemy `2.0.38` (sync `Session`, `READ COMMITTED`), `psycopg[binary]==3.2.5`, Alembic `1.14.1` |
| Background Jobs | Redis 7 Alpine broker, Celery `5.4.0`, Celery Beat (`release_expired_reservations` every 30s, batch size 100) |
| Validation & Config | Pydantic `2.10.6`, Pydantic Settings `2.8.1` |
| Localization | `app/i18n/translator.py` with UTF-8 JSON catalogs `en.json`, `hi.json`, `gu.json` (41 keys each), `Accept-Language` negotiation with `q=` and fallback |
| Logging & Middleware | `RequestIDMiddleware` (`X-Request-ID`), `LanguageMiddleware` (`Content-Language`), structured JSON logging (`app/core/logging.py`) |
| Schema (Migration `0001_initial_schema`) | 3 tables: `inventory`, `orders`, `reservations` (UUID PKs, UTC `TIMESTAMPTZ`, `CHECK` constraints, `UNIQUE` constraints, `ON DELETE RESTRICT` FKs) |
| API Endpoints | `/health`, `/ready`, `/api/v1/inventory` (CRUD + `adjust-stock`), `/api/v1/orders` (create, list, get), `/api/v1/reservations` (create, list, get, `confirm`, `cancel`) |
| Frontend | **Not present** |
| Authentication / RBAC | **Not present** |
| Tests & Quality | 75 Pytest tests (unit, integration, concurrency A–G, e2e Celery worker), Ruff lint/format, coverage threshold 85% |

## 2. Baseline Automated Test Evidence (Preserved)

This sandbox environment has **Python 3.14.11** (standard library + `pip 26.3` only) and does **not** have Docker, Node.js/npm, PostgreSQL, Redis, or Pytest installed, nor outbound network access to install packages. Therefore, baseline tests could **not** be re-executed inside this sandbox.

The **existing committed baseline test artifacts** from `e72a979` (executed on `2026-12-22T11:03:07Z` against live PostgreSQL 16 + Redis 7 + Celery 5.4.0 in container `a932564dca4e`) are preserved unchanged under `reports/baseline/`:

- **`reports/baseline/test-results.xml`:** `tests="75" errors="0" failures="0" skipped="0" time="100.894s"`
- **`reports/baseline/coverage.xml`:** `87.76%` line/branch coverage (reported in `README.md`)
- **`reports/baseline/test-report.html`:** Full self-contained HTML report

Key verified baseline scenarios included in `test-results.xml`:
- `test_a_high_contention_100_stock_200_concurrent_requests`
- `test_b_conflicting_quantities_10_stock_7_and_6`
- `test_c_exact_capacity_50_stock_50_requests`
- `test_d_concurrent_duplicate_idempotency_key`
- `test_e_concurrent_confirmation_and_expiration`
- `test_f_concurrent_cancellation_and_expiration`
- `test_g_concurrent_stock_adjustment_and_reservation`
- `test_celery_worker_releases_expired_reservation_end_to_end`
- Localization parity, fallback, and HTTP header tests (`en`, `hi`, `gu`)

## 3. Strengths of the Existing Codebase

1. **Strong concurrency foundation:** `SELECT ... FOR UPDATE` with `populate_existing=True` and strict canonical lock ordering (`Inventory -> Order -> Reservation`).
2. **Authoritative derived availability:** `available_stock = total_stock - reserved_stock` is never stored redundantly.
3. **Strict database invariants:** `total_stock >= 0`, `reserved_stock >= 0`, `reserved_stock <= total_stock`, `quantity > 0`, valid status `CHECK` constraints, `ON DELETE RESTRICT` FKs.
4. **Eager expiry enforcement:** `confirm_reservation` and `cancel_reservation` commit expiration and stock release before raising `RESERVATION_EXPIRED` (409).
5. **Retryable DB error handling:** Deadlocks (`40P01`) and serialization failures (`40001`) retry with exponential backoff and jitter.
6. **Batch-isolated Celery expiry worker:** Non-locking candidate ID scan followed by isolated session/transaction per reservation.
7. **Zero hard-coded user-facing strings:** Consistent `translator.translate()` usage with UTF-8 `en`, `hi`, `gu` catalogs and parity tests.

## 4. Weaknesses, Gaps & Risks Identified

| Category | Finding | Severity |
|---|---|---|
| **Security** | Zero authentication, authorization (RBAC), password hashing, CORS policy, security headers, rate limiting, or request size limits. | Critical |
| **Auditability** | No immutable `audit_logs` table for auth, inventory, reservation, or admin events. | High |
| **Inventory Traceability** | No `inventory_transactions` ledger recording before/after balances, actor, reason, and transaction type. | High |
| **Idempotency Scope** | `idempotency_key` lives only on `reservations` (global unique, not actor+operation scoped, no TTL retention, not available for bulk/confirm/cancel/order/stock adjustments). | High |
| **Data Model Completeness** | Missing `users`, `categories`, `suppliers`, `order_items`, `inventory_transactions`, `idempotency_records`, `notifications`, `audit_logs`, `outbox_events`. No `unit`, `unit_price` (`NUMERIC(12,2)`), `low_stock_threshold`, `is_active`, or `version` columns on `inventory`. | High |
| **Reservation Capabilities** | No bulk multi-item atomic reservations, no optional partial reservation policy, no reservation extension endpoint with caps. | Medium |
| **Operations & Reliability** | No transactional outbox pattern, no real-time event stream (SSE), no reconciliation job/endpoint, no Redis read caching, no DB statement/lock timeouts. | High |
| **Query & Index Optimization** | `ix_reservations_status_expires_at` is a full index rather than a partial index on `status = 'ACTIVE'`. No index on `reservations.created_at` or `inventory_transactions`. | Medium |
| **Observability** | No Prometheus `/metrics` endpoint, no Grafana dashboards, no alert rules, no Nginx reverse proxy / multi-API load balancing. | Medium |
| **Frontend** | No React/TypeScript web application, no visual dashboard, no multilingual UI, no Playwright E2E tests. | High |
| **Performance Testing** | Only `scripts/demo_concurrency.py`; no Locust load test suite. | Medium |
| **Security Scanning & CI** | CI only runs Ruff and Pytest; missing Bandit, pip-audit, Gitleaks, Trivy, frontend checks, image build, and deployment/rollback workflows. | Medium |
| **Error Envelope** | Baseline uses `{success, code, message, details}` without `request_id` in the body (only header). We should preserve compatibility while adding `request_id` cleanly. | Low |
| **DB Driver / Pool** | `docker-compose.yml` exposes Postgres (`5432`) and Redis (`6379`) to host directly; production compose must isolate them on internal networks. | Medium |
