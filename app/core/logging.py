"""Structured JSON logging with request ID propagation and secret redaction."""

from __future__ import annotations

import json
import logging
import re
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

_EXTRA_FIELDS = (
    "operation",
    "inventory_id",
    "order_id",
    "reservation_id",
    "user_id",
    "actor_id",
    "outcome",
    "error_code",
    "processed_count",
    "released_count",
    "failed_count",
    "published_count",
    "attempt",
    "status_code",
    "duration_ms",
)

_SENSITIVE_PATTERN = re.compile(
    r"(?i)(authorization|password|secret|token|cookie|api[_-]?key|credential|dsn)"
    r"(\s*[:=]\s*|\s+bearer\s+)([^\s,;\"'}]+)"
)


def redact_sensitive_text(text: str) -> str:
    """Redact common credential/token patterns from free-form log messages."""
    return _SENSITIVE_PATTERN.sub(r"\1\2[REDACTED]", text)


class JsonLogFormatter(logging.Formatter):
    """Formats log records as single-line structured JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_sensitive_text(record.getMessage()),
            "request_id": request_id_var.get(),
        }
        for field in _EXTRA_FIELDS:
            value = getattr(record, field, None)
            if value is not None:
                payload[field] = str(value) if not isinstance(value, int | float | bool) else value

        if record.exc_info:
            payload["exception"] = redact_sensitive_text(self.formatException(record.exc_info))

        return json.dumps(payload, ensure_ascii=False)


def configure_logging(log_level: str = "INFO") -> None:
    """Configure root logger with structured JSON output to stdout."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonLogFormatter())

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(log_level.upper())

    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Return a named application logger."""
    return logging.getLogger(name)
