# V4.0 Upgrade Plan — Enterprise Intelligence, Automation & Resilience

Executed incrementally on branch `feature/v4-intelligence-platform` without breaking V1/V2/V3 APIs, database rows, roles, or localization.

## Phases
1. **Phase 0:** Baseline assessment, upgrade plan, requirements matrix, architecture, risk register, V4 Mermaid diagrams.
2. **Phase 1 — Foundation:** `0004_v4_intelligence_platform.py` + `app/models/v4_enterprise.py`, feature flags, `BudgetService`, `AssetService`, `ReturnService`.
3. **Phase 2 — Predictive Intelligence:** `anomaly_detection.py`, `stockout_risk.py`, `allocation.py`, `supplier_risk.py`.
4. **Phase 3 — Digital Twin & Simulation:** `app/simulation/engine.py` (strictly isolated, reproducible seeds).
5. **Phase 4 — Workflow Automation:** `app/automation/engine.py` (declarative, allowlisted, cycle-safe, versioned, idempotent).
6. **Phase 5 — Offline Sync & Enterprise Integrations:** `app/integrations/security.py` (SSRF guard, HMAC-SHA256, hashed API keys), `app/services/sync_service.py`.
7. **Phase 6 — Security & Resilience:** `app/security/mfa.py` (TOTP + replay guard + encrypted secret + recovery codes), `app/security/audit_integrity.py` (partitioned hash chain + verification), `app/resilience/circuit_breaker.py`.
8. **Phase 7 — APIs, Localization & Frontend:** V4 routers under `/api/v1`, exact `en`/`hi`/`gu` backend & frontend parity, V4 enterprise React pages & offline IndexedDB client helper.
9. **Phase 8 — Tests, Verification & Final Docs:** Executable pure-Python logic tests (run directly in Python 3.14.11!), PostgreSQL concurrency/integration specs, AST + locale verification, AI evaluation/limitations/monitoring, capacity estimate, disaster recovery, retrospective, release notes.

**Safety Constraints:** Never commit secrets, never push automatically, preserve `.gitignore` edit, never fabricate test/benchmark/scan/AI numbers.
