# Concurrency Control & Reservation Algorithms

## 1. Comparison of Concurrency Strategies

| Strategy | Overselling Prevention | High-Contention Behavior | Deadlock Risk | Verdict |
|---|---|---|---|---|
| **Pessimistic row-level locking (`SELECT ... FOR UPDATE`)** | Strong — serialized inside PostgreSQL | Predictable queue, zero retry storm | Controlled via deterministic lock ordering | **Primary strategy** |
| Optimistic versioning (`version` column) | Strong with atomic `WHERE version = :v` | High abort/retry storms under burst contention | None on single row | Retained `version` column for metadata/diagnostics & secondary auditing |
| Atomic conditional `UPDATE` | Strong for single-row balance checks | Fast, minimal lock duration | Minimal | Used for conditional state claims / outbox `SKIP LOCKED` |
| Redis distributed lock | **Weak** (GC pauses, failover split-brain) | Fast but unsafe as sole truth | Lease expiry bugs | **Prohibited** for inventory correctness |

## 2. Deterministic Lock Ordering

To eliminate lock-inversion deadlocks across API instances, bulk reservations, confirmations, cancellations, extensions, and background expiry workers:

```text
1. Inventory rows sorted by ascending UUID (id ASC)   [SELECT ... FOR UPDATE]
2. Order row                                           [SELECT ... FOR UPDATE]
3. Reservation row(s) sorted by ascending UUID         [SELECT ... FOR UPDATE]
```

Operations starting from `reservation_id` perform a non-locking read of immutable `(inventory_id, order_id)` first, then acquire locks strictly in canonical order and re-read under lock with `populate_existing=True`.

## 3. PostgreSQL Timeouts & Bounded Retries

Every database session enforces (on PostgreSQL):
- `SET LOCAL lock_timeout = '5s'` (configurable via `DB_LOCK_TIMEOUT_MS`)
- `SET LOCAL statement_timeout = '15s'` (configurable via `DB_STATEMENT_TIMEOUT_MS`)

If PostgreSQL raises `40P01` (deadlock detected) or `40001` (serialization failure), the **entire transaction** is rolled back and retried up to `MAX_LOCK_RETRIES` times with exponential backoff and random jitter.

## 4. Mutual Exclusion Between Confirmation, Cancellation, Extension, and Expiration

All four operations lock the exact same `Inventory -> Order -> Reservation` rows:
- Whichever acquires the lock first sees `status = 'ACTIVE'` and commits its terminal transition (or extends `expires_at` if unexpired and within cap).
- The second acquires the lock after commit, observes the updated row via `populate_existing=True`, and either rejects with `409` or becomes a safe idempotent no-op.
- **Zero double-deduction. Zero double-release.**

## 5. Bulk Atomic & Partial Reservations

- **Duplicate product IDs** in a single bulk request are consistently **rejected** (or aggregated if explicitly enabled; default: reject duplicate IDs in payload with `422` for clarity and zero ambiguity).
- All product inventory rows are locked in ascending UUID order in **one** transaction.
- **All-or-nothing (default):** if any item lacks sufficient stock, the entire transaction rolls back — zero partial commits.
- **Partial reservation (optional, `PARTIAL_RESERVATIONS_ENABLED=true` AND request `allow_partial=true`):** reserves `min(requested, available)` and explicitly returns `requested_quantity`, `reserved_quantity`, and `unfulfilled_quantity` for each item. Never silently short-fills.

## 6. Expiry Worker Concurrency Safety

- Candidate query fetches up to `EXPIRY_BATCH_SIZE` IDs where `status = 'ACTIVE' AND expires_at <= now()` without locking.
- Multiple concurrent workers may select overlapping IDs safely because each candidate is processed inside its own transaction with canonical locking and re-verification (`status == 'ACTIVE' AND expires_at <= now()`).
- Expected maximum delay before idle expired stock is reclaimed: **`<= EXPIRY_SCAN_INTERVAL_SECONDS` (default 30s)** plus batch execution time. Logical expiry is enforced **immediately** on any confirm/cancel/extend call.
