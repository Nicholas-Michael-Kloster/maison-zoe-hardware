"""CLI runner for zoe-jewelry-case opaque-box 4-tier E2E suite and --self-check."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import ast
import json
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from e2e_tests.common.contract_adapter import RUNTIME_OPTIONS, E2EContractError
from e2e_tests.common.hygiene_oracle import find_markdown_files, scan_home_path_leaks
from e2e_tests.common.toolchain import probe_toolchain, sanitize_path_for_report
from e2e_tests.registry import FEATURES, select_tests, validate_registry_thresholds
from e2e_tests.test_self_check import SELF_CHECKS


def _run_self_check(verbose: bool = False) -> tuple[bool, dict[str, Any]]:
    e2e_dir = REPO_ROOT / "e2e_tests"
    results: list[dict[str, Any]] = []
    ok = True

    # 1. Syntax / AST + in-memory bytecode compile check for all .py files in e2e_tests/
    py_files = sorted(e2e_dir.rglob("*.py"))
    for pf in py_files:
        src = pf.read_text(encoding="utf-8")
        ast.parse(src, filename=pf.name)
        compile(src, pf.name, "exec")
    if verbose:
        print(f"[SELF-CHECK] Compiled & AST-parsed {len(py_files)} Python files cleanly")

    # 2. Registry threshold & feature coverage check
    counts = validate_registry_thresholds()
    if verbose:
        print(
            f"[SELF-CHECK] Registry verified: total={counts['total']} "
            f"(T1={counts['tier1']}, T2={counts['tier2']}, T3={counts['tier3']}, T4={counts['tier4']})"
        )

    # 3. Suite hygiene check (zero .md, zero home path leaks in e2e_tests/)
    e2e_mds = find_markdown_files(e2e_dir)
    if e2e_mds:
        raise AssertionError(f"Markdown files forbidden in e2e_tests/: {e2e_mds}")
    e2e_leaks = scan_home_path_leaks(e2e_dir, include_e2e=True)
    if e2e_leaks:
        raise AssertionError(f"Home path leaks in e2e_tests/: {e2e_leaks}")
    if verbose:
        print("[SELF-CHECK] e2e_tests/ hygiene clean (0 .md files, 0 home-path leaks)")

    # 4. Run synthetic fixture checks for every oracle & harness
    for sc_id, desc, fn in SELF_CHECKS:
        t0 = time.monotonic()
        try:
            fn()
            dt = time.monotonic() - t0
            results.append({"id": sc_id, "status": "PASS", "duration_s": round(dt, 3), "description": desc})
            if verbose:
                print(f"  PASS {sc_id}: {desc} ({dt:.2f}s)")
        except Exception as exc:
            ok = False
            dt = time.monotonic() - t0
            results.append(
                {
                    "id": sc_id,
                    "status": "FAIL",
                    "duration_s": round(dt, 3),
                    "description": desc,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            print(f"  FAIL {sc_id}: {desc} -> {type(exc).__name__}: {exc}")

    tc_info = probe_toolchain()
    summary = {
        "mode": "self-check",
        "ok": ok,
        "py_files_checked": len(py_files),
        "registry_counts": counts,
        "toolchain": tc_info,
        "self_checks": results,
    }
    return ok, summary


def _run_tiers(
    tier: str,
    feature: str | None,
    verbose: bool = False,
) -> tuple[bool, dict[str, Any]]:
    cases = select_tests(tier=tier, feature=feature)
    results: list[dict[str, Any]] = []
    passed = 0
    failed = 0
    by_tier: dict[int, dict[str, int]] = {}
    by_feature: dict[str, dict[str, int]] = {}

    for tc in cases:
        t0 = time.monotonic()
        status = "PASS"
        error_code = ""
        error_msg = ""
        try:
            tc.runner()
            passed += 1
        except E2EContractError as exc:
            status = "FAIL"
            error_code = exc.error_code
            error_msg = str(exc)
            failed += 1
        except AssertionError as exc:
            status = "FAIL"
            error_code = "ASSERTION_FAILED"
            error_msg = str(exc) or "AssertionError"
            failed += 1
        except Exception as exc:
            status = "FAIL"
            error_code = type(exc).__name__.upper()
            error_msg = str(exc)
            failed += 1

        dt = time.monotonic() - t0
        by_tier.setdefault(tc.tier, {"pass": 0, "fail": 0})
        by_feature.setdefault(tc.feature_id, {"pass": 0, "fail": 0})
        if status == "PASS":
            by_tier[tc.tier]["pass"] += 1
            by_feature[tc.feature_id]["pass"] += 1
            if verbose:
                print(f"PASS {tc.test_id} [{tc.feature_id}] {tc.description} ({dt:.2f}s)")
        else:
            by_tier[tc.tier]["fail"] += 1
            by_feature[tc.feature_id]["fail"] += 1
            print(f"FAIL {tc.test_id} [{tc.feature_id}] ({error_code}): {error_msg}")

        results.append(
            {
                "test_id": tc.test_id,
                "tier": tc.tier,
                "feature_id": tc.feature_id,
                "features": list(tc.features),
                "description": tc.description,
                "status": status,
                "error_code": error_code,
                "error": error_msg,
                "duration_s": round(dt, 4),
            }
        )

    print(
        f"\nSummary (tier={tier}, feature={feature or 'ALL'}): "
        f"{passed}/{len(cases)} PASSED, {failed} FAILED"
    )
    for t_num in sorted(by_tier):
        st = by_tier[t_num]
        print(f"  Tier {t_num}: {st['pass']} pass, {st['fail']} fail")

    ok = failed == 0 and len(cases) > 0
    report = {
        "mode": "e2e",
        "tier": tier,
        "feature": feature,
        "ok": ok,
        "total": len(cases),
        "passed": passed,
        "failed": failed,
        "by_tier": {str(k): v for k, v in sorted(by_tier.items())},
        "by_feature": {k: by_feature[k] for k in sorted(by_feature)},
        "results": results,
    }
    return ok, report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Opaque-box 4-tier E2E test runner for zoe-jewelry-case."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--tier",
        choices=["1", "2", "3", "4", "all"],
        help="Execute E2E test tier(s) against repository artifacts.",
    )
    group.add_argument(
        "--self-check",
        action="store_true",
        help="Validate suite syntax, 210-test registry thresholds, hygiene, and synthetic oracles.",
    )
    parser.add_argument(
        "--feature",
        choices=sorted(FEATURES.keys()),
        help="Optional feature filter (F01..F18).",
    )
    parser.add_argument(
        "--check-pages",
        action="store_true",
        help="Enable live GitHub Pages HTTP 200 checks in F18/T4-10.",
    )
    parser.add_argument(
        "--json-report",
        type=str,
        default=None,
        help="Optional path to write JSON summary report.",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose output.")

    args = parser.parse_args(argv)
    RUNTIME_OPTIONS["check_pages"] = bool(args.check_pages)

    if args.self_check:
        ok, payload = _run_self_check(verbose=args.verbose)
    else:
        ok, payload = _run_tiers(tier=args.tier, feature=args.feature, verbose=args.verbose)

    if args.json_report:
        out_path = Path(args.json_report)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        if args.verbose:
            print(f"Wrote JSON report: {sanitize_path_for_report(out_path)}")

    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
