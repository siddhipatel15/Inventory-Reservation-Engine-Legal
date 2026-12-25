# Database Design — Inventory Reservation Engine (Legal)

## 1. Migration Strategy

Schema evolution is strictly managed via Alembic:

- `0001_initial_schema.py` — Baseline tables (`inventory`, `orders`, `reservations`).
- `0002_upgrade_platform_schema.py` — Backward-compatible extension adding new tables and nullable/defaulted columns on existing tables without dropping or resetting data.

### Data Preservation Rules

- No existing tables or columns are dropped.
- `inventory.category` (string) is preserved alongside optional `inventory.category_id` FK.
- `reservations.idempotency_key` and `reservations.request_hash` are preserved while adding actor+operation scoped `idempotency_records`.
- `reservations.status` retains `'ACTIVE'`, `'CONFIRMED'`, `'CANCELLED'`, `'EXPIRED'`.
- All monetary columns (`inventory.unit_price`, `order_items.unit_price`) use `NUMERIC(12, 2)` — never `FLOAT`.
- All timestamps use UTC `TIMESTAMPTZ`.

## 2. Tables Overview

| Table | Purpose | Key Constraints / Indexes |
|---|---|---|
| `users` | Auth accounts, roles (`ADMIN`, `INVENTORY_MANAGER`, `STAFF`), `preferred_language`, `is_active` | `UNIQUE(email)`, `CHECK(role IN ...)` |
| `categories` | Product categories | `UNIQUE(name)` |
| `suppliers` | Approved firm suppliers | `UNIQUE(name)`, `ix_suppliers_is_active` |
| `inventory` | Authoritative stock & product catalog | `UNIQUE(sku)`, `CHECK(total_stock >= 0)`, `CHECK(reserved_stock >= 0)`, `CHECK(reserved_stock <= total_stock)`, `CHECK(low_stock_threshold >= 0)`, `CHECK(unit_price IS NULL OR unit_price >= 0)` |
| `orders` | Employee orders (`created_by`, `department`, `notes`) | `UNIQUE(order_reference)`, `CHECK(status IN ...)` |
| `order_items` | Line items for single/multi-item orders | `FK(order_id)`, `FK(inventory_id)`, `CHECK(requested_quantity > 0)`, `UNIQUE(order_id, inventory_id)` |
| `reservations` | Temporary stock allocations with deadline expiry | `CHECK(quantity > 0)`, `CHECK(status IN ...)`, `CHECK(extension_count >= 0)`, partial index `ix_reservations_active_expires_at` (`WHERE status = 'ACTIVE'`) |
| `inventory_transactions` | Immutable stock movement ledger (before/after balances) | `CHECK(quantity > 0)`, `CHECK(transaction_type IN ...)`, `ix_inv_tx_product_created_at` |
| `idempotency_records` | Durable PostgreSQL idempotency store | `UNIQUE(user_id, operation, idempotency_key)`, `ix_idempotency_expires_at` |
| `audit_logs` | Append-only security & administrative audit trail | `ix_audit_logs_actor_created_at`, `ix_audit_logs_resource` |
| `notifications` | Localized notification keys & parameters per user | `ix_notifications_user_read_created_at` |
| `outbox_events` | Transactional outbox for reliable event publishing | Partial index `ix_outbox_unpublished` (`WHERE published_at IS NULL`) |
| `refresh_tokens` | Hashed refresh token tracking & revocation | `UNIQUE(token_hash)`, `ix_refresh_tokens_user_id` |

## 3. Derived Stock Formula

```sql
available_stock = total_stock - reserved_stock
```

Because `available_stock` is never stored independently, stale/divergent availability values are structurally impossible.

## 4. Index Strategy & Query Optimization

- **Expiry sweeps:** Partial composite index `CREATE INDEX ix_reservations_active_expires_at ON reservations (expires_at, id) WHERE status = 'ACTIVE'` keeps the index tiny even with millions of historical terminal reservations.
- **Outbox polling:** Partial index `CREATE INDEX ix_outbox_unpublished ON outbox_events (next_attempt_at, created_at) WHERE published_at IS NULL` ensures O(backlog) polling instead of full-table scans.
- **History & audit pagination:** Composite `(product_id, created_at DESC)` and `(actor_id, created_at DESC)` support indexed range/sort scans.
- **Low-stock queries:** Filtered directly on `is_active = TRUE AND (total_stock - reserved_stock) <= low_stock_threshold`.
- **N+1 prevention:** Repository queries use `selectinload` / explicit joins for order items, categories, suppliers, and product summaries.

Note: Run `EXPLAIN (ANALYZE, BUFFERS)` against a realistic PostgreSQL dataset after seeding to confirm planner choices (not executed in sandbox because PostgreSQL is not installed here).
