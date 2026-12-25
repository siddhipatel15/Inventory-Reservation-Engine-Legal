"""Security headers, request body size limit, and Prometheus HTTP metrics middleware."""

from __future__ import annotations

import time

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.config import get_settings
from app.i18n.translator import translator
from app.monitoring.metrics import HTTP_REQUEST_DURATION_SECONDS, HTTP_REQUESTS_TOTAL


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach standard defensive HTTP headers to every response."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject requests whose Content-Length exceeds MAX_REQUEST_BODY_BYTES."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        max_bytes = get_settings().max_request_body_bytes
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > max_bytes:
                    lang = getattr(request.state, "language", translator.default_language)
                    return JSONResponse(
                        status_code=413,
                        content={
                            "success": False,
                            "code": "PAYLOAD_TOO_LARGE",
                            "message": translator.translate(
                                "error.payload_too_large", language=lang
                            ),
                            "details": {"max_bytes": max_bytes},
                        },
                        headers={"Content-Language": lang},
                    )
            except ValueError:
                pass
        return await call_next(request)


class MetricsMiddleware(BaseHTTPMiddleware):
    """Record low-cardinality HTTP request count and duration histograms."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        duration = time.perf_counter() - start
        route = request.scope.get("route")
        route_template = route.path if route is not None and hasattr(route, "path") else "unmatched"
        method = request.method
        HTTP_REQUESTS_TOTAL.labels(
            method=method,
            route=route_template,
            status_code=str(response.status_code),
        ).inc()
        HTTP_REQUEST_DURATION_SECONDS.labels(
            method=method,
            route=route_template,
        ).observe(duration)
        return response
