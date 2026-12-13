"""CLI entry point for jewelry_case_os (`python3 -m jewelry_case_os`)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from .constants import (
    DEFAULT_TAU,
    NON_CLINICAL_NOTICE,
    PACKAGE_VERSION,
    get_governance_flags,
)
from .system import JewelryCaseSystem, export_web_bundle


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jewelry_case_os",
        description=(
            "Pure-stdlib Modular Jewelry Case Bio-Inspired Body + Brain Simulator "
            "(Educational & Preclinical Research Prototype ONLY)."
        ),
    )
    parser.add_argument(
        "--mode",
        choices=("together", "separate"),
        default="together",
        help="Operating mode to demonstrate (default: together).",
    )
    parser.add_argument(
        "--prompt",
        default="Preclinical modular jewelry case safety and topology check",
        help="Prompt for Brain Puck Kloster A_tau(p) routing.",
    )
    parser.add_argument(
        "--tau",
        type=float,
        default=DEFAULT_TAU,
        help=f"Kloster A_tau(p) threshold in (0, 1) (default: {DEFAULT_TAU}).",
    )
    parser.add_argument(
        "--dialogue-track",
        choices=("book_club", "politics_of_bugs"),
        default=None,
        help="Optional offline dialogue track to run on Brain Puck.",
    )
    parser.add_argument(
        "--scenario",
        default=None,
        help="Optional dialogue scenario_id.",
    )
    parser.add_argument(
        "--choice",
        default=None,
        help="Optional dialogue choice_id (A/B/C).",
    )
    parser.add_argument(
        "--export-web",
        default=None,
        help="Optional output JSON path for export_web_bundle().",
    )
    parser.add_argument(
        "--audit",
        action="store_true",
        help="Include full safety & isolation audit breakdown.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit canonical indented JSON output.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    system = JewelryCaseSystem(tau=args.tau)
    if args.mode == "together":
        system.dock_all()
        step_result = system.step(prompt=args.prompt)
    else:
        step_result = system.step_separate("brain_puck", {"prompt": args.prompt, "tau": args.tau})

    dialogue_result: dict[str, Any] | None = None
    if args.dialogue_track or args.scenario:
        brain = system.modules["brain_puck"]
        dialogue_result = brain.run_dialogue(
            track=args.dialogue_track,
            scenario_id=args.scenario,
            choice_id=args.choice,
        )

    exported_path: str | None = None
    if args.export_web:
        export_web_bundle(args.export_web, tau=args.tau)
        exported_path = str(args.export_web)

    chain_verified, chain_errors = system.ledger.verify()
    safety_audit = system.run_safety_audit()

    output: dict[str, Any] = {
        "package_version": PACKAGE_VERSION,
        "non_clinical_notice": NON_CLINICAL_NOTICE,
        "governance_flags": get_governance_flags(),
        "mode": system.active_mode.value,
        "step_result": step_result,
        "safety_audit": safety_audit,
        "chain_verified": chain_verified,
        "chain_errors": chain_errors,
        "receipt": step_result["receipt"],
    }
    if dialogue_result is not None:
        output["dialogue_result"] = dialogue_result
    if exported_path is not None:
        output["exported_path"] = exported_path

    sys.stdout.write(json.dumps(output, sort_keys=True, indent=2, ensure_ascii=True) + "\n")
    return 0 if chain_verified and safety_audit["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
