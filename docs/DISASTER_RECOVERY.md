# Disaster Recovery & Resilience Runbook (V4.0)

## Source of Truth
PostgreSQL is the sole authoritative store for inventory balances, reservations, budgets, assets, returns, outbox events, idempotency records, and audit integrity checkpoints.

## Backup Strategy
- Scheduled `pg_dump` (custom format `-Fc`) stored encrypted off-host with SHA-256 checksums recorded in `backup_records` via `/api/v1/system/recovery/backups`.
- Continuous WAL archiving recommended in production for point-in-time recovery (PITR).
- Retention controlled by `BACKUP_RETENTION_DAYS` (default `30`).

## Restore Verification Procedure
1. Restore latest dump into an isolated staging PostgreSQL instance.
2. Run `alembic current` and verify migration `0004_v4_intelligence_platform` is applied.
3. Run inventory reconciliation endpoint (`POST /api/v1/reconciliation/run`) and verify zero unexplained discrepancies.
4. Verify tamper-evident audit hash chain via `GET /api/v1/audit/integrity/verify`.
5. Record verification timestamp and `VERIFIED` status in `backup_records`.

## Honest Gap Note
Automated backup/restore drill execution against a live PostgreSQL instance has **not** been run in this sandbox (Docker/PostgreSQL not installed).
