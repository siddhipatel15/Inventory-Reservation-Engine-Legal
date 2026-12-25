"""Burst contention Locust scenario targeting a single hot SKU."""

from __future__ import annotations

import os
import uuid

from locust import HttpUser, constant, task


class HotSkuBurstUser(HttpUser):
    wait_time = constant(0)
    token: str | None = None
    hot_sku_id: str | None = None

    def on_start(self) -> None:
        self.hot_sku_id = os.getenv("LOAD_TEST_HOT_SKU_ID")
        email = os.getenv("LOAD_TEST_EMAIL", "staff@firm.example.test")
        password = os.getenv("LOAD_TEST_PASSWORD", "")
        if not password:
            return
        res = self.client.post("/api/v1/auth/login", json={"email": email, "password": password})
        if res.status_code == 200:
            self.token = res.json()["data"]["access_token"]

    @task
    def burst_reserve(self) -> None:
        if not self.token or not self.hot_sku_id:
            return
        headers = {"Authorization": f"Bearer {self.token}"}
        ref = f"BURST-{uuid.uuid4().hex[:12]}"
        ord_res = self.client.post(
            "/api/v1/orders",
            headers=headers,
            json={"order_reference": ref, "employee_reference": "BURST-EMP"},
        )
        if ord_res.status_code != 201:
            return
        oid = ord_res.json()["data"]["id"]
        with self.client.post(
            "/api/v1/reservations",
            headers={**headers, "Idempotency-Key": f"burst-{ref}"},
            json={"order_id": oid, "inventory_id": self.hot_sku_id, "quantity": 1},
            catch_response=True,
        ) as resp:
            if resp.status_code in (200, 201, 409, 429):
                resp.success()
            else:
                resp.failure(f"Unexpected HTTP {resp.status_code}")
