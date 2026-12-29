# Purchase Order Approval Workflow

```mermaid
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> PENDING_APPROVAL: submit
    DRAFT --> CANCELLED: cancel
    PENDING_APPROVAL --> APPROVED: approve (SoD enforced)
    PENDING_APPROVAL --> REJECTED: reject
    APPROVED --> ORDERED: mark ordered
    APPROVED --> CANCELLED: cancel
    ORDERED --> PARTIALLY_RECEIVED: partial goods receipt
    ORDERED --> RECEIVED: full goods receipt
    PARTIALLY_RECEIVED --> PARTIALLY_RECEIVED: additional receipt
    PARTIALLY_RECEIVED --> RECEIVED: final receipt
    RECEIVED --> CLOSED: close PO
```
