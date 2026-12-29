# V4.0 Core Architecture & State Diagrams

## Overall V4.0 Architecture
```mermaid
flowchart TD
    U[Enterprise Users] --> PWA[React PWA + IndexedDB Offline Queue]
    PWA --> GW[Nginx Gateway]
    GW --> API[Stateless FastAPI Instances]
    API --> CORE[Core: Inventory / Reservations / Transfers / POs]
    API --> ENT[Enterprise: Budgets / Assets / Returns]
    API --> INTEL[Intelligence: Anomaly / Stockout / Allocation / Supplier Risk]
    API --> SIM[Digital Twin & Scenario Simulator - Isolated]
    API --> AUTO[Declarative Workflow Engine]
    API --> SEC[MFA / Sessions / Audit Hash Chain / Circuit Breakers]
    CORE --> PG[(PostgreSQL 16)]
    ENT --> PG
    AUTO --> PG
    SEC --> PG
    PG --> OB[Transactional Outbox Relay]
    OB --> REDIS[(Redis 7 / Celery)]
    REDIS --> WH[SSRF-Safe Signed Webhooks]
```

## Asset Lifecycle State Machine
```mermaid
stateDiagram-v2
    [*] --> REGISTERED
    REGISTERED --> AVAILABLE
    AVAILABLE --> ASSIGNED
    ASSIGNED --> AVAILABLE
    ASSIGNED --> UNDER_MAINTENANCE
    AVAILABLE --> UNDER_MAINTENANCE
    UNDER_MAINTENANCE --> AVAILABLE
    AVAILABLE --> RETIRED
    UNDER_MAINTENANCE --> RETIRED
    RETIRED --> DISPOSED
```

## Return Management State Machine
```mermaid
stateDiagram-v2
    [*] --> REQUESTED
    REQUESTED --> UNDER_REVIEW
    REQUESTED --> CANCELLED
    UNDER_REVIEW --> APPROVED
    UNDER_REVIEW --> REJECTED
    APPROVED --> RECEIVED
    RECEIVED --> INSPECTED
    INSPECTED --> COMPLETED
```

## Offline Synchronization Sequence
```mermaid
sequenceDiagram
    actor User
    participant IDB as IndexedDB Queue
    participant API as FastAPI /sync
    participant DB as PostgreSQL

    User->>IDB: Save provisional draft (LOCAL_DRAFT)
    Note over IDB: Connectivity restored
    IDB->>API: POST /api/v1/sync/push (JWT + Idempotency-Key + base_version)
    API->>DB: Verify auth, RBAC, version & authoritative stock
    alt Version or stock conflict
        API-->>IDB: CONFLICT (actionable details; no LWW overwrite)
    else Valid
        API->>DB: Commit transaction + idempotency record
        API-->>IDB: SYNCED (authoritative server response)
    end
```

## Tamper-Evident Audit Hash Chain
```mermaid
flowchart LR
    E1["Event N-1 (hash_N-1)"] --> E2["Event N: SHA256(prev_hash + canonical_payload)"]
    E2 --> E3["Event N+1 (prev=hash_N)"]
    E3 --> CP["Periodic Signed Checkpoint (External Store)"]
```
