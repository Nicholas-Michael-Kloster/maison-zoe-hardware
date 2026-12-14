"""Unit tests for R5 safety framing, stdlib-only AST enforcement, and hygiene."""

from __future__ import annotations

import ast
from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src" / "gentle_stride"
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from gentle_stride import safety  # noqa: E402


class TestSafetyAndStdlib(unittest.TestCase):
    """Verify R5 regulatory invariants, formatters, and pure-stdlib imports."""

    def test_pure_stdlib_ast_imports(self) -> None:
        py_files = sorted(SRC_DIR.glob("*.py"))
        self.assertGreaterEqual(len(py_files), 7)
        allowed = set(sys.stdlib_module_names) | {"gentle_stride"}

        for py_file in py_files:
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top_pkg = alias.name.split(".")[0]
                        self.assertIn(
                            top_pkg,
                            allowed,
                            f"Non-stdlib import {alias.name!r} in {py_file.name}",
                        )
                elif isinstance(node, ast.ImportFrom):
                    if node.level == 0 and node.module is not None:
                        top_pkg = node.module.split(".")[0]
                        self.assertIn(
                            top_pkg,
                            allowed,
                            f"Non-stdlib from-import {node.module!r} in {py_file.name}",
                        )

    def test_safety_flags_exact_and_isolated(self) -> None:
        expected = {
            "executed": False,
            "clinical_action_authorized": False,
            "medical_device_cleared": False,
            "cure_claim": False,
            "sentience_claimed": False,
            "tokens_used": 0,
        }
        self.assertEqual(safety.SAFETY_FLAGS, expected)

        copy_flags = safety.get_safety_flags()
        self.assertEqual(copy_flags, expected)
        copy_flags["executed"] = True
        self.assertFalse(safety.SAFETY_FLAGS["executed"])

        banner_data = safety.format_html_banner_data()
        banner_data["flags"]["cure_claim"] = True
        self.assertFalse(safety.SAFETY_FLAGS["cure_claim"])

        meta = safety.build_safety_metadata(hardware_output_emitted=False)
        self.assertFalse(meta["hardware_output_emitted"])
        with self.assertRaises(ValueError):
            safety.build_safety_metadata(hardware_output_emitted=True)

    def test_oversight_entities_and_formatters(self) -> None:
        required_entities = (
            "licensed pediatric neurologists",
            "orthopedic surgeons",
            "Certified Prosthetist-Orthotists (CPO)",
            "physical therapists",
            "FDA/IRB regulatory oversight",
        )
        self.assertIn(
            "Open-Source Educational & Preclinical Biomechanics Research Prototype",
            safety.PRECLINICAL_NOTICE,
        )
        self.assertIn(
            "Open-Source Educational & Preclinical Biomechanics Research Prototype",
            safety.format_text_banner(),
        )
        for text in (
            safety.CLINICAL_OVERSIGHT_DISCLAIMER,
            safety.format_text_banner(),
        ):
            for entity in required_entities:
                self.assertIn(entity, text)

        dxf_lines = safety.format_dxf_notice_lines(max_chars=78)
        self.assertGreaterEqual(len(dxf_lines), 6)
        for line in dxf_lines:
            self.assertTrue(line.isascii(), f"Non-ASCII DXF line: {line!r}")
            self.assertLessEqual(len(line), 78, f"DXF line exceeds 78 chars: {line!r}")
        joined = "\n".join(dxf_lines)
        for entity in required_entities:
            self.assertIn(entity, joined)
        for k, v in safety.SAFETY_FLAGS.items():
            self.assertIn(f"{k}={v}", joined)

        footer = safety.format_slide_footer()
        self.assertIn("FDA/IRB regulatory oversight", footer)
        self.assertIn("executed=False", footer)

    def test_workspace_hygiene_no_md_or_home_path_leaks(self) -> None:
        md_files = [p for p in REPO_ROOT.rglob("*.md") if ".pytest_cache" not in p.parts and p != REPO_ROOT / "README.md"]
        self.assertEqual(md_files, [], f"Forbidden markdown files in repo: {md_files}")

        forbidden_prefix = "/home/" + "cowboy"
        for folder in (REPO_ROOT / "src", REPO_ROOT / "tests"):
            for path in folder.rglob("*.py"):
                content = path.read_text(encoding="utf-8")
                self.assertNotIn(
                    forbidden_prefix,
                    content,
                    f"Forbidden home path leak found in {path.relative_to(REPO_ROOT)}",
                )


if __name__ == "__main__":
    unittest.main()
