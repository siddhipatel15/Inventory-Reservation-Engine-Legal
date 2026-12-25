"""Shared Redis client management for caching, rate limiting, and Pub/Sub."""

from __future__ import annotations

import redis

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_pool: redis.ConnectionPool | None = None


def get_redis_client() -> redis.Redis:
    """Return a Redis client backed by a shared connection pool."""
    global _pool
    settings = get_settings()
    if _pool is None:
        _pool = redis.ConnectionPool.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
            max_connections=50,
        )
    return redis.Redis(connection_pool=_pool)


def reset_redis_pool() -> None:
    """Reset the Redis connection pool (used by tests or config reload)."""
    global _pool
    if _pool is not None:
        _pool.disconnect()
    _pool = None


def check_redis_connection(redis_url: str | None = None) -> bool:
    """Execute a lightweight PING probe to verify Redis readiness."""
    client: redis.Redis | None = None
    try:
        if redis_url:
            client = redis.Redis.from_url(
                redis_url,
                socket_connect_timeout=2,
                socket_timeout=2,
                decode_responses=True,
            )
            return bool(client.ping())
        return bool(get_redis_client().ping())
    except Exception:
        return False
    finally:
        if redis_url and client is not None:
            client.close()
