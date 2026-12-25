# Five-Minute Demonstration Script

> **Note:** Prepared for the presenter to record. No video has been recorded or uploaded.

- **0:00–0:30 — Introduction:** Explain the corporate law firm inventory problem (overselling, race conditions, stale holds) and the v2.0 upgrade objectives.
- **0:30–1:15 — Dashboard & Localization:** Sign in to `http://localhost:8080`, tour Overview KPIs & Recharts visualizations, switch language `EN -> हिं -> गु`, toggle light/dark mode.
- **1:15–2:00 — Reservation Lifecycle:** Create a reservation, observe live stock decrement and countdown timer, confirm one reservation, cancel another, and show automatic expiry reclamation.
- **2:00–2:45 — Concurrency & Idempotency:** Show `tests/integration/test_concurrency.py` & `tests/concurrency/test_extended_concurrency.py` output (`SELECT ... FOR UPDATE`, deterministic sorted UUID lock ordering, zero overselling), demonstrate duplicate `Idempotency-Key` replay (`200`) and mismatch (`409`).
- **2:45–3:30 — Security & Audit:** Show unauthenticated `401`, staff role blocked (`403`) from `/audit-logs` and `/inventory/reconcile`, and inspect sanitized audit logs.
- **3:30–4:15 — Monitoring & Outbox:** Open Grafana (`127.0.0.1:3000`) & Prometheus (`127.0.0.1:9090`), show live request rate, conflicts, outbox backlog, and reconciliation status.
- **4:15–5:00 — Deployment & Wrap-Up:** Show `docker compose ps`, Swagger UI (`/docs`), `README.md`, architecture diagrams, and summarize engineering outcomes.
