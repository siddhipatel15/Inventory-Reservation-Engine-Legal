"""Authenticated Server-Sent Events (SSE) stream for real-time inventory updates."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator

import redis
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.core.config import get_settings
from app.core.dependencies import get_current_user
from app.models.user import User
from app.security.authorization import has_permission

router = APIRouter(prefix="/events", tags=["Events"])

_MANAGER_ONLY_EVENTS = frozenset({"inventory.low_stock", "reconciliation.warning"})


def _can_receive_event(user: User, event_data: dict) -> bool:
    event_type = str(event_data.get("event_type", ""))
    if event_type in _MANAGER_ONLY_EVENTS:
        return has_permission(user.role, "inventory:write")
    return True


@router.get("", summary="Subscribe to real-time inventory events (SSE)")
async def stream_events(
    request: Request,
    user: User = Depends(get_current_user),
) -> StreamingResponse:
    """Streams Redis Pub/Sub outbox notifications as SSE events.

    Clients should always treat these events as invalidation hints and refetch
    authoritative stock quantities from the REST API on reconnect or receipt.
    """
    settings = get_settings()

    async def event_generator() -> AsyncGenerator[str, None]:
        client: redis.Redis | None = None
        pubsub: redis.client.PubSub | None = None
        try:
            client = redis.Redis.from_url(
                settings.redis_url,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=1,
            )
            pubsub = client.pubsub(ignore_subscribe_messages=True)
            pubsub.subscribe(settings.redis_events_channel)

            yield 'event: connected\ndata: {"status":"connected"}\n\n'
            heartbeat_ticks = 0
            while True:
                if await request.is_disconnected():
                    break
                msg = await asyncio.to_thread(pubsub.get_message, timeout=1.0)
                if msg and msg.get("type") == "message":
                    raw = msg.get("data")
                    try:
                        parsed = json.loads(raw) if isinstance(raw, str) else {}
                    except json.JSONDecodeError:
                        continue
                    if not _can_receive_event(user, parsed):
                        continue
                    event_type = parsed.get("event_type", "update")
                    event_id = parsed.get("event_id", "")
                    # Strip order details for non-privileged staff consumers.
                    safe_payload = dict(parsed.get("payload", {}))
                    if not has_permission(user.role, "orders:read_all"):
                        safe_payload.pop("order_id", None)
                    out = json.dumps(
                        {
                            "event_id": event_id,
                            "event_type": event_type,
                            "aggregate_type": parsed.get("aggregate_type"),
                            "aggregate_id": parsed.get("aggregate_id"),
                            "payload": safe_payload,
                        },
                        ensure_ascii=False,
                    )
                    yield f"id: {event_id}\nevent: {event_type}\ndata: {out}\n\n"
                    heartbeat_ticks = 0
                else:
                    heartbeat_ticks += 1
                    if heartbeat_ticks >= 15:
                        yield ": keep-alive\n\n"
                        heartbeat_ticks = 0
        except Exception:
            yield 'event: error\ndata: {"code":"EVENT_STREAM_UNAVAILABLE"}\n\n'
        finally:
            if pubsub is not None:
                try:
                    pubsub.unsubscribe(settings.redis_events_channel)
                    pubsub.close()
                except Exception:
                    pass
            if client is not None:
                try:
                    client.close()
                except Exception:
                    pass

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
