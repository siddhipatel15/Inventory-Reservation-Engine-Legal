# Performance Report

## 1. Execution Status

**No fabricated benchmark numbers are included.** Docker, PostgreSQL, Redis, and Locust are not installed in this sandbox environment, so live load tests could **not** be executed here.

## 2. Planning Assumptions (Not Measured Results)

- Expected concurrent users: ~100
- Typical request rate: ~20 req/s (burst target ~200 req/s)
- Planned DB connection budget: 60 max across `api-1`, `api-2`, `celery-worker`, `outbox-worker`, and `migrate` (headroom under PostgreSQL default 100).

## 3. Reproducible Benchmark Commands

```bash
# Start full stack
docker compose up --build -d
docker compose exec api-1 python scripts/seed_data.py

# Mixed workload (50 users, 60s)
export LOAD_TEST_EMAIL="staff@firm.example.test"
export LOAD_TEST_PASSWORD="<your-password>"
locust -f load_tests/locustfile.py --host http://localhost:8080 --headless -u 50 -r 10 -t 60s --csv reports/performance/mixed

# Hot-SKU burst contention test
export LOAD_TEST_HOT_SKU_ID="<product-uuid>"
locust -f load_tests/burst_test.py --host http://localhost:8080 --headless -u 50 -r 50 -t 30s --csv reports/performance/burst

# Mandatory post-test invariant check
docker compose exec api-1 python scripts/reconcile_inventory.py
```

## 4. Key Optimizations Added in v2.0

1. Partial composite index `ix_reservations_active_expires_at` (`WHERE status = 'ACTIVE'`).
2. Partial index `ix_outbox_unpublished` (`WHERE published_at IS NULL`).
3. `FOR UPDATE SKIP LOCKED` outbox batch polling.
4. Redis read-through caching for categories & analytics overview (stock approvals always remain PostgreSQL-backed).
5. Dual stateless API instances (`api-1`, `api-2`) behind Nginx `least_conn` load balancing.
6. Explicit PostgreSQL `lock_timeout` (5s) and `statement_timeout` (15s).
