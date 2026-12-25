# Rollback Plan

## Triggers
- Sustained HTTP 5xx rate > 5%
- `/ready` failing across API instances
- `ire_reconciliation_discrepancies_count > 0`
- Critical security regression

## Procedure
1. Retain the previous approved immutable image tag.
2. Execute:
   ```bash
   ./scripts/rollback.sh <previous-image-tag>
   ```
3. Verify `/health` and `/ready` return HTTP `200`.
4. Run `docker compose exec api-1 python scripts/reconcile_inventory.py`.
5. **Database safety:** Do **not** automatically run `alembic downgrade` against production data if it drops columns/tables containing live inventory or audit records. Because `0002_upgrade_platform_schema` is backward-compatible, application rollback can normally run safely against the upgraded schema.
