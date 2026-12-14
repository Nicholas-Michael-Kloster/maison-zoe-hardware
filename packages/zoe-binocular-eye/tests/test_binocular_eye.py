#!/usr/bin/env python3
"""Automated tests for Zoe Binocular Co-Learning Eye Pair + Twin Optical Pod CAD."""

from __future__ import annotations

import json
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import binocular_eye as be  # noqa: E402


class TestBinocularEye(unittest.TestCase):
    def test_eye_learns_from_partner_and_reduces_error(self) -> None:
        demo = be.run_demo_scenarios()
        s1 = demo["scenario_1_eye_teaches_eye"]
        self.assertGreater(s1["error_reduction_pct"], 85.0)
        self.assertEqual(s1["learned_shift_x"], 2)
        self.assertLess(s1["calibrated_right_rmse_after"], 0.05)

    def test_cross_eye_gap_filling_recovers_full_vision(self) -> None:
        demo = be.run_demo_scenarios()
        s2 = demo["scenario_2_cross_eye_gap_fill"]
        self.assertEqual(s2["coverage_ratio"], 1.0)
        self.assertGreater(s2["gaps_filled_by_right"], 50)
        self.assertGreater(s2["gaps_filled_by_left"], 20)
        self.assertLess(s2["fused_rmse_vs_ground_truth"], 0.001)

    def test_solo_eye_monocular_micro_parallax_balance(self) -> None:
        demo = be.run_demo_scenarios()
        s3 = demo["scenario_3_one_eye_solo_balance"]
        self.assertEqual(s3["depth_mode"], "MONOCULAR_MICRO_PARALLAX_BALANCE")
        self.assertEqual(s3["balance_weights"]["left"], 0.0)
        self.assertEqual(s3["balance_weights"]["right"], 1.0)
        self.assertEqual(s3["coverage_ratio"], 1.0)
        self.assertGreater(s3["estimated_depth_m"], 0.1)

    def test_bci_schema_safety_and_cad_watertight_hygiene(self) -> None:
        scene = be.make_scene_grid()
        rl, ml = be.degrade_eye_view(scene)
        rr, mr = be.degrade_eye_view(scene)
        out = be.BinocularEyePair().step(rl, ml, rr, mr)
        frame = out["bci_benchtop_frame"]
        self.assertEqual(frame["channel_count"], 32)
        self.assertEqual(len(frame["channel_rates_hz"]), 32)
        self.assertTrue(all(0.0 <= r <= 120.0 for r in frame["channel_rates_hz"]))
        for k in ("medical_device_cleared", "neural_implant_interface_cleared", "clinical_action_authorized", "cure_claim", "sentience_claimed", "executed"):
            self.assertIs(frame[k], False)
        self.assertEqual(frame["tokens_used"], 0)

        cad_dir = ROOT / "cad"
        man = json.loads((cad_dir / "cad_manifest.json").read_text(encoding="utf-8"))
        topo = man["topology"]
        self.assertTrue(topo["watertight_manifold"])
        self.assertEqual(topo["open_edges"], 0)
        self.assertEqual(topo["non_manifold_edges"], 0)
        self.assertEqual(topo["degenerate_tris"], 0)

        stl_b = (cad_dir / "zoe_binocular_pod.stl").read_bytes()
        n_tris = struct.unpack("<I", stl_b[80:84])[0]
        self.assertEqual(len(stl_b), 84 + n_tris * 50)

        dxf_t = (cad_dir / "zoe_binocular_pod.dxf").read_text(encoding="utf-8")
        self.assertIn("AC1009", dxf_t)
        self.assertIn("EOF", dxf_t)

        # Hygiene: zero stray .md files (allow package root README.md, ignore .pytest_cache), zero external CDNs, zero private home path strings
        stray_md = [p for p in ROOT.rglob("*.md") if ".pytest_cache" not in p.parts and p != ROOT / "README.md"]
        self.assertEqual(stray_md, [])
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        private_prefix = "/" + "home/" + "cowboy"
        self.assertNotIn(private_prefix, html)
        self.assertNotRegex(html, r"<(script|link)[^>]+https?://")


if __name__ == "__main__":
    unittest.main()
