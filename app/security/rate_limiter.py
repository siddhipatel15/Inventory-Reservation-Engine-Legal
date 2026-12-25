"""Redis-backed atomic sliding/fixed-window rate limiter using a Lua script."""

from __future__ import annotations

from fastapi import Request

from app.core.config import get_settings
from app.core.exceptions import RateLimitExceeded, ServiceUnavailable
from app.core.logging import get_logger
from app.core.redis_client import get_redis_client
from app.monitoring.metrics import REDIS_ERRORS_TOTAL

logger = get_logger(__name__)

# Atomic INCR + EXPIRE-on-first-hit Lua script. Returns {current_count, ttl_seconds}.
_RATE_LIMIT_LUA = """
local current = redis.call("INCR", KEYS[1])
if current == 1 then
    redis.call("EXPIRE", KEYS[1], ARGV[1])
end
local ttl = redis.call("TTL", KEYS[1])
return {current, ttl}
"""


def get_client_ip(request: Request) -> str:
    """Resolve client IP honoring X-Forwarded-For only from configured trusted proxies."""
    settings = get_settings()
    peer_ip = request.client.host if request.client else "unknown"
    if peer_ip in settings.trusted_proxies_set:
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            first_ip = forwarded.split(",", 1)[0].strip()
            if first_ip:
                return first_ip
    return peer_ip


def check_rate_limit(
    *,
    bucket: str,
    identifier: str,
    limit: int,
    window_seconds: int,
    fail_closed: bool = True,
) -> None:
    """Enforce an atomic Redis-backed rate limit.

    Auth and abuse-sensitive writes default to fail_closed=True so a Redis outage
    returns 503 rather than silently disabling protection.
    """
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return

    key = f"ire:rl:{bucket}:{identifier}"
    try:
        client = get_redis_client()
        result = client.eval(_RATE_LIMIT_LUA, 1, key, int(window_seconds))
        current = int(result[0])
        ttl = max(1, int(result[1]))
    except Exception as exc:
        REDIS_ERRORS_TOTAL.labels(operation="rate_limit").inc()
        logger.warning(
            "Rate limiter Redis error",
            extra={
                "operation": f"rate_limit:{bucket}",
                "outcome": "error",
                "error_code": type(exc).__name__,
            },
        )
        if fail_closed:
            raise ServiceUnavailable(
                details={"reason": "rate_limiter_unavailable"}
            ) from exc
        return

    if current > limit:
        raise RateLimitExceeded(
            details={"bucket": bucket, "retry_after_seconds": ttl},
            headers={"Retry-After": str(ttl)},
        )
