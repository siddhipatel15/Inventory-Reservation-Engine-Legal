# V4.0 Requirements Matrix

| ID | Feature | Baseline | V4.0 Implementation | Affected Modules | Acceptance Criteria | Verification Status |
|---|---|---|---|---|---|---|
| V4-01 | Preserve V1–V3 Core | Existing | Kept intact | `app/services/*`, `app/i18n/*` | Backward compatible | PASS (AST 164 files) |
| V4-02 | Departmental Budgets | Missing | `Decimal` + `FOR UPDATE` overspend guard | `budget_service.py`, `v4_enterprise.py` | No concurrent overspend | PASS (AST/Decimal) / PG Pending |
| V4-03 | Asset Lifecycle | Missing | Separate serialized asset state machine | `asset_service.py`, `v4_enterprise.py` | Valid transitions only | PASS (AST/Static) / PG Pending |
| V4-04 | Return Management | Missing | Eligible-qty guard + quarantine damaged | `return_service.py`, `v4_enterprise.py` | No over-return / bad restock | PASS (AST/Static) / PG Pending |
| V4-05 | Anomaly Detection | Missing | Z-score + IQR + review lifecycle | `app/ai/anomaly_detection.py`, `v4_intelligence.py` | Explainable, advisory only | PASS (Executed) |
| V4-06 | Stockout Risk | Missing | Threshold risk + heuristic label | `app/ai/stockout_risk.py`, `v4_intelligence.py` | No fake probabilities | PASS (Executed) |
| V4-07 | Warehouse Allocation | Missing | Deterministic cost/delay optimizer | `app/ai/allocation.py`, `v4_intelligence.py` | Proposal only; never locks stale cache | PASS (Executed) |
| V4-08 | Supplier Risk | Missing | Weighted scoring + insufficient-data guard | `app/ai/supplier_risk.py`, `v4_intelligence.py` | Missing data != bad score | PASS (Executed) |
| V4-09 | Digital Twin & Simulation | Missing | Isolated reproducible scenario engine | `app/simulation/engine.py`, `v4_intelligence.py` | Zero live DB mutation | PASS (Executed) |
| V4-10 | Workflow Automation | Missing | Declarative allowlisted + cycle check | `app/automation/engine.py`, `v4_intelligence.py` | No eval/SQL; loop-safe | PASS (Executed) |
| V4-11 | Offline Sync | Missing | IndexedDB queue + server revalidation | `sync_service.py`, `frontend/src/offline/queue.ts`, `v4_enterprise.py` | No blind LWW; version check | PASS (AST/Static) / PG Pending |
| V4-12 | API Keys & Webhooks | Missing | Hashed keys + HMAC + SSRF guard | `app/integrations/security.py`, `v4_security_ops.py` | Blocks loopback/private/meta IPs | PASS (Executed) |
| V4-13 | MFA (TOTP) | Missing | RFC 6238 TOTP + replay guard + recovery | `app/security/mfa.py`, `v4_security_ops.py` | Encrypted secret, single-use codes | PASS (Executed; `plain-dev` fallback in stdlib sandbox) |
| V4-14 | Session Management | Missing | Active session list + revocation | `v4_security_ops.py` + `user_sessions` | Revokes compromised sessions | PASS (AST/Static) / PG Pending |
| V4-15 | Tamper-Evident Audit | Partial | Canonical SHA-256 hash chain + verify | `app/security/audit_integrity.py`, `v4_security_ops.py` | Detects tampering/gaps | PASS (Executed) |
| V4-16 | Circuit Breakers | Missing | `CLOSED`/`OPEN`/`HALF_OPEN` state machine | `app/resilience/circuit_breaker.py` | Protects external calls | PASS (Executed) |
| V4-17 | Custom/Scheduled Reports | Partial | Allowlisted template builder + schedules | `v4_security_ops.py` | Zero raw SQL | PASS (AST/Static) / PG Pending |
| V4-18 | `en`/`hi`/`gu` Localization | Existing | Extended backend & frontend catalogs | `app/i18n/locales/`, `frontend/src/locales/` | Exact key parity (160 BE / 251 FE) | PASS (Executed) |
| V4-19 | Live PG / Docker / Scans / Locust | Blocked | Configured in repo & CI | `tests/`, `.github/workflows/` | Real execution required | BLOCKED (Sandbox Tooling) |
