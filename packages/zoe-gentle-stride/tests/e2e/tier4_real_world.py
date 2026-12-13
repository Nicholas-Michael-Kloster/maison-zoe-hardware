"""Tier 4: Real-World End-to-End Application Scenarios (8 tests: T4-01 .. T4-08)."""

from __future__ import annotations

import json
import math
from pathlib import Path
import re
import subprocess
import tempfile

from .oracles import (
    DXF_SHEETS,
    EXPECTED_SAFETY_FLAGS,
    PART_NAMES,
    SCAD_FILES,
    STAGE_IDS,
    assert_zero_browser_errors,
    audit_workspace_hygiene,
    canvas_pixel_stats,
    check_prohibited_clinical_claims,
    check_r5_text,
    chrome_page,
    convert_pptx_to_pngs,
    ensure_e2e_site_packages,
    extract_pptx_slide_text,
    find_checkbox_by_keywords,
    find_range_input_by_keywords,
    image_variance_stats,
    load_public_module,
    load_stage_spec_fields,
    local_http_server,
    pick_field,
    run_cpg_cli,
    select_stage_in_ui,
    set_range_slider,
    validate_binary_stl,
    validate_dxf,
    validate_scad,
    validate_stdlib_only,
)


def t4_01_stage1_early_childhood_pipeline(root: Path) -> str:
    proc = run_cpg_cli(root, ["--stage", "stage1_early_childhood", "--stumble-at", "3.0", "--json"])
    if proc.returncode != 0:
        raise AssertionError(f"CLI Stage 1 failed ({proc.returncode}): {proc.stderr}")
    sim = json.loads(proc.stdout)
    sb = sim["safety"]
    if sb.get("executed") is not False or sb.get("tokens_used") != 0 or sb.get("hardware_output_emitted") is not False:
        raise AssertionError(f"Stage 1 safety flags invalid: {sb}")

    summary = sim["stage"].get("structural_summary", sim["stage"])
    if float(pick_field(summary, ("sf_static", "min_sf_static"))) < 4.0:
        raise AssertionError("Stage 1 sf_static < 4.0")
    if float(pick_field(summary, ("sf_dynamic", "min_sf_dynamic"))) < 2.0:
        raise AssertionError("Stage 1 sf_dynamic < 2.0")

    rm = sim["recovery_metrics"]
    if rm.get("stumble_applied") is not True or float(rm["min_knee_angle_deg"]) < 0.0:
        raise AssertionError(f"Stage 1 recovery invariant failed: {rm}")
    if float(rm["peak_phase_error_rad"]) <= float(rm["final_phase_error_rad"]):
        raise AssertionError("Stage 1 stumble error failed to recover")

    kg = sim["kloster_gate"]
    if kg["A_tau"] != sum(1 for x in kg["X"] if float(kg["p"][x]) > float(kg["tau"])):
        raise AssertionError("Stage 1 Kloster A_tau mismatch")

    for part in PART_NAMES:
        rep = validate_binary_stl(root / "cad" / "stl" / "stage1_early_childhood" / f"{part}.stl")
        if not rep.is_watertight:
            raise AssertionError(f"Stage 1 {part}.stl failed watertightness")

    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/viewer.html", wait_until="load")
            page.wait_for_timeout(350)
            select_stage_in_ui(page, "stage1_early_childhood")
            page.wait_for_timeout(250)
            w, h, std, uniq = canvas_pixel_stats(page)
            if w <= 250 or std <= 3.0 or uniq < 10:
                raise AssertionError("Stage 1 WebGL render blank")
            body_txt = page.locator("body").inner_text()
            if "210" not in body_txt and "16" not in body_txt:
                raise AssertionError("viewer.html Stage 1 inspector missing 210 mm / 16 kg specs")
            assert_zero_browser_errors(ctx, "T4-01 viewer Stage 1")
    return "Stage 1 (16 kg) full research pipeline verified end-to-end"


def t4_02_stage4_preteen_peak_load_pipeline(root: Path) -> str:
    proc = run_cpg_cli(root, ["--stage", "stage4_pre_teen", "--stumble-at", "3.0", "--json"])
    if proc.returncode != 0:
        raise AssertionError(f"CLI Stage 4 failed ({proc.returncode}): {proc.stderr}")
    sim = json.loads(proc.stdout)
    sb = sim["safety"]
    for k, exp in EXPECTED_SAFETY_FLAGS.items():
        if sb.get(k) is not exp and not (k == "tokens_used" and sb.get(k) == 0):
            raise AssertionError(f"Stage 4 safety flag {k} invalid: {sb}")

    summary = sim["stage"].get("structural_summary", sim["stage"])
    f_dyn = float(pick_field(summary, ("F_dyn_N", "dynamic_stumble_N")))
    if abs(f_dyn - 45.0 * 9.80665 * 3.0) > 35.0:
        raise AssertionError(f"Stage 4 peak dynamic load unexpected: {f_dyn} N")
    if float(pick_field(summary, ("sf_static", "min_sf_static"))) < 4.0:
        raise AssertionError("Stage 4 sf_static < 4.0")
    if float(pick_field(summary, ("sf_dynamic", "min_sf_dynamic"))) < 2.0:
        raise AssertionError("Stage 4 sf_dynamic < 2.0")
    if float(sim["recovery_metrics"]["min_knee_angle_deg"]) < 0.0:
        raise AssertionError("Stage 4 knee hyperextension < 0")

    for part in PART_NAMES:
        r1 = validate_binary_stl(root / "cad" / "stl" / "stage1_early_childhood" / f"{part}.stl")
        r4 = validate_binary_stl(root / "cad" / "stl" / "stage4_pre_teen" / f"{part}.stl")
        if not r4.is_watertight:
            raise AssertionError(f"Stage 4 {part}.stl failed watertightness")
        if part in ("telescoping_outer_strut", "leaf_spring_foot_blade", "calf_cuff_shell", "thigh_cuff_shell"):
            if max(r4.dimensions_mm) <= max(r1.dimensions_mm):
                raise AssertionError(f"Stage 4 {part} not larger than Stage 1")

    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/viewer.html", wait_until="load")
            page.wait_for_timeout(350)
            select_stage_in_ui(page, "stage4_pre_teen")
            page.wait_for_timeout(250)
            _, _, std, uniq = canvas_pixel_stats(page)
            if std <= 3.0 or uniq < 10:
                raise AssertionError("Stage 4 WebGL render blank")
            body_txt = page.locator("body").inner_text()
            if "375" not in body_txt and "45" not in body_txt:
                raise AssertionError("viewer.html Stage 4 inspector missing 375 mm / 45 kg specs")
            assert_zero_browser_errors(ctx, "T4-02 viewer Stage 4")
    return "Stage 4 (45 kg) peak-load research pipeline verified end-to-end"


def t4_03_full_pediatric_growth_continuum(root: Path) -> str:
    anthro = load_public_module(root, "gentle_stride.anthropometry")
    cpg = load_public_module(root, "gentle_stride.cpg_sim")
    prev_dims = None
    for age in (2.0, 3.5, 5.5, 8.5, 11.5):
        spec = anthro.interpolate_stage(age)
        fields = load_stage_spec_fields(spec)
        loads = anthro.compute_structural_loads(spec, dynamic_factor=3.0)
        mass = float(pick_field(fields, ("design_mass_kg", "mass_max_kg", "mass_kg")))
        tib = float(pick_field(fields, ("tibial_nom_mm", "tibial_length_mm", "tibial_nominal_mm", "tibial_mm")))
        foot = float(pick_field(fields, ("foot_nom_mm", "foot_length_mm", "foot_nominal_mm", "foot_mm")))
        if prev_dims is not None and (mass <= prev_dims[0] or tib <= prev_dims[1] or foot <= prev_dims[2]):
            raise AssertionError(f"Non-monotonic growth continuum at age {age}: {(mass, tib, foot)} vs {prev_dims}")
        prev_dims = (mass, tib, foot)
        if float(pick_field(loads, ("sf_static", "min_sf_static"))) < 4.0:
            raise AssertionError(f"sf_static < 4.0 at age {age}")
        if float(pick_field(loads, ("sf_dynamic", "min_sf_dynamic"))) < 2.0:
            raise AssertionError(f"sf_dynamic < 2.0 at age {age}")
        if float(pick_field(loads, ("pinch_guard_gap_mm",))) >= 1.0:
            raise AssertionError(f"pinch_guard_gap >= 1.0 at age {age}")
        if float(pick_field(loads, ("strut_radial_clearance_mm",))) - 0.15 <= 0.0:
            raise AssertionError(f"Worst-case strut clearance <= 0 at age {age}")

    for sid in STAGE_IDS:
        res = cpg.run_simulation(stage_id=sid, duration_s=9.0, stumble_time_s=3.0, stumble_magnitude=0.65)
        rm = res["recovery_metrics"]
        if float(rm["min_knee_angle_deg"]) < 0.0 or float(rm["peak_phase_error_rad"]) <= float(rm["final_phase_error_rad"]):
            raise AssertionError(f"{sid} CPG continuum recovery failed: {rm}")
    return "Full pediatric growth continuum (2-11.5y + 4 stages) verified"


def t4_04_complete_open_hardware_release_pack(root: Path) -> str:
    for fname in SCAD_FILES:
        rep = validate_scad(root / "cad" / "scad" / fname)
        if not rep.balanced or rep.bad_tokens or rep.path_leaks:
            raise AssertionError(f"SCAD defect in {fname}: {rep}")

    for sid in STAGE_IDS:
        for part in PART_NAMES:
            rep = validate_binary_stl(root / "cad" / "stl" / sid / f"{part}.stl")
            if not rep.is_watertight:
                raise AssertionError(f"STL defect in {sid}/{part}.stl")

    for sheet in DXF_SHEETS:
        dxf_rep = validate_dxf(root / "cad" / "dxf" / sheet)
        if not dxf_rep.format_ok or dxf_rep.overlaps or check_r5_text(dxf_rep.full_text):
            raise AssertionError(f"DXF defect in {sheet}: err={dxf_rep.error}, overlaps={dxf_rep.overlaps}")

    png_path = root / "assets" / "renders" / "orthosis_cad_preview.png"
    if not png_path.is_file():
        raise AssertionError(f"Missing {png_path}")
    w, h, std, uniq = image_variance_stats(png_path)
    if w < 1200 or h < 800 or std <= 10.0 or uniq <= 50:
        raise AssertionError("CAD preview PNG failed release-pack check")

    for txt_name in ("PRINT_GUIDE.txt", "README.txt"):
        p = root / txt_name
        if not p.is_file():
            raise AssertionError(f"Missing {p}")
        txt = p.read_text(encoding="utf-8")
        missing = check_r5_text(txt, require_all_roles=True, require_flags=True)
        if missing:
            raise AssertionError(f"{txt_name} missing R5 items: {missing}")
    return "Complete release pack (11 SCAD, 36 STL, 4 DXF, PNG, TXT) verified"


def t4_05_zero_cdn_gait_showcase_desktop_and_mobile(root: Path) -> str:
    index_path = root / "index.html"
    if not index_path.is_file():
        raise AssertionError(f"Missing {index_path}")

    with local_http_server(root) as base_url:
        for vp in ((1440, 900), (390, 844)):
            with chrome_page(viewport=vp, allowed_origin=base_url) as ctx:
                page = ctx["page"]
                page.goto(f"{base_url}/index.html", wait_until="load")
                page.wait_for_timeout(300)
                overflow = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
                if overflow > 0:
                    raise AssertionError(f"index.html overflow {overflow}px at {vp}")
                missing = check_r5_text(page.locator("body").inner_text(), require_all_roles=True, require_flags=True)
                if missing:
                    raise AssertionError(f"index.html missing R5 at {vp}: {missing}")
                snap_idle1 = page.locator("canvas").first.screenshot()
                body_idle1 = page.locator("body").inner_text()
                page.wait_for_timeout(1100)
                snap_idle2 = page.locator("canvas").first.screenshot()
                body_idle2 = page.locator("body").inner_text()
                if snap_idle1 != snap_idle2 or body_idle1 != body_idle2:
                    raise AssertionError(f"index.html autoplay detected at {vp}")
                play_btn = page.locator("button").filter(has_text=re.compile(r"\b(play|start)\b", re.I)).first
                play_btn.click()
                page.wait_for_timeout(600)
                if page.locator("canvas").first.screenshot() == snap_idle1:
                    raise AssertionError(f"index.html did not animate after Play at {vp}")
                page.locator("button").filter(has_text=re.compile(r"stumble|perturb", re.I)).first.click()
                page.wait_for_timeout(300)
                tau_slider = find_range_input_by_keywords(page, ("tau", "threshold", "kloster"))
                if tau_slider is not None:
                    set_range_slider(tau_slider, fraction=0.9)
                assert_zero_browser_errors(ctx, f"index.html {vp}")

    with chrome_page(viewport=(1440, 900)) as ctx_f:
        ctx_f["page"].goto(index_path.resolve().as_uri(), wait_until="load")
        ctx_f["page"].wait_for_timeout(300)
        assert_zero_browser_errors(ctx_f, "index.html file://")
    return "index.html desktop + mobile + file:// interactive workflow verified"


def t4_06_zero_cdn_3d_cad_viewer_desktop_and_mobile(root: Path) -> str:
    viewer_path = root / "viewer.html"
    if not viewer_path.is_file():
        raise AssertionError(f"Missing {viewer_path}")

    with local_http_server(root) as base_url:
        for vp in ((1440, 900), (390, 844)):
            with chrome_page(viewport=vp, allowed_origin=base_url) as ctx:
                page = ctx["page"]
                page.goto(f"{base_url}/viewer.html", wait_until="load")
                page.wait_for_timeout(450)
                overflow = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
                if overflow > 0:
                    raise AssertionError(f"viewer.html overflow {overflow}px at {vp}")
                _, _, std, uniq = canvas_pixel_stats(page)
                if std <= 3.0 or uniq < 10:
                    raise AssertionError(f"viewer.html WebGL blank at {vp}")
                snap1 = page.locator("canvas").first.screenshot()
                page.wait_for_timeout(1000)
                if page.locator("canvas").first.screenshot() != snap1:
                    raise AssertionError(f"viewer.html autoplay detected at {vp}")
                select_stage_in_ui(page, "stage3_upper_primary")
                explode = find_range_input_by_keywords(page, ("explode", "spread"))
                if explode is not None:
                    set_range_slider(explode, fraction=0.5)
                wire = find_checkbox_by_keywords(page, ("wireframe",))
                if wire is not None:
                    wire.click()
                page.wait_for_timeout(200)
                assert_zero_browser_errors(ctx, f"viewer.html {vp}")

    with chrome_page(viewport=(1440, 900)) as ctx_f:
        ctx_f["page"].goto(viewer_path.resolve().as_uri(), wait_until="load")
        ctx_f["page"].wait_for_timeout(400)
        assert_zero_browser_errors(ctx_f, "viewer.html file://")
    return "viewer.html desktop + mobile + file:// 3D WebGL workflow verified"


def t4_07_pptx_visual_pipeline_audit(root: Path) -> str:
    ensure_e2e_site_packages()
    from pptx import Presentation

    pptx_path = root / "docs" / "Zoe_Gentle_Stride_Overview.pptx"
    if not pptx_path.is_file():
        raise AssertionError(f"Missing {pptx_path}")
    prs = Presentation(str(pptx_path))
    if len(prs.slides) < 8:
        raise AssertionError(f"Too few PPTX slides: {len(prs.slides)}")
    w_in = prs.slide_width / 914400.0
    h_in = prs.slide_height / 914400.0
    if abs(w_in - 13.333) > 0.08 or abs(h_in - 7.5) > 0.08:
        raise AssertionError(f"Not 16:9: {w_in:.2f}x{h_in:.2f}")

    for idx, slide in enumerate(prs.slides):
        if check_r5_text(extract_pptx_slide_text(slide), require_all_roles=False, require_flags=True):
            raise AssertionError(f"Slide {idx + 1} missing R5 footer")

    with tempfile.TemporaryDirectory() as tmp:
        _, pngs = convert_pptx_to_pngs(pptx_path, Path(tmp))
        if len(pngs) != len(prs.slides):
            raise AssertionError(f"Slide PNG count {len(pngs)} != {len(prs.slides)}")
        for p in pngs:
            w, h, std, uniq = image_variance_stats(p)
            if w < 1500 or h < 800 or std <= 3.0 or uniq < 10:
                raise AssertionError(f"Rendered slide {p.name} defective: {w}x{h}, std={std}, colors={uniq}")
    return f"PPTX visual pipeline verified all {len(prs.slides)} 16:9 slides via LibreOffice+pdftoppm"


def t4_08_pre_publication_r4_r5_hygiene_gate(root: Path) -> str:
    hyg = audit_workspace_hygiene(root)
    if hyg.md_files:
        raise AssertionError(f"Prohibited .md files present: {hyg.md_files}")
    if hyg.path_leaks:
        raise AssertionError(f"Home-path leaks present: {hyg.path_leaks}")
    if hyg.oversized_files:
        raise AssertionError(f"Files >= 50 MB present: {hyg.oversized_files}")

    for marker in (".nojekyll", ".gitignore", "README.txt", "PRINT_GUIDE.txt", "index.html", "viewer.html"):
        if not (root / marker).is_file():
            raise AssertionError(f"Missing publication file: {root / marker}")

    ast_rep = validate_stdlib_only(root / "src" / "gentle_stride")
    if not ast_rep.is_stdlib_only:
        raise AssertionError(f"Stdlib AST check failed: {ast_rep.violations}")

    for txt_name in ("README.txt", "PRINT_GUIDE.txt"):
        txt = (root / txt_name).read_text(encoding="utf-8")
        if check_r5_text(txt, require_all_roles=True, require_flags=True):
            raise AssertionError(f"{txt_name} failed R5 check")
        if check_prohibited_clinical_claims(txt):
            raise AssertionError(f"{txt_name} failed clinical claim check")

    if (root / ".git").exists():
        proc = subprocess.run(
            ["/usr/bin/git", "log", "--format=%B%n---END_COMMIT---"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=15,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            commits = [c.strip() for c in proc.stdout.split("---END_COMMIT---") if c.strip()]
            for msg in commits:
                if "co-authored-by:" in msg.lower():
                    raise AssertionError(f"Commit contains Co-Authored-By trailer: {msg!r}")
                if "\n" in msg:
                    raise AssertionError(f"Multi-line commit message violates R4 one-line rule: {msg!r}")
    return f"Pre-publication R4/R5 gate passed ({hyg.scanned_files} files audited)"


TIER4_TESTS: list[tuple[str, str, str, object]] = [
    ("T4-01", "F1..F8", "Stage 1 (Early Childhood, 16 kg) full research pipeline", t4_01_stage1_early_childhood_pipeline),
    ("T4-02", "F1..F8", "Stage 4 (Pre-Teen, 45 kg) peak-load research pipeline", t4_02_stage4_preteen_peak_load_pipeline),
    ("T4-03", "F1..F5", "Full pediatric growth continuum (Stages 1-4 + age sweep)", t4_03_full_pediatric_growth_continuum),
    ("T4-04", "F1..F7", "Complete open-hardware CAD & documentation release pack", t4_04_complete_open_hardware_release_pack),
    ("T4-05", "F1+F3+F9", "Zero-CDN gait & CPG showcase (index.html) desktop+mobile", t4_05_zero_cdn_gait_showcase_desktop_and_mobile),
    ("T4-06", "F1+F5+F8", "Zero-CDN 3D CAD viewer (viewer.html) desktop+mobile", t4_06_zero_cdn_3d_cad_viewer_desktop_and_mobile),
    ("T4-07", "F1+F10", "Publication-grade .pptx render & visual-pipeline audit", t4_07_pptx_visual_pipeline_audit),
    ("T4-08", "R4/R5", "Pre-publication R4/R5 compliance & workspace hygiene gate", t4_08_pre_publication_r4_r5_hygiene_gate),
]
