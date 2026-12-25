"""Top-level API v1 router aggregating all domain routers."""

from fastapi import APIRouter

from app.api.v1 import (
    analytics,
    audit_logs,
    auth,
    categories,
    events,
    health,
    inventory,
    notifications,
    orders,
    products,
    reservations,
    suppliers,
    users,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(categories.router)
api_router.include_router(suppliers.router)
api_router.include_router(products.router)
api_router.include_router(inventory.router)
api_router.include_router(orders.router)
api_router.include_router(reservations.router)
api_router.include_router(analytics.router)
api_router.include_router(notifications.router)
api_router.include_router(audit_logs.router)
api_router.include_router(events.router)
api_router.include_router(health.router, include_in_schema=False)
