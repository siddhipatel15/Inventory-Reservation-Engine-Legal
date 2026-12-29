# V3.0 Architecture — Inventory Reservation Engine (Legal)

V3.0 evolves the existing modular monolith into a multi-branch, multi-warehouse, event-driven, AI-assisted enterprise platform while keeping **PostgreSQL** as the single authoritative source of truth.

## Architectural Layers

- **API Gateway:** Nginx reverse proxy load-balancing stateless FastAPI instances (`api-1`, `api-2`), terminating TLS in production, proxying REST, SSE, and authenticated WebSockets.
- **Core & Security:** Argon2id, PyJWT, rotating HttpOnly refresh cookies + CSRF, 9-role RBAC (preserving V2 roles), branch/warehouse assignment scoping, separation-of-duties approval checks, Redis Lua rate limiter (fail-closed for auth/writes), OpenTelemetry optional hook, structured JSON logging with redaction.
- **Domain Modules:**
  - Inventory & Multi-Warehouse (`branches`, `warehouses`, `warehouse_inventory`, `inventory_movements`, `stock_count_sessions`)
  - Reservations & Intelligence (`reservations`, `reservation_state_history`, `reservation_waitlist`)
  - Procurement & Transfers (`suppliers`, `supplier_products`, `purchase_orders`, `goods_receipts`, `stock_transfers`, `transfer_receipts`)
  - Governance (`approval_requests`, `approval_steps`, `approval_history`, `audit_logs`, `feature_flags`)
- **AI & Automation Layer (`app/ai/`):**
  - Statistical forecasting (`historical_average`, `moving_average`, `exponential_smoothing`, `holt_winters`) with chronological backtesting (`MAE`, `RMSE`, `WAPE`)
  - Smart reorder point recommendation engine with explainable factors and draft PO conversion
  - Provider-abstracted Gemini AI assistant with strict read-only, permission-scoped backend tools and prompt-injection defenses
- **Event & Notification Layer:**
  - Transactional outbox (`outbox_events`) written atomically inside PostgreSQL transactions
  - Relay using `FOR UPDATE SKIP LOCKED`, processing leases, exponential backoff with jitter, consumer dedup (`processed_events`), dead-letter queue (`dead_letter_events`), and authorized replay
  - Real-time delivery via authenticated SSE (`/api/v1/events`) and WebSockets (`/api/v1/ws/notifications`) backed by Redis Pub/Sub
- **Reporting & Identification Layer (`app/reporting/`):**
  - Code 128 barcode & QR code generators + printable PDF labels
  - PDF (`reportlab`), Excel (`openpyxl`), and formula-safe CSV exports with `report_jobs`

## V3 Diagrams

See [`docs/diagrams/`](diagrams/):
- [`v3_system_architecture.md`](diagrams/v3_system_architecture.md)
- [`v3_stock_transfer_sequence.md`](diagrams/v3_stock_transfer_sequence.md)
- [`v3_po_approval_workflow.md`](diagrams/v3_po_approval_workflow.md)
- [`v3_ai_forecasting_pipeline.md`](diagrams/v3_ai_forecasting_pipeline.md)
- [`v3_ai_assistant_architecture.md`](diagrams/v3_ai_assistant_architecture.md)
