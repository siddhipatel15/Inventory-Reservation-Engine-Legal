# Multi-Warehouse Stock Transfer Sequence

```mermaid
sequenceDiagram
    actor Req as Requester
    actor Mgr as Approver
    participant API as FastAPI
    participant DB as PostgreSQL

    Req->>API: POST /api/v1/transfers (DRAFT)
    Req->>API: POST /api/v1/transfers/{id}/submit (PENDING_APPROVAL)
    Mgr->>API: POST /api/v1/transfers/{id}/approve (SoD check)
    API->>DB: Lock source warehouse_inventory rows (sorted UUIDs)
    API->>DB: Reserve transfer qty at source; status=APPROVED
    API->>DB: POST /api/v1/transfers/{id}/dispatch
    API->>DB: Move reserved -> source on_hand-, dest in_transit+; status=IN_TRANSIT
    API->>DB: POST /api/v1/transfers/{id}/receive
    API->>DB: Confirm receipt: in_transit-, dest on_hand+; log movements; status=RECEIVED/COMPLETED
```
