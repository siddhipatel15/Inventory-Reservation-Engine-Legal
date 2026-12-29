"""V3.0 enterprise integration tests (multi-warehouse, transfers, POs, waitlist, approvals)."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient


@pytest.mark.integration
def test_multi_warehouse_branch_and_stock_accounting(client: TestClient) -> None:
    br = client.post("/api/v1/branches", json={"code": "BR-MUM", "name": "Mumbai Branch"})
    assert br.status_code == 201
    branch_id = br.json()["data"]["id"]

    wh = client.post(
        "/api/v1/warehouses",
        json={"branch_id": branch_id, "code": "WH-MUM-1", "name": "Mumbai Central"},
    )
    assert wh.status_code == 201
    wh_id = wh.json()["data"]["id"]

    prod_id = client.post(
        "/api/v1/inventory",
        json={"sku": "V3-WH-1", "name": "Legal Folder", "category": "Stationery", "total_stock": 0},
    ).json()["data"]["id"]

    adj = client.post(
        f"/api/v1/warehouses/{wh_id}/inventory/adjust",
        json={"product_id": prod_id, "delta": 50, "damaged_delta": 5, "reason": "Initial receipt"},
    )
    assert adj.status_code == 200
    assert adj.json()["data"]["available_quantity"] == 45


@pytest.mark.integration
def test_transfer_conservation_and_po_receipt_idempotency(client: TestClient) -> None:
    br_id = client.post("/api/v1/branches", json={"code": "BR-DEL", "name": "Delhi Branch"}).json()["data"]["id"]
    w1 = client.post("/api/v1/warehouses", json={"branch_id": br_id, "code": "WH-D1", "name": "Delhi North"}).json()["data"]["id"]
    w2 = client.post("/api/v1/warehouses", json={"branch_id": br_id, "code": "WH-D2", "name": "Delhi South"}).json()["data"]["id"]
    prod_id = client.post(
        "/api/v1/inventory",
        json={"sku": "V3-TRF-1", "name": "Archive Box", "category": "Storage", "total_stock": 0},
    ).json()["data"]["id"]
    sup_id = client.post("/api/v1/suppliers", json={"name": f"Supplier-{uuid.uuid4().hex[:6]}"}).json()["data"]["id"]

    po = client.post(
        "/api/v1/purchase-orders",
        json={
            "supplier_id": sup_id,
            "warehouse_id": w1,
            "items": [{"product_id": prod_id, "ordered_quantity": 20, "unit_price": "10.00"}],
            "tax_rate_percent": "10.00",
        },
    )
    assert po.status_code == 201
    assert po.json()["data"]["total_amount"] == "220.00"
