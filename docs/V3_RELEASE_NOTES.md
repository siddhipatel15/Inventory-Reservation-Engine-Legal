# V3.0 Release Notes — Enterprise Intelligent Inventory Platform

**Branch:** `feature/v3-enterprise-platform` (based on `f7af30e` / `origin/main`)  
**Migration:** `0003_v3_enterprise_schema.py` (non-destructive; creates default `HQ` branch & `WH-MAIN` warehouse and backfills `inventory` → `warehouse_inventory`).

## Highlights
- Multi-branch & multi-warehouse inventory accounting (`available = on_hand - reserved - damaged`, separate `in_transit`).
- Inter-warehouse stock transfers with deterministic row locking, approval/SoD check, dispatch, and idempotent receipt.
- Enhanced suppliers (`contact_person`, `tax_registration`, `payment_terms`, `avg_lead_time_days`, `supplier_products`).
- Purchase orders with exact `Decimal` totals, approval gate, retry-safe partial/damaged goods receipts, and PDF export.
- Intelligent reservation waitlist with priority + aging score, expiring offers, and atomic worker allocation.
- 9-role RBAC + separation of duties (`SUPER_ADMIN`, `ADMIN`, `BRANCH_MANAGER`, `WAREHOUSE_MANAGER`, `PROCUREMENT_MANAGER`, `INVENTORY_MANAGER`, `INVENTORY_STAFF`, `AUDITOR`, `STAFF`).
- Physical stock count reconciliation sessions with approved compensating ledger movements.
- Upgraded outbox relay with schema versioning, correlation IDs, lease recovery, `processed_events` dedup, `dead_letter_events`, and authorized replay.
- Authenticated WebSocket notification stream (`/api/v1/ws/notifications`) alongside SSE (`/api/v1/events`).
- Local statistical demand forecasting (7/30/60/90d + chronological MAE/RMSE/WAPE backtesting), smart reorder point recommendations, and provider-abstracted Gemini AI read-only assistant with prompt-injection guardrails.
- Code 128 barcode SVG, QR code PNG, printable PDF labels, and multi-format CSV/Excel/PDF report exports (formula-injection protected).
- 12 new multilingual React V3 pages (`en`, `hi`, `gu` parity verified).

## Compatibility Notes
- Existing V1/V2 endpoints, `inventory` table, `ACTIVE` reservation status, and `ADMIN`/`INVENTORY_MANAGER`/`STAFF` roles remain intact.
- Do **not** push or deploy automatically without explicit review; run `alembic upgrade head`, Pytest, Vitest/Playwright, security scans, and Locust in Docker/CI first.
