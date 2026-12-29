# V3.0 Overall System Architecture

```mermaid
flowchart TD
    U[Enterprise Users / Auditors] --> N[Nginx Gateway]
    N --> FE[React V3 Dashboard]
    N --> A1[FastAPI Instance 1]
    N --> A2[FastAPI Instance 2]

    subgraph core["Modular Monolith Domains"]
        AUTH[Auth, RBAC, SoD & i18n]
        INV[Multi-Warehouse & Transfers]
        RES[Reservations & Waitlist]
        PROC[Suppliers, POs & GRN]
        AI[Forecasting, Reorder & Assistant]
    end

    A1 --> core
    A2 --> core
    core --> PG[(PostgreSQL 16 Authoritative Store)]
    PG --> OB[Transactional Outbox]
    OB --> RELAY[Event Relay / SKIP LOCKED]
    RELAY --> R[(Redis 7)]
    R --> CW[Celery Workers & Beat]
    CW --> PG
    R --> WS[SSE & WebSocket Notifications]
    WS --> FE

    AI -. optional read-only .-> GEM[Gemini API Provider]
    PROM[Prometheus / Grafana / OTel] --> A1
    PROM --> A2
```
