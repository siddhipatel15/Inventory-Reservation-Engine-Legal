"""Pydantic schemas for inventory and product management endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class InventoryCreate(BaseModel):
    """Payload to create a new inventory SKU / product."""

    sku: str = Field(
        ...,
        min_length=1,
        max_length=64,
        examples=["LEG-001"],
        description="Unique stock keeping unit identifier.",
    )
    name: str = Field(
        ...,
        min_length=1,
        max_length=255,
        examples=["Legal Document Folder"],
    )
    description: str | None = Field(
        default=None,
        max_length=2000,
        examples=["Heavy-duty A4 legal document folder for client case files."],
    )
    category: str = Field(
        ...,
        min_length=1,
        max_length=100,
        examples=["Stationery"],
    )
    category_id: uuid.UUID | None = None
    supplier_id: uuid.UUID | None = None
    unit: str = Field(default="unit", min_length=1, max_length=32, examples=["box"])
    unit_price: Decimal | None = Field(default=None, ge=0, decimal_places=2, examples=["14.50"])
    low_stock_threshold: int = Field(default=10, ge=0, examples=[10])
    total_stock: int = Field(
        ...,
        ge=0,
        examples=[100],
        description="Initial physical quantity on hand (must be >= 0).",
    )

    @field_validator("sku", "name", "category", "unit")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be blank")
        return stripped


class InventoryUpdate(BaseModel):
    """Payload to update descriptive inventory/product fields (stock uses stock endpoints)."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    category: str | None = Field(default=None, min_length=1, max_length=100)
    category_id: uuid.UUID | None = None
    supplier_id: uuid.UUID | None = None
    unit: str | None = Field(default=None, min_length=1, max_length=32)
    unit_price: Decimal | None = Field(default=None, ge=0, decimal_places=2)
    low_stock_threshold: int | None = Field(default=None, ge=0)

    @field_validator("name", "category", "unit")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be blank")
        return stripped


class StockAdjustmentRequest(BaseModel):
    """Payload to safely adjust inventory total stock using either delta or target total."""

    delta: int | None = Field(
        default=None,
        examples=[25],
        description="Relative change in total stock (positive to add, negative to remove).",
    )
    total_stock: int | None = Field(
        default=None,
        ge=0,
        examples=[125],
        description="Absolute new total stock value (must be >= reserved_stock).",
    )
    reason: str | None = Field(
        default=None,
        max_length=500,
        examples=["Quarterly physical stock count reconciliation"],
    )

    @model_validator(mode="after")
    def validate_exactly_one_mode(self) -> StockAdjustmentRequest:
        if (self.delta is None) == (self.total_stock is None):
            raise ValueError("Provide exactly one of 'delta' or 'total_stock'")
        return self


class StockDeltaRequest(BaseModel):
    """Payload for explicit add-stock or remove-stock operations."""

    quantity: int = Field(..., gt=0, examples=[20])
    reason: str = Field(..., min_length=1, max_length=500, examples=["Supplier shipment received"])

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Reason cannot be blank")
        return stripped


class InventoryResponse(BaseModel):
    """Serialized inventory/product representation with computed available_stock."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sku: str
    name: str
    description: str | None
    category: str
    category_id: uuid.UUID | None = None
    supplier_id: uuid.UUID | None = None
    unit: str = "unit"
    unit_price: Decimal | None = None
    low_stock_threshold: int = 10
    version: int = 1
    is_active: bool = True
    total_stock: int
    reserved_stock: int
    available_stock: int
    stock_status: str = "IN_STOCK"
    created_at: datetime
    updated_at: datetime


class InventoryTransactionResponse(BaseModel):
    """Serialized immutable inventory ledger entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    reservation_id: uuid.UUID | None
    order_id: uuid.UUID | None
    transaction_type: str
    quantity: int
    total_quantity_before: int
    total_quantity_after: int
    reserved_quantity_before: int
    reserved_quantity_after: int
    performed_by: uuid.UUID | None
    reason: str | None
    created_at: datetime
