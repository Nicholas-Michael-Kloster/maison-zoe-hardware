"""Tier 4: Real-World Application Scenarios (10 E2E workflows >= 9 required)."""

from __future__ import annotations

import io
import json
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Callable

import numpy as np
from PIL import Image

from e2e_tests.common.browser_harness import (
    EphemeralStaticServer,
    check_live_http_200,
    run_playwright_session,
)
from e2e_tests.common.contract_adapter import (
    REPO_ROOT,
    RUNTIME_OPTIONS,
    STL_PARTS,
    E2EContractError,
    brain_route_stem,
    call_matching,
    export_web_bundle_to,
    get_attr_or_key,
    head_encode_braille,
    make_brain_puck,
    make_system,
    mod_snapshot,
    mod_write_private,
    read_json,
    require_file,
    sys_dock,
    sys_get_module,
    sys_pluck,
    sys_step,
)
from e2e_tests.common.deck_oracle import inspect_png, inspect_pptx, render_pptx_to_pngs
from e2e_tests.common.dxf_scad_oracle import parse_dxf, validate_scad
from e2e_tests.common.hygiene_oracle import (
    check_git_hygiene,
    count_home_markdown_files,
    find_markdown_files,
    scan_file_sizes,
    scan_forbidden_references,
    scan_home_path_leaks,
    scan_web_static_cdn_autoplay,
)
from e2e_tests.common.receipt_oracle import assert_r5_flags, verify_receipt_chain
from e2e_tests.common.stl_oracle import analyze_stl_topology
from e2e_tests.common.toolchain import find_system_python


def test_t4_01() -> None:
    """T4-01: Classroom Stem-Layering & Tactile Accessibility Lab."""
    sys_obj = make_system()
    sys_dock(sys_obj, "BRAIN")
    sys_dock(sys_obj, "HEAD")
    puck = sys_get_module(sys_obj, "brain_puck")
    dome = sys_get_module(sys_obj, "head_dome")
    dec = brain_route_stem(puck, "Classroom tactile lab", tau=0.08)
    assert get_attr_or_key(dec, "tokens_used", default=0) == 0
    cells = head_encode_braille(dome, "SAFE LAB")
    assert len(cells) == len("SAFE LAB")
    r1 = sys_step(sys_obj)["receipt"]
    r2 = sys_step(sys_obj)["receipt"]
    verify_receipt_chain([r1, r2], check_digest=True)
    with tempfile.TemporaryDirectory() as td:
        bundle = export_web_bundle_to(Path(td) / "zjc_data.json")
        assert_r5_flags(bundle["governance_flags"])


def test_t4_02() -> None:
    """T4-02: Preclinical Benchtop Gentle-Touch Force-Limit Audit."""
    sys_obj = make_system()
    sys_dock(sys_obj, "ARM_L")
    sys_dock(sys_obj, "ARM_R")
    arm_l = sys_get_module(sys_obj, "arm_left")
    arm_r = sys_get_module(sys_obj, "arm_right")
    for f in (1.49, 1.50, 2.50, 3.00):
        res = call_matching(arm_l, ("apply_tactile_contact", "apply_contact"), f)
        assert float(get_attr_or_key(res, "output_force_n", "effective_force_n")) <= 3.0 + 1e-6
        assert get_attr_or_key(res, "relief_tripped", default=False) is False
    for overload in (3.01, 4.00):
        res = call_matching(arm_r, ("apply_tactile_contact", "apply_contact"), overload)
        assert float(get_attr_or_key(res, "output_force_n", "effective_force_n")) <= 3.0 + 1e-6
        assert get_attr_or_key(res, "relief_tripped") is True
    sys_pluck(sys_obj, "ARM_R")
    mod_write_private(arm_r, "bench", "SEPARATE_ARM_R")
    assert "SEPARATE_ARM_R" not in json.dumps(mod_snapshot(arm_l), default=str)


def test_t4_03() -> None:
    """T4-03: Growth-Adjustable Passive Stride Prototype Characterization."""
    sys_obj = make_system()
    for pid in ("SPINE", "LEG_L", "LEG_R"):
        sys_dock(sys_obj, pid)
    leg_l = sys_get_module(sys_obj, "leg_left")
    for detent in (0, 1, 2):
        call_matching(leg_l, ("set_growth_detent", "select_detent"), detent)
        stride = call_matching(leg_l, ("simulate_stride_compression", "compress"), 8.0)
        e_in = float(stride["stored_energy_j"])
        e_out = float(stride["returned_energy_j"])
        assert 0.0 < e_out <= e_in + 1e-9
    coupler = analyze_stl_topology(require_file(STL_PARTS["limb_spine_coupler_ring"]["path"]))
    assert coupler["watertight_ok"] and coupler["fits_220mm"]
    stack = read_json("cad/TOLERANCE_STACKUP.json")
    assert "pogo" in json.dumps(stack).lower()


def test_t4_04() -> None:
    """T4-04: Complete Makerspace 3D-Print Readiness & Packing Workflow."""
    verifier = require_file("cad/verify_cad.py")
    proc = subprocess.run(
        [find_system_python(), "-B", str(verifier)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    for meta in STL_PARTS.values():
        info = analyze_stl_topology(require_file(meta["path"]))
        assert info["watertight_ok"] and info["fits_220mm"]
    for rel in ("cad/dxf/zjc_bayonet_72_3l_standard.dxf", "cad/dxf/jewelry_case_assembly_2d.dxf"):
        dxf = parse_dxf(require_file(rel))
        assert dxf["acadver"] == "AC1009" and not dxf["undefined_layers"]
    for sf in ("jewelry_case_tray.scad", "jewelry_case_lid.scad", "torso_docking_hub.scad"):
        scad = validate_scad(require_file(f"cad/scad/{sf}"))
        assert scad["balanced"] and scad["has_r5_notice"]
    png = inspect_png(require_file("cad/cad_preview_sheet.png"))
    assert png["width"] >= 2400 and png["height"] >= 1600 and png["non_blank"]
    require_file("cad/BOM.csv")
    require_file("PRINT_GUIDE.txt")


def _png_bytes_stddev(png_bytes: bytes) -> float:
    with Image.open(io.BytesIO(png_bytes)) as img:
        arr = np.asarray(img.convert("RGB"), dtype=np.float32)
    return float(np.std(arr))


def test_t4_05() -> None:
    """T4-05: Interactive Browser 'Jewelry Case' Workshop (Dock, Inspect 3D, Pluck)."""
    require_file("index.html")
    require_file("viewer.html")

    def workshop_index(page: Any) -> dict[str, Any]:
        # 1. Dock modules into TOGETHER mode
        dock_btn = page.locator(
            "button:has-text('Dock All'), button:has-text('Together'), "
            "[data-port='BRAIN'] button, button[data-port='BRAIN']"
        ).first
        assert dock_btn.count() == 1, "Missing dock / Together Mode control in index.html"
        dock_btn.click()
        page.wait_for_timeout(100)
        after_dock = page.inner_text("body")
        assert "TOGETHER" in after_dock.upper(), "Expected TOGETHER mode after docking"

        # 2. Adjust tau across 0.08 -> 0.001 -> 0.99 and verify live receipt & tier
        slider = page.locator("input[type='range'], input[id*='tau'], [data-tau]").first
        assert slider.count() == 1, "Missing tau slider/input in index.html"
        tau_bodies: list[str] = []
        for tau_val in ("0.08", "0.001", "0.99"):
            slider.fill(tau_val)
            slider.dispatch_event("input")
            slider.dispatch_event("change")
            page.wait_for_timeout(80)
            txt = page.inner_text("body")
            assert "NaN" not in txt and "undefined" not in txt
            assert "gear1_eliza" in txt or "local_qwen" in txt
            assert re.search(r"\b[0-9a-f]{64}\b", txt), f"Missing 64-hex receipt at tau={tau_val}"
            tau_bodies.append(txt)

        # 3. Pluck brain_puck to SEPARATE mode
        before_pluck = page.inner_text("body")
        pluck_btn = page.locator(
            "[data-port='BRAIN'] button, button[data-port='BRAIN'], "
            "button[data-module='brain_puck'], button:has-text('Pluck'), button:has-text('Detach'), button:has-text('Separate')"
        ).first
        assert pluck_btn.count() == 1, "Missing pluck/detach control for brain_puck in index.html"
        pluck_btn.click()
        page.wait_for_timeout(120)
        after_pluck = page.inner_text("body")
        assert after_pluck != before_pluck, "Plucking brain_puck produced no DOM update"
        assert "SEPARATE" in after_pluck.upper(), "Expected SEPARATE state after plucking brain_puck"
        return {"tau_count": len(tau_bodies), "after_pluck": after_pluck}

    def workshop_viewer(page: Any) -> dict[str, Any]:
        canvas = page.locator("canvas").first
        assert canvas.count() == 1, "viewer.html missing 3D <canvas>"
        box = canvas.bounding_box()
        assert box and box["width"] > 100 and box["height"] > 100

        part_stddevs: dict[str, float] = {}
        for part_key in ("torso_docking_hub", "cognitive_brain_puck"):
            select_el = page.locator("select").first
            if select_el.count() == 1:
                opts = select_el.locator("option")
                matched = None
                for i in range(opts.count()):
                    val = opts.nth(i).get_attribute("value") or ""
                    lbl = opts.nth(i).inner_text() or ""
                    if part_key in val.lower() or part_key in lbl.lower():
                        matched = val
                        break
                assert matched is not None, f"viewer.html missing option {part_key}"
                select_el.select_option(matched)
            else:
                btns = page.locator("[data-part], [data-stl], button")
                clicked = False
                for i in range(btns.count()):
                    b = btns.nth(i)
                    hay = " ".join(
                        filter(None, [b.get_attribute("data-part"), b.get_attribute("data-stl"), b.inner_text()])
                    ).lower()
                    if part_key in hay:
                        b.click()
                        clicked = True
                        break
                assert clicked, f"viewer.html missing control for {part_key}"
            page.wait_for_timeout(150)
            snap_before = canvas.screenshot()
            sd_before = _png_bytes_stddev(snap_before)
            assert sd_before > 5.0, f"Blank canvas for {part_key}: stddev={sd_before:.2f}"
            page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            page.mouse.down()
            page.mouse.move(box["x"] + box["width"] / 2 + 55, box["y"] + box["height"] / 2 + 25)
            page.mouse.up()
            page.wait_for_timeout(150)
            snap_after = canvas.screenshot()
            assert snap_before != snap_after, f"STL drag spin produced no canvas change for {part_key}"
            part_stddevs[part_key] = sd_before
        return {"part_stddevs": part_stddevs}

    with EphemeralStaticServer(REPO_ROOT) as srv:
        r_idx = run_playwright_session(srv.url("index.html"), action_fn=workshop_index)
        r_view = run_playwright_session(srv.url("viewer.html"), action_fn=workshop_viewer)
    for res in (r_idx, r_view):
        assert res["status"] == 200
        assert not res["console_errors"] and not res["page_errors"]
        assert not res["external_requests"]
        assert res["autoplay_count"] == 0 and not res["audio_calls"]


def test_t4_06() -> None:
    """T4-06: Offline 'Book Club & Politics of Bugs' Governance Circle."""
    puck = make_brain_puck()
    cat = call_matching(puck, ("get_dialogue_catalog",))
    bc = cat["tracks"]["book_club"]
    pb = cat["tracks"]["politics_of_bugs"]
    assert len(bc) >= 1 and len(pb) >= 1
    out_bc = call_matching(puck, ("run_dialogue_turn",), bc[0]["scenario_id"], choice_id="A")
    out_pb = call_matching(puck, ("run_dialogue_turn",), pb[0]["scenario_id"], choice_id="C")
    assert out_bc["governance_flags"]["tokens_used"] == 0
    assert "mono" in json.dumps(out_pb, default=str).lower()
    require_file("index.html")
    with EphemeralStaticServer(REPO_ROOT) as srv:
        r = run_playwright_session(srv.url("index.html"))
    assert not r["external_requests"] and not r["console_errors"]


def test_t4_07() -> None:
    """T4-07: Peer-Review Ethics & Pediatric Safety Audit across all surfaces."""
    for rel in (
        "README.txt",
        "PRINT_GUIDE.txt",
        "cad/BOM.txt",
        "cad/TOLERANCE_STACKUP.txt",
        "index.html",
        "viewer.html",
    ):
        txt = require_file(rel).read_text(encoding="utf-8").lower()
        assert "research prototype" in txt or "educational" in txt, f"{rel} missing R5 framing"
        assert "fda" in txt or "irb" in txt or "cpo" in txt or "medical_device_cleared" in txt
    pptx_info = inspect_pptx(require_file("zoe_jewelry_case_overview.pptx"))
    assert "research prototype" in pptx_info["full_text"].lower()
    assert not scan_home_path_leaks(REPO_ROOT, include_e2e=False)


def test_t4_08() -> None:
    """T4-08: Fault-Injection Bus Recovery & Poka-Yoke Stress Workflow."""
    sys_obj = make_system()
    try:
        sys_dock(sys_obj, "ARM_L", "head_dome")
        raise AssertionError("Wrong-port dock should have been rejected")
    except (ValueError, KeyError, TypeError, RuntimeError):
        pass
    for pid in ("HEAD", "BRAIN", "SPINE", "ARM_L", "ARM_R", "LEG_L", "LEG_R"):
        sys_dock(sys_obj, pid)
    rec = sys_step(sys_obj)["receipt"]
    sc = rec["safety_checks"]
    assert get_attr_or_key(sc, "power_budget_ok") is True
    assert get_attr_or_key(sc, "bayonet_interlock_ok") is True


def test_t4_09() -> None:
    """T4-09: Open-Hardware Conference Presentation & Slide Integrity Check."""
    pptx_path = require_file("zoe_jewelry_case_overview.pptx")
    info = inspect_pptx(pptx_path)
    assert info["slide_count"] >= 8
    assert not info["off_slide_issues"]
    assert not info["overlap_issues"]
    with tempfile.TemporaryDirectory() as td:
        pngs = render_pptx_to_pngs(pptx_path, Path(td), dpi=150)
        assert len(pngs) == info["slide_count"]
        for p in pngs:
            pi = inspect_png(p)
            assert pi["width"] > 1000 and pi["non_blank"]


def test_t4_10() -> None:
    """T4-10: Pre-Publication Release Gate & GitHub Pages Delivery Check."""
    assert find_markdown_files(REPO_ROOT) == []
    assert count_home_markdown_files() >= 14
    assert scan_home_path_leaks(REPO_ROOT, include_e2e=False) == []
    assert scan_forbidden_references(REPO_ROOT) == []
    assert scan_file_sizes(REPO_ROOT) == []
    web = scan_web_static_cdn_autoplay(REPO_ROOT)
    assert not web["external_urls"] and not web["autoplay_hits"] and not web["root_abs_hits"]
    git_info = check_git_hygiene(REPO_ROOT)
    assert not git_info["violations"]
    if RUNTIME_OPTIONS.get("check_pages"):
        for url in (
            "https://nicholas-michael-kloster.github.io/zoe-jewelry-case/",
            "https://nicholas-michael-kloster.github.io/zoe-jewelry-case/viewer.html",
            "https://nicholas-michael-kloster.github.io/zoe-jewelry-case/assets/zjc_data.json",
        ):
            code, _ = check_live_http_200(url)
            if code != 200:
                raise E2EContractError("PAGES_UNPUBLISHED", f"{url} returned HTTP {code}")


TIER4_TESTS: list[tuple[str, tuple[str, ...], str, Callable[[], None]]] = [
    ("T4-01", ("F02", "F03", "F09"), "Classroom Stem-Layering & Tactile Accessibility Lab", test_t4_01),
    ("T4-02", ("F06", "F08", "F09"), "Preclinical Benchtop Gentle-Touch Force-Limit Audit", test_t4_02),
    ("T4-03", ("F05", "F07", "F14"), "Growth-Adjustable Passive Stride Prototype Characterization", test_t4_03),
    ("T4-04", ("F10", "F11", "F12", "F13", "F14", "F15"), "Complete Makerspace 3D-Print Readiness & Packing Workflow", test_t4_04),
    ("T4-05", ("F16", "F08", "F15"), "Interactive Browser Jewelry Case Workshop (Dock, 3D, Pluck)", test_t4_05),
    ("T4-06", ("F02", "F08", "F16"), "Offline Book Club & Politics of Bugs Governance Circle", test_t4_06),
    ("T4-07", ("F09", "F17", "F18"), "Peer-Review Ethics & Pediatric Safety Audit", test_t4_07),
    ("T4-08", ("F01", "F04", "F08"), "Fault-Injection Bus Recovery & Poka-Yoke Stress Workflow", test_t4_08),
    ("T4-09", ("F17", "F15"), "Open-Hardware Conference Presentation & Slide Integrity Check", test_t4_09),
    ("T4-10", ("F18", "F16"), "Pre-Publication Release Gate & GitHub Pages Delivery Check", test_t4_10),
]
