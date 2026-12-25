"""Integration tests for upgraded platform features: bulk, extend, ledger, reconciliation."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient


@pytest.mark.integration
def test_bulk_reservation_all_or_nothing_rollback(client: TestClient) -> None:
    p1 = client.post(
        "/api/v1/inventory",
        json={"sku": "BLK-1", "name": "Folder", "category": "Stationery", "total_stock": 10},
    ).json()["data"]["id"]
    p2 = client.post(
        "/api/v1/inventory",
        json={"sku": "BLK-2", "name": "Toner", "category": "Stationery", "total_stock": 2},
    ).json()["data"]["id"]
    order_id = client.post(
        "/api/v1/orders",
        json={"order_reference": f"ORD-BLK-{uuid.uuid4().hex[:6]}", "employee_reference": "EMP-1"},
    ).json()["data"]["id"]

    # Second item exceeds stock (5 > 2) -> entire transaction must roll back!
    fail = client.post(
        "/api/v1/reservations/bulk",
        headers={"Idempotency-Key": f"blk-fail-{uuid.uuid4().hex[:8]}"},
        json={
            "order_id": order_id,
            "items": [
                {"inventory_id": p1, "quantity": 5},
                {"inventory_id": p2, "quantity": 5},
            ],
        },
    )
    assert fail.status_code == 409
    assert client.get(f"/api/v1/inventory/{p1}").json()["data"]["reserved_stock"] == 0
    assert client.get(f"/api/v1/inventory/{p2}").json()["data"]["reserved_stock"] == 0

    # Valid bulk request commits both atomically.
    ok = client.post(
        "/api/v1/reservations/bulk",
        headers={"Idempotency-Key": f"blk-ok-{uuid.uuid4().hex[:8]}"},
        json={
            "order_id": order_id,
            "items": [
                {"inventory_id": p1, "quantity": 4},
                {"inventory_id": p2, "quantity": 2},
            ],
        },
    )
    assert ok.status_code == 201
    assert ok.json()["data"]["total_reserved"] == 6
    assert client.get(f"/api/v1/inventory/{p1}").json()["data"]["reserved_stock"] == 4
    assert client.get(f"/api/v1/inventory/{p2}").json()["data"]["reserved_stock"] == 2


@pytest.mark.integration
def test_reservation_extension_ledger_and_reconciliation(client: TestClient) -> None:
    prod_id = client.post(
        "/api/v1/inventory",
        json={"sku": "EXT-1", "name": "Binders", "category": "Stationery", "total_stock": 20},
    ).json()["data"]["id"]
    order_id = client.post(
        "/api/v1/orders",
        json={"order_reference": f"ORD-EXT-{uuid.uuid4().hex[:6]}", "employee_reference": "EMP-2"},
    ).json()["data"]["id"]

    res = client.post(
        "/api/v1/reservations",
        headers={"Idempotency-Key": f"ext-key-{uuid.uuid4().hex[:8]}"},
        json={"order_id": order_id, "inventory_id": prod_id, "quantity": 5},
    )
    assert res.status_code == 201
    res_id = res.json()["data"]["id"]

    ext = client.post(f"/api/v1/reservations/{res_id}/extend", json={"extension_minutes": 10})
    assert ext.status_code == 200
    assert ext.json()["data"]["extension_count"] == 1

    txs = client.get(f"/api/v1/inventory/{prod_id}/transactions")
    assert txs.status_code == 200
    tx_types = [t["transaction_type"] for t in txs.json()["data"]["items"]]
    assert "STOCK_ADDED" in tx_types
    assert "RESERVED" in tx_types

    rec = client.post("/api/v1/inventory/reconcile")
    assert rec.status_code == 200
    assert rec.json()["data"]["is_consistent"] is True


@pytest.mark.integration
def test_rbac_blocks_unauthenticated_and_staff_admin_routes(
    anon_client: TestClient, staff_client: TestClient
) -> None:
    assert anon_client.get("/api/v1/inventory").status_code == 401
    assert staff_client.get("/api/v1/audit-logs").status_code == 403
    assert staff_client.get("/api/v1/users").status_code == 403
    assert staff_client.post("/api/v1/inventory/reconcile").status_code == 403
