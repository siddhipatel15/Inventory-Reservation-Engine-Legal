# V4.0 Risk Register

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Concurrent PO approvals exceeding budget | Medium | High | `SELECT ... FOR UPDATE` on `budgets` row + atomic commitment check |
| Webhook SSRF targeting internal/metadata IPs | Medium | Critical | Strict HTTPS check + DNS resolution + block private/loopback/link-local/metadata IPs |
| Infinite recursive workflow loops | Medium | High | DFS cycle detection on publish + `max_execution_depth` runtime guard |
| Tampering of audit logs by privileged attacker | Low | Critical | Partitioned SHA-256 hash chain + externally stored periodic checkpoints (explicitly documented as tamper-*evident*, not tamper-*proof*) |
| TOTP secret exposure or replay | Low | High | Encrypted secrets at rest, never logged, last-accepted-window replay guard, rate limiting |
| Offline mode overwriting live stock | Medium | High | No last-write-wins; offline reservations are provisional drafts revalidated against locked PG rows on sync |
| Simulation leaking into production stock | Low | Critical | Pure in-memory/isolated snapshot tables; zero production writes or outbound webhooks |
| Missing test runtime in sandbox | High | Medium | Pure-Python logic verified directly in Python 3.14.11; full PG/Docker/Scan/Locust suites run in CI |
