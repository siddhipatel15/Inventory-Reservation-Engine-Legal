# Reservation Expiry Workflow

```mermaid
flowchart TD
    BEAT[Celery Beat every 30s] --> REDIS[(Redis Broker)]
    REDIS --> WORKER[Celery Worker]
    WORKER --> SCAN["SELECT id FROM reservations WHERE status='ACTIVE' AND expires_at <= now() LIMIT batch_size"]
    SCAN --> LOOP{For each candidate ID}
    LOOP --> SESS[Open fresh SQLAlchemy Session]
    SESS --> LOCK["Lock Inventory -> Order -> Reservation"]
    LOCK --> CHECK{"Still ACTIVE and expires_at <= now()?"}
    CHECK -- No --> RB[Rollback / No-op]
    CHECK -- Yes --> REL["reserved_stock -= qty; status=EXPIRED; ledger + audit + outbox + notify"]
    REL --> COMMIT[Commit transaction]
    COMMIT --> LOOP
    RB --> LOOP
```
