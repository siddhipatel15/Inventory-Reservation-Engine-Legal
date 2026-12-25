# Deployment & Monitoring Architecture

```mermaid
flowchart TD
    INET[HTTPS / HTTP Client] --> NGINX[Nginx Reverse Proxy]
    NGINX --> FE[React Static Container]
    NGINX --> API1[api-1 :8000]
    NGINX --> API2[api-2 :8000]

    subgraph internal_net["Internal Docker Network (no public DB/Redis ports)"]
        API1 --> PG[(postgres:16-alpine)]
        API2 --> PG
        API1 --> REDIS[(redis:7-alpine)]
        API2 --> REDIS
        MIG[migrate: alembic upgrade head] --> PG
        BEAT[celery-beat] --> REDIS
        CW[celery-worker] --> REDIS
        CW --> PG
        OW[outbox-worker] --> PG
        OW --> REDIS
    end

    PROM[Prometheus] --> API1
    PROM --> API2
    PROM --> CW
    GRAF[Grafana] --> PROM
```
