# Backup & Recovery Guide

## Automated PostgreSQL Backup
```bash
./scripts/backup_database.sh
```
Produces a custom-format compressed dump (`backups/inventory_db_<UTC_TIMESTAMP>.dump`).

## Isolated Restore Verification
Always verify restores on an isolated database before trusting backups:
```bash
./scripts/restore_database.sh backups/inventory_db_<UTC_TIMESTAMP>.dump
docker compose exec api-1 python scripts/reconcile_inventory.py
```

## Recovery Expectations
- **PostgreSQL:** Persistent volume `postgres_data`; enable WAL archiving / PITR in production cloud environments.
- **Redis:** AOF persistence enabled (`--appendonly yes`); Redis holds ephemeral cache/rate-limit/broker state only, never authoritative stock balances.
