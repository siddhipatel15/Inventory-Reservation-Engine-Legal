"""Lightweight CLOSED / OPEN / HALF_OPEN circuit breaker for external dependencies."""

from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass
class CircuitBreaker:
    name: str
    failure_threshold: int = 3
    recovery_timeout_seconds: float = 30.0
    state: str = "CLOSED"
    failure_count: int = 0
    opened_at: float | None = field(default=None)

    def allow_request(self, *, now: float | None = None) -> bool:
        ts = time.monotonic() if now is None else now
        if self.state == "CLOSED":
            return True
        if self.state == "OPEN":
            if self.opened_at is not None and (ts - self.opened_at) >= self.recovery_timeout_seconds:
                self.state = "HALF_OPEN"
                return True
            return False
        return True  # HALF_OPEN allows probe request

    def record_success(self) -> None:
        self.failure_count = 0
        self.state = "CLOSED"
        self.opened_at = None

    def record_failure(self, *, now: float | None = None) -> None:
        ts = time.monotonic() if now is None else now
        self.failure_count += 1
        if self.failure_count >= self.failure_threshold:
            self.state = "OPEN"
            self.opened_at = ts
