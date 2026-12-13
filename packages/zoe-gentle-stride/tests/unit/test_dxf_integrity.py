"""Unit tests for AutoCAD R12 DXF generation, non-overlapping dimensions, and R5 title blocks."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from gentle_stride.anthropometry import GROWTH_STAGES  # noqa: E402
from gentle_stride.dxf_writer import (  # noqa: E402
    DxfDocument,
    generate_all_dxf_sheets,
    validate_dxf_text,
)


class TestDxfIntegrity(unittest.TestCase):
    """Verify all 4 blueprint sheets across all 4 stages and adversarial collision checks."""

    def test_all_four_dxf_sheets_valid_and_r5_compliant(self) -> None:
        forbidden_prefix = "/home/" + "cowboy"
        with tempfile.TemporaryDirectory() as tmp_dir:
            for spec in GROWTH_STAGES:
                stage_dir = Path(tmp_dir) / spec.stage_id
                res = generate_all_dxf_sheets(stage_dir, stage_id=spec.stage_id)
                self.assertTrue(res["all_valid"], f"{spec.stage_id} failed")
                self.assertEqual(len(res["sheets"]), 4)

                for fname, info in res["sheets"].items():
                    path = Path(info["path"])
                    self.assertTrue(path.exists())
                    txt = path.read_text(encoding="ascii")
                    self.assertNotIn(forbidden_prefix, txt)

                    rep = validate_dxf_text(txt)
                    self.assertTrue(rep.is_valid, f"{spec.stage_id}/{fname} failed: {rep.errors}")
                    self.assertTrue(rep.is_ascii)
                    self.assertTrue(rep.even_line_count)
                    self.assertTrue(rep.has_required_sections)
                    self.assertTrue(rep.has_required_layers)
                    self.assertEqual(rep.overlapping_dimension_count, 0)
                    self.assertEqual(rep.overlapping_text_count, 0)
                    self.assertEqual(rep.out_of_bounds_count, 0)
                    self.assertEqual(rep.invalid_geometry_count, 0)
                    self.assertEqual(rep.unclosed_polylines, 0)
                    self.assertFalse(rep.has_non_finite)
                    self.assertFalse(rep.has_path_leak)
                    self.assertTrue(rep.has_r5_notice)

    def test_validator_catches_out_of_bounds_and_text_outline_overlaps(self) -> None:
        # 1. Out-of-bounds entity must fail validation
        doc_oob = DxfDocument()
        doc_oob.add_r5_title_block("OOB TEST", "Stage 2", 1, 1)
        doc_oob.add_line(20.0, 20.0, 415.0, 20.0, layer="OUTLINE")
        rep_oob = validate_dxf_text(doc_oob.to_dxf_text())
        self.assertFalse(rep_oob.is_valid)
        self.assertGreater(rep_oob.out_of_bounds_count, 0)

        # 2. TEXT overlapping OUTLINE geometry must fail validation
        doc_ov = DxfDocument()
        doc_ov.add_r5_title_block("OVERLAP TEST", "Stage 2", 1, 1)
        doc_ov.add_rect(80.0, 140.0, 60.0, 40.0, layer="OUTLINE")
        doc_ov.add_text(90.0, 155.0, "COLLIDING LABEL", height=3.5, layer="TEXT", check_overlap=False)
        rep_ov = validate_dxf_text(doc_ov.to_dxf_text())
        self.assertFalse(rep_ov.is_valid)
        self.assertGreater(rep_ov.overlapping_text_count, 0)

    def test_adversarial_coincident_dimensions_do_not_overlap(self) -> None:
        doc = DxfDocument()
        doc.add_r5_title_block("ADVERSARIAL COLLISION CHECK", "Stage 2", 1, 1)

        # 5 coincident linear dimensions on identical endpoints
        for k in range(5):
            doc.add_linear_dimension(
                (60.0, 110.0),
                (150.0, 110.0),
                normal_sign=1.0,
                base_offset=10.0,
                label=f"SPAN_{k}",
            )

        # 4 coincident radial dimensions on the same circle
        doc.add_circle(210.0, 180.0, 22.0)
        for k in range(4):
            doc.add_radial_dimension(
                (210.0, 180.0),
                22.0,
                angle_deg=45.0,
                label=f"RAD_{k}",
            )

        # Dimension near title block region must stay clear of title block
        doc.add_linear_dimension(
            (230.0, 110.0),
            (380.0, 110.0),
            normal_sign=1.0,
            base_offset=10.0,
            label="TOP_OF_TITLEBLOCK",
        )

        rep = validate_dxf_text(doc.to_dxf_text())
        self.assertTrue(rep.is_valid, f"Adversarial DXF failed: {rep.errors}")
        self.assertEqual(rep.dimension_text_count, 10)
        self.assertEqual(rep.overlapping_dimension_count, 0)


if __name__ == "__main__":
    unittest.main()
