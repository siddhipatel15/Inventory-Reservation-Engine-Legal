"""Pydantic schemas for inventory reservation endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator


class ReservationCreate(BaseModel):
    """Payload to reserve inventory against a pending order."""

    order_id: uuid.UUID = Field(..., description="Identifier of the order requesting stock.")
    inventory_id: uuid.UUID = Field(..., description="Identifier of the inventory item to reserve.")
    quantity: int = Field(
        ...,
        gt=0,
        examples=[5],
        description="Quantity to reserve (must be greater than zero).",
    )
    allow_partial: bool = Field(
        default=False,
        description="Allow reserving less than requested if policy is enabled.",
    )


class BulkReservationItemRequest(BaseModel):
    """Single item in a bulk reservation request."""

    inventory_id: uuid.UUID
    quantity: int = Field(..., gt=0, examples=[10])


class BulkReservationCreate(BaseModel):
    """Payload to reserve multiple products atomically in one transaction."""

    order_id: uuid.UUID
    items: list[BulkReservationItemRequest] = Field(..., min_length=1, max_length=200)
    allow_partial: bool = Field(
        default=False,
        description="Only permitted when PARTIAL_RESERVATIONS_ENABLED=true.",
    )

    @model_validator(mode="after")
    def reject_duplicate_products(self) -> BulkReservationCreate:
        ids = [item.inventory_id for item in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate inventory_id entries are not permitted in a bulk request")
        return self


class ReservationExtendRequest(BaseModel):
    """Payload to extend an active unexpired reservation."""

    extension_minutes: int = Field(..., ge=1, le=60, examples=[15])


class ReservationResponse(BaseModel):
    """Serialized reservation representation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reservation_reference: str | None = None
    order_id: uuid.UUID
    inventory_id: uuid.UUID
    requested_quantity: int | None = None
    quantity: int
    status: str
    idempotency_key: str
    extension_count: int = 0
    created_by: uuid.UUID | None = None
    expires_at: datetime
    confirmed_at: datetime | None
    cancelled_at: datetime | None
    expired_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def reservation_id(self) -> uuid.UUID:
        return self.id

    @computed_field
    @property
    def unfulfilled_quantity(self) -> int:
        req = self.requested_quantity if self.requested_quantity is not None else self.quantity
        return max(0, req - self.quantity)


class BulkReservationResponse(BaseModel):
    """Result envelope for atomic bulk reservations."""

    order_id: uuid.UUID
    allow_partial: bool
    reservations: list[ReservationResponse]
    total_requested: int
    total_reserved: int
    total_unfulfilled: int
