# V3.0 Baseline Assessment — Inventory Reservation Engine (Legal)

> **Baseline Commit SHA:** `f7af30e0ea48b17bbb94f8435e42c37099bd9750` (`origin/main` & `feature/inventory-engine-upgrade`)  
> **V3.0 Branch:** `feature/v3-enterprise-platform`  
> **Local Uncommitted Changes Preserved:** `.gitignore` edit (left untouched)

---

## 1. Current Repository State (V2.0)

| Layer | Existing Implementation |
|---|---|
| Backend | FastAPI `0.115.11`, SQLAlchemy `2.0.38` (sync `Session`, `READ COMMITTED`), `psycopg[binary]==3.2.5`, Alembic `1.14.1` (`0001`, `0002`), Pydantic `2.10.6` |
| Database Schema (13 tables) | `inventory`, `orders`, `order_items`, `reservations`, `inventory_transactions`, `users`, `refresh_tokens`, `categories`, `suppliers`, `idempotency_records`, `notifications`, `audit_logs`, `outbox_events` |
| Security & Auth | Argon2id (`argon2-cffi`), PyJWT access tokens + rotating HttpOnly refresh cookie + CSRF double-submit check, RBAC (`ADMIN`, `INVENTORY_MANAGER`, `STAFF`), fail-closed Redis Lua rate limiter, security headers, strict CORS, body size limits, log/audit secret redaction |
| Reservation & Concurrency | `SELECT ... FOR UPDATE` with sorted UUID lock order, bulk atomic reservations, optional policy-gated partial reservations, bounded extensions, eager expiry enforcement, Celery Beat expiry task |
| Eventing & Caching | `outbox_events` with `FOR UPDATE SKIP LOCKED`, standalone outbox worker, Redis Pub/Sub, authenticated SSE `/api/v1/events`, Redis read-through cache |
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, React Router, Recharts, i18next (14 pages, light/dark mode, `en`/`hi`/`gu` — 180 keys) |
| Localization | Backend `app/i18n/locales/{en,hi,gu}.json` (88 keys each, exact parity); Frontend 180 keys each (exact parity) |
| Monitoring & DevOps | Prometheus `/metrics`, Grafana overview dashboard + 5 alerts, Nginx dual-API (`api-1`, `api-2`), Docker Compose (`dev`/`prod`/`test`), GitHub Actions (`ci.yml`, `security.yml` using `trivy-action@v0.36.0`, `build-deploy.yml`) |

## 2. Actual Baseline Verification Status

- **Local sandbox runtime:** Python `3.14.11` (stdlib + `pip` only; no project dependencies, no Docker, Node.js, PostgreSQL, or Redis installed). Therefore live Pytest/PostgreSQL/Locust/Playwright tests could **not** be executed here.
- **Preserved V1.0 test artifacts (`reports/baseline/`):** `tests="75" errors="0" failures="0" skipped="0" time="100.894s"`, `87.76%` coverage (from `e72a979`, executed `2026-12-22T11:03:07Z`).
- **V2.0 static verification:** 108 Python files parsed cleanly via `ast.parse`; 88 backend & 180 frontend locale keys verified for exact parity; JSON configs valid.
- **Known blocker:** Full live test execution, Alembic upgrade on PostgreSQL, `npm run build`, Locust load tests, and Bandit/pip-audit/Gitleaks/Trivy scans require Docker/CI or a local machine with those tools installed.

## 3. Gap Analysis: V2.0 → V3.0 Enterprise Requirements

| Area | V2.0 Status | V3.0 Gap |
|---|---|---|
| Branches & Multi-Warehouse | Missing | Need `branches`, `warehouses`, `warehouse_user_assignments`, `warehouse_inventory` (with `on_hand`, `reserved`, `unavailable`/`damaged`, `in_transit`, `reorder_level`, `safety_stock`, `max_stock_level`, `unit_cost`) + default warehouse migration |
| Stock Transfers | Missing | Need `stock_transfers`, `stock_transfer_items`, `transfer_receipts`, deterministic locking, `DRAFT -> PENDING_APPROVAL -> APPROVED -> DISPATCHED -> IN_TRANSIT -> RECEIVED -> COMPLETED` lifecycle |
| Enhanced Suppliers | Partial (`suppliers` table exists) | Extend with `contact_person`, `tax_registration`, `payment_terms`, `avg_lead_time_days`, `supplier_products` pricing & real delivery-history performance analytics |
| Purchase Orders & Goods Receipt | Missing | Need `purchase_orders`, `purchase_order_items`, `goods_receipts`, `goods_receipt_items`, Decimal tax/discount/totals, partial/damaged receipts, PDF generation |
| Advanced Reservations & Waitlist | Partial | Extend with `PENDING_APPROVAL`/`PARTIALLY_FULFILLED`/`FULFILLED`/`REJECTED`, priority levels, `reservation_state_history`, `reservation_waitlist` with priority+aging deterministic allocation & expiring offers |
| Enterprise RBAC & Approvals | Partial (3 roles) | Extend with `SUPER_ADMIN`, `BRANCH_MANAGER`, `WAREHOUSE_MANAGER`, `PROCUREMENT_MANAGER`, `INVENTORY_STAFF`, `AUDITOR`, `STAFF` (backward-compatible mapping for `ADMIN`/`INVENTORY_MANAGER`), `approval_requests`/`approval_steps`/`approval_history` with separation of duties |
| Movement Ledger & Reconciliation | Partial | Add append-only `warehouse_id`/correlation-aware `stock_count_sessions` & `stock_count_items` (physical count sessions) + compensating adjustments |
| Transactional Outbox Relay | Partial | Add `event_schema_version`, `correlation_id`, `processing_status`, lease recovery, `processed_events` consumer dedup, `dead_letter_events`, replay endpoint |
| Notification Center | Partial (in-app SSE) | Add authenticated WebSocket endpoint (`/api/v1/ws/notifications`), `notification_preferences`, email provider abstraction |
| AI Forecasting & Smart Reorder | Missing | Add local statistical forecasting (`historical_average`, `moving_average`, `exponential_smoothing`, `holt_winters` via pure Python/statsmodels), chronological backtesting (MAE/RMSE/WAPE), `demand_forecasts`, `forecast_model_runs`, `reorder_recommendations` with draft PO conversion |
| AI Inventory Assistant | Missing | Add provider-abstracted Gemini API + graceful fallback, strict read-only permission-scoped tools (no raw SQL), prompt-injection guardrails, `en`/`hi`/`gu` support |
| Barcode & QR Support | Missing | Add Code 128 & QR generation endpoints, printable PDF labels (`reportlab`), frontend scanner/manual lookup |
| Advanced Reporting & Exports | Partial (single CSV) | Add PDF (`reportlab`), Excel (`openpyxl`), formula-safe CSV reports across inventory/warehouse/PO/transfer/supplier/forecast/reorder/audit, `report_jobs` |
| Feature Flags & OpenTelemetry | Missing | Add `feature_flags` table/env toggles and optional OpenTelemetry hook |
| V3.0 Frontend Pages | 14 V2 pages | Add Warehouses, Transfers, Purchase Orders, Waitlist, Approvals, Reconciliation, Barcode/QR, AI Forecasting, Smart Reorder, AI Assistant, Reports, System Health |
