"""Webhook SSRF protection, HMAC-SHA256 timestamped signatures, and scoped API key hashing."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import secrets
import socket
import time
from urllib.parse import urlparse


def generate_api_key() -> tuple[str, str, str]:
    """Generate a scoped API key returning (plaintext_shown_once, prefix, sha256_hash)."""
    raw = f"lv_{secrets.token_urlsafe(32)}"
    return raw, raw[:10], hashlib.sha256(raw.encode("utf-8")).hexdigest()


def verify_api_key_hash(raw_key: str, expected_hash: str) -> bool:
    computed = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
    return hmac.compare_digest(computed, expected_hash)


def sign_webhook_payload(secret: str, payload_bytes: bytes, *, timestamp: int | None = None) -> tuple[str, str]:
    """Return (timestamp_str, hex_hmac_sha256) signature header pair."""
    ts = str(int(time.time()) if timestamp is None else int(timestamp))
    message = ts.encode("utf-8") + b"." + payload_bytes
    sig = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return ts, sig


def verify_webhook_signature(
    secret: str, payload_bytes: bytes, *, timestamp: str, signature: str, tolerance_seconds: int = 300
) -> bool:
    """Constant-time verification with replay-window enforcement."""
    try:
        ts_int = int(timestamp)
    except ValueError:
        return False
    if abs(int(time.time()) - ts_int) > tolerance_seconds:
        return False
    _, expected = sign_webhook_payload(secret, payload_bytes, timestamp=ts_int)
    return hmac.compare_digest(expected, signature)


def _is_forbidden_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_webhook_url(url: str, *, allow_http_dev: bool = False, resolve_dns: bool = False) -> tuple[bool, str]:
    """Block SSRF destinations: non-HTTPS (in prod), loopback, private, and cloud metadata IPs."""
    parsed = urlparse((url or "").strip())
    allowed_schemes = ("https", "http") if allow_http_dev else ("https",)
    if parsed.scheme.lower() not in allowed_schemes:
        return False, "Webhook URL must use HTTPS."
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False, "Webhook URL must include a hostname."
    if host in {"localhost", "metadata.google.internal", "169.254.169.254"}:
        return False, "Destination host is blocked by SSRF policy."

    # Check literal IP address directly.
    try:
        ip_obj = ipaddress.ip_address(host)
        if _is_forbidden_ip(ip_obj):
            return False, "Private, loopback, or link-local IP destinations are blocked."
        return True, "ok"
    except ValueError:
        pass

    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, parsed.port or 443, proto=socket.IPPROTO_TCP)
            for info in infos:
                resolved = ipaddress.ip_address(info[4][0])
                if _is_forbidden_ip(resolved):
                    return False, "Resolved IP is blocked by SSRF policy."
        except socket.gaierror:
            return False, "Unable to resolve webhook hostname."

    return True, "ok"
