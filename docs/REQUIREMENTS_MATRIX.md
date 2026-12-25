# Requirements Traceability Matrix

Status values: **Implemented** (code present), **Tested** (tests authored), **Verified** (executed in current environment), **Baseline Verified** (verified in preserved `reports/baseline/`), **Blocked** (requires unavailable runtime tools in sandbox).

## 1. Original Internship Requirements

| # | Requirement | Existing Baseline | Upgrade Implementation | Test Coverage | Status |
|---|---|---|---|---|---|
| 1 | Short design note before coding | `docs/DESIGN.md` | Updated `docs/DESIGN.md`, `docs/DATABASE_DESIGN.md`, `docs/CONCURRENCY.md` | N/A | Implemented |
| 2 | Clean, modular code & error handling | `app/` layered architecture | Extended cleanly across `security/`, `monitoring/`, `services/`, `repositories/`, `api/v1/`, `workers/` | `tests/unit/`, Ruff | Implemented |
| 3 | Automated tests | 75 tests (`reports/baseline/`) | Expanded unit, integration, concurrency, security, localization, failure tests + Vitest + Playwright | `tests/`, `frontend/tests/`, `frontend/e2e/` | Baseline Verified / Upgraded Tests Authored |
| 4 | README with setup/execution | `README.md` | Expanded with frontend, auth, outbox, monitoring, PowerShell & bash instructions | Manual review | Implemented |
| 5 | Concurrency-safe reservation locking | `SELECT ... FOR UPDATE` | Enhanced with deterministic sorted UUID lock order, lock/statement timeouts, bulk atomic locking | `tests/integration/test_concurrency.py` | Baseline Verified / Enhanced |
| 6 | Background job releasing stale reservations | Celery Beat + `expiry_tasks.py` | Enhanced with ledger entries, outbox events, notifications, metrics, batch reconciliation | `tests/e2e/test_worker_expiry.py`, `tests/integration/test_expiration.py` | Baseline Verified / Enhanced |
| 7 | Parallel order tests proving no overselling | Tests A–G | Added Scenario 1 (50/100), Scenario 2 (100/50×3), multi-expiry worker, overlapping bulk deadlock test | `tests/integration/test_concurrency.py`, `tests/concurrency/` | Baseline Verified / Enhanced |
| 8 | English, Hindi, Gujarati localization | `app/i18n/locales/{en,hi,gu}.json` | Preserved & expanded backend catalogs + `frontend/src/locales/{en,hi,gu}/translation.json` | `tests/unit/test_translator.py`, `tests/localization/` | Implemented |
| 9 | No hard-coded user-facing strings | Enforced via `translator.translate()` | Enforced on backend & React frontend (`i18next`) | Locale parity tests | Implemented |
| 10 | GitHub repository submission | `origin` repo exists | Branch `feature/inventory-engine-upgrade`, `docs/SUBMISSION.md` | N/A | Implemented |
| 11 | Screenshot of passing test report | `reports/baseline/test-report.html` | Instructions & placeholder notes (no fabricated screenshots) | Run in Docker/CI | Blocked in sandbox |

## 2. Upgraded Platform Requirements

| Feature | Classification | Implementation Location | Tests | Status |
|---|---|---|---|---|
| Durable Idempotency (`idempotency_records`) | Improved | `app/models/idempotency.py`, `app/services/idempotency_service.py` | `tests/integration/test_idempotency.py` | Implemented / Tested (authored) |
| Bulk Atomic Reservations | Missing → Added | `app/services/reservation_service.py`, `POST /api/v1/reservations/bulk` | `tests/integration/test_bulk_reservations.py` | Implemented / Tested (authored) |
| Optional Partial Reservations | Missing → Added | `PARTIAL_RESERVATIONS_ENABLED`, `allow_partial` flag | `tests/integration/test_bulk_reservations.py` | Implemented / Tested (authored) |
| Reservation Extension | Missing → Added | `POST /api/v1/reservations/{id}/extend` | `tests/integration/test_reservation_lifecycle_ext.py` | Implemented / Tested (authored) |
| Categories & Suppliers | Missing → Added | `app/models/category.py`, `app/models/supplier.py`, `app/api/v1/{categories,suppliers}.py` | `tests/integration/test_catalog_api.py` | Implemented / Tested (authored) |
| Products API & Soft Deactivation | Missing → Added | `app/api/v1/products.py`, `POST /products/{id}/deactivate` | `tests/integration/test_catalog_api.py` | Implemented / Tested (authored) |
| Order Items & Multi-Item Orders | Missing → Added | `app/models/order_item.py`, `app/services/order_service.py` | `tests/integration/test_order_api.py` | Implemented / Tested (authored) |
| Inventory Transaction Ledger | Missing → Added | `app/models/inventory_transaction.py`, `app/services/inventory_service.py` | `tests/integration/test_inventory_api.py` | Implemented / Tested (authored) |
| Low-Stock & Lifecycle Notifications | Missing → Added | `app/models/notification.py`, `app/services/notification_service.py`, `app/api/v1/notifications.py` | `tests/integration/test_notifications_reconciliation.py` | Implemented / Tested (authored) |
| Inventory Reconciliation | Missing → Added | `app/services/reconciliation_service.py`, `app/workers/reconciliation_tasks.py`, `scripts/reconcile_inventory.py` | `tests/integration/test_notifications_reconciliation.py` | Implemented / Tested (authored) |
| Analytics & Safe CSV Export | Missing → Added | `app/services/analytics_service.py`, `app/api/v1/analytics.py` | `tests/integration/test_analytics_api.py` | Implemented / Tested (authored) |
| JWT Auth + Argon2id + Refresh Cookies | Missing → Added | `app/security/`, `app/api/v1/auth.py` | `tests/security/test_auth_rbac.py` | Implemented / Tested (authored) |
| RBAC & Resource Ownership | Missing → Added | `app/security/authorization.py`, `app/api/v1/users.py` | `tests/security/test_auth_rbac.py` | Implemented / Tested (authored) |
| Redis Atomic Rate Limiting | Missing → Added | `app/security/rate_limiter.py` | `tests/security/test_rate_limiting.py` | Implemented / Tested (authored) |
| Security Headers, CORS, Body Limits, Redaction | Missing → Added | `app/middleware/security.py`, `app/core/logging.py` | `tests/security/test_security_controls.py` | Implemented / Tested (authored) |
| Immutable Audit Logging | Missing → Added | `app/models/audit_log.py`, `app/services/audit_service.py`, `app/api/v1/audit_logs.py` | `tests/security/test_auth_rbac.py` | Implemented / Tested (authored) |
| Transactional Outbox & Publisher | Missing → Added | `app/models/outbox_event.py`, `app/services/outbox_service.py`, `app/workers/outbox_tasks.py` | `tests/integration/test_outbox_and_cache.py` | Implemented / Tested (authored) |
| Real-Time SSE Events (`/events`) | Missing → Added | `app/api/v1/events.py`, `app/core/redis_client.py` | `tests/integration/test_outbox_and_cache.py` | Implemented / Tested (authored) |
| Redis Read-Through Caching | Missing → Added | `app/services/cache_service.py` | `tests/integration/test_outbox_and_cache.py` | Implemented / Tested (authored) |
| React + TS + Vite + Tailwind Dashboard | Missing → Added | `frontend/` (14 pages, i18next, Recharts, SSE hook) | `frontend/tests/`, `frontend/e2e/` | Implemented / Tests Authored |
| Prometheus Metrics & Grafana Dashboards | Missing → Added | `app/monitoring/metrics.py`, `monitoring/prometheus/`, `monitoring/grafana/` | Manual & CI | Implemented |
| Nginx + Multi-API + Prod/Test Compose | Missing → Added | `nginx/nginx.conf`, `docker-compose*.yml` | Manual & CI | Implemented |
| GitHub Actions CI/CD & Security Scans | Improved | `.github/workflows/ci.yml`, `security.yml`, `build-deploy.yml` | GitHub Actions | Implemented |
| Locust Load Tests | Missing → Added | `load_tests/locustfile.py`, `load_tests/burst_test.py` | Run against live stack | Implemented / Blocked in sandbox |
