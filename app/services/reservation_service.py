"""Concurrency-safe inventory reservation engine using PostgreSQL row-level locking.

Canonical lock acquisition order across ALL operations:
    1. Inventory row(s) sorted by ascending UUID (SELECT ... FOR UPDATE)
    2. Order row (SELECT ... FOR UPDATE)
    3. Reservation row(s) (SELECT ... FOR UPDATE)
"""

from __future__ import annotations

import hashlib
import json
import random
import time
import uuid
from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    BulkLimitExceeded,
    DuplicateOrder,
    ExtensionLimitExceeded,
    IdempotencyConflict,
    InsufficientStock,
    InvalidQuantity,
    InvalidReservationState,
    InventoryNotFound,
    OrderNotFound,
    PartialReservationsDisabled,
    ProductInactive,
    ReservationExpired,
    ReservationNotFound,
)
from app.core.logging import get_logger
from app.models.enums import (
    AuditOutcome,
    NotificationType,
    OrderStatus,
    ReservationStatus,
    TransactionType,
)
from app.models.inventory import Inventory
from app.models.inventory_transaction import InventoryTransaction
from app.models.order import Order
from app.models.reservation import Reservation
from app.monitoring.metrics import (
    EXPIRY_PROCESSING_DELAY_SECONDS,
    RESERVATION_CONFLICTS_TOTAL,
    RESERVATIONS_TOTAL,
)
from app.repositories.inventory_repository import InventoryRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.reservation_repository import ReservationRepository
from app.services.audit_service import AuditService
from app.services.cache_service import cache_delete_prefix
from app.services.notification_service import NotificationService
from app.services.outbox_service import OutboxService
from app.utils.datetime_utils import add_seconds, ensure_utc, utc_now

logger = get_logger(__name__)

_RETRYABLE_PG_SQLSTATES = frozenset({"40P01", "40001"})


def compute_request_hash(inventory_id: uuid.UUID, order_id: uuid.UUID, quantity: int) -> str:
    """Compute a stable SHA-256 fingerprint for idempotency payload verification."""
    canonical = json.dumps(
        {
            "inventory_id": str(inventory_id),
            "order_id": str(order_id),
            "quantity": int(quantity),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def is_retryable_db_error(exc: OperationalError) -> bool:
    """Return True for transient PostgreSQL deadlock or serialization errors."""
    orig = getattr(exc, "orig", None)
    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    return sqlstate in _RETRYABLE_PG_SQLSTATES


def _new_reservation_reference() -> str:
    return f"RES-{uuid.uuid4().hex[:12].upper()}"


class ReservationService:
    """Implements single, bulk, partial, confirm, cancel, extend, and expiry workflows."""

    def __init__(
        self,
        db: Session,
        ttl_seconds: int = 900,
        max_retries: int = 3,
        retry_base_delay_seconds: float = 0.05,
    ) -> None:
        self.db = db
        self.ttl_seconds = ttl_seconds
        self.max_retries = max_retries
        self.retry_base_delay_seconds = retry_base_delay_seconds
        self.inventory_repo = InventoryRepository(db)
        self.order_repo = OrderRepository(db)
        self.reservation_repo = ReservationRepository(db)
        self.audit = AuditService(db)
        self.outbox = OutboxService(db)
        self.notifications = NotificationService(db)

    def _backoff_sleep(self, attempt: int) -> None:
        delay = self.retry_base_delay_seconds * (2**attempt) + random.uniform(0.0, 0.025)
        time.sleep(delay)

    def _lock_inventory_and_order(
        self,
        inventory_id: uuid.UUID,
        order_id: uuid.UUID,
    ) -> tuple[Inventory, Order]:
        """Acquire locks in canonical order: Inventory -> Order."""
        inventory = self.inventory_repo.get_by_id_for_update(inventory_id)
        if inventory is None:
            raise InventoryNotFound(details={"inventory_id": str(inventory_id)})

        order = self.order_repo.get_by_id_for_update(order_id)
        if order is None:
            raise OrderNotFound(details={"order_id": str(order_id)})

        return inventory, order

    def _validate_idempotency_replay(
        self,
        existing: Reservation,
        *,
        request_hash: str,
        idempotency_key: str,
    ) -> Reservation:
        if existing.request_hash != request_hash:
            RESERVATION_CONFLICTS_TOTAL.labels(reason="idempotency_conflict").inc()
            raise IdempotencyConflict(details={"idempotency_key": idempotency_key})
        return existing

    def _record_ledger(
        self,
        *,
        inventory: Inventory,
        reservation: Reservation,
        tx_type: TransactionType,
        quantity: int,
        before_total: int,
        before_reserved: int,
        actor_id: uuid.UUID | None,
        reason: str,
        now: datetime,
    ) -> None:
        self.db.add(
            InventoryTransaction(
                product_id=inventory.id,
                reservation_id=reservation.id,
                order_id=reservation.order_id,
                transaction_type=tx_type.value,
                quantity=quantity,
                total_quantity_before=before_total,
                total_quantity_after=inventory.total_stock,
                reserved_quantity_before=before_reserved,
                reserved_quantity_after=inventory.reserved_stock,
                performed_by=actor_id,
                reason=reason,
                created_at=now,
                updated_at=now,
            )
        )

    def _sync_order_status(self, order: Order, *, now: datetime) -> None:
        reservations = self.reservation_repo.list_by_order_id(order.id)
        if not reservations:
            return
        statuses = {r.status for r in reservations}
        if ReservationStatus.ACTIVE.value in statuses:
            order.status = OrderStatus.RESERVED.value
        elif statuses == {ReservationStatus.CONFIRMED.value}:
            order.status = OrderStatus.CONFIRMED.value
        elif statuses == {ReservationStatus.EXPIRED.value}:
            order.status = OrderStatus.EXPIRED.value
        elif statuses == {ReservationStatus.CANCELLED.value}:
            order.status = OrderStatus.CANCELLED.value
        elif ReservationStatus.CONFIRMED.value in statuses:
            order.status = OrderStatus.CONFIRMED.value
        else:
            order.status = OrderStatus.EXPIRED.value
        order.updated_at = now

    def _expire_locked_records(
        self,
        *,
        inventory: Inventory,
        order: Order,
        reservation: Reservation,
        now: datetime,
        actor_id: uuid.UUID | None = None,
    ) -> None:
        """Apply expiration transitions on already-locked records inside caller's txn."""
        before_total = inventory.total_stock
        before_reserved = inventory.reserved_stock
        inventory.reserved_stock -= reservation.quantity
        inventory.version += 1
        inventory.updated_at = now
        reservation.status = ReservationStatus.EXPIRED.value
        reservation.expired_at = now
        reservation.updated_at = now
        self._sync_order_status(order, now=now)

        self._record_ledger(
            inventory=inventory,
            reservation=reservation,
            tx_type=TransactionType.EXPIRED,
            quantity=reservation.quantity,
            before_total=before_total,
            before_reserved=before_reserved,
            actor_id=actor_id,
            reason="Reservation TTL expired",
            now=now,
        )
        self.audit.record(
            action="reservation.expired",
            resource_type="reservation",
            resource_id=reservation.id,
            actor_id=actor_id,
            outcome=AuditOutcome.SUCCESS,
            metadata={"quantity": reservation.quantity, "inventory_id": str(inventory.id)},
        )
        self.outbox.enqueue(
            event_type="reservation.expired",
            aggregate_type="reservation",
            aggregate_id=reservation.id,
            payload={
                "reservation_id": str(reservation.id),
                "inventory_id": str(inventory.id),
                "order_id": str(order.id),
                "quantity": reservation.quantity,
                "available_stock": inventory.total_stock - inventory.reserved_stock,
            },
        )
        if reservation.created_by is not None:
            self.notifications.notify_user(
                user_id=reservation.created_by,
                notification_type=NotificationType.RESERVATION_EXPIRED,
                message_key="notification.reservation_expired",
                message_parameters={
                    "sku": inventory.sku,
                    "quantity": reservation.quantity,
                },
                dedup_key=f"res_expired:{reservation.id}",
            )
        delay = (now - ensure_utc(reservation.expires_at)).total_seconds()
        if delay >= 0:
            EXPIRY_PROCESSING_DELAY_SECONDS.observe(delay)

    def get_reservation(self, reservation_id: uuid.UUID) -> Reservation:
        reservation = self.reservation_repo.get_by_id(reservation_id)
        if reservation is None:
            raise ReservationNotFound(details={"reservation_id": str(reservation_id)})
        return reservation

    def list_reservations(
        self,
        *,
        page: int,
        page_size: int,
        status: str | None = None,
        inventory_id: uuid.UUID | None = None,
        order_id: uuid.UUID | None = None,
        created_by: uuid.UUID | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> tuple[list[Reservation], int]:
        return self.reservation_repo.list_reservations(
            page=page,
            page_size=page_size,
            status=status,
            inventory_id=inventory_id,
            order_id=order_id,
            created_by=created_by,
            date_from=date_from,
            date_to=date_to,
        )

    def list_expired_candidate_ids(
        self,
        *,
        limit: int,
        now: datetime | None = None,
    ) -> list[uuid.UUID]:
        reference_time = ensure_utc(now) if now is not None else utc_now()
        return self.reservation_repo.find_expired_candidate_ids(
            now=reference_time,
            limit=limit,
        )

    def create_reservation(
        self,
        *,
        inventory_id: uuid.UUID,
        order_id: uuid.UUID,
        quantity: int,
        idempotency_key: str,
        actor_id: uuid.UUID | None = None,
        allow_partial: bool = False,
        now: datetime | None = None,
    ) -> tuple[Reservation, bool]:
        """Reserve inventory atomically. Returns (reservation, is_idempotent_replay)."""
        if quantity <= 0:
            raise InvalidQuantity(details={"requested_quantity": quantity})

        cleaned_key = idempotency_key.strip()
        if not cleaned_key:
            raise InvalidQuantity(
                code="MISSING_IDEMPOTENCY_KEY",
                message_key="idempotency.missing_key",
                status_code=422,
            )

        settings = get_settings()
        if allow_partial and not settings.partial_reservations_enabled:
            raise PartialReservationsDisabled()

        request_hash = compute_request_hash(inventory_id, order_id, quantity)

        for attempt in range(self.max_retries + 1):
            try:
                result = self._create_reservation_once(
                    inventory_id=inventory_id,
                    order_id=order_id,
                    quantity=quantity,
                    idempotency_key=cleaned_key,
                    request_hash=request_hash,
                    actor_id=actor_id,
                    allow_partial=allow_partial,
                    now=ensure_utc(now) if now is not None else utc_now(),
                )
                RESERVATIONS_TOTAL.labels(
                    operation="create", outcome="replay" if result[1] else "success"
                ).inc()
                return result
            except OperationalError as exc:
                self.db.rollback()
                if is_retryable_db_error(exc) and attempt < self.max_retries:
                    self._backoff_sleep(attempt)
                    continue
                raise

        raise RuntimeError("Unreachable retry loop termination")  # pragma: no cover

    def _create_reservation_once(
        self,
        *,
        inventory_id: uuid.UUID,
        order_id: uuid.UUID,
        quantity: int,
        idempotency_key: str,
        request_hash: str,
        actor_id: uuid.UUID | None,
        allow_partial: bool,
        now: datetime,
    ) -> tuple[Reservation, bool]:
        try:
            existing_by_key = self.reservation_repo.get_by_idempotency_key(idempotency_key)
            if existing_by_key is not None:
                replay = self._validate_idempotency_replay(
                    existing_by_key,
                    request_hash=request_hash,
                    idempotency_key=idempotency_key,
                )
                self.db.commit()
                return replay, True

            inventory, order = self._lock_inventory_and_order(inventory_id, order_id)

            if not inventory.is_active:
                self.db.rollback()
                raise ProductInactive(details={"inventory_id": str(inventory_id)})

            existing_by_key = self.reservation_repo.get_by_idempotency_key(idempotency_key)
            if existing_by_key is not None:
                replay = self._validate_idempotency_replay(
                    existing_by_key,
                    request_hash=request_hash,
                    idempotency_key=idempotency_key,
                )
                self.db.commit()
                return replay, True

            existing_by_pair = self.reservation_repo.get_by_order_and_inventory(
                order_id, inventory_id
            )
            if existing_by_pair is not None:
                RESERVATION_CONFLICTS_TOTAL.labels(reason="duplicate_order").inc()
                raise DuplicateOrder(details={"order_id": str(order_id)})

            if order.status not in {OrderStatus.PENDING.value, OrderStatus.RESERVED.value}:
                RESERVATION_CONFLICTS_TOTAL.labels(reason="invalid_state").inc()
                raise InvalidReservationState(
                    params={"current_status": order.status, "action": "reserve"},
                    details={"order_id": str(order_id), "order_status": order.status},
                )

            available_stock = inventory.total_stock - inventory.reserved_stock
            reserve_qty = quantity
            if quantity > available_stock:
                if allow_partial and available_stock > 0:
                    reserve_qty = available_stock
                else:
                    self.db.rollback()
                    RESERVATION_CONFLICTS_TOTAL.labels(reason="insufficient_stock").inc()
                    RESERVATIONS_TOTAL.labels(operation="create", outcome="rejected").inc()
                    raise InsufficientStock(
                        params={
                            "requested_quantity": quantity,
                            "available_quantity": available_stock,
                        },
                        details={
                            "requested_quantity": quantity,
                            "available_quantity": available_stock,
                        },
                    )

            before_total = inventory.total_stock
            before_reserved = inventory.reserved_stock
            inventory.reserved_stock += reserve_qty
            inventory.version += 1
            inventory.updated_at = now

            reservation = Reservation(
                reservation_reference=_new_reservation_reference(),
                order_id=order.id,
                inventory_id=inventory.id,
                requested_quantity=quantity,
                quantity=reserve_qty,
                status=ReservationStatus.ACTIVE.value,
                idempotency_key=idempotency_key,
                request_hash=request_hash,
                extension_count=0,
                created_by=actor_id,
                expires_at=add_seconds(now, self.ttl_seconds),
            )
            self.reservation_repo.add(reservation)

            order.status = OrderStatus.RESERVED.value
            order.updated_at = now

            self._record_ledger(
                inventory=inventory,
                reservation=reservation,
                tx_type=TransactionType.RESERVED,
                quantity=reserve_qty,
                before_total=before_total,
                before_reserved=before_reserved,
                actor_id=actor_id,
                reason="Stock reserved against order",
                now=now,
            )
            self.audit.record(
                action="reservation.created",
                resource_type="reservation",
                resource_id=reservation.id,
                actor_id=actor_id,
                outcome=AuditOutcome.SUCCESS,
                metadata={
                    "inventory_id": str(inventory.id),
                    "order_id": str(order.id),
                    "requested_quantity": quantity,
                    "reserved_quantity": reserve_qty,
                },
            )
            self.outbox.enqueue(
                event_type="reservation.created",
                aggregate_type="reservation",
                aggregate_id=reservation.id,
                payload={
                    "reservation_id": str(reservation.id),
                    "inventory_id": str(inventory.id),
                    "order_id": str(order.id),
                    "quantity": reserve_qty,
                    "available_stock": inventory.total_stock - inventory.reserved_stock,
                    "expires_at": reservation.expires_at.isoformat(),
                },
            )
            alert_type = self.notifications.check_and_notify_stock_level(inventory)
            if alert_type:
                self.outbox.enqueue(
                    event_type="inventory.low_stock",
                    aggregate_type="inventory",
                    aggregate_id=inventory.id,
                    payload={
                        "inventory_id": str(inventory.id),
                        "sku": inventory.sku,
                        "status": alert_type,
                        "available_stock": inventory.total_stock - inventory.reserved_stock,
                    },
                )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            existing_by_key = self.reservation_repo.get_by_idempotency_key(idempotency_key)
            if existing_by_key is not None:
                replay = self._validate_idempotency_replay(
                    existing_by_key,
                    request_hash=request_hash,
                    idempotency_key=idempotency_key,
                )
                return replay, True

            existing_by_pair = self.reservation_repo.get_by_order_and_inventory(
                order_id, inventory_id
            )
            if existing_by_pair is not None:
                raise DuplicateOrder(details={"order_id": str(order_id)}) from exc
            raise
        except Exception:
            self.db.rollback()
            raise

        cache_delete_prefix("analytics:")
        return reservation, False

    def create_bulk_reservation(
        self,
        *,
        order_id: uuid.UUID,
        items: list[tuple[uuid.UUID, int]],
        idempotency_key: str,
        actor_id: uuid.UUID | None = None,
        allow_partial: bool = False,
        now: datetime | None = None,
    ) -> tuple[list[Reservation], bool]:
        """Atomically reserve multiple products in deterministic ascending UUID lock order."""
        settings = get_settings()
        if len(items) > settings.max_bulk_reservation_items:
            raise BulkLimitExceeded(
                params={"max_items": settings.max_bulk_reservation_items},
                details={"requested_items": len(items)},
            )
        if allow_partial and not settings.partial_reservations_enabled:
            raise PartialReservationsDisabled()

        normalized = sorted(
            [(inv_id, int(qty)) for inv_id, qty in items],
            key=lambda pair: str(pair[0]),
        )
        canonical_payload = {
            "order_id": str(order_id),
            "allow_partial": allow_partial,
            "items": [{"inventory_id": str(i), "quantity": q} for i, q in normalized],
        }
        request_hash = hashlib.sha256(
            json.dumps(canonical_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()

        for attempt in range(self.max_retries + 1):
            try:
                return self._create_bulk_once(
                    order_id=order_id,
                    items=normalized,
                    idempotency_key=idempotency_key.strip(),
                    request_hash=request_hash,
                    actor_id=actor_id,
                    allow_partial=allow_partial,
                    now=ensure_utc(now) if now is not None else utc_now(),
                )
            except OperationalError as exc:
                self.db.rollback()
                if is_retryable_db_error(exc) and attempt < self.max_retries:
                    self._backoff_sleep(attempt)
                    continue
                raise

        raise RuntimeError("Unreachable retry loop termination")  # pragma: no cover

    def _create_bulk_once(
        self,
        *,
        order_id: uuid.UUID,
        items: list[tuple[uuid.UUID, int]],
        idempotency_key: str,
        request_hash: str,
        actor_id: uuid.UUID | None,
        allow_partial: bool,
        now: datetime,
    ) -> tuple[list[Reservation], bool]:
        try:
            # Lock ALL inventory rows first in ascending UUID order, then order.
            inventory_ids = [inv_id for inv_id, _ in items]
            locked_inventories = self.inventory_repo.get_many_for_update(inventory_ids)
            for inv_id in inventory_ids:
                inv = locked_inventories.get(inv_id)
                if inv is None:
                    self.db.rollback()
                    raise InventoryNotFound(details={"inventory_id": str(inv_id)})
                if not inv.is_active:
                    self.db.rollback()
                    raise ProductInactive(details={"inventory_id": str(inv_id)})

            order = self.order_repo.get_by_id_for_update(order_id)
            if order is None:
                self.db.rollback()
                raise OrderNotFound(details={"order_id": str(order_id)})

            if order.status not in {OrderStatus.PENDING.value, OrderStatus.RESERVED.value}:
                self.db.rollback()
                raise InvalidReservationState(
                    params={"current_status": order.status, "action": "reserve_bulk"},
                    details={"order_id": str(order_id), "order_status": order.status},
                )

            created: list[Reservation] = []
            # Validate ALL availability before mutating any row (all-or-nothing unless partial).
            allocations: list[tuple[Inventory, int, int]] = []
            for inv_id, req_qty in items:
                if req_qty <= 0:
                    self.db.rollback()
                    raise InvalidQuantity(details={"requested_quantity": req_qty})
                existing_pair = self.reservation_repo.get_by_order_and_inventory(order_id, inv_id)
                if existing_pair is not None:
                    self.db.rollback()
                    raise DuplicateOrder(
                        details={"order_id": str(order_id), "inventory_id": str(inv_id)}
                    )
                inv = locked_inventories[inv_id]
                available = inv.total_stock - inv.reserved_stock
                if req_qty > available:
                    if allow_partial and available > 0:
                        allocations.append((inv, req_qty, available))
                    else:
                        self.db.rollback()
                        RESERVATION_CONFLICTS_TOTAL.labels(reason="insufficient_stock").inc()
                        raise InsufficientStock(
                            params={
                                "requested_quantity": req_qty,
                                "available_quantity": available,
                            },
                            details={
                                "inventory_id": str(inv_id),
                                "requested_quantity": req_qty,
                                "available_quantity": available,
                            },
                        )
                else:
                    allocations.append((inv, req_qty, req_qty))

            expires_at = add_seconds(now, self.ttl_seconds)
            for inv, req_qty, reserve_qty in allocations:
                before_total = inv.total_stock
                before_reserved = inv.reserved_stock
                inv.reserved_stock += reserve_qty
                inv.version += 1
                inv.updated_at = now
                res = Reservation(
                    reservation_reference=_new_reservation_reference(),
                    order_id=order.id,
                    inventory_id=inv.id,
                    requested_quantity=req_qty,
                    quantity=reserve_qty,
                    status=ReservationStatus.ACTIVE.value,
                    idempotency_key=f"{idempotency_key}:{inv.id}"[:128],
                    request_hash=request_hash,
                    extension_count=0,
                    created_by=actor_id,
                    expires_at=expires_at,
                )
                self.reservation_repo.add(res)
                self._record_ledger(
                    inventory=inv,
                    reservation=res,
                    tx_type=TransactionType.RESERVED,
                    quantity=reserve_qty,
                    before_total=before_total,
                    before_reserved=before_reserved,
                    actor_id=actor_id,
                    reason="Bulk reservation against order",
                    now=now,
                )
                self.outbox.enqueue(
                    event_type="reservation.created",
                    aggregate_type="reservation",
                    aggregate_id=res.id,
                    payload={
                        "reservation_id": str(res.id),
                        "inventory_id": str(inv.id),
                        "order_id": str(order.id),
                        "quantity": reserve_qty,
                        "available_stock": inv.total_stock - inv.reserved_stock,
                        "expires_at": expires_at.isoformat(),
                    },
                )
                self.notifications.check_and_notify_stock_level(inv)
                created.append(res)

            order.status = OrderStatus.RESERVED.value
            order.updated_at = now
            self.audit.record(
                action="reservation.bulk_created",
                resource_type="order",
                resource_id=order.id,
                actor_id=actor_id,
                outcome=AuditOutcome.SUCCESS,
                metadata={"item_count": len(created), "allow_partial": allow_partial},
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        RESERVATIONS_TOTAL.labels(operation="bulk_create", outcome="success").inc()
        cache_delete_prefix("analytics:")
        return created, False

    def confirm_reservation(
        self,
        reservation_id: uuid.UUID,
        *,
        actor_id: uuid.UUID | None = None,
        now: datetime | None = None,
    ) -> tuple[Reservation, bool]:
        """Confirm an active unexpired reservation. Returns (reservation, is_replay)."""
        for attempt in range(self.max_retries + 1):
            try:
                return self._confirm_reservation_once(
                    reservation_id=reservation_id,
                    actor_id=actor_id,
                    now=ensure_utc(now) if now is not None else utc_now(),
                )
            except OperationalError as exc:
                self.db.rollback()
                if is_retryable_db_error(exc) and attempt < self.max_retries:
                    self._backoff_sleep(attempt)
                    continue
                raise

        raise RuntimeError("Unreachable retry loop termination")  # pragma: no cover

    def _confirm_reservation_once(
        self,
        *,
        reservation_id: uuid.UUID,
        actor_id: uuid.UUID | None,
        now: datetime,
    ) -> tuple[Reservation, bool]:
        identifiers = self.reservation_repo.get_identifiers_by_id(reservation_id)
        if identifiers is None:
            raise ReservationNotFound(details={"reservation_id": str(reservation_id)})
        inventory_id, order_id = identifiers

        expired_now = False
        try:
            inventory, order = self._lock_inventory_and_order(inventory_id, order_id)
            reservation = self.reservation_repo.get_by_id_for_update(reservation_id)
            if reservation is None:
                raise ReservationNotFound(details={"reservation_id": str(reservation_id)})

            if reservation.status == ReservationStatus.CONFIRMED.value:
                self.db.commit()
                return reservation, True

            if reservation.status == ReservationStatus.EXPIRED.value:
                self.db.rollback()
                raise ReservationExpired(details={"reservation_id": str(reservation_id)})

            if reservation.status != ReservationStatus.ACTIVE.value:
                current_status = reservation.status
                self.db.rollback()
                raise InvalidReservationState(
                    params={"current_status": current_status, "action": "confirm"},
                    details={
                        "reservation_id": str(reservation_id),
                        "current_status": current_status,
                    },
                )

            if ensure_utc(reservation.expires_at) <= now:
                self._expire_locked_records(
                    inventory=inventory,
                    order=order,
                    reservation=reservation,
                    now=now,
                    actor_id=actor_id,
                )
                self.db.commit()
                expired_now = True
            else:
                before_total = inventory.total_stock
                before_reserved = inventory.reserved_stock
                inventory.total_stock -= reservation.quantity
                inventory.reserved_stock -= reservation.quantity
                inventory.version += 1
                inventory.updated_at = now
                reservation.status = ReservationStatus.CONFIRMED.value
                reservation.confirmed_at = now
                reservation.updated_at = now
                self._sync_order_status(order, now=now)

                self._record_ledger(
                    inventory=inventory,
                    reservation=reservation,
                    tx_type=TransactionType.CONFIRMED,
                    quantity=reservation.quantity,
                    before_total=before_total,
                    before_reserved=before_reserved,
                    actor_id=actor_id,
                    reason="Reservation confirmed",
                    now=now,
                )
                self.audit.record(
                    action="reservation.confirmed",
                    resource_type="reservation",
                    resource_id=reservation.id,
                    actor_id=actor_id,
                    outcome=AuditOutcome.SUCCESS,
                    metadata={"quantity": reservation.quantity, "inventory_id": str(inventory.id)},
                )
                self.outbox.enqueue(
                    event_type="reservation.confirmed",
                    aggregate_type="reservation",
                    aggregate_id=reservation.id,
                    payload={
                        "reservation_id": str(reservation.id),
                        "inventory_id": str(inventory.id),
                        "order_id": str(order.id),
                        "quantity": reservation.quantity,
                        "total_stock": inventory.total_stock,
                        "reserved_stock": inventory.reserved_stock,
                        "available_stock": inventory.total_stock - inventory.reserved_stock,
                    },
                )
                if reservation.created_by is not None:
                    self.notifications.notify_user(
                        user_id=reservation.created_by,
                        notification_type=NotificationType.RESERVATION_CONFIRMED,
                        message_key="notification.reservation_confirmed",
                        message_parameters={"sku": inventory.sku, "quantity": reservation.quantity},
                        dedup_key=f"res_confirmed:{reservation.id}",
                    )
                self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        cache_delete_prefix("analytics:")
        if expired_now:
            RESERVATIONS_TOTAL.labels(operation="confirm", outcome="expired").inc()
            raise ReservationExpired(details={"reservation_id": str(reservation_id)})

        RESERVATIONS_TOTAL.labels(operation="confirm", outcome="success").inc()
        return reservation, False

    def cancel_reservation(
        self,
        reservation_id: uuid.UUID,
        *,
        actor_id: uuid.UUID | None = None,
        now: datetime | None = None,
    ) -> tuple[Reservation, bool]:
        """Cancel an active unexpired reservation. Returns (reservation, is_replay)."""
        for attempt in range(self.max_retries + 1):
            try:
                return self._cancel_reservation_once(
                    reservation_id=reservation_id,
                    actor_id=actor_id,
                    now=ensure_utc(now) if now is not None else utc_now(),
                )
            except OperationalError as exc:
                self.db.rollback()
                if is_retryable_db_error(exc) and attempt < self.max_retries:
                    self._backoff_sleep(attempt)
                    continue
                raise

        raise RuntimeError("Unreachable retry loop termination")  # pragma: no cover

    def _cancel_reservation_once(
        self,
        *,
        reservation_id: uuid.UUID,
        actor_id: uuid.UUID | None,
        now: datetime,
    ) -> tuple[Reservation, bool]:
        identifiers = self.reservation_repo.get_identifiers_by_id(reservation_id)
        if identifiers is None:
            raise ReservationNotFound(details={"reservation_id": str(reservation_id)})
        inventory_id, order_id = identifiers

        expired_now = False
        try:
            inventory, order = self._lock_inventory_and_order(inventory_id, order_id)
            reservation = self.reservation_repo.get_by_id_for_update(reservation_id)
            if reservation is None:
                raise ReservationNotFound(details={"reservation_id": str(reservation_id)})

            if reservation.status == ReservationStatus.CANCELLED.value:
                self.db.commit()
                return reservation, True

            if reservation.status == ReservationStatus.EXPIRED.value:
                self.db.rollback()
                raise ReservationExpired(details={"reservation_id": str(reservation_id)})

            if reservation.status != ReservationStatus.ACTIVE.value:
                current_status = reservation.status
                self.db.rollback()
                raise InvalidReservationState(
                    params={"current_status": current_status, "action": "cancel"},
                    details={
                        "reservation_id": str(reservation_id),
                        "current_status": current_status,
                    },
                )

            if ensure_utc(reservation.expires_at) <= now:
                self._expire_locked_records(
                    inventory=inventory,
                    order=order,
                    reservation=reservation,
                    now=now,
                    actor_id=actor_id,
                )
                self.db.commit()
                expired_now = True
            else:
                before_total = inventory.total_stock
                before_reserved = inventory.reserved_stock
                inventory.reserved_stock -= reservation.quantity
                inventory.version += 1
                inventory.updated_at = now
                reservation.status = ReservationStatus.CANCELLED.value
                reservation.cancelled_at = now
                reservation.updated_at = now
                self._sync_order_status(order, now=now)

                self._record_ledger(
                    inventory=inventory,
                    reservation=reservation,
                    tx_type=TransactionType.CANCELLED,
                    quantity=reservation.quantity,
                    before_total=before_total,
                    before_reserved=before_reserved,
                    actor_id=actor_id,
                    reason="Reservation cancelled",
                    now=now,
                )
                self.audit.record(
                    action="reservation.cancelled",
                    resource_type="reservation",
                    resource_id=reservation.id,
                    actor_id=actor_id,
                    outcome=AuditOutcome.SUCCESS,
                    metadata={"quantity": reservation.quantity, "inventory_id": str(inventory.id)},
                )
                self.outbox.enqueue(
                    event_type="reservation.cancelled",
                    aggregate_type="reservation",
                    aggregate_id=reservation.id,
                    payload={
                        "reservation_id": str(reservation.id),
                        "inventory_id": str(inventory.id),
                        "order_id": str(order.id),
                        "quantity": reservation.quantity,
                        "available_stock": inventory.total_stock - inventory.reserved_stock,
                    },
                )
                if reservation.created_by is not None:
                    self.notifications.notify_user(
                        user_id=reservation.created_by,
                        notification_type=NotificationType.RESERVATION_CANCELLED,
                        message_key="notification.reservation_cancelled",
                        message_parameters={"sku": inventory.sku, "quantity": reservation.quantity},
                        dedup_key=f"res_cancelled:{reservation.id}",
                    )
                self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        cache_delete_prefix("analytics:")
        if expired_now:
            RESERVATIONS_TOTAL.labels(operation="cancel", outcome="expired").inc()
            raise ReservationExpired(details={"reservation_id": str(reservation_id)})

        RESERVATIONS_TOTAL.labels(operation="cancel", outcome="success").inc()
        return reservation, False

    def extend_reservation(
        self,
        reservation_id: uuid.UUID,
        *,
        extension_minutes: int,
        actor_id: uuid.UUID | None = None,
        now: datetime | None = None,
    ) -> Reservation:
        """Extend an active unexpired reservation subject to count and total duration caps."""
        settings = get_settings()
        reference_time = ensure_utc(now) if now is not None else utc_now()
        identifiers = self.reservation_repo.get_identifiers_by_id(reservation_id)
        if identifiers is None:
            raise ReservationNotFound(details={"reservation_id": str(reservation_id)})
        inventory_id, order_id = identifiers

        expired_now = False
        try:
            inventory, order = self._lock_inventory_and_order(inventory_id, order_id)
            reservation = self.reservation_repo.get_by_id_for_update(reservation_id)
            if reservation is None:
                raise ReservationNotFound(details={"reservation_id": str(reservation_id)})

            if reservation.status != ReservationStatus.ACTIVE.value:
                current_status = reservation.status
                self.db.rollback()
                raise InvalidReservationState(
                    params={"current_status": current_status, "action": "extend"},
                    details={
                        "reservation_id": str(reservation_id),
                        "current_status": current_status,
                    },
                )

            if ensure_utc(reservation.expires_at) <= reference_time:
                self._expire_locked_records(
                    inventory=inventory,
                    order=order,
                    reservation=reservation,
                    now=reference_time,
                    actor_id=actor_id,
                )
                self.db.commit()
                expired_now = True
            else:
                if reservation.extension_count >= settings.max_reservation_extensions:
                    self.db.rollback()
                    raise ExtensionLimitExceeded(
                        details={"max_extensions": settings.max_reservation_extensions}
                    )

                created_at = ensure_utc(reservation.created_at)
                max_deadline = created_at + timedelta(
                    minutes=settings.max_reservation_duration_minutes
                )
                proposed_deadline = ensure_utc(reservation.expires_at) + timedelta(
                    minutes=extension_minutes
                )
                if proposed_deadline > max_deadline:
                    self.db.rollback()
                    raise ExtensionLimitExceeded(
                        details={
                            "max_duration_minutes": settings.max_reservation_duration_minutes,
                            "max_expires_at": max_deadline.isoformat(),
                        }
                    )

                previous_expires = reservation.expires_at.isoformat()
                reservation.expires_at = proposed_deadline
                reservation.extension_count += 1
                reservation.updated_at = reference_time
                self.audit.record(
                    action="reservation.extended",
                    resource_type="reservation",
                    resource_id=reservation.id,
                    actor_id=actor_id,
                    outcome=AuditOutcome.SUCCESS,
                    metadata={
                        "previous_expires_at": previous_expires,
                        "new_expires_at": proposed_deadline.isoformat(),
                        "extension_count": reservation.extension_count,
                    },
                )
                self.outbox.enqueue(
                    event_type="reservation.extended",
                    aggregate_type="reservation",
                    aggregate_id=reservation.id,
                    payload={
                        "reservation_id": str(reservation.id),
                        "inventory_id": str(inventory.id),
                        "expires_at": proposed_deadline.isoformat(),
                        "extension_count": reservation.extension_count,
                    },
                )
                self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        if expired_now:
            raise ReservationExpired(details={"reservation_id": str(reservation_id)})

        return reservation

    def expire_reservation_by_id(
        self,
        reservation_id: uuid.UUID,
        *,
        now: datetime | None = None,
    ) -> bool:
        """Idempotently expire a single overdue ACTIVE reservation."""
        reference_time = ensure_utc(now) if now is not None else utc_now()

        for attempt in range(self.max_retries + 1):
            try:
                identifiers = self.reservation_repo.get_identifiers_by_id(reservation_id)
                if identifiers is None:
                    return False
                inventory_id, order_id = identifiers

                inventory, order = self._lock_inventory_and_order(inventory_id, order_id)
                reservation = self.reservation_repo.get_by_id_for_update(reservation_id)
                if reservation is None:
                    self.db.rollback()
                    return False

                if (
                    reservation.status != ReservationStatus.ACTIVE.value
                    or ensure_utc(reservation.expires_at) > reference_time
                ):
                    self.db.rollback()
                    return False

                self._expire_locked_records(
                    inventory=inventory,
                    order=order,
                    reservation=reservation,
                    now=reference_time,
                )
                self.db.commit()
                RESERVATIONS_TOTAL.labels(operation="expire", outcome="success").inc()
                cache_delete_prefix("analytics:")
                return True
            except OperationalError as exc:
                self.db.rollback()
                if is_retryable_db_error(exc) and attempt < self.max_retries:
                    self._backoff_sleep(attempt)
                    continue
                raise
            except Exception:
                self.db.rollback()
                raise

        return False  # pragma: no cover
