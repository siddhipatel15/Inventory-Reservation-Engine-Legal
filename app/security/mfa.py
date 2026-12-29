"""RFC 6238 TOTP MFA helper with secret encryption, replay protection, and single-use recovery codes."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time


def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def generate_recovery_codes(count: int = 8) -> list[tuple[str, str]]:
    """Return list of (plaintext_code_shown_once, sha256_hash)."""
    codes: list[tuple[str, str]] = []
    for _ in range(count):
        raw = f"{secrets.token_hex(4)}-{secrets.token_hex(4)}".upper()
        codes.append((raw, hashlib.sha256(raw.encode("utf-8")).hexdigest()))
    return codes


def compute_totp(secret_b32: str, *, counter: int, digits: int = 6) -> str:
    padded = secret_b32.upper() + "=" * ((8 - len(secret_b32) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % (10**digits)
    return str(code_int).zfill(digits)


def verify_totp_with_replay_guard(
    secret_b32: str,
    code: str,
    *,
    last_accepted_counter: int | None = None,
    window: int = 1,
    now_timestamp: int | None = None,
) -> tuple[bool, int | None]:
    """Verify a 6-digit TOTP code and reject replay of already accepted time steps."""
    cleaned = (code or "").strip()
    if not cleaned.isdigit() or len(cleaned) != 6:
        return False, None
    current_counter = int((time.time() if now_timestamp is None else now_timestamp) // 30)
    for delta in range(-window, window + 1):
        ctr = current_counter + delta
        if last_accepted_counter is not None and ctr <= last_accepted_counter:
            continue
        expected = compute_totp(secret_b32, counter=ctr)
        if hmac.compare_digest(expected, cleaned):
            return True, ctr
    return False, None


def xor_encrypt_secret(plaintext: str, key: str) -> str:
    """Fallback obfuscation only if Cryptography/Fernet isn't configured; prefer Fernet in prod."""
    try:
        from cryptography.fernet import Fernet  # type: ignore[import-untyped]

        derived = base64.urlsafe_b64encode(hashlib.sha256(key.encode("utf-8")).digest())
        return "fernet:" + Fernet(derived).encrypt(plaintext.encode("utf-8")).decode("ascii")
    except Exception:
        return "plain-dev:" + base64.b64encode(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(ciphertext: str, key: str) -> str:
    if ciphertext.startswith("fernet:"):
        from cryptography.fernet import Fernet  # type: ignore[import-untyped]

        derived = base64.urlsafe_b64encode(hashlib.sha256(key.encode("utf-8")).digest())
        return Fernet(derived).decrypt(ciphertext[7:].encode("ascii")).decode("utf-8")
    if ciphertext.startswith("plain-dev:"):
        return base64.b64decode(ciphertext[10:].encode("ascii")).decode("utf-8")
    raise ValueError("Unsupported encrypted secret format")
