"""Typed domain exceptions carrying stable codes and translation keys."""

from __future__ import annotations

from typing import Any


class AppException(Exception):
    """Base domain exception translated at the API boundary."""

    status_code: int = 400
    code: str = "BAD_REQUEST"
    message_key: str = "error.http_error"

    def __init__(
        self,
        *,
        params: dict[str, Any] | None = None,
        details: dict[str, Any] | None = None,
        code: str | None = None,
        message_key: str | None = None,
        status_code: int | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.params = params or {}
        self.details = details or {}
        self.headers = headers or {}
        if code is not None:
            self.code = code
        if message_key is not None:
            self.message_key = message_key
        if status_code is not None:
            self.status_code = status_code
        super().__init__(self.code)


class InventoryNotFound(AppException):
    status_code = 404
    code = "INVENTORY_NOT_FOUND"
    message_key = "inventory.not_found"


class DuplicateSKU(AppException):
    status_code = 409
    code = "DUPLICATE_SKU"
    message_key = "inventory.duplicate_sku"


class ProductInactive(AppException):
    status_code = 409
    code = "PRODUCT_INACTIVE"
    message_key = "inventory.product_inactive"


class CategoryNotFound(AppException):
    status_code = 404
    code = "CATEGORY_NOT_FOUND"
    message_key = "category.not_found"


class DuplicateCategory(AppException):
    status_code = 409
    code = "DUPLICATE_CATEGORY"
    message_key = "category.duplicate"


class SupplierNotFound(AppException):
    status_code = 404
    code = "SUPPLIER_NOT_FOUND"
    message_key = "supplier.not_found"


class DuplicateSupplier(AppException):
    status_code = 409
    code = "DUPLICATE_SUPPLIER"
    message_key = "supplier.duplicate"


class OrderNotFound(AppException):
    status_code = 404
    code = "ORDER_NOT_FOUND"
    message_key = "order.not_found"


class DuplicateOrderReference(AppException):
    status_code = 409
    code = "DUPLICATE_ORDER_REFERENCE"
    message_key = "order.duplicate_reference"


class ReservationNotFound(AppException):
    status_code = 404
    code = "RESERVATION_NOT_FOUND"
    message_key = "reservation.not_found"


class InsufficientStock(AppException):
    status_code = 409
    code = "INSUFFICIENT_STOCK"
    message_key = "inventory.insufficient_stock"


class InvalidStockAdjustment(AppException):
    status_code = 409
    code = "INVALID_STOCK_ADJUSTMENT"
    message_key = "inventory.invalid_stock_adjustment"


class InvalidQuantity(AppException):
    status_code = 400
    code = "INVALID_QUANTITY"
    message_key = "validation.invalid_quantity"


class InvalidReservationState(AppException):
    status_code = 409
    code = "INVALID_RESERVATION_STATE"
    message_key = "reservation.invalid_state"


class ReservationExpired(AppException):
    status_code = 409
    code = "RESERVATION_EXPIRED"
    message_key = "reservation.expired"


class ExtensionLimitExceeded(AppException):
    status_code = 409
    code = "EXTENSION_LIMIT_EXCEEDED"
    message_key = "reservation.extension_limit_exceeded"


class DuplicateOrder(AppException):
    status_code = 409
    code = "DUPLICATE_ORDER"
    message_key = "order.duplicate_reservation"


class IdempotencyConflict(AppException):
    status_code = 409
    code = "IDEMPOTENCY_CONFLICT"
    message_key = "idempotency.conflict"


class PartialReservationsDisabled(AppException):
    status_code = 400
    code = "PARTIAL_RESERVATIONS_DISABLED"
    message_key = "reservation.partial_disabled"


class BulkLimitExceeded(AppException):
    status_code = 400
    code = "BULK_LIMIT_EXCEEDED"
    message_key = "reservation.bulk_limit_exceeded"


class NotificationNotFound(AppException):
    status_code = 404
    code = "NOTIFICATION_NOT_FOUND"
    message_key = "notification.not_found"


class InvalidCredentials(AppException):
    status_code = 401
    code = "INVALID_CREDENTIALS"
    message_key = "auth.invalid_credentials"


class AuthenticationRequired(AppException):
    status_code = 401
    code = "AUTHENTICATION_REQUIRED"
    message_key = "auth.required"


class TokenInvalid(AppException):
    status_code = 401
    code = "INVALID_TOKEN"
    message_key = "auth.invalid_token"


class AccountInactive(AppException):
    status_code = 403
    code = "ACCOUNT_INACTIVE"
    message_key = "auth.account_inactive"


class PermissionDenied(AppException):
    status_code = 403
    code = "PERMISSION_DENIED"
    message_key = "auth.permission_denied"


class UserNotFound(AppException):
    status_code = 404
    code = "USER_NOT_FOUND"
    message_key = "user.not_found"


class DuplicateEmail(AppException):
    status_code = 409
    code = "DUPLICATE_EMAIL"
    message_key = "user.duplicate_email"


class RateLimitExceeded(AppException):
    status_code = 429
    code = "RATE_LIMIT_EXCEEDED"
    message_key = "error.rate_limit_exceeded"


class ServiceUnavailable(AppException):
    status_code = 503
    code = "SERVICE_UNAVAILABLE"
    message_key = "health.unavailable"


class DatabaseUnavailable(AppException):
    status_code = 503
    code = "DATABASE_UNAVAILABLE"
    message_key = "error.database_unavailable"
