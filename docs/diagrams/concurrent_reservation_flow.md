# Concurrent Reservation Flow

```mermaid
flowchart TD
    R1[Request 1: Reserve 7 of 10] --> TX1[BEGIN TX 1]
    R2[Request 2: Reserve 6 of 10] --> TX2[BEGIN TX 2]
    TX1 --> LOCK1["SELECT inventory FOR UPDATE (Row A)"]
    TX2 --> WAIT["Blocked waiting for Row A lock"]
    LOCK1 --> CHK1["available = 10 - 0 = 10 >= 7"]
    CHK1 --> UPD1["reserved_stock = 7; COMMIT"]
    UPD1 --> WAIT
    WAIT --> LOCK2["TX 2 acquires lock, re-reads row (populate_existing)"]
    LOCK2 --> CHK2["available = 10 - 7 = 3 < 6"]
    CHK2 --> RB2["ROLLBACK; 409 INSUFFICIENT_STOCK"]
```
