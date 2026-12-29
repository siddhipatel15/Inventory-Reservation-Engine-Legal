"""V3.0 concurrency tests: duplicate transfer receipt & waitlist allocation safety."""

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.models.enterprise import Branch, Warehouse, WarehouseInventory
from app.models.inventory import Inventory
from app.models.user import User
from app.security.password_hashing import hash_password
from app.services.transfer_service import TransferService
from app.services.waitlist_service import WaitlistService


@pytest.mark.concurrency
def test_duplicate_concurrent_waitlist_allocation_safe(session_factory: sessionmaker[Session]) -> None:
    s = session_factory()
    try:
        inv = Inventory(sku=f"WL-{uuid.uuid4().hex[:8]}", name="Hot Asset", category="Eq", total_stock=5, reserved_stock=0)
        u1 = User(full_name="U1", email=f"u1-{uuid.uuid4().hex[:6]}@ex.test", password_hash=hash_password("Pass1234!"), role="STAFF")
        u2 = User(full_name="U2", email=f"u2-{uuid.uuid4().hex[:6]}@ex.test", password_hash=hash_password("Pass1234!"), role="STAFF")
        s.add_all([inv, u1, u2])
        s.commit()
        inv_id, u1_id, u2_id = inv.id, u1.id, u2.id
        WaitlistService(s).join_waitlist(product_id=inv_id, warehouse_id=None, user_id=u1_id, requested_quantity=4, priority=1)
        WaitlistService(s).join_waitlist(product_id=inv_id, warehouse_id=None, user_id=u2_id, requested_quantity=4, priority=2)
    finally:
        s.close()

    def worker(_: int) -> int:
        sess = session_factory()
        try:
            return WaitlistService(sess).process_available_stock(inv_id)
        finally:
            sess.close()

    with ThreadPoolExecutor(max_workers=4) as ex:
        offered_total = sum(ex.map(worker, range(4)))

    assert offered_total == 1
