# Upgrade Plan — Inventory Reservation Engine (Legal)

> **Status:** Active Execution on branch `feature/inventory-engine-upgrade`  
> **Approach:** Incremental modular monolith upgrade preserving all baseline features, database rows, and concurrency invariants.

---

## 1. Backward-Compatibility Decisions

| Decision | Rationale |
|---|---|
| Keep `postgresql+psycopg://` sync SQLAlchemy 2.x | Existing repository, services, Celery workers, and 75 tests are built cleanly on sync SQLAlchemy with FastAPI threadpool routes. Switching to `asyncpg` would rewrite working code with no concurrency advantage. |
| Keep existing `inventory` table and columns (`total_stock`, `reserved_stock`, `category`) | Non-destructive extension via Alembic `0002_upgrade_platform_schema.py` adds `version`, `unit`, `unit_price`, `low_stock_threshold`, `is_active`, `category_id`, `supplier_id`. `/api/v1/products` is backed directly by `inventory` (single source of truth). |
| Keep `ACTIVE` as the canonical DB reservation status alongside existing tests | Avoids breaking existing `CHECK` constraints, tests, and data rows. Documentation clearly maps `ACTIVE` (DB) ↔ `PENDING` (conceptual spec). |
| Enforce deny-by-default JWT auth + RBAC on `/api/v1/*` | Required for production corporate law firm security. Existing integration tests are updated via `tests/conftest.py` authenticated client fixtures (never bypassing auth in app code). Documented as a deliberate security upgrade. |
| Keep `app/i18n/locales/{en,hi,gu}.json` | All existing 41 keys are preserved unchanged; new keys are added with full `en`/`hi`/`gu` parity. |
| Keep existing JSON envelope `{success, code, message, data/details}` and add `request_id` | Preserves existing client parsing while satisfying request correlation requirements. |

## 2. Classification of Proposed Features

| Feature Area | Classification | Target Phase |
|---|---|---|
| Core `inventory`, `orders`, `reservations` schema | Already implemented (extended) | Phase 2 |
| `SELECT ... FOR UPDATE` + canonical lock ordering | Already implemented (improved with multi-product deterministic UUID ordering + timeouts) | Phase 2 |
| Automatic Celery Beat expiry (`release_expired_reservations`) | Already implemented (improved with transactions, outbox, metrics, notifications) | Phase 2 |
| Existing reservation `Idempotency-Key` | Requires improvement (add durable `idempotency_records` table scoped by actor+operation with TTL) | Phase 2 |
| `en` / `hi` / `gu` backend localization | Already implemented (extended with new keys) | Phase 2–6 |
| Structured JSON logging + `X-Request-ID` | Already implemented (extended with secret redaction) | Phase 4 |
| Bulk atomic reservations (`POST /reservations/bulk`) | Missing | Phase 2 |
| Optional partial reservations (feature-flagged off by default) | Missing | Phase 2 |
| Reservation extensions (`POST /reservations/{id}/extend`) | Missing | Phase 3 |
| Categories & Suppliers management | Missing | Phase 3 |
| Product management endpoints (`/products`) & soft deactivation | Missing | Phase 3 |
| Order items (multi-item orders) | Missing | Phase 3 |
| Inventory transaction ledger (`inventory_transactions`) | Missing | Phase 3 |
| Low-stock & lifecycle notifications (`notifications`) | Missing | Phase 3 |
| Inventory reconciliation service, task, CLI & admin endpoint | Missing | Phase 3 |
| Analytics aggregate endpoints (`/analytics/*`) & safe CSV export | Missing | Phase 3 |
| JWT (PyJWT) + Argon2id (`argon2-cffi`) auth + refresh cookies | Missing | Phase 4 |
| RBAC (`ADMIN`, `INVENTORY_MANAGER`, `STAFF`) + ownership checks | Missing | Phase 4 |
| Redis-backed atomic rate limiting (fail-closed for auth) | Missing | Phase 4 |
| Security headers, strict CORS, body size limits, log redaction | Missing | Phase 4 |
| Immutable `audit_logs` table + viewer endpoint | Missing | Phase 4 |
| Transactional outbox (`outbox_events`) + background publisher | Missing | Phase 5 |
| Real-time SSE event stream (`GET /api/v1/events`) via Redis Pub/Sub | Missing | Phase 5 |
| Redis read-through caching (categories, metadata, analytics) | Missing | Phase 5 |
| React + TypeScript + Vite + Tailwind + shadcn/ui + i18next dashboard | Missing | Phase 6 |
| Light/dark theme, responsive sidebar, Recharts, live countdown | Missing | Phase 6 |
| Expanded backend/concurrency/security/failure tests | Missing | Phase 7 |
| Vitest + React Testing Library + Playwright E2E tests | Missing | Phase 7 |
| Locust load testing suite (`load_tests/`) | Missing | Phase 8 |
| Partial DB indexes, query tuning & connection budget | Requires improvement | Phase 8 |
| Prometheus `/metrics`, Grafana dashboards & alert rules | Missing | Phase 9 |
| Nginx reverse proxy + dual API (`api-1`, `api-2`) + prod/test Compose | Missing | Phase 9 |
| Expanded GitHub Actions CI/CD + security scans (Bandit, pip-audit, Gitleaks, Trivy) | Requires improvement | Phase 9 |
| Complete docs, Mermaid diagrams, demo script, submission guide | Requires improvement | Phase 10 |
| Live execution in this sandbox (Pytest/Docker/Node/Locust/Scans) | Blocked (Docker, Node, PostgreSQL, Redis, pip packages not installed in sandbox) | Documented transparently |

## 3. Execution Order

1. **Assessment & Design Docs:** Review, plan, requirements matrix, design, architecture, database design, concurrency doc, Mermaid diagrams.
2. **Core Engine & Migration `0002`:** Models, Alembic migration, config hardening, timeouts, durable idempotency, bulk reservations, partial reservations, extensions, inventory ledger, reconciliation.
3. **Business Services & Endpoints:** Categories, suppliers, products, inventory operations, orders with items, notifications, analytics, CSV export.
4. **Security & Audit:** Argon2id, JWT access + HttpOnly refresh cookie + CSRF check, RBAC matrix, Redis atomic rate limiter, log redaction, security headers, CORS, body limit middleware, `audit_logs`.
5. **Distributed Reliability:** Transactional outbox service/worker, Redis Pub/Sub publisher, authenticated SSE `/api/v1/events`, Redis read cache with invalidation on commit.
6. **Frontend Dashboard:** Full React + TypeScript + Vite + Tailwind app in `frontend/` with all 14 pages, `en`/`hi`/`gu` i18next catalogs, live SSE reconnection, charts, dark/light themes, Vitest & Playwright suites.
7. **Tests & Load Tests:** Expanded Pytest suites (unit, integration, concurrency, security, localization, failure recovery), Locust scripts, Makefile.
8. **Infrastructure & Monitoring:** Prometheus instrumentation & scrape config, Grafana provisioned dashboards & alerts, Nginx config, `Dockerfile`, `docker-compose.yml`, `docker-compose.prod.yml`, `docker-compose.test.yml`, GitHub Actions workflows.
9. **Verification & Final Documentation:** Static verification (`ast.parse`, JSON validation, locale parity check, OpenAPI structure check), `README.md`, `SECURITY.md`, `CHANGELOG.md`, `docs/DEPLOYMENT.md`, `docs/ROLLBACK_PLAN.md`, `docs/BACKUP_RECOVERY.md`, `docs/MONITORING.md`, `docs/LOCALIZATION.md`, `docs/PERFORMANCE_REPORT.md`, `docs/DEMO_SCRIPT.md`, `docs/SUBMISSION.md`, `docs/UPGRADE_SUMMARY.md`.
