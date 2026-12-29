# V4.0 Baseline Assessment — Inventory Reservation Engine (Legal)

> **Baseline Commit SHA:** `da0863f85b54c5121241f7831f44aae51dff0757` (`origin/main` & `feature/v3-enterprise-platform`)  
> **V4.0 Branch:** `feature/v4-intelligence-platform`  
> **Local Uncommitted Changes Preserved:** `.gitignore` edit left untouched

## 1. Existing V3.0 Implementation Summary

- **Database:** PostgreSQL 16 + Alembic migrations `0001_initial_schema`, `0002_upgrade_platform_schema`, `0003_v3_enterprise_schema` (42 ORM tables across core, multi-warehouse, procurement, transfers, waitlist, approvals, reconciliation, AI forecasting/reorder, outbox/DLQ, reports, feature flags).
- **Backend:** FastAPI modular monolith (`app/`), SQLAlchemy 2.x sync `Session` (`READ COMMITTED`), `SELECT ... FOR UPDATE` with deterministic UUID lock ordering, Argon2id, PyJWT, rotating HttpOnly refresh cookies + CSRF, 9-role RBAC + separation of duties, Redis atomic Lua rate limiting, SSE + WebSocket notifications, Gemini provider-abstracted read-only assistant, Code 128/QR/PDF/Excel/CSV reporting.
- **Frontend:** React 18 + TypeScript + Vite + Tailwind + TanStack Query + Recharts + i18next (26 pages total across V2+V3, `en`/`hi`/`gu` — 212 keys each).
- **Verification State (Honest Baseline):**
  - Sandbox has Python `3.14.11` stdlib + pip only (no Docker, Node.js, PostgreSQL, Redis, Pytest, Locust, or security scanners installed).
  - V3.0 static verification passed: 140 Python files AST-parsed cleanly; 123 backend & 212 frontend `en`/`hi`/`gu` keys exact parity; pure-Python AI forecasting 28d synthetic test (`MAE=0.8333`, `RMSE=0.9955`, `WAPE=7.2464%`) & reorder test executed cleanly.
  - Preserved V1.0 live baseline (`reports/baseline/`): 75 passed, 0 failed, 87.76% coverage (`2026-12-22`).
  - Live PostgreSQL, Docker, npm build, Playwright, Locust, and security scans remain **BLOCKED** inside this sandbox and run via GitHub Actions CI or a local Docker environment.

## 2. V3.0 → V4.0 Gap Analysis

| Domain | V3.0 Status | V4.0 Requirement |
|---|---|---|
| Budgets & Cost Centers | Missing | Departmental budgets (`Decimal`), PO commitments vs. expenditure, `FOR UPDATE` overspend prevention |
| Asset Lifecycle | Missing | Serialized assets (`REGISTERED -> AVAILABLE -> ASSIGNED -> UNDER_MAINTENANCE -> RETIRED -> DISPOSED`), separate from consumable stock |
| Return Management | Missing | Return lifecycle (`REQUESTED -> UNDER_REVIEW -> APPROVED -> RECEIVED -> INSPECTED -> COMPLETED`), quarantine damaged items |
| Anomaly Detection | Missing | Statistical (Z-score, IQR, rolling) + optional IsolationForest, review lifecycle, explainable scores |
| Stockout Risk Intelligence | Missing | Risk levels (`LOW`/`MEDIUM`/`HIGH`/`CRITICAL`), heuristic vs calibrated distinction, advisory actions |
| Warehouse Allocation | Missing | Deterministic cost/delay/safety-stock optimizer + optional OR-Tools proposal |
| Digital Twin & What-If Sim | Missing | Immutable snapshot-isolated reproducible simulation engine (zero live mutation) |
| Supplier Risk Intelligence | Missing | Weighted statistical risk scoring clearly separating insufficient data from poor performance |
| Workflow Automation | Missing | Declarative allowlisted triggers/conditions/actions, cycle detection, versioning, durable execution, DLQ |
| Offline-First Sync | Missing | IndexedDB/Dexie-ready operation queue, backend version/permission/idempotency revalidation, conflict reporting |
| API Keys & Webhooks | Missing | Scoped SHA-256 hashed API keys (shown once), HMAC-SHA256 timestamped webhooks, SSRF URL/IP guard |
| Custom & Scheduled Reports | Partial | Allowlisted query builder templates, schedules, AI executive summary adapter |
| MFA & Session Management | Missing | TOTP (`pyotp`/RFC 6238), encrypted secret, single-use hashed recovery codes, replay protection, active sessions |
| Tamper-Evident Audit Chain | Partial | Canonical SHA-256 partitioned hash chain + checkpoint verification & tamper detection |
| Circuit Breakers & Recovery | Partial | `CLOSED`/`OPEN`/`HALF_OPEN` circuit breaker, backup/recovery exercise records & readiness API |
