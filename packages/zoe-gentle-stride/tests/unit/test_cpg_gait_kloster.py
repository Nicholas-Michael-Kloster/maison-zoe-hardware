"""Unit tests for spinal CPG oscillator, stumble recovery, and Kloster A_tau(p)."""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
import subprocess
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from gentle_stride.anthropometry import GROWTH_STAGES  # noqa: E402
from gentle_stride.cpg_sim import run_simulation  # noqa: E402


class TestCpgGaitAndKloster(unittest.TestCase):
    """Verify RK4 CPG anti-phase stability, stumble recovery, and Kloster gating."""

    def test_nominal_gait_across_all_stages_and_interpolated(self) -> None:
        cases = [(s.stage_id, None) for s in GROWTH_STAGES] + [("stage2_lower_primary", 6.2)]
        for stage_id, age in cases:
            res = run_simulation(stage_id=stage_id, age_years=age, duration_s=7.0)
            safety = res["safety"]
            self.assertFalse(safety["executed"])
            self.assertFalse(safety["clinical_action_authorized"])
            self.assertFalse(safety["medical_device_cleared"])
            self.assertFalse(safety["cure_claim"])
            self.assertFalse(safety["sentience_claimed"])
            self.assertEqual(safety["tokens_used"], 0)
            self.assertFalse(safety["hardware_output_emitted"])

            rec = res["recovery_metrics"]
            self.assertFalse(rec["stumble_applied"])
            self.assertLess(rec["final_phase_error_rad"], 0.10)
            self.assertGreaterEqual(rec["min_knee_angle_deg"], 0.0)
            self.assertGreaterEqual(rec["left_duty_cycle"], 0.45)
            self.assertLessEqual(rec["left_duty_cycle"], 0.65)
            self.assertGreaterEqual(rec["right_duty_cycle"], 0.45)
            self.assertLessEqual(rec["right_duty_cycle"], 0.65)

            for frame in res["time_series"]:
                self.assertGreaterEqual(frame["l_knee_deg"], 0.0)
                self.assertGreaterEqual(frame["r_knee_deg"], 0.0)
                for k, v in frame.items():
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        self.assertTrue(math.isfinite(v), f"Non-finite {k} in {stage_id}")

    def test_stumble_perturbation_recovery_and_anti_hyperextension(self) -> None:
        res = run_simulation(
            stage_id="stage2_lower_primary",
            duration_s=8.0,
            stumble_time_s=3.0,
            stumble_magnitude=0.65,
            tau=0.75,
        )
        rec = res["recovery_metrics"]
        self.assertTrue(rec["stumble_applied"])
        self.assertTrue(rec["settled"])
        self.assertGreater(rec["peak_phase_error_rad"], 0.30)
        self.assertLessEqual(rec["settled_within_cycles"], 3.0)
        self.assertLess(rec["final_phase_error_rad"], 0.10)
        self.assertGreaterEqual(rec["min_knee_angle_deg"], 0.0)
        self.assertGreater(rec["knee_stop_engaged_count"], 0)

    def test_kloster_gate_identity_strict_inequality_and_monotonicity(self) -> None:
        res_lo = run_simulation(stumble_time_s=3.0, tau=0.30)
        res_mid = run_simulation(stumble_time_s=3.0, tau=0.75)
        res_hi = run_simulation(stumble_time_s=3.0, tau=0.99)

        for res in (res_lo, res_mid, res_hi):
            kg = res["kloster_gate"]
            expected_a = sum(1 for x in kg["X"] if kg["p"][x] > kg["tau"])
            self.assertEqual(kg["A_tau"], expected_a)

        self.assertGreaterEqual(res_lo["kloster_gate"]["A_tau"], res_mid["kloster_gate"]["A_tau"])
        self.assertGreaterEqual(res_mid["kloster_gate"]["A_tau"], res_hi["kloster_gate"]["A_tau"])

        # Strict '>' boundary test: tau equal to every reported score must match A_tau identically
        for pv in res_mid["kloster_gate"]["p"].values():
            res_eq = run_simulation(
                stage_id="stage2_lower_primary",
                stumble_time_s=3.0,
                stumble_magnitude=0.65,
                tau=pv,
            )
            kg_eq = res_eq["kloster_gate"]
            self.assertEqual(
                kg_eq["A_tau"],
                sum(1 for v in kg_eq["p"].values() if v > pv),
                f"Kloster A_tau mismatch at boundary tau={pv}",
            )

    def test_late_stumble_window_reports_unsettled(self) -> None:
        res = run_simulation(
            stage_id="stage2_lower_primary",
            duration_s=8.0,
            stumble_time_s=7.95,
            stumble_magnitude=0.65,
        )
        rec = res["recovery_metrics"]
        self.assertTrue(rec["stumble_applied"])
        self.assertFalse(rec["settled"])
        expected_cycles = round((8.0 - 7.95) * res["stage"]["cadence_hz"], 4)
        self.assertEqual(rec["settled_within_cycles"], expected_cycles)
        self.assertEqual(res["kloster_gate"]["p"]["stumble_recovery_margin"], 0.0)

    def test_adversarial_stumble_and_invalid_inputs(self) -> None:
        res_ext = run_simulation(stumble_time_s=2.5, stumble_magnitude=3.0, duration_s=9.0)
        self.assertGreaterEqual(res_ext["recovery_metrics"]["min_knee_angle_deg"], 0.0)
        self.assertTrue(math.isfinite(res_ext["recovery_metrics"]["final_phase_error_rad"]))

        for kwargs in (
            {"dt": 0.0},
            {"dt": 0.5},
            {"cadence_hz": -1.0},
            {"tau": 1.5},
            {"stage_id": "invalid_stage"},
            {"duration_s": True},
            {"dt": True},
            {"cadence_hz": True},
            {"stumble_time_s": True},
            {"stumble_magnitude": True},
            {"tau": True},
            {"age_years": True},
            {"dynamic_factor": True},
            {"tau": False},
            {"dynamic_factor": False},
        ):
            with self.assertRaises(ValueError):
                run_simulation(**kwargs)  # type: ignore[arg-type]

    def test_cli_json_subprocess(self) -> None:
        env = dict(os.environ)
        env["PYTHONPATH"] = str(REPO_ROOT / "src")
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "gentle_stride.cpg_sim",
                "--stage",
                "stage2_lower_primary",
                "--stumble-at",
                "3.0",
                "--json",
            ],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        payload = json.loads(proc.stdout)
        self.assertFalse(payload["safety"]["executed"])
        self.assertFalse(payload["safety"]["clinical_action_authorized"])
        self.assertFalse(payload["safety"]["medical_device_cleared"])
        self.assertFalse(payload["safety"]["cure_claim"])
        self.assertFalse(payload["safety"]["sentience_claimed"])
        self.assertEqual(payload["safety"]["tokens_used"], 0)
        self.assertFalse(payload["safety"]["hardware_output_emitted"])
        self.assertTrue(payload["recovery_metrics"]["stumble_applied"])


if __name__ == "__main__":
    unittest.main()
