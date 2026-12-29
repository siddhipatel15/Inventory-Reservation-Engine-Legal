# V3.0 Upgrade Plan — Inventory Reservation Engine (Legal)

> **Approach:** Incremental modular-monolith upgrade on branch `feature/v3-enterprise-platform` preserving all V1/V2 APIs, tables, concurrency locks, localization catalogs, and existing tests.

## 1. Compatibility Strategy

- **Keep existing `inventory` table** as the authoritative product catalog & global aggregate/legacy V1-V2 API backing store so all existing `/api/v1/inventory`, `/api/v1/orders`, and `/api/v1/reservations` calls continue working identically.
- **Add `warehouse_inventory`** linked to `branches` and `warehouses` via Alembic migration `0003_v3_enterprise_schema.py`, which safely creates a default branch (`HQ`) and default warehouse (`WH-MAIN`) and backfills existing `inventory` balances into `warehouse_inventory` with **zero data loss**.
- **Preserve existing roles** (`ADMIN`, `INVENTORY_MANAGER`, `STAFF`) and add enterprise roles (`SUPER_ADMIN`, `BRANCH_MANAGER`, `WAREHOUSE_MANAGER`, `PROCUREMENT_MANAGER`, `INVENTORY_STAFF`, `AUDITOR`). Map `ADMIN` → full permissions alongside `SUPER_ADMIN` so existing tests and accounts continue working seamlessly.
- **Additive feature flags:** All major V3 modules are configurable via environment/config feature flags (`ENABLE_MULTI_WAREHOUSE`, `ENABLE_WAITLIST`, `ENABLE_PROCUREMENT`, `ENABLE_APPROVAL_WORKFLOWS`, `ENABLE_AI_FORECASTING`, `ENABLE_AI_ASSISTANT`, `ENABLE_BARCODE_SCANNING`, `ENABLE_REALTIME_NOTIFICATIONS`, `ENABLE_ADVANCED_REPORTING`). Flags never bypass authorization or concurrency locks.
- **Zero external AI hard dependency:** Core inventory and reservation APIs never fail if `GEMINI_API_KEY` is unset. Forecasting runs locally with pure-Python/statistical baselines (using NumPy/Statsmodels when installed and clean stdlib fallbacks when absent).

## 2. Implementation Phases

1. **Phase 0 — Assessment & Architecture Docs:** `V3_BASELINE_ASSESSMENT.md`, `V3_UPGRADE_PLAN.md`, `V3_REQUIREMENTS_MATRIX.md`, `V3_ARCHITECTURE.md`, and V3 Mermaid diagrams under `docs/diagrams/`.
2. **Phase 1 — Database Foundation & Multi-Warehouse:** New V3 ORM models, Alembic `0003_v3_enterprise_schema.py`, extended roles/permissions with warehouse-scoped checks, branches & warehouses API, warehouse inventory accounting (`available = on_hand - reserved - damaged`).
3. **Phase 2 — Procurement, Transfers & Reconciliation:** Enhanced suppliers + `supplier_products` pricing/performance, purchase orders + goods receipts (Decimal math, retry-safe receipt, PDF export), inter-warehouse stock transfers (deterministic locking, partial receipts), physical stock count sessions (`stock_count_sessions`).
4. **Phase 3 — Reservation Intelligence & Approvals:** Waitlist with priority + aging + expiring offers + atomic worker allocation, reservation state history, configurable single/multi-level approval engine with separation of duties.
5. **Phase 4 — Event Relay, DLQ & Notification Center:** Enhanced outbox relay with leases/dedup (`processed_events`)/dead-letter queue (`dead_letter_events`)/replay endpoint, authenticated WebSocket notification stream (`/api/v1/ws/notifications`), notification preferences.
6. **Phase 5 — AI Forecasting, Smart Reorder & Assistant:** Chronological forecasting pipeline (`historical_average`, `moving_average`, `exponential_smoothing`, `holt_winters`), backtesting metrics (`MAE`, `RMSE`, `WAPE`), smart reorder point engine + draft PO conversion, Gemini provider abstraction + strict read-only permission-scoped AI assistant with prompt-injection protections.
7. **Phase 6 — Barcode/QR & Advanced Reporting:** Code 128 & QR generation, printable PDF label endpoint, multi-format reports (PDF/Excel/formula-safe CSV) with `report_jobs` tracking and multilingual font fallback notes.
8. **Phase 7 — V3 Multilingual React Dashboard:** New pages for Warehouses, Transfers, Purchase Orders, Waitlist, Approvals, Reconciliation, Barcode/QR, AI Forecasting, Smart Reorder, AI Assistant, Reports, System Health + full `en`/`hi`/`gu` locale parity.
9. **Phase 8 — Tests, Benchmarks, DevOps & Final Verification:** Unit/integration/concurrency/security/AI/reliability Pytest suites, Playwright E2E spec, Locust multi-scenario benchmarks, OpenTelemetry hook, updated Docker/Nginx/Prometheus/Grafana/CI, static verification, complete V3 docs & release notes.
