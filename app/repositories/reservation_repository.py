"""Database access repository for reservations."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.enums import ReservationStatus
from app.models.reservation import Reservation


class ReservationRepository:
    """Encapsulates SQLAlchemy queries for the reservations table."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, reservation: Reservation) -> Reservation:
        self.db.add(reservation)
        self.db.flush()
        return reservation

    def get_by_id(self, reservation_id: uuid.UUID) -> Reservation | None:
        stmt = select(Reservation).where(Reservation.id == reservation_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_identifiers_by_id(
        self, reservation_id: uuid.UUID
    ) -> tuple[uuid.UUID, uuid.UUID] | None:
        """Read immutable (inventory_id, order_id) without locking to preserve lock ordering."""
        stmt = select(Reservation.inventory_id, Reservation.order_id).where(
            Reservation.id == reservation_id
        )
        row = self.db.execute(stmt).first()
        if row is None:
            return None
        return row[0], row[1]

    def get_by_id_for_update(self, reservation_id: uuid.UUID) -> Reservation | None:
        """Acquire a PostgreSQL row-level FOR UPDATE lock on a reservation row."""
        stmt = (
            select(Reservation)
            .where(Reservation.id == reservation_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_idempotency_key(self, idempotency_key: str) -> Reservation | None:
        stmt = (
            select(Reservation)
            .where(Reservation.idempotency_key == idempotency_key)
            .execution_options(populate_existing=True)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_order_and_inventory(
        self, order_id: uuid.UUID, inventory_id: uuid.UUID
    ) -> Reservation | None:
        stmt = (
            select(Reservation)
            .where(
                Reservation.order_id == order_id,
                Reservation.inventory_id == inventory_id,
            )
            .execution_options(populate_existing=True)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_order_id(self, order_id: uuid.UUID) -> Reservation | None:
        stmt = (
            select(Reservation)
            .where(Reservation.order_id == order_id)
            .execution_options(populate_existing=True)
        )
        return self.db.execute(stmt).scalars().first()

    def list_by_order_id(self, order_id: uuid.UUID) -> list[Reservation]:
        stmt = (
            select(Reservation)
            .where(Reservation.order_id == order_id)
            .order_by(Reservation.created_at.asc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def find_expired_candidate_ids(
        self,
        *,
        now: datetime,
        limit: int,
    ) -> list[uuid.UUID]:
        """Select overdue ACTIVE reservation IDs without locking reservation rows."""
        stmt = (
            select(Reservation.id)
            .where(
                Reservation.status == ReservationStatus.ACTIVE.value,
                Reservation.expires_at <= now,
            )
            .order_by(Reservation.expires_at.asc(), Reservation.id.asc())
            .limit(limit)
        )
        return list(self.db.execute(stmt).scalars().all())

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
        filters = []
        if status:
            norm_status = status.strip().upper()
            if norm_status == "PENDING":
                norm_status = ReservationStatus.ACTIVE.value
            filters.append(Reservation.status == norm_status)
        if inventory_id is not None:
            filters.append(Reservation.inventory_id == inventory_id)
        if order_id is not None:
            filters.append(Reservation.order_id == order_id)
        if created_by is not None:
            filters.append(Reservation.created_by == created_by)
        if date_from is not None:
            filters.append(Reservation.created_at >= date_from)
        if date_to is not None:
            filters.append(Reservation.created_at <= date_to)

        count_stmt = select(func.count(Reservation.id))
        items_stmt = select(Reservation)
        if filters:
            count_stmt = count_stmt.where(*filters)
            items_stmt = items_stmt.where(*filters)

        total = int(self.db.execute(count_stmt).scalar_one())
        offset = (page - 1) * page_size
        items_stmt = items_stmt.order_by(Reservation.created_at.desc(), Reservation.id.asc())
        items_stmt = items_stmt.offset(offset).limit(page_size)
        items = list(self.db.execute(items_stmt).scalars().all())
        return items, total
