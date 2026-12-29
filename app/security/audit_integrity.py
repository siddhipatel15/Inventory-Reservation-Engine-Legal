"""Tamper-evident canonical SHA-256 audit hash chaining and verification.

Important: Hash chaining makes unauthorized modification *tamper-evident*, not *tamper-proof*.
Store periodic checkpoints in an independently protected system to resist privileged rewriting.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

GENESIS_HASH = "0" * 64


def compute_audit_record_hash(
    *,
    chain_id: str,
    seq_number: int,
    prev_hash: str,
    payload_summary: dict[str, Any],
) -> str:
    canonical = json.dumps(
        {
            "chain_id": chain_id,
            "seq_number": seq_number,
            "prev_hash": prev_hash,
            "payload": payload_summary,
        },
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify_audit_chain(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Verify sequence continuity, previous hash links, and SHA-256 record hashes."""
    expected_prev = GENESIS_HASH
    expected_seq = 1
    for rec in records:
        if rec["seq_number"] != expected_seq:
            return {
                "valid": False,
                "checked": expected_seq - 1,
                "error": f"Sequence gap/mismatch at expected={expected_seq}, got={rec['seq_number']}",
            }
        if rec["prev_hash"] != expected_prev:
            return {
                "valid": False,
                "checked": expected_seq - 1,
                "error": f"Broken prev_hash link at seq={expected_seq}",
            }
        recomputed = compute_audit_record_hash(
            chain_id=rec["chain_id"],
            seq_number=rec["seq_number"],
            prev_hash=rec["prev_hash"],
            payload_summary=rec["payload_summary"],
        )
        if recomputed != rec["record_hash"]:
            return {
                "valid": False,
                "checked": expected_seq - 1,
                "error": f"Record hash mismatch (tampering detected) at seq={expected_seq}",
            }
        expected_prev = rec["record_hash"]
        expected_seq += 1
    return {"valid": True, "checked": len(records), "error": None}
