# V4.0 System Architecture

V4.0 preserves the **modular monolith** architecture with stateless FastAPI instances, PostgreSQL 16 (single authoritative store), Redis 7, Celery workers/Beat, transactional outbox relay, and React PWA frontend.

- **Core Layer:** Inventory, multi-warehouse, reservations, waitlist, transfers, procurement, approvals, reconciliation.
- **Enterprise Layer:** Departmental budgets (`Decimal` + `FOR UPDATE`), serialized assets, return management with damage quarantine.
- **Intelligence Layer (`app/ai/`):** Anomaly detection (Z-score/IQR), stockout risk estimation, deterministic warehouse allocation, supplier risk scoring (explicitly separating missing data from poor performance).
- **Simulation Layer (`app/simulation/`):** Isolated digital twin snapshots & reproducible what-if scenario engine (`random.Random(seed)`).
- **Automation Layer (`app/automation/`):** Declarative allowlisted triggers/conditions/actions with DFS cycle detection, version immutability, max depth, and zero arbitrary code execution.
- **Integration & Offline Layer:** Scoped SHA-256 hashed API keys, HMAC-SHA256 timestamped webhooks with SSRF IP validation, offline draft queue revalidated server-side with optimistic versioning.
- **Security & Resilience Layer:** RFC 6238 TOTP MFA (encrypted secrets, replay guard, single-use hashed recovery codes), session management, partitioned SHA-256 tamper-evident audit hash chain, and `CLOSED`/`OPEN`/`HALF_OPEN` circuit breakers.

Diagrams are located under [`docs/diagrams/`](diagrams/).
