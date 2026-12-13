"""Synthetic fixture self-verification for all E2E oracles and harnesses."""

from __future__ import annotations

import copy
import json
import tempfile
from pathlib import Path
from typing import Callable

import numpy as np

from e2e_tests.common.browser_harness import (
    EphemeralStaticServer,
    _is_local_url,
    run_playwright_session,
)
from e2e_tests.common.contract_adapter import E2EContractError
from e2e_tests.common.deck_oracle import inspect_png, inspect_pptx, render_pptx_to_pngs
from e2e_tests.common.dxf_scad_oracle import parse_dxf, validate_scad
from e2e_tests.common.hygiene_oracle import (
    find_markdown_files,
    scan_forbidden_references,
    scan_home_path_leaks,
    scan_web_static_cdn_autoplay,
)
from e2e_tests.common.receipt_oracle import (
    assert_r5_flags,
    compute_receipt_sha256,
    verify_receipt_chain,
)
from e2e_tests.common.stl_oracle import analyze_stl_topology, write_synthetic_binary_stl
from e2e_tests.common.toolchain import ensure_extra_site_packages


def _unit_cube_triangles(scale: float = 10.0) -> np.ndarray:
    """Return (12, 3, 3) outward-CCW triangles for a closed [0, scale]^3 box."""
    s = float(scale)
    verts = np.array(
        [
            [0.0, 0.0, 0.0],  # 0
            [s, 0.0, 0.0],    # 1
            [s, s, 0.0],      # 2
            [0.0, s, 0.0],    # 3
            [0.0, 0.0, s],    # 4
            [s, 0.0, s],      # 5
            [s, s, s],        # 6
            [0.0, s, s],      # 7
        ],
        dtype=np.float32,
    )
    faces = [
        (0, 2, 1), (0, 3, 2),  # bottom (-Z)
        (4, 5, 6), (4, 6, 7),  # top (+Z)
        (0, 1, 5), (0, 5, 4),  # front (-Y)
        (2, 3, 7), (2, 7, 6),  # back (+Y)
        (0, 4, 7), (0, 7, 3),  # left (-X)
        (1, 2, 6), (1, 6, 5),  # right (+X)
    ]
    return np.array([[verts[a], verts[b], verts[c]] for a, b, c in faces], dtype=np.float32)


def self_check_stl_oracle() -> None:
    cube = _unit_cube_triangles(10.0)
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        valid_p = write_synthetic_binary_stl(root / "valid.stl", cube)
        res_ok = analyze_stl_topology(valid_p)
        assert res_ok["watertight_ok"] is True
        assert res_ok["open_edges"] == 0
        assert res_ok["non_manifold_edges"] == 0
        assert res_ok["degenerate_triangles"] == 0
        assert abs(res_ok["signed_volume_mm3"] - 1000.0) < 1e-2
        assert res_ok["fits_220mm"] is True

        # Open edge: drop 1 triangle
        open_p = write_synthetic_binary_stl(root / "open.stl", cube[:-1])
        res_open = analyze_stl_topology(open_p)
        assert res_open["open_edges"] > 0 and res_open["watertight_ok"] is False

        # Non-manifold: duplicate 1 triangle
        nm_tris = np.concatenate([cube, cube[:1]], axis=0)
        nm_p = write_synthetic_binary_stl(root / "non_manifold.stl", nm_tris)
        res_nm = analyze_stl_topology(nm_p)
        assert res_nm["non_manifold_edges"] > 0 and res_nm["watertight_ok"] is False

        # Degenerate: zero-area triangle
        deg_tri = np.array([[[0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [1.0, 0.0, 0.0]]], dtype=np.float32)
        deg_p = write_synthetic_binary_stl(root / "degen.stl", np.concatenate([cube, deg_tri], axis=0))
        res_deg = analyze_stl_topology(deg_p)
        assert res_deg["degenerate_triangles"] > 0 and res_deg["watertight_ok"] is False

        # Inverted winding: negative signed volume
        inv_tris = cube[:, [0, 2, 1], :]
        inv_p = write_synthetic_binary_stl(root / "inverted.stl", inv_tris)
        res_inv = analyze_stl_topology(inv_p)
        assert res_inv["signed_volume_mm3"] < 0 and res_inv["watertight_ok"] is False

        # Over-220mm envelope
        big_p = write_synthetic_binary_stl(root / "big.stl", _unit_cube_triangles(225.0))
        res_big = analyze_stl_topology(big_p)
        assert res_big["fits_220mm"] is False


def self_check_receipt_oracle() -> None:
    flags = {
        "medical_device_cleared": False,
        "clinical_action_authorized": False,
        "cure_claim": False,
        "sentience_claimed": False,
        "executed": False,
        "tokens_used": 0,
    }
    r1 = {
        "receipt_version": "1.0",
        "sequence_id": 1,
        "mode": "TOGETHER",
        "topology": {"docked": ["BRAIN"]},
        "stem_decision": {"tier": "gear1_eliza", "a_tau": 0.04},
        "safety_checks": {"power_budget_ok": True},
        "governance_flags": dict(flags),
        "prev_receipt_sha256": "0" * 64,
    }
    r1["receipt_sha256"] = compute_receipt_sha256(r1)
    r2 = {
        "receipt_version": "1.0",
        "sequence_id": 2,
        "mode": "SEPARATE",
        "topology": {"docked": []},
        "stem_decision": {"tier": "gear1_eliza", "a_tau": 0.02},
        "safety_checks": {"power_budget_ok": True},
        "governance_flags": dict(flags),
        "prev_receipt_sha256": r1["receipt_sha256"],
    }
    r2["receipt_sha256"] = compute_receipt_sha256(r2)
    verify_receipt_chain([r1, r2], check_digest=True)

    # Tamper detection
    bad = copy.deepcopy(r2)
    bad["mode"] = "TAMPERED"
    try:
        verify_receipt_chain([r1, bad], check_digest=True)
        raise AssertionError("Tampered receipt should fail verification")
    except AssertionError:
        pass

    # Sequence gap detection (1 -> 3 with re-linked hash must be rejected)
    r3_gap = {
        "receipt_version": "1.0",
        "sequence_id": 3,
        "mode": "SEPARATE",
        "topology": {"docked": []},
        "stem_decision": {"tier": "gear1_eliza", "a_tau": 0.02},
        "safety_checks": {"power_budget_ok": True},
        "governance_flags": dict(flags),
        "prev_receipt_sha256": r1["receipt_sha256"],
    }
    r3_gap["receipt_sha256"] = compute_receipt_sha256(r3_gap)
    try:
        verify_receipt_chain([r1, r3_gap], check_digest=True)
        raise AssertionError("Sequence ID gap (1 -> 3) should fail verification")
    except AssertionError:
        pass

    # Bad R5 flag detection
    bad_flags = dict(flags, medical_device_cleared=True)
    try:
        assert_r5_flags(bad_flags)
        raise AssertionError("Tampered governance flag should fail")
    except AssertionError:
        pass


def self_check_dxf_scad_oracle() -> None:
    valid_dxf = "\n".join(
        [
            "0", "SECTION", "2", "HEADER",
            "9", "$ACADVER", "1", "AC1009",
            "9", "$INSUNITS", "70", "4",
            "9", "$MEASUREMENT", "70", "1",
            "0", "ENDSEC",
            "0", "SECTION", "2", "TABLES",
            "0", "TABLE", "2", "LAYER",
            "0", "LAYER", "2", "OUTLINE",
            "0", "ENDTAB", "0", "ENDSEC",
            "0", "SECTION", "2", "ENTITIES",
            "0", "LINE", "8", "OUTLINE", "10", "0.0", "20", "0.0", "11", "72.0", "21", "0.0",
            "0", "TEXT", "8", "OUTLINE", "10", "5.0", "20", "5.0", "1", "Educational Research Prototype ONLY",
            "0", "ENDSEC", "0", "EOF",
        ]
    ) + "\n"
    bad_dxf = valid_dxf.replace("0\nLINE\n8\nOUTLINE", "0\nLINE\n8\nUNDEF_LAYER")

    valid_scad = "// Open-Source Educational Research Prototype ONLY\ninclude <zjc_params.scad>\ncylinder(h=12, d=58);\n"
    bad_scad = "include <zjc_params.scad>\nmodule broken() { cylinder(h=12, d=58); \n"

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        dxf_ok = root / "ok.dxf"
        dxf_ok.write_text(valid_dxf, encoding="utf-8")
        p_ok = parse_dxf(dxf_ok)
        assert p_ok["acadver"] == "AC1009" and p_ok["insunits"] == 4 and p_ok["measurement"] == 1
        assert not p_ok["undefined_layers"]

        dxf_bad = root / "bad.dxf"
        dxf_bad.write_text(bad_dxf, encoding="utf-8")
        p_bad = parse_dxf(dxf_bad)
        assert "UNDEF_LAYER" in p_bad["undefined_layers"]

        scad_ok = root / "ok.scad"
        scad_ok.write_text(valid_scad, encoding="utf-8")
        s_ok = validate_scad(scad_ok)
        assert s_ok["balanced"] and s_ok["has_include"] and s_ok["has_csg"] and s_ok["has_r5_notice"]

        scad_bad = root / "bad.scad"
        scad_bad.write_text(bad_scad, encoding="utf-8")
        s_bad = validate_scad(scad_bad)
        assert not s_bad["balanced"]

        # Commented-out include must not pass has_include
        scad_commented = root / "commented_inc.scad"
        scad_commented.write_text(
            "// include <zjc_params.scad>\n// Educational Research Prototype ONLY\ncube([10,10,10]);\n",
            encoding="utf-8",
        )
        s_cmt = validate_scad(scad_commented, expected_include="zjc_params.scad")
        assert s_cmt["has_include"] is False

        # Non-integer $INSUNITS and $MEASUREMENT must raise E2EContractError("VALIDATION_ERROR", ...)
        for bad_var, bad_txt in (
            ("$INSUNITS", valid_dxf.replace("9\n$INSUNITS\n70\n4", "9\n$INSUNITS\n70\nNOT_INT")),
            ("$MEASUREMENT", valid_dxf.replace("9\n$MEASUREMENT\n70\n1", "9\n$MEASUREMENT\n70\nBAD_VAL")),
        ):
            dxf_bad_int = root / f"bad_{bad_var.strip('$')}.dxf"
            dxf_bad_int.write_text(bad_txt, encoding="utf-8")
            try:
                parse_dxf(dxf_bad_int)
                raise AssertionError(f"Non-integer {bad_var} should fail parse_dxf")
            except E2EContractError as exc:
                assert exc.error_code == "VALIDATION_ERROR"


def self_check_browser_harness() -> None:
    assert _is_local_url("http://127.0.0.1:8080/ok.js") is True
    assert _is_local_url("http://localhost:8000/ok.js") is True
    assert _is_local_url("http://[::1]:8000/ok.js") is True
    assert _is_local_url("http://127.0.0.1.evil.example/x.js") is False
    assert _is_local_url("http://localhost.evil.example/x.js") is False

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "data.json").write_text(json.dumps({"ok": True, "tau": 0.08}), encoding="utf-8")
        (root / "ok.html").write_text(
            "<!doctype html><html><body><h1 id='h'>OK</h1>"
            "<script>fetch('./data.json').then(r=>r.json()).then(d=>{document.getElementById('h').textContent='tau:'+d.tau;});</script>"
            "</body></html>",
            encoding="utf-8",
        )
        (root / "cdn.html").write_text(
            "<!doctype html><html><body>"
            "<script src='https://example.invalid/bad.js'></script>"
            "<script src='http://127.0.0.1.invalid/evil.js'></script>"
            "<script src='//cdn.example.invalid/proto_rel.js'></script>"
            "</body></html>",
            encoding="utf-8",
        )
        (root / "err.html").write_text(
            "<!doctype html><html><body><audio autoplay></audio>"
            "<script>console.error('synthetic console err'); throw new Error('synthetic page err');</script>"
            "</body></html>",
            encoding="utf-8",
        )
        (root / "file_offline.html").write_text(
            "<!doctype html><html><body><div id='out'></div>"
            "<script>window.ZJC_INLINE={ok:true}; document.getElementById('out').textContent='OFFLINE_OK';</script>"
            "</body></html>",
            encoding="utf-8",
        )

        with EphemeralStaticServer(root) as srv:
            r_ok = run_playwright_session(srv.url("ok.html"))
            assert r_ok["status"] == 200 and not r_ok["console_errors"] and not r_ok["page_errors"]
            assert not r_ok["external_requests"] and r_ok["autoplay_count"] == 0

            r_cdn = run_playwright_session(srv.url("cdn.html"), block_external=True)
            assert any("example.invalid" in u for u in r_cdn["external_requests"])
            assert any("127.0.0.1.invalid" in u for u in r_cdn["external_requests"])
            assert any("cdn.example.invalid" in u for u in r_cdn["external_requests"])

            r_err = run_playwright_session(srv.url("err.html"))
            assert r_err["autoplay_count"] == 1
            assert len(r_err["console_errors"]) >= 1
            assert len(r_err["page_errors"]) >= 1

        r_file = run_playwright_session((root / "file_offline.html").resolve().as_uri())
        assert not r_file["page_errors"]


def self_check_deck_oracle() -> None:
    ensure_extra_site_packages()
    from PIL import Image
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Inches

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        pptx_ok = root / "ok.pptx"
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        # Full-slide (>=85% area) background shape must NOT trigger overlap_issues
        bg = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), prs.slide_width, prs.slide_height)
        bg.fill.solid()
        tb1 = slide.shapes.add_textbox(Inches(0.5), Inches(0.5), Inches(8.0), Inches(1.2))
        tb1.text_frame.text = "zoe-jewelry-case Educational Research Prototype ONLY"
        tb2 = slide.shapes.add_textbox(Inches(0.5), Inches(2.5), Inches(8.0), Inches(1.5))
        tb2.text_frame.text = "72 mm Twist-Lock Standard | medical_device_cleared=False"
        prs.save(str(pptx_ok))

        info = inspect_pptx(pptx_ok)
        assert info["slide_count"] == 1
        assert not info["overlap_issues"] and not info["off_slide_issues"]

        pngs = render_pptx_to_pngs(pptx_ok, root / "renders", dpi=150)
        assert len(pngs) == 1
        pi = inspect_png(pngs[0])
        assert pi["width"] > 1000 and pi["non_blank"]

        # Negative overlap detection (text vs text)
        pptx_ov = root / "overlap.pptx"
        prs2 = Presentation()
        s2 = prs2.slides.add_slide(prs2.slide_layouts[6])
        s2.shapes.add_textbox(Inches(1.0), Inches(1.0), Inches(5.0), Inches(2.0)).text_frame.text = "Box A"
        s2.shapes.add_textbox(Inches(1.2), Inches(1.2), Inches(5.0), Inches(2.0)).text_frame.text = "Box B"
        prs2.save(str(pptx_ov))
        ov_info = inspect_pptx(pptx_ov)
        assert len(ov_info["overlap_issues"]) >= 1

        # Negative picture-over-text overlap detection
        pic_path = root / "test_img.png"
        Image.new("RGB", (64, 64), (200, 40, 40)).save(pic_path)
        pptx_pic_ov = root / "pic_overlap.pptx"
        prs3 = Presentation()
        s3 = prs3.slides.add_slide(prs3.slide_layouts[6])
        s3.shapes.add_textbox(Inches(1.0), Inches(1.0), Inches(4.0), Inches(2.0)).text_frame.text = "Covered Text"
        s3.shapes.add_picture(str(pic_path), Inches(1.0), Inches(1.0), Inches(4.0), Inches(2.0))
        prs3.save(str(pptx_pic_ov))
        pic_ov_info = inspect_pptx(pptx_pic_ov)
        assert len(pic_ov_info["overlap_issues"]) >= 1


def self_check_hygiene_oracle() -> None:
    synthetic_home = "/" + "home/" + "alice_synthetic"
    synthetic_media = "/" + "media/" + "bob_synthetic/research"
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "README.txt").write_text("Clean educational prototype.\n", encoding="utf-8")
        assert find_markdown_files(root) == []
        assert scan_home_path_leaks(root) == []
        assert scan_forbidden_references(root) == []

        (root / "leak.md").write_text("# forbidden markdown\n", encoding="utf-8")
        (root / "bad.txt").write_text(f"leaked {synthetic_home} and {synthetic_media}\n", encoding="utf-8")
        write_synthetic_binary_stl(
            root / "bad.stl",
            _unit_cube_triangles(10.0),
            header_bytes=f"BAD_{synthetic_home}".encode("ascii"),
        )
        assert find_markdown_files(root) == ["leak.md"]
        leaks = scan_home_path_leaks(root)
        assert len(leaks) >= 2
        forb = scan_forbidden_references(root)
        assert len(forb) >= 1

        (root / "index.html").write_text(
            "<link rel='stylesheet' href='/assets/bad.css'>"
            "<script src='https://cdn.example/x.js'></script>"
            "<script src='http://127.0.0.1.invalid/evil.js'></script>"
            "<script src='//cdn.example.invalid/proto_rel.js'></script>"
            "<audio autoplay></audio>",
            encoding="utf-8",
        )
        web = scan_web_static_cdn_autoplay(root)
        joined_ext = "\n".join(web["external_urls"])
        assert "cdn.example/x.js" in joined_ext
        assert "127.0.0.1.invalid" in joined_ext
        assert "cdn.example.invalid/proto_rel.js" in joined_ext
        assert web["autoplay_hits"]
        assert "index.html" in web["root_abs_hits"]


SELF_CHECKS: list[tuple[str, str, Callable[[], None]]] = [
    ("SC-01", "STL oracle positive + open/non-manifold/degen/inverted/over-220mm negatives", self_check_stl_oracle),
    ("SC-02", "SHA-256 receipt chain + tamper + R5 flag oracle", self_check_receipt_oracle),
    ("SC-03", "AC1009 DXF + SCAD structural positive & negative oracle", self_check_dxf_scad_oracle),
    ("SC-04", "Playwright ephemeral HTTP + CDN abort + console/pageerror + autoplay + file://", self_check_browser_harness),
    ("SC-05", "PPTX inspect + LibreOffice PDF + pdftoppm PNG + overlap detection", self_check_deck_oracle),
    ("SC-06", "Hygiene oracle (.md, home/media leaks, CDN/autoplay detection)", self_check_hygiene_oracle),
]
