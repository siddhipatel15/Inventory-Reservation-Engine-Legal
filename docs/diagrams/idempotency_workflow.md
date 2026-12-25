# Durable Idempotency Workflow

```mermaid
flowchart TD
    REQ["Write request + Idempotency-Key"] --> HASH["Compute SHA-256 of canonical request payload"]
    HASH --> LOOKUP["Lookup (user_id, operation, idempotency_key) in PostgreSQL"]
    LOOKUP -- Not found --> EXEC["Execute business tx + INSERT idempotency_records atomically"]
    EXEC -- Unique conflict race --> REFETCH["Rollback & refetch committed winner"]
    REFETCH --> CMP
    EXEC -- Committed --> OK201[Return original status & body]
    LOOKUP -- Found --> CMP{"Stored request_hash == incoming hash?"}
    CMP -- No --> C409["409 IDEMPOTENCY_CONFLICT"]
    CMP -- Yes --> REPLAY["Return stored response_status & response_body (replay)"]
```
