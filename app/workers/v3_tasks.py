"""V3.0 Celery tasks: waitlist offer expiration and periodic cleanup."""

from __future__ import annotations

from app.core.database import get_session_factory
from app.services.waitlist_service import WaitlistService
from app.workers.celery_app import celery_app


@celery_app.task(name="expire_waitlist_offers")
def expire_waitlist_offers() -> dict[str, int]:
    session = get_session_factory()()
    try:
        expired = WaitlistService(session).expire_stale_offers()
        return {"expired_offers": expired}
    finally:
        session.close()
