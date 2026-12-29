# Changelog

## [4.0.0] — Branch `feature/v4-intelligence-platform`
### Added
- Additive Alembic migration `0004_v4_intelligence_platform.py` and 22 ORM entities (`app/models/v4_enterprise.py`).
- Departmental budgets (`Decimal` + `SELECT ... FOR UPDATE`), serialized asset lifecycle management, return inspection with damaged-stock quarantine, and offline-first sync queue (`frontend/src/offline/queue.ts`, `app/services/sync_service.py`).
- Advisory intelligence layer: Z-score/IQR anomaly detection, heuristic stockout risk (`is_calibrated_probability=False`), safety-stock-protecting warehouse allocation, supplier risk with insufficient-data guard (`< 3` orders), and isolated seeded what-if simulator.
- Safe declarative workflow automation engine with allowlisted triggers/operators/actions and DFS cycle detection (zero arbitrary code/SQL execution).
- Scoped API keys (SHA-256 hashed, shown once), HMAC-SHA256 signed SSRF-safe webhooks, RFC 6238 TOTP MFA with replay protection and recovery codes, session revocation, tamper-evident SHA-256 audit hash chaining, backup records, and circuit breakers.
- New V4 API routers (`v4_enterprise.py`, `v4_intelligence.py`, `v4_security_ops.py`), V4 React pages (`EnterpriseV4.tsx`, `IntelligenceV4.tsx`), `tests/v4/test_v4_engines.py`, and exact `en`/`hi`/`gu` localization parity (160 backend / 251 frontend keys).
- V4 AI evaluation, limitations, model monitoring, disaster recovery, scalability, capacity, retrospective, and release notes documentation.

## [3.0.0] — Branch `feature/v3-enterprise-platform`
### Added
- Non-destructive Alembic migration `0003_v3_enterprise_schema.py` with default `HQ` branch & `WH-MAIN` warehouse backfill.
- Multi-warehouse stock accounting (`warehouse_inventory`, `inventory_movements`, `stock_count_sessions`), inter-warehouse transfers, suppliers/products, purchase orders (`Decimal` math) + idempotent goods receipts + PDF export.
- Priority+aging reservation waitlist, configurable approval workflows with separation of duties, and 9-role RBAC preserving V2 roles.
- Enhanced transactional outbox relay (leases, `processed_events`, `dead_letter_events`, replay) and authenticated WebSocket notifications (`/api/v1/ws/notifications`).
- AI demand forecasting pipeline (chronological MAE/RMSE/WAPE backtest), smart reorder point engine, and read-only permission-scoped Gemini AI assistant with prompt-injection guardrails and local fallback.
- Code 128 barcode / QR / PDF label generation and formula-safe CSV/Excel/PDF enterprise reports.
- 12 new multilingual React V3 pages with exact `en`/`hi`/`gu` locale parity.
- V3 unit, AI, integration, and concurrency test suites plus V3 architecture & evaluation docs.

## [2.0.0] — Upgrade Branch (`feature/inventory-engine-upgrade`)
### Added
- Non-destructive Alembic migration `0002_upgrade_platform_schema` (users, refresh tokens, categories, suppliers, order items, inventory transactions, durable idempotency records, notifications, audit logs, transactional outbox).
- JWT authentication (Argon2id + rotating HttpOnly refresh cookie + CSRF double-submit check), deny-by-default RBAC (`ADMIN`, `INVENTORY_MANAGER`, `STAFF`), Redis atomic rate limiting, security headers, body size limits, and secret redaction.
- Bulk atomic reservations, optional policy-gated partial reservations, bounded reservation extensions, inventory transaction ledger, low-stock deduplicated notifications, reconciliation service/CLI/task, and analytics with formula-safe CSV export.
- Transactional outbox publisher (`FOR UPDATE SKIP LOCKED`), authenticated SSE real-time stream (`/api/v1/events`), and Redis read-through caching.
- React + TypeScript + Vite + Tailwind + Recharts + TanStack Query + i18next dashboard (`frontend/`) with 14 pages, light/dark themes, and `en`/`hi`/`gu` localization.
- Nginx dual-API load balancing, Prometheus metrics, provisioned Grafana dashboard & alerts, Locust load test suite, and GitHub Actions security/build workflows.
- Comprehensive architecture diagrams (`docs/diagrams/`), review, upgrade plan, requirements matrix, deployment/rollback/backup guides, and demo script.

### Changed
- API endpoints under `/api/v1/*` now require authentication (deny-by-default); baseline integration test fixtures updated to use authenticated test clients.
- `reservations` uniqueness evolved from `UNIQUE(order_id)` to `UNIQUE(order_id, inventory_id)` to support atomic bulk multi-item orders.

## [1.0.0] — Baseline (`e72a979`)
- Initial concurrency-safe FastAPI + PostgreSQL + Celery inventory reservation engine with `en`/`hi`/`gu` localization and 75 passing baseline tests.
