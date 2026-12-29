"""Authenticated WebSocket endpoint delivering real-time Redis Pub/Sub notifications."""

from __future__ import annotations

import asyncio
import json
import uuid

import redis
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.models.user import User
from app.security.authentication import decode_access_token
from app.security.authorization import has_permission

router = APIRouter(tags=["Events"])


@router.websocket("/ws/notifications")
async def notifications_ws(websocket: WebSocket) -> None:
    """Authenticate via query `token` JWT, verify active account, and stream events."""
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4401)
        return
    try:
        payload = decode_access_token(token)
        user_id = uuid.UUID(str(payload["sub"]))
    except Exception:
        await websocket.close(code=4401)
        return

    session = get_session_factory()()
    try:
        user = session.get(User, user_id)
        if user is None or not user.is_active:
            await websocket.close(code=4403)
            return
        user_role = user.role
    finally:
        session.close()

    await websocket.accept()
    settings = get_settings()
    client: redis.Redis | None = None
    pubsub: redis.client.PubSub | None = None
    try:
        client = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_connect_timeout=2, socket_timeout=1)
        pubsub = client.pubsub(ignore_subscribe_messages=True)
        pubsub.subscribe(settings.redis_events_channel)
        await websocket.send_json({"event_type": "connected", "status": "ok"})

        while True:
            msg = await asyncio.to_thread(pubsub.get_message, timeout=1.0)
            if msg and msg.get("type") == "message":
                raw = msg.get("data")
                try:
                    data = json.loads(raw) if isinstance(raw, str) else {}
                except json.JSONDecodeError:
                    continue
                if data.get("event_type") in {"inventory.low_stock", "reconciliation.warning"} and not has_permission(user_role, "inventory:write"):
                    continue
                await websocket.send_json(data)
            else:
                await asyncio.sleep(0.1)
    except WebSocketDisconnect:
        pass
    except Exception:
        try:
            await websocket.close(code=1011)
        except Exception:
            pass
    finally:
        if pubsub is not None:
            try:
                pubsub.close()
            except Exception:
                pass
        if client is not None:
            try:
                client.close()
            except Exception:
                pass
