"""ORM model exports ensuring Alembic discovers all V2.0 and V3.0 mapped tables."""

from app.models.audit_log import AuditLog
from app.models.base import Base
from app.models.category import Category
from app.models.enterprise import (
    AiConversationMessage,
    ApprovalHistory,
    ApprovalRequest,
    ApprovalStep,
    Branch,
    DeadLetterEvent,
    DemandForecast,
    FeatureFlag,
    ForecastModelRun,
    GoodsReceipt,
    GoodsReceiptItem,
    InventoryMovement,
    NotificationPreference,
    ProcessedEvent,
    PurchaseOrder,
    PurchaseOrderItem,
    ReorderRecommendation,
    ReportJob,
    ReservationStateHistory,
    ReservationWaitlist,
    StockCountItem,
    StockCountSession,
    StockTransfer,
    StockTransferItem,
    SupplierProduct,
    TransferReceipt,
    Warehouse,
    WarehouseInventory,
    WarehouseUserAssignment,
)
from app.models.idempotency import IdempotencyRecord
from app.models.inventory import Inventory
from app.models.inventory_transaction import InventoryTransaction
from app.models.notification import Notification
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.outbox_event import OutboxEvent
from app.models.reservation import Reservation
from app.models.supplier import Supplier
from app.models.user import RefreshToken, User

__all__ = [
    "AiConversationMessage",
    "ApprovalHistory",
    "ApprovalRequest",
    "ApprovalStep",
    "AuditLog",
    "Base",
    "Branch",
    "Category",
    "DeadLetterEvent",
    "DemandForecast",
    "FeatureFlag",
    "ForecastModelRun",
    "GoodsReceipt",
    "GoodsReceiptItem",
    "IdempotencyRecord",
    "Inventory",
    "InventoryMovement",
    "InventoryTransaction",
    "Notification",
    "NotificationPreference",
    "Order",
    "OrderItem",
    "OutboxEvent",
    "ProcessedEvent",
    "PurchaseOrder",
    "PurchaseOrderItem",
    "RefreshToken",
    "ReorderRecommendation",
    "ReportJob",
    "Reservation",
    "ReservationStateHistory",
    "ReservationWaitlist",
    "StockCountItem",
    "StockCountSession",
    "StockTransfer",
    "StockTransferItem",
    "Supplier",
    "SupplierProduct",
    "TransferReceipt",
    "User",
    "Warehouse",
    "WarehouseInventory",
    "WarehouseUserAssignment",
]
