"""Unit tests for pediatric growth anthropometry, tolerances, and structural SF."""

from __future__ import annotations

import math
from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from gentle_stride.anthropometry import (  # noqa: E402
    GROWTH_STAGES,
    compute_structural_loads,
    get_stage,
    interpolate_stage,
)


class TestAnthropometryAndLoads(unittest.TestCase):
    """Verify 4 growth stages, continuous interpolation, and SF >= 4.0 / >= 2.0 invariants."""

    def test_four_canonical_overlapping_stages(self) -> None:
        self.assertEqual(len(GROWTH_STAGES), 4)
        for idx in range(len(GROWTH_STAGES) - 1):
            curr_s = GROWTH_STAGES[idx]
            next_s = GROWTH_STAGES[idx + 1]
            self.assertLess(curr_s.rep_age_yr, next_s.rep_age_yr)
            self.assertLess(curr_s.design_mass_kg, next_s.design_mass_kg)
            self.assertLess(curr_s.tibial_nom_mm, next_s.tibial_nom_mm)
            self.assertLess(curr_s.femoral_nom_mm, next_s.femoral_nom_mm)
            self.assertLess(curr_s.foot_nom_mm, next_s.foot_nom_mm)
            self.assertGreaterEqual(curr_s.age_max_yr, next_s.age_min_yr)

        for spec in GROWTH_STAGES:
            fetched = get_stage(spec.stage_id)
            self.assertEqual(fetched, spec)
            self.assertAlmostEqual(
                spec.cuff_calf_inner_diam_mm,
                spec.calf_limb_diam_mm + 2.0 * spec.liner_allowance_mm,
                places=6,
            )
            self.assertAlmostEqual(
                spec.cuff_thigh_inner_diam_mm,
                spec.thigh_limb_diam_mm + 2.0 * spec.liner_allowance_mm,
                places=6,
            )

        with self.assertRaises(ValueError):
            get_stage("nonexistent_stage")

    def test_continuous_interpolation_monotonic_and_bounds(self) -> None:
        ages = [2.0 + 0.25 * k for k in range(43)]  # 2.0 to 12.5 inclusive
        prev_tibial = 0.0
        prev_mass = 0.0
        for age in ages:
            spec = interpolate_stage(age)
            self.assertGreaterEqual(spec.tibial_nom_mm, prev_tibial)
            self.assertGreaterEqual(spec.design_mass_kg, prev_mass)
            prev_tibial = spec.tibial_nom_mm
            prev_mass = spec.design_mass_kg

        for bad_age in (1.5, 13.0, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                interpolate_stage(bad_age)

    def test_structural_loads_safety_factors_and_tolerances(self) -> None:
        specs = list(GROWTH_STAGES) + [interpolate_stage(4.2), interpolate_stage(9.7)]
        for spec in specs:
            loads = compute_structural_loads(spec, dynamic_factor=3.0)
            self.assertGreaterEqual(loads["sf_static"], 4.0)
            self.assertGreaterEqual(loads["sf_dynamic"], 2.0)
            self.assertAlmostEqual(loads["F_gait_N"], 1.8 * loads["W_N"], places=6)
            self.assertAlmostEqual(loads["F_dyn_N"], 3.0 * loads["W_N"], places=6)
            self.assertGreater(loads["blade_deflection_gait_mm"], 0.0)
            self.assertGreater(loads["blade_energy_gait_j"], 0.0)
            self.assertGreater(loads["blade_energy_dyn_j"], loads["blade_energy_gait_j"])

            tol = loads["tolerances"]
            self.assertEqual(tol["strut_radial_clearance_mm"], 0.25)
            self.assertGreater(tol["strut_mmc_mm"], 0.0)
            self.assertEqual(tol["pinch_guard_gap_mm"], 0.40)
            self.assertGreater(tol["pinch_guard_mmc_mm"], 0.0)
            self.assertLess(tol["pinch_guard_lmc_mm"], 1.0)
            self.assertEqual(tol["coupler_clearance_mm"], 0.20)
            self.assertGreater(tol["coupler_mmc_mm"], 0.0)
            self.assertEqual(tol["liner_allowance_mm"], 6.0)
            self.assertTrue(all(math.isfinite(v) for v in tol.values()))

        with self.assertRaises(ValueError):
            compute_structural_loads(GROWTH_STAGES[0], dynamic_factor=0.0)
        with self.assertRaises(ValueError):
            compute_structural_loads(GROWTH_STAGES[0], dynamic_factor=-2.0)

    def test_bool_inputs_rejected_with_value_error(self) -> None:
        for bad_bool in (True, False):
            with self.assertRaises(ValueError):
                interpolate_stage(bad_bool)  # type: ignore[arg-type]
            with self.assertRaises(ValueError):
                compute_structural_loads(GROWTH_STAGES[0], dynamic_factor=bad_bool)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
