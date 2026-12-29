"""Serialized asset lifecycle management service (strictly separate from consumable stock)."""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.v4_enterprise import Asset, AssetStateHistory
from app.services.audit_service import AuditService
from app.utils.datetime_utils import utc_now

ASSET_ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "REGISTERED": frozenset({"AVAILABLE", "DAMAGED", "RETIRED"}),
    "AVAILABLE": frozenset({"ASSIGNED", "UNDER_MAINTENANCE", "DAMAGED", "LOST", "RETIRED"}),
    "ASSIGNED": frozenset({"AVAILABLE", "UNDER_MAINTENANCE", "DAMAGED", "LOST"}),
    "UNDER_MAINTENANCE": frozenset({"AVAILABLE", "DAMAGED", "RETIRED"}),
    "DAMAGED": frozenset({"UNDER_MAINTENANCE", "RETIRED"}),
    "LOST": frozenset({"AVAILABLE", "RETIRED"}),
    "RETIRED": frozenset({"DISPOSED"}),
    "DISPOSED": frozenset(),
}


def is_valid_asset_transition(current: str, target: str) -> bool:
    return target in ASSET_ALLOWED_TRANSITIONS.get(current, frozenset())


class AssetService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.audit = AuditService(db)

    def register_asset(
        self,
        *,
        asset_tag: str,
        serial_number: str | None,
        name: str,
        category: str,
        branch_id: uuid.UUID | None,
        purchase_cost: Decimal | None,
        actor_id: uuid.UUID,
    ) -> Asset:
        asset = Asset(
            asset_tag=asset_tag.strip().upper(),
            serial_number=serial_number.strip() if serial_number else None,
            name=name.strip(),
            category=category.strip(),
            branch_id=branch_id,
            purchase_cost=purchase_cost,
            status="REGISTERED",
        )
        try:
            self.db.add(asset)
            self.db.flush()
            self.db.add(AssetStateHistory(asset_id=asset.id, from_status=None, to_status="REGISTERED", actor_id=actor_id))
            self.audit.record(action="asset.registered", resource_type="asset", resource_id=asset.id, actor_id=actor_id)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise AppException(status_code=409, code="DUPLICATE_ASSET", message_key="asset.duplicate") from exc
        return asset

    def transition(
        self,
        *,
        asset_id: uuid.UUID,
        target_status: str,
        assigned_to_user_id: uuid.UUID | None,
        notes: str | None,
        actor_id: uuid.UUID,
    ) -> Asset:
        asset = self.db.execute(select(Asset).where(Asset.id == asset_id).with_for_update()).scalar_one_or_none()
        if asset is None:
            raise AppException(status_code=404, code="ASSET_NOT_FOUND", message_key="asset.not_found")
        if not is_valid_asset_transition(asset.status, target_status):
            raise AppException(status_code=409, code="INVALID_ASSET_STATE", message_key="asset.invalid_state")

        prev = asset.status
        asset.status = target_status
        asset.assigned_to_user_id = assigned_to_user_id if target_status == "ASSIGNED" else None
        asset.updated_at = utc_now()
        self.db.add(AssetStateHistory(asset_id=asset.id, from_status=prev, to_status=target_status, actor_id=actor_id, notes=notes))
        self.audit.record(action=f"asset.{target_status.lower()}", resource_type="asset", resource_id=asset.id, actor_id=actor_id)
        self.db.commit()
        return asset
