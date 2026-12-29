# V4.0 Capacity Estimate (Planning Baseline)

*Note: These are analytical planning estimates for a mid-size corporate law firm, NOT measured benchmark results.*

| Dimension | Planning Assumption | Mitigation |
| --- | --- | --- |
| Branches / Warehouses | 3–15 branches, 5–25 warehouses | Scoped warehouse indexes & deterministic lock ordering |
| Concurrent Users | 50–300 active staff | Stateless FastAPI replicas + Nginx + Redis rate limits |
| Peak Reservation Writes | 10–50 req/sec on hot supplies | Short `FOR UPDATE` transactions + bounded retries |
| Offline Sync Batch | Up to 100 drafts/push | `client_op_id` dedup + optimistic version check |
| Simulations | `SIMULATION_MAX_CONCURRENT_JOBS=2` | Bounded execution (`<= 365` days), isolated DB records |
| Backup Retention | `BACKUP_RETENTION_DAYS=30` | Off-host encrypted `pg_dump` + checksum verification |
