# Reservation Sequence Diagram

```mermaid
sequenceDiagram
    actor User
    participant API as FastAPI
    participant Idem as IdempotencyService
    participant Svc as ReservationService
    participant DB as PostgreSQL
    participant Outbox as OutboxWorker
    participant Redis as Redis Pub/Sub

    User->>API: POST /api/v1/reservations (Bearer JWT, Idempotency-Key)
    API->>Idem: Check (user_id, operation, key, request_hash)
    alt Already committed & same hash
        Idem-->>API: Original response (200 replay)
        API-->>User: 200 OK (replayed)
    else Already committed & different hash
        Idem-->>API: 409 IDEMPOTENCY_CONFLICT
        API-->>User: 409 Conflict
    else New request
        API->>Svc: create_reservation()
        Svc->>DB: BEGIN (READ COMMITTED)
        Svc->>DB: SELECT inventory FOR UPDATE (sorted UUIDs)
        Svc->>DB: SELECT order FOR UPDATE
        Svc->>DB: Check available = total - reserved
        alt Insufficient stock
            Svc->>DB: ROLLBACK
            API-->>User: 409 INSUFFICIENT_STOCK
        else Sufficient stock
            Svc->>DB: UPDATE inventory reserved_stock += qty
            Svc->>DB: INSERT reservation (ACTIVE, expires_at)
            Svc->>DB: INSERT inventory_transactions (RESERVED)
            Svc->>DB: INSERT audit_logs & outbox_events
            Svc->>DB: INSERT idempotency_records
            Svc->>DB: COMMIT
            API-->>User: 201 Created
        end
    end
    Outbox->>DB: SELECT outbox_events FOR UPDATE SKIP LOCKED
    Outbox->>Redis: PUBLISH inventory.events
    Outbox->>DB: UPDATE published_at = now()
```
