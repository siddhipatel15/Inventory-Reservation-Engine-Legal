"""Extended real PostgreSQL concurrency scenarios (no SQLite, no mocking)."""

from __future__ import annotations

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import timedelta

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.exceptions import InsufficientStock
from app.models.enums import OrderStatus, ReservationStatus
from app.models.inventory import Inventory
from app.models.order import Order
from app.models.reservation import Reservation
from app.services.reservation_service import ReservationService
from app.utils.datetime_utils import utc_now
from app.workers.expiry_tasks import process_expired_reservations_batch


def _seed_inv(sf: sessionmaker[Session], total_stock: int) -> uuid.UUID:
    s = sf()
    try:
        item = Inventory(
            sku=f"EXT-{uuid.uuid4().hex[:10]}",
            name="Extended Concurrency Asset",
            category="Stationery",
            total_stock=total_stock,
            reserved_stock=0,
        )
        s.add(item)
        s.commit()
        return item.id
    finally:
        s.close()


def _seed_orders(sf: sessionmaker[Session], count: int) -> list[uuid.UUID]:
    s = sf()
    try:
        rows = [
            Order(
                order_reference=f"ORD-EXT-{uuid.uuid4().hex[:12]}",
                employee_reference=f"EMP-{i}",
                status=OrderStatus.PENDING.value,
            )
            for i in range(count)
        ]
        s.add_all(rows)
        s.commit()
        return [r.id for r in rows]
    finally:
        s.close()


@pytest.mark.concurrency
def test_scenario_1_50_stock_100_concurrent_qty_1(session_factory: sessionmaker[Session]) -> None:
    """Scenario 1: 50 initial stock, 100 concurrent qty=1 -> exactly 50 succeed."""
    inv_id = _seed_inv(session_factory, 50)
    orders = _seed_orders(session_factory, 100)

    def worker(oid: uuid.UUID) -> str:
        s = session_factory()
        try:
            ReservationService(db=s).create_reservation(
                inventory_id=inv_id,
                order_id=oid,
                quantity=1,
                idempotency_key=f"s1-{oid}",
            )
            return "OK"
        except InsufficientStock:
            return "INSUFFICIENT"
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=20) as ex:
        results = [f.result() for f in as_completed([ex.submit(worker, o) for o in orders])]

    assert results.count("OK") == 50
    assert results.count("INSUFFICIENT") == 50

    verify = session_factory()
    try:
        item = verify.get(Inventory, inv_id)
        assert item is not None
        assert item.reserved_stock == 50
        assert item.available_stock == 0
    finally:
        verify.close()


@pytest.mark.concurrency
def test_scenario_2_100_stock_50_concurrent_qty_3(session_factory: sessionmaker[Session]) -> None:
    """Scenario 2: 100 initial stock, 50 concurrent qty=3 -> at most 33 succeed."""
    inv_id = _seed_inv(session_factory, 100)
    orders = _seed_orders(session_factory, 50)

    def worker(oid: uuid.UUID) -> str:
        s = session_factory()
        try:
            ReservationService(db=s).create_reservation(
                inventory_id=inv_id,
                order_id=oid,
                quantity=3,
                idempotency_key=f"s2-{oid}",
            )
            return "OK"
        except InsufficientStock:
            return "INSUFFICIENT"
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=20) as ex:
        results = [f.result() for f in as_completed([ex.submit(worker, o) for o in orders])]

    assert results.count("OK") <= 33
    verify = session_factory()
    try:
        item = verify.get(Inventory, inv_id)
        assert item is not None
        assert item.reserved_stock == results.count("OK") * 3
        assert item.reserved_stock <= 100
        assert item.available_stock >= 0
    finally:
        verify.close()


@pytest.mark.concurrency
def test_scenario_4_multiple_expiry_workers_no_double_release(
    session_factory: sessionmaker[Session],
) -> None:
    """Multiple expiry workers racing on the same overdue batch release stock exactly once."""
    inv_id = _seed_inv(session_factory, 30)
    order_ids = _seed_orders(session_factory, 5)

    s = session_factory()
    try:
        svc = ReservationService(db=s)
        for oid in order_ids:
            res, _ = svc.create_reservation(
                inventory_id=inv_id,
                order_id=oid,
                quantity=4,
                idempotency_key=f"s4-{oid}",
            )
            row = s.get(Reservation, res.id)
            assert row is not None
            row.expires_at = utc_now() - timedelta(seconds=5)
        s.commit()
    finally:
        s.close()

    barrier = threading.Barrier(4)

    def run_worker(_: int) -> int:
        barrier.wait(timeout=10)
        stats = process_expired_reservations_batch(session_factory=session_factory, batch_size=20)
        return stats["released_count"]

    with ThreadPoolExecutor(max_workers=4) as ex:
        total_released = sum(ex.map(run_worker, range(4)))

    assert total_released == 5
    verify = session_factory()
    try:
        item = verify.get(Inventory, inv_id)
        assert item is not None
        assert item.reserved_stock == 0
        assert item.total_stock == 30
        expired_count = (
            verify.query(Reservation)
            .filter(Reservation.status == ReservationStatus.EXPIRED.value)
            .count()
        )
        assert expired_count == 5
    finally:
        verify.close()


@pytest.mark.concurrency
def test_scenario_5_overlapping_bulk_reservations_deadlock_free(
    session_factory: sessionmaker[Session],
) -> None:
    """Overlapping bulk reservations submitted in opposite product orders lock deterministically."""
    inv_a = _seed_inv(session_factory, 10)
    inv_b = _seed_inv(session_factory, 10)
    ord_1, ord_2 = _seed_orders(session_factory, 2)
    barrier = threading.Barrier(2)

    def bulk_worker(oid: uuid.UUID, items: list[tuple[uuid.UUID, int]]) -> str:
        s = session_factory()
        try:
            barrier.wait(timeout=10)
            ReservationService(db=s).create_bulk_reservation(
                order_id=oid,
                items=items,
                idempotency_key=f"s5-{oid}",
            )
            return "OK"
        except InsufficientStock:
            return "INSUFFICIENT"
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=2) as ex:
        f1 = ex.submit(bulk_worker, ord_1, [(inv_a, 7), (inv_b, 7)])
        f2 = ex.submit(bulk_worker, ord_2, [(inv_b, 7), (inv_a, 7)])
        outcomes = [f1.result(), f2.result()]

    assert outcomes.count("OK") == 1
    assert outcomes.count("INSUFFICIENT") == 1

    verify = session_factory()
    try:
        a = verify.get(Inventory, inv_a)
        b = verify.get(Inventory, inv_b)
        assert a is not None and b is not None
        assert a.reserved_stock == 7
        assert b.reserved_stock == 7
    finally:
        verify.close()
