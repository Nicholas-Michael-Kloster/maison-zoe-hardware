"""Canonical JSON, deterministic SHA-256 receipt chain, and R5 governance oracle."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

HEX64_RE = re.compile(r"^[0-9a-f]{64}$")

REQUIRED_RECEIPT_KEYS = (
    "receipt_version",
    "sequence_id",
    "mode",
    "topology",
    "stem_decision",
    "safety_checks",
    "governance_flags",
    "prev_receipt_sha256",
    "receipt_sha256",
)

MANDATORY_R5_FLAGS: dict[str, Any] = {
    "medical_device_cleared": False,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "sentience_claimed": False,
    "executed": False,
    "tokens_used": 0,
}

TIMESTAMP_EXCLUDE_KEYS = ("timestamp", "display_timestamp", "created_at", "generated_at")


def canonical_json(obj: Any) -> str:
    """Serialize object deterministically matching PROJECT.md contract."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def compute_receipt_sha256(receipt: dict[str, Any]) -> str:
    """Compute canonical SHA-256 digest of a receipt payload excluding receipt_sha256."""
    payload = {
        k: v
        for k, v in receipt.items()
        if k != "receipt_sha256" and k not in TIMESTAMP_EXCLUDE_KEYS
    }
    return hashlib.sha256(canonical_json(payload).encode("ascii")).hexdigest()


def assert_r5_flags(flags: dict[str, Any], context: str = "governance_flags") -> None:
    """Strictly assert all 6 mandatory R5 non-clinical/offline flags."""
    if not isinstance(flags, dict):
        raise AssertionError(f"{context}: expected dict, got {type(flags).__name__}")
    for key, expected in MANDATORY_R5_FLAGS.items():
        if key not in flags:
            raise AssertionError(f"{context}: missing mandatory R5 flag '{key}'")
        actual = flags[key]
        if isinstance(expected, bool):
            if actual is not expected:
                raise AssertionError(f"{context}.{key}: expected {expected!r}, got {actual!r}")
        else:
            if isinstance(actual, bool) or actual != expected:
                raise AssertionError(f"{context}.{key}: expected {expected!r}, got {actual!r}")


def verify_receipt(receipt: dict[str, Any], check_digest: bool = True) -> None:
    """Validate receipt schema, 64-hex SHA-256 format, digest integrity, and R5 flags."""
    if not isinstance(receipt, dict):
        raise AssertionError(f"Receipt must be dict, got {type(receipt).__name__}")
    for key in REQUIRED_RECEIPT_KEYS:
        if key not in receipt:
            raise AssertionError(f"Receipt missing required key: {key}")

    digest = receipt["receipt_sha256"]
    if not isinstance(digest, str) or not HEX64_RE.match(digest):
        raise AssertionError(f"Invalid receipt_sha256 format: {digest!r}")

    prev = receipt["prev_receipt_sha256"]
    if prev is not None and prev != "" and not (isinstance(prev, str) and HEX64_RE.match(prev)):
        raise AssertionError(f"Invalid prev_receipt_sha256 format: {prev!r}")

    if check_digest:
        recomputed = compute_receipt_sha256(receipt)
        if recomputed != digest:
            raise AssertionError(
                f"Receipt SHA-256 mismatch: stored={digest}, recomputed={recomputed}"
            )

    assert_r5_flags(receipt["governance_flags"], context="receipt.governance_flags")


def verify_receipt_chain(receipts: list[dict[str, Any]], check_digest: bool = True) -> None:
    """Verify contiguous sequence_id and prev_receipt_sha256 linking across receipts."""
    if not receipts:
        raise AssertionError("Receipt chain must be non-empty")
    for idx, rec in enumerate(receipts):
        verify_receipt(rec, check_digest=check_digest)
        seq = rec["sequence_id"]
        if isinstance(seq, bool) or not isinstance(seq, int):
            raise AssertionError(f"Invalid sequence_id type: {seq!r}")
        if idx > 0:
            prev_rec = receipts[idx - 1]
            if seq != prev_rec["sequence_id"] + 1:
                raise AssertionError(
                    f"Non-contiguous sequence_id: {prev_rec['sequence_id']} -> {seq}"
                )
            if rec["prev_receipt_sha256"] != prev_rec["receipt_sha256"]:
                raise AssertionError(
                    f"Broken chain at seq {seq}: "
                    f"prev={rec['prev_receipt_sha256']} != prior={prev_rec['receipt_sha256']}"
                )
