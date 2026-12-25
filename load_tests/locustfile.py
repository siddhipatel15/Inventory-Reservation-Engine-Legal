"""Locust load test simulating mixed browsing and concurrent inventory reservations.

Set LOAD_TEST_EMAIL and LOAD_TEST_PASSWORD in the environment before running.
"""

from __future__ import annotations

import os
import random
import uuid

from locust import HttpUser, between, task


class InventoryUser(HttpUser):
    wait_time = between(0.2, 1.0)
    token: str | None = None
    product_ids: list[str] = []

    def on_start(self) -> None:
        email = os.getenv("LOAD_TEST_EMAIL", "staff@firm.example.test")
        password = os.getenv("LOAD_TEST_PASSWORD", "")
        if not password:
            return
        res = self.client.post("/api/v1/auth/login", json={"email": email, "password": password})
        if res.status_code == 200:
            self.token = res.json()["data"]["access_token"]
            inv = self.client.get("/api/v1/inventory?page=1&page_size=20", headers=self._headers())
            if inv.status_code == 200:
                self.product_ids = [item["id"] for item in inv.json()["data"]["items"]]

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers: dict[str, str] = {}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if extra:
            headers.update(extra)
        return headers

    @task(4)
    def browse_inventory(self) -> None:
        if not self.token:
            return
        self.client.get("/api/v1/inventory?page=1&page_size=20", headers=self._headers())

    @task(2)
    def create_and_reserve(self) -> None:
        if not self.token or not self.product_ids:
            return
        order_ref = f"LOAD-{uuid.uuid4().hex[:12]}"
        ord_res = self.client.post(
            "/api/v1/orders",
            headers=self._headers(),
            json={"order_reference": order_ref, "employee_reference": "LOAD-EMP"},
        )
        if ord_res.status_code != 201:
            return
        order_id = ord_res.json()["data"]["id"]
        inv_id = random.choice(self.product_ids)
        with self.client.post(
            "/api/v1/reservations",
            headers=self._headers({"Idempotency-Key": f"idem-{order_ref}"}),
            json={"order_id": order_id, "inventory_id": inv_id, "quantity": 1},
            catch_response=True,
        ) as resp:
            # Expected stock conflict (409) and rate limit (429) are tracked separately from 5xx.
            if resp.status_code in (200, 201, 409, 429):
                resp.success()
            else:
                resp.failure(f"Unexpected status {resp.status_code}")
