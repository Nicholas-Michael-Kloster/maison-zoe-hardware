#!/usr/bin/env python3
"""Opaque-box 4-tier E2E test runner for zoe-gentle-stride."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time
import traceback

sys.dont_write_bytecode = True

if __package__ in (None, ""):
    _REPO_PARENT = str(Path(__file__).resolve().parents[2])
    if _REPO_PARENT not in sys.path:
        sys.path.insert(0, _REPO_PARENT)
    from tests.e2e.oracles import default_repo_root
    from tests.e2e.self_test import SELF_TESTS
    from tests.e2e.tier1_feature_coverage import TIER1_TESTS
    from tests.e2e.tier2_boundary_corner import TIER2_TESTS
    from tests.e2e.tier3_cross_feature import TIER3_TESTS
    from tests.e2e.tier4_real_world import TIER4_TESTS
else:
    from .oracles import default_repo_root
    from .self_test import SELF_TESTS
    from .tier1_feature_coverage import TIER1_TESTS
    from .tier2_boundary_corner import TIER2_TESTS
    from .tier3_cross_feature import TIER3_TESTS
    from .tier4_real_world import TIER4_TESTS


TIER_REGISTRY = {
    1: TIER1_TESTS,
    2: TIER2_TESTS,
    3: TIER3_TESTS,
    4: TIER4_TESTS,
}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="run_e2e.py",
        description="Opaque-box 4-tier E2E test runner for zoe-gentle-stride.",
    )
    parser.add_argument(
        "--tier",
        action="append",
        type=int,
        choices=[1, 2, 3, 4],
        help="Run a specific E2E tier (repeatable, e.g. --tier 1 --tier 2).",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Run all 4 E2E tiers (128 tests).",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run synthetic fixture self-tests for oracles, runner, browser, and PPTX harnesses.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON results to stdout.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print per-test status details.",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Override target repository root (default: auto-detected from script path).",
    )
    args = parser.parse_args(argv)
    if not args.all and not args.tier and not args.self_test:
        parser.error("Explicit mode selector required: specify --tier {1,2,3,4}, --all, or --self-test")
    if args.self_test and (args.all or args.tier):
        parser.error("--self-test cannot be combined with --tier or --all")
    return args


def execute_cases(cases: list[tuple[int | str, str, str, str, object]], root: Path, *, verbose: bool, json_mode: bool) -> dict:
    results: list[dict] = []
    passed = 0
    failed = 0
    errors = 0
    t0 = time.monotonic()

    for tier_label, test_id, feature, desc, fn in cases:
        start = time.monotonic()
        status = "pass"
        details = ""
        try:
            msg = fn(root)
            details = str(msg) if msg else desc
            passed += 1
        except AssertionError as exc:
            status = "fail"
            details = str(exc) or desc
            failed += 1
        except Exception as exc:  # noqa: BLE001
            status = "error"
            details = f"{type(exc).__name__}: {exc}"
            if verbose:
                details += "\n" + traceback.format_exc()
            errors += 1
        dur = round(time.monotonic() - start, 4)
        entry = {
            "tier": tier_label,
            "id": test_id,
            "feature": feature,
            "description": desc,
            "status": status,
            "duration_s": dur,
            "details": details,
        }
        results.append(entry)
        if not json_mode and (verbose or status != "pass"):
            tag = "PASS" if status == "pass" else ("FAIL" if status == "fail" else "ERR ")
            print(f"[{tag}] {test_id} ({feature}) [{dur:.2f}s]: {details}")

    total_dur = round(time.monotonic() - t0, 4)
    return {
        "summary": {
            "total": len(cases),
            "passed": passed,
            "failed": failed,
            "errors": errors,
            "duration_s": total_dur,
        },
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    root = (args.root if args.root is not None else default_repo_root()).resolve()

    if args.self_test:
        mode = "self-test"
        tiers_requested: list[int] = []
        cases = [(0, tid, feat, desc, fn) for (tid, feat, desc, fn) in SELF_TESTS]
    else:
        mode = "tiers"
        tiers_requested = [1, 2, 3, 4] if args.all else sorted(set(args.tier or []))
        cases = []
        for t in tiers_requested:
            for tid, feat, desc, fn in TIER_REGISTRY[t]:
                cases.append((t, tid, feat, desc, fn))

    run_data = execute_cases(cases, root, verbose=args.verbose, json_mode=args.json)
    payload = {
        "suite": "zoe-gentle-stride-e2e",
        "mode": mode,
        "root": str(root),
        "tiers_requested": tiers_requested,
        **run_data,
    }

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        s = payload["summary"]
        print(
            f"\nSummary ({mode}): total={s['total']} passed={s['passed']} "
            f"failed={s['failed']} errors={s['errors']} duration={s['duration_s']:.2f}s"
        )

    s = payload["summary"]
    return 0 if (s["failed"] == 0 and s["errors"] == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
