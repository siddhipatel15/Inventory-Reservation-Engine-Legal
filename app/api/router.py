"""Top-level API v1 router aggregating all V2.0 and V3.0 domain routers."""

from fastapi import APIRouter

from app.api.v1 import (
    analytics,
    approvals,
    assistant,
    audit_logs,
    auth,
    barcodes,
    categories,
    events,
    forecasting,
    health,
    inventory,
    notifications,
    orders,
    products,
    purchase_orders,
    reconciliation,
    reports,
    reservations,
    suppliers,
    system,
    transfers,
    users,
    v4_enterprise,
    v4_intelligence,
    v4_security_ops,
    waitlist,
    warehouses,
    ws,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(warehouses.router)
api_router.include_router(categories.router)
api_router.include_router(suppliers.router)
api_router.include_router(products.router)
api_router.include_router(inventory.router)
api_router.include_router(orders.router)
api_router.include_router(reservations.router)
api_router.include_router(waitlist.router)
api_router.include_router(transfers.router)
api_router.include_router(purchase_orders.router)
api_router.include_router(approvals.router)
api_router.include_router(reconciliation.router)
api_router.include_router(forecasting.router)
api_router.include_router(assistant.router)
api_router.include_router(barcodes.router)
api_router.include_router(reports.router)
api_router.include_router(analytics.router)
api_router.include_router(notifications.router)
api_router.include_router(audit_logs.router)
api_router.include_router(events.router)
api_router.include_router(ws.router)
api_router.include_router(v4_enterprise.router)
api_router.include_router(v4_intelligence.router)
api_router.include_router(v4_security_ops.router)
api_router.include_router(system.router)
api_router.include_router(health.router, include_in_schema=False)
