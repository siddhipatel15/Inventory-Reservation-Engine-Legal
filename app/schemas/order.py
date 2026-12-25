"""Pydantic schemas for order management endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class OrderItemCreate(BaseModel):
    """Requested product line item on an order."""

    product_id: uuid.UUID
    requested_quantity: int = Field(..., gt=0, examples=[5])


class OrderItemResponse(BaseModel):
    """Serialized order line item."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    requested_quantity: int
    unit_price: Decimal | None = None
    created_at: datetime


class OrderCreate(BaseModel):
    """Payload to create a new employee order."""

    order_reference: str = Field(
        ...,
        min_length=1,
        max_length=100,
        examples=["ORD-2026-0001"],
        description="Unique business order reference.",
    )
    employee_reference: str = Field(
        ...,
        min_length=1,
        max_length=100,
        examples=["EMP-LEGAL-042"],
        description="Non-sensitive employee identifier.",
    )
    department: str | None = Field(default=None, max_length=100, examples=["Corporate M&A"])
    notes: str | None = Field(default=None, max_length=1000)
    items: list[OrderItemCreate] = Field(default_factory=list, max_length=50)

    @field_validator("order_reference", "employee_reference")
    @classmethod
    def strip_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be blank")
        return stripped


class OrderResponse(BaseModel):
    """Serialized order representation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_reference: str
    employee_reference: str
    created_by: uuid.UUID | None = None
    department: str | None = None
    notes: str | None = None
    status: str
    items: list[OrderItemResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
