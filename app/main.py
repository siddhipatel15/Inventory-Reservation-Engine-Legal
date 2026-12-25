"""FastAPI application factory and ASGI entrypoint."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.api.v1 import health
from app.core.config import get_settings
from app.core.error_handlers import register_exception_handlers
from app.core.logging import configure_logging
from app.i18n.translator import translator
from app.middleware.language import LanguageMiddleware
from app.middleware.request_id import RequestIDMiddleware
from app.middleware.security import (
    BodySizeLimitMiddleware,
    MetricsMiddleware,
    SecurityHeadersMiddleware,
)

OPENAPI_TAGS = [
    {"name": "Authentication", "description": "JWT authentication, refresh rotation, and profile."},
    {"name": "Administration", "description": "User management and append-only audit logs."},
    {"name": "Categories", "description": "Manage inventory categories."},
    {"name": "Suppliers", "description": "Manage approved legal office suppliers."},
    {"name": "Products", "description": "Manage product metadata and soft deactivation."},
    {"name": "Inventory", "description": "Manage stock levels, ledger history, and reconciliation."},
    {"name": "Orders", "description": "Create and track multi-item employee orders."},
    {
        "name": "Reservations",
        "description": (
            "Concurrency-safe single, bulk, optional partial, confirm, cancel, and extend workflows."
        ),
    },
    {"name": "Analytics", "description": "SQL aggregate metrics and safe CSV export."},
    {"name": "Notifications", "description": "Localized low-stock and lifecycle alerts."},
    {"name": "Events", "description": "Authenticated SSE real-time inventory updates."},
    {"name": "Health", "description": "Liveness, readiness, and restricted metrics endpoints."},
]


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    configure_logging(settings.log_level)

    is_prod = settings.app_env.strip().lower() in {"prod", "production"}
    show_docs = settings.enable_docs and not is_prod

    application = FastAPI(
        title=f"{settings.app_name} — Legal",
        version=settings.app_version,
        description=translator.translate("api.description", language=settings.default_language),
        openapi_tags=OPENAPI_TAGS,
        docs_url="/docs" if show_docs else None,
        redoc_url="/redoc" if show_docs else None,
        openapi_url="/openapi.json" if show_docs else None,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Accept-Language",
            "Idempotency-Key",
            "X-CSRF-Token",
            "X-Request-ID",
        ],
        expose_headers=["Content-Language", "X-Request-ID", "Retry-After"],
    )
    application.add_middleware(SecurityHeadersMiddleware)
    application.add_middleware(BodySizeLimitMiddleware)
    application.add_middleware(MetricsMiddleware)
    application.add_middleware(LanguageMiddleware)
    application.add_middleware(RequestIDMiddleware)

    register_exception_handlers(application)

    application.include_router(health.router)
    application.include_router(api_router)

    return application


app = create_app()
