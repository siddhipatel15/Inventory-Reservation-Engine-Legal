# Transactional Outbox & Real-Time Delivery Workflow

```mermaid
flowchart LR
    API[FastAPI / Worker] -->|Single PG TX| DB[(PostgreSQL)]
    DB -. commits both .-> BIZ[Business Tables]
    DB -. commits both .-> OB[outbox_events]
    PUB[Outbox Worker] -->|"SELECT FOR UPDATE SKIP LOCKED"| OB
    PUB -->|PUBLISH event JSON| REDIS[(Redis Pub/Sub)]
    REDIS --> SSE["FastAPI /api/v1/events (SSE)"]
    SSE -->|Live event hint| UI[React Dashboard]
    UI -. refetch on event/reconnect .-> API
```
