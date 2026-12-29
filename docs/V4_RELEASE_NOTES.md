# V4.0 Release Notes — Enterprise Inventory Intelligence, Automation & Resilience

## Highlights
- **Enterprise Schema & Migration:** Additive Alembic migration `0004_v4_intelligence_platform.py` and 22 ORM entities (`app/models/v4_enterprise.py`).
- **Departmental Budgets:** `Decimal` precision + `SELECT ... FOR UPDATE` overspend prevention (`app/services/budget_service.py`, `/api/v1/budgets`).
- **Serialized Asset Lifecycle & Returns:** Strict state machines separating serialized assets from consumable stock, plus return inspection quarantining damaged items separately from available stock.
- **Intelligence Layer (Advisory Only):** Z-score/IQR anomaly detection, heuristic stockout risk (`is_calibrated_probability=False`), safety-stock-protecting warehouse allocation, and supplier risk with insufficient-data guard (`< 3` orders).
- **Isolated What-If Simulator:** Reproducible seeded virtual simulation (`app/simulation/engine.py`) with strict isolation from live PostgreSQL stock.
- **Declarative Workflow Automation:** Allowlisted triggers/operators/actions + DFS cycle detection (`app/automation/engine.py`) with zero arbitrary code/SQL execution.
- **Offline-First Sync:** Per-user IndexedDB draft queue (`frontend/src/offline/queue.ts`) + server revalidation and optimistic version conflict handling (`app/services/sync_service.py`).
- **Security & Resilience:** Scoped API keys (SHA-256 hashed, shown once), HMAC-SHA256 signed SSRF-safe webhooks, RFC 6238 TOTP MFA with replay guard and recovery codes, tamper-evident SHA-256 audit hash chaining, user session tracking, backup records, and circuit breakers.
- **Multilingual UI:** New V4 React pages (`EnterpriseV4.tsx`, `IntelligenceV4.tsx`) and full `en`/`hi`/`gu` localization parity.

## Verification Summary (Real Results)
- `AST_PARSE_TOTAL=164 ERRORS=0` (Python 3.14.11).
- `LOCALE_PARITY_OK backend: 160 keys across ['en', 'gu', 'hi']`.
- `LOCALE_PARITY_OK frontend: 251 keys across ['en', 'gu', 'hi']`.
- `V4_VERIFICATION_COMPLETE checks_passed=10/10` (pure-Python engines executed).
- **Blocked in sandbox:** PostgreSQL/Redis/Docker, Node/npm/Playwright, security scanners, Locust.
