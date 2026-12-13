"""Full 210-test catalog and coverage threshold validator for zoe-jewelry-case E2E suite."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from e2e_tests.test_tier1_features import TIER1_TESTS
from e2e_tests.test_tier2_boundaries import TIER2_TESTS
from e2e_tests.test_tier3_pairwise import TIER3_TESTS
from e2e_tests.test_tier4_workflows import TIER4_TESTS

FEATURES: dict[str, str] = {
    "F01": "Universal 72 mm 3-Lead Twist-Lock Bus & Registry (ZJC-BAY-72-3L)",
    "F02": "Cognitive Brain Puck (A_tau(p), 9-Sister Honeycomb, Book Club & Politics of Bugs)",
    "F03": "Sensory Head Dome (Spectral/Acoustic + 2x4 Braille)",
    "F04": "Modular Torso Hub (7-Port Power/Bus Distribution & Fault Isolation)",
    "F05": "Spinal CPG Core Spine (Coupled Oscillator Rhythmogenesis)",
    "F06": "Gentle-Touch Arms L/R (Passive 1.5-3.0 N Force Cap)",
    "F07": "Assistive Stride Legs L/R (Growth-Adjustable Passive Energy-Return)",
    "F08": "Together vs. Separate State Isolation (ModuleSandbox)",
    "F09": "Deterministic SHA-256 Receipts, R5 Safety Flags & Web Export",
    "F10": "Heirloom Jewelry-Case Organizer Tray & Lid CAD (<= 220 mm)",
    "F11": "Universal 72 mm Twist-Lock Torso Docking Hub CAD",
    "F12": "Detachable Cognitive Brain Puck Enclosure CAD",
    "F13": "Sensory Head Dome Shell CAD",
    "F14": "Standardized Limb/Spine Bayonet Coupler Ring CAD",
    "F15": "DXF, SCAD, Watertight STL, Stack-Up, BOM, PRINT_GUIDE.txt, 300 DPI PNG",
    "F16": "Zero-CDN Interactive index.html & viewer.html",
    "F17": "Visually Verified .pptx Presentation & README.txt",
    "F18": "Workspace Invariants & Publication Readiness",
}


@dataclass(frozen=True)
class TestCase:
    test_id: str
    tier: int
    feature_id: str
    features: tuple[str, ...]
    description: str
    runner: Callable[[], None]


def build_registry() -> list[TestCase]:
    """Build and return the complete 210-test catalog."""
    cases: list[TestCase] = []
    for tid, fid, desc, fn in TIER1_TESTS:
        cases.append(TestCase(tid, 1, fid, (fid,), desc, fn))
    for tid, fid, desc, fn in TIER2_TESTS:
        cases.append(TestCase(tid, 2, fid, (fid,), desc, fn))
    for tid, fids, desc, fn in TIER3_TESTS:
        cases.append(TestCase(tid, 3, fids[0], fids, desc, fn))
    for tid, fids, desc, fn in TIER4_TESTS:
        cases.append(TestCase(tid, 4, fids[0], fids, desc, fn))
    return cases


ALL_TESTS: list[TestCase] = build_registry()


def validate_registry_thresholds(cases: list[TestCase] | None = None) -> dict[str, object]:
    """Enforce SCOPE.md minimum thresholds across all 18 features and 4 tiers."""
    items = cases if cases is not None else ALL_TESTS
    seen_ids: set[str] = set()
    for tc in items:
        if tc.test_id in seen_ids:
            raise AssertionError(f"Duplicate test_id in registry: {tc.test_id}")
        seen_ids.add(tc.test_id)
        for fid in tc.features:
            if fid not in FEATURES:
                raise AssertionError(f"Unknown feature_id {fid} in {tc.test_id}")

    t1 = [tc for tc in items if tc.tier == 1]
    t2 = [tc for tc in items if tc.tier == 2]
    t3 = [tc for tc in items if tc.tier == 3]
    t4 = [tc for tc in items if tc.tier == 4]

    for fid in FEATURES:
        c1 = sum(1 for tc in t1 if tc.feature_id == fid)
        c2 = sum(1 for tc in t2 if tc.feature_id == fid)
        if c1 < 5:
            raise AssertionError(f"Feature {fid} has {c1} < 5 Tier 1 tests")
        if c2 < 5:
            raise AssertionError(f"Feature {fid} has {c2} < 5 Tier 2 tests")

    if len(t1) < 90:
        raise AssertionError(f"Tier 1 count {len(t1)} < 90")
    if len(t2) < 90:
        raise AssertionError(f"Tier 2 count {len(t2)} < 90")
    if len(t3) < 18:
        raise AssertionError(f"Tier 3 count {len(t3)} < 18")
    if len(t4) < 9:
        raise AssertionError(f"Tier 4 count {len(t4)} < 9")
    if len(items) < 207:
        raise AssertionError(f"Total registered count {len(items)} < 207")

    return {
        "features": len(FEATURES),
        "tier1": len(t1),
        "tier2": len(t2),
        "tier3": len(t3),
        "tier4": len(t4),
        "total": len(items),
    }


def select_tests(
    cases: list[TestCase] | None = None,
    tier: str = "all",
    feature: str | None = None,
) -> list[TestCase]:
    """Filter test cases by tier ('1'|'2'|'3'|'4'|'all') and optional feature ID."""
    items = cases if cases is not None else ALL_TESTS
    if tier != "all":
        tier_num = int(tier)
        items = [tc for tc in items if tc.tier == tier_num]
    if feature:
        if feature not in FEATURES:
            raise ValueError(f"Unknown feature '{feature}'. Expected one of {sorted(FEATURES)}")
        items = [tc for tc in items if feature in tc.features]
    return items
