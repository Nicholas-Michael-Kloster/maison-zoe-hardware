"""Canonical JSON serialization and deterministic SHA-256 receipt chaining."""

from __future__ import annotations

import copy
import hashlib
import json
from typing import Any

from .constants import (
    GENESIS_PREV_SHA256,
    GOVERNANCE_FLAGS_TEMPLATE,
    OperatingMode,
    RECEIPT_VERSION,
)

NONDETERMINISTIC_KEYS = frozenset(
    {
        "generated_at_utc",
        "timestamp_utc",
        "wall_clock_utc",
        "display_timestamp_utc",
    }
)

REQUIRED_RECEIPT_BODY_KEYS: tuple[str, ...] = (
    "receipt_version",
    "sequence_id",
    "mode",
    "topology",
    "stem_decision",
    "safety_checks",
    "governance_flags",
    "prev_receipt_sha256",
)


def strip_nondeterministic(obj: Any) -> Any:
    """Recursively strip display-only timestamp keys and normalize tuples to lists."""
    if isinstance(obj, dict):
        return {
            str(k): strip_nondeterministic(v)
            for k, v in obj.items()
            if k not in NONDETERMINISTIC_KEYS
        }
    if isinstance(obj, (list, tuple)):
        return [strip_nondeterministic(v) for v in obj]
    return obj


def canonical_json(payload: Any) -> str:
    """Serialize payload as sorted-key compact ASCII JSON without nondeterministic timestamps."""
    cleaned = strip_nondeterministic(payload)
    return json.dumps(
        cleaned,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )


def sha256_canonical(payload: Any) -> str:
    """Compute SHA-256 hex digest over canonical_json(payload)."""
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def _validate_governance_flags(flags: dict[str, Any] | None) -> dict[str, Any]:
    merged = dict(GOVERNANCE_FLAGS_TEMPLATE)
    if flags is not None:
        if not isinstance(flags, dict):
            raise ValueError("governance_flags must be a dict")
        for key, val in flags.items():
            if key not in GOVERNANCE_FLAGS_TEMPLATE:
                raise ValueError(f"Unexpected governance_flags key: {key!r}")
            expected = GOVERNANCE_FLAGS_TEMPLATE[key]
            if type(val) is not type(expected) or val != expected:
                raise ValueError(
                    f"Mandatory R5 governance invariant violated for {key!r}: "
                    f"expected {expected!r} ({type(expected).__name__}), "
                    f"got {val!r} ({type(val).__name__})"
                )
            merged[key] = val
    for key, expected in GOVERNANCE_FLAGS_TEMPLATE.items():
        val = merged.get(key)
        if type(val) is not type(expected) or val != expected:
            raise ValueError(
                f"Governance flag {key!r} must equal {expected!r} ({type(expected).__name__})"
            )
    return merged


def build_receipt(
    *,
    sequence_id: int,
    mode: OperatingMode | str,
    topology: dict[str, Any],
    stem_decision: dict[str, Any],
    safety_checks: dict[str, Any],
    prev_receipt_sha256: str = GENESIS_PREV_SHA256,
    governance_flags: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Construct a deterministic chained SHA-256 receipt."""
    if isinstance(sequence_id, bool) or not isinstance(sequence_id, int) or sequence_id < 1:
        raise ValueError(f"sequence_id must be an int >= 1, got {sequence_id!r}")
    mode_str = mode.value if isinstance(mode, OperatingMode) else str(mode)
    if mode_str not in (OperatingMode.TOGETHER.value, OperatingMode.SEPARATE.value):
        raise ValueError(f"Invalid mode: {mode_str!r}")
    if not isinstance(prev_receipt_sha256, str) or len(prev_receipt_sha256) != 64:
        raise ValueError("prev_receipt_sha256 must be a 64-character lowercase hex string")

    validated_flags = _validate_governance_flags(governance_flags)
    receipt_body = {
        "receipt_version": RECEIPT_VERSION,
        "sequence_id": sequence_id,
        "mode": mode_str,
        "topology": strip_nondeterministic(copy.deepcopy(topology)),
        "stem_decision": strip_nondeterministic(copy.deepcopy(stem_decision)),
        "safety_checks": strip_nondeterministic(copy.deepcopy(safety_checks)),
        "governance_flags": validated_flags,
        "prev_receipt_sha256": prev_receipt_sha256,
    }
    receipt_sha256 = sha256_canonical(receipt_body)
    return {**receipt_body, "receipt_sha256": receipt_sha256}


def verify_receipt(
    receipt: dict[str, Any],
    expected_prev_sha256: str | None = None,
) -> tuple[bool, list[str]]:
    """Verify receipt structure, R5 governance invariants, prev link, and SHA-256 digest."""
    errors: list[str] = []
    if not isinstance(receipt, dict):
        return False, ["receipt must be a dict"]

    for key in (*REQUIRED_RECEIPT_BODY_KEYS, "receipt_sha256"):
        if key not in receipt:
            errors.append(f"Missing required receipt key: {key}")
    if errors:
        return False, errors

    flags = receipt.get("governance_flags")
    if not isinstance(flags, dict) or set(flags.keys()) != set(GOVERNANCE_FLAGS_TEMPLATE.keys()):
        errors.append("governance_flags does not match mandatory R5 template")
    else:
        for key, expected in GOVERNANCE_FLAGS_TEMPLATE.items():
            val = flags.get(key)
            if type(val) is not type(expected) or val != expected:
                errors.append(
                    f"governance_flags[{key!r}] must be {expected!r} ({type(expected).__name__}), "
                    f"got {val!r} ({type(val).__name__})"
                )

    if expected_prev_sha256 is not None and receipt.get("prev_receipt_sha256") != expected_prev_sha256:
        errors.append(
            f"prev_receipt_sha256 mismatch: expected {expected_prev_sha256}, "
            f"got {receipt.get('prev_receipt_sha256')}"
        )

    body = {k: receipt[k] for k in REQUIRED_RECEIPT_BODY_KEYS}
    recomputed = sha256_canonical(body)
    if receipt.get("receipt_sha256") != recomputed:
        errors.append(
            f"receipt_sha256 mismatch: expected {recomputed}, got {receipt.get('receipt_sha256')}"
        )

    return len(errors) == 0, errors


def verify_receipt_chain(receipts: list[dict[str, Any]]) -> tuple[bool, list[str]]:
    """Verify an ordered list of chained receipts from genesis through tail."""
    errors: list[str] = []
    if not isinstance(receipts, list):
        return False, ["receipts must be a list"]

    prev_sha = GENESIS_PREV_SHA256
    for idx, rec in enumerate(receipts, start=1):
        if not isinstance(rec, dict):
            errors.append(f"Receipt #{idx} is not a dict")
            continue
        if rec.get("sequence_id") != idx:
            errors.append(f"Receipt #{idx} sequence_id mismatch: got {rec.get('sequence_id')!r}")
        ok, rec_errors = verify_receipt(rec, expected_prev_sha256=prev_sha)
        if not ok:
            for err in rec_errors:
                errors.append(f"Receipt #{idx}: {err}")
        prev_sha = str(rec.get("receipt_sha256", ""))

    return len(errors) == 0, errors


class ReceiptLedger:
    """Append-only deterministic receipt chain ledger."""

    def __init__(self) -> None:
        self._receipts: list[dict[str, Any]] = []

    @property
    def last_sha256(self) -> str:
        if not self._receipts:
            return GENESIS_PREV_SHA256
        return str(self._receipts[-1]["receipt_sha256"])

    @property
    def next_sequence_id(self) -> int:
        return len(self._receipts) + 1

    @property
    def chain(self) -> list[dict[str, Any]]:
        return copy.deepcopy(self._receipts)

    def emit(
        self,
        *,
        mode: OperatingMode | str,
        topology: dict[str, Any],
        stem_decision: dict[str, Any],
        safety_checks: dict[str, Any],
        governance_flags: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        receipt = build_receipt(
            sequence_id=self.next_sequence_id,
            mode=mode,
            topology=topology,
            stem_decision=stem_decision,
            safety_checks=safety_checks,
            prev_receipt_sha256=self.last_sha256,
            governance_flags=governance_flags,
        )
        ok, errs = verify_receipt(receipt, expected_prev_sha256=self.last_sha256)
        if not ok:
            raise ValueError(f"Internal receipt verification failed: {errs}")
        self._receipts.append(receipt)
        return copy.deepcopy(receipt)

    def verify(self) -> tuple[bool, list[str]]:
        return verify_receipt_chain(self._receipts)
