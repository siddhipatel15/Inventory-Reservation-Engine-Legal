# Engineering Retrospective (V1.0 → V4.0)

## What Went Well
- Preserved original internship concurrency invariants (`SELECT ... FOR UPDATE`, deterministic locking, automatic expiry, parallel oversell tests) across three major upgrades.
- Kept PostgreSQL as the sole authoritative source of truth for inventory, reservations, budgets, idempotency, outbox events, and audit integrity checkpoints.
- Maintained exact `en`/`hi`/`gu` localization parity on both backend (160 keys) and frontend (251 keys) with zero empty strings.
- Pure-Python statistical/security modules allowed real runtime verification directly in the sandbox without fabricating DB/Docker results.

## Key Engineering Decisions
- Chose a modular monolith over microservices to match the mid-size corporate law firm scope.
- Chose declarative allowlisted workflows with DFS cycle detection instead of arbitrary script evaluation.
- Labeled stockout risk scores explicitly as heuristic (`is_calibrated_probability=False`) and audit hash chaining as tamper-*evident* (not tamper-*proof*).
- Scoped offline queues per user ID with optimistic version conflict reporting rather than blind last-write-wins overwrites.

## Remaining Environment-Gated Verification
- Live PostgreSQL migration `0004_v4_intelligence_platform` (`upgrade`/`downgrade`), concurrent lock/budget contention tests, and `pg_dump`/restore drill.
- Frontend `npm run build` / Vitest / Playwright E2E checks.
- Security scans (`bandit`, `pip-audit`, `gitleaks`, `trivy`, OWASP ZAP) and Locust load tests.
