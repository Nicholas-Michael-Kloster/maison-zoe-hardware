#!/usr/bin/env python3
"""Automated tests for Zoe Smart Biomechanical Textiles & 3-Tier SIM Socket CAD."""

from __future__ import annotations

import json
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import smart_textiles as st  # noqa: E402


class TestSmartTextiles(unittest.TestCase):
    def test_laplace_pressure_and_child_safe_defaults(self) -> None:
        demo = st.run_wearable_suite_demo()
        for k in ("medical_device_cleared", "clinical_action_authorized", "cure_claim", "sentience_claimed", "executed"):
            self.assertIs(demo["safety"][k], False)
        self.assertEqual(demo["safety"]["tokens_used"], 0)
        for name, item in demo["cases"].items():
            self.assertEqual(item["comfort_band"], "COMFY_CHILD_SAFE", f"{name} exceeded comfort band: {item}")
            self.assertTrue(item["flush_fit"], f"{name} SIM tier not flush: {item}")
            self.assertGreaterEqual(item["overall_comfort_pct"], 80.0)

    def test_excessive_strain_triggers_loosen_fit_warning(self) -> None:
        res = st.simulate_garment_skin_interface(
            textile_id="spacer_mesh_footwear",
            zone_id="fingertip_glove",
            limb_radius_mm=9.0,
            circumferential_strain_pct=35.0,
            sim_tier="standard",
        )
        self.assertEqual(res["mechanics"]["comfort_band"], "EXCESSIVE_LOOSEN_FIT")
        self.assertFalse(res["sim_socket"]["flush_fit"])

    def test_three_watertight_sim_stls_dxf_and_hygiene(self) -> None:
        cad_dir = ROOT / "cad"
        man = json.loads((cad_dir / "cad_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(len(man["parts"]), 3)
        for p in man["parts"]:
            self.assertTrue(p["watertight_manifold"])
            self.assertEqual(p["open_edges"], 0)
            self.assertEqual(p["non_manifold_edges"], 0)
            self.assertEqual(p["degenerate_tris"], 0)
            stl_b = (cad_dir / p["file"]).read_bytes()
            n_tris = struct.unpack("<I", stl_b[80:84])[0]
            self.assertEqual(len(stl_b), 84 + n_tris * 50)

        dxf = (cad_dir / "zoe_sim_textile_sockets.dxf").read_text(encoding="utf-8")
        self.assertIn("AC1009", dxf)
        self.assertIn("STANDARD 25x15 MM", dxf)
        self.assertIn("NANO 12.3x8.3 MM", dxf)

        stray_md = [p for p in ROOT.rglob("*.md") if ".pytest_cache" not in p.parts and p != ROOT / "README.md"]
        self.assertEqual(stray_md, [])
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        private_prefix = "/" + "home/" + "cowboy"
        self.assertNotIn(private_prefix, html)
        self.assertNotRegex(html, r"<(script|link)[^>]+https?://")


if __name__ == "__main__":
    unittest.main()
