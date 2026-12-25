# Entity Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ ORDERS : creates
    USERS ||--o{ RESERVATIONS : creates
    USERS ||--o{ INVENTORY_TRANSACTIONS : performs
    USERS ||--o{ IDEMPOTENCY_RECORDS : owns
    USERS ||--o{ AUDIT_LOGS : triggers
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ REFRESH_TOKENS : holds

    CATEGORIES ||--o{ INVENTORY : classifies
    SUPPLIERS ||--o{ INVENTORY : supplies

    INVENTORY ||--o{ ORDER_ITEMS : referenced_by
    INVENTORY ||--o{ RESERVATIONS : allocated_by
    INVENTORY ||--o{ INVENTORY_TRANSACTIONS : logged_for

    ORDERS ||--o{ ORDER_ITEMS : contains
    ORDERS ||--o{ RESERVATIONS : reserves
    ORDERS ||--o{ INVENTORY_TRANSACTIONS : related_to

    RESERVATIONS ||--o{ INVENTORY_TRANSACTIONS : recorded_in

    USERS {
        uuid id PK
        varchar full_name
        varchar email UK
        varchar password_hash
        varchar role
        varchar preferred_language
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }
    CATEGORIES {
        uuid id PK
        varchar name UK
        text description
    }
    SUPPLIERS {
        uuid id PK
        varchar name UK
        varchar email
        varchar phone
        text address
        boolean is_active
    }
    INVENTORY {
        uuid id PK
        varchar sku UK
        varchar name
        varchar category
        uuid category_id FK
        uuid supplier_id FK
        varchar unit
        numeric unit_price
        integer total_stock
        integer reserved_stock
        integer low_stock_threshold
        integer version
        boolean is_active
    }
    ORDERS {
        uuid id PK
        varchar order_reference UK
        varchar employee_reference
        uuid created_by FK
        varchar department
        varchar status
        text notes
    }
    ORDER_ITEMS {
        uuid id PK
        uuid order_id FK
        uuid product_id FK
        integer requested_quantity
        numeric unit_price
    }
    RESERVATIONS {
        uuid id PK
        varchar reservation_reference UK
        uuid order_id FK
        uuid inventory_id FK
        integer requested_quantity
        integer quantity
        varchar status
        varchar idempotency_key
        varchar request_hash
        integer extension_count
        timestamptz expires_at
        uuid created_by FK
    }
    INVENTORY_TRANSACTIONS {
        uuid id PK
        uuid product_id FK
        uuid reservation_id FK
        uuid order_id FK
        varchar transaction_type
        integer quantity
        integer total_quantity_before
        integer total_quantity_after
        integer reserved_quantity_before
        integer reserved_quantity_after
        uuid performed_by FK
        text reason
    }
    IDEMPOTENCY_RECORDS {
        uuid id PK
        uuid user_id FK
        varchar operation
        varchar idempotency_key
        varchar request_hash
        integer response_status
        json response_body
        uuid resource_id
        timestamptz expires_at
    }
    AUDIT_LOGS {
        uuid id PK
        uuid actor_id FK
        varchar action
        varchar resource_type
        varchar resource_id
        varchar outcome
        varchar request_id
        json sanitized_metadata
        timestamptz created_at
    }
    NOTIFICATIONS {
        uuid id PK
        uuid user_id FK
        varchar notification_type
        varchar message_key
        json message_parameters
        boolean is_read
    }
    OUTBOX_EVENTS {
        uuid id PK
        varchar event_type
        varchar aggregate_type
        varchar aggregate_id
        json payload
        timestamptz published_at
        integer retry_count
        timestamptz next_attempt_at
    }
    REFRESH_TOKENS {
        uuid id PK
        uuid user_id FK
        varchar token_hash UK
        timestamptz expires_at
        timestamptz revoked_at
    }
```
