"""Redis read-through cache helper (NEVER used for authoritative stock approvals)."""

from __future__ import annotations

import json
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.redis_client import get_redis_client
from app.monitoring.metrics import REDIS_ERRORS_TOTAL

logger = get_logger(__name__)


def cache_get_json(key: str) -> Any | None:
    """Return cached JSON value or None on miss/failure (graceful degradation)."""
    settings = get_settings()
    if not settings.cache_enabled:
        return None
    try:
        raw = get_redis_client().get(f"ire:cache:{key}")
        return json.loads(raw) if raw is not None else None
    except Exception as exc:
        REDIS_ERRORS_TOTAL.labels(operation="cache_get").inc()
        logger.warning(
            "Cache read failed; falling back to PostgreSQL",
            extra={"operation": "cache_get", "error_code": type(exc).__name__},
        )
        return None


def cache_set_json(key: str, value: Any, *, ttl_seconds: int | None = None) -> None:
    """Store JSON value in Redis with TTL; silently degrades on Redis failure."""
    settings = get_settings()
    if not settings.cache_enabled:
        return
    ttl = ttl_seconds or settings.cache_ttl_seconds
    try:
        get_redis_client().setex(
            f"ire:cache:{key}",
            int(ttl),
            json.dumps(value, default=str, ensure_ascii=False),
        )
    except Exception as exc:
        REDIS_ERRORS_TOTAL.labels(operation="cache_set").inc()
        logger.warning(
            "Cache write failed",
            extra={"operation": "cache_set", "error_code": type(exc).__name__},
        )


def cache_delete_prefix(prefix: str) -> None:
    """Invalidate cached entries matching a prefix after committed mutations."""
    settings = get_settings()
    if not settings.cache_enabled:
        return
    try:
        client = get_redis_client()
        cursor = 0
        pattern = f"ire:cache:{prefix}*"
        while True:
            cursor, keys = client.scan(cursor=cursor, match=pattern, count=100)
            if keys:
                client.delete(*keys)
            if cursor == 0:
                break
    except Exception as exc:
        REDIS_ERRORS_TOTAL.labels(operation="cache_invalidate").inc()
        logger.warning(
            "Cache invalidation failed",
            extra={"operation": "cache_invalidate", "error_code": type(exc).__name__},
        )
