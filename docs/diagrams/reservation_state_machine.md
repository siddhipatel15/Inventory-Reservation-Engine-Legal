# Reservation State Machine

```mermaid
stateDiagram-v2
    [*] --> ACTIVE: create reservation (DB status: ACTIVE / pending)
    ACTIVE --> ACTIVE: extend (unexpired & within caps)
    ACTIVE --> CONFIRMED: confirm (before expires_at)
    ACTIVE --> CANCELLED: cancel (before expires_at)
    ACTIVE --> EXPIRED: expire (at or after expires_at)
    CONFIRMED --> [*]
    CANCELLED --> [*]
    EXPIRED --> [*]
```
