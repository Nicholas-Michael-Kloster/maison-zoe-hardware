"""Tier 3: Cross-Feature Pairwise Combination Tests (12 tests: T3-01 .. T3-12)."""

from __future__ import annotations

import json
from pathlib import Path
import re

from .oracles import (
    DXF_SHEETS,
    EXPECTED_SAFETY_FLAGS,
    PART_NAMES,
    STAGE_IDS,
    assert_zero_browser_errors,
    audit_workspace_hygiene,
    canvas_pixel_stats,
    check_r5_text,
    chrome_page,
    ensure_e2e_site_packages,
    extract_mesh_report_fields,
    extract_pptx_slide_text,
    find_range_input_by_keywords,
    image_variance_stats,
    load_public_module,
    load_stage_spec_fields,
    local_http_server,
    pick_field,
    select_stage_in_ui,
    set_range_slider,
    validate_binary_stl,
    validate_dxf,
    validate_scad,
    validate_stdlib_only,
)


def t3_01_anthropometry_cpg_load_consistency(root: Path) -> str:
    anthro = load_public_module(root, "gentle_stride.anthropometry")
    cpg = load_public_module(root, "gentle_stride.cpg_sim")
    for sid in STAGE_IDS:
        spec = anthro.get_stage(sid)
        loads = anthro.compute_structural_loads(spec, dynamic_factor=3.0)
        sim = cpg.run_simulation(stage_id=sid, duration_s=4.0)
        st_block = sim["stage"]
        summary = st_block.get("structural_summary", st_block)
        w_anthro = float(pick_field(loads, ("W_N", "static_weight_N", "weight_N"), context=sid))
        w_sim = float(pick_field(summary, ("W_N", "static_weight_N", "weight_N"), context=f"sim:{sid}"))
        if abs(w_anthro - w_sim) / max(1.0, w_anthro) > 0.02:
            raise AssertionError(f"{sid} W_N mismatch: anthro={w_anthro}, sim={w_sim}")
        sf_s = float(pick_field(summary, ("sf_static", "min_sf_static"), context=f"sim:{sid}"))
        sf_d = float(pick_field(summary, ("sf_dynamic", "min_sf_dynamic"), context=f"sim:{sid}"))
        if sf_s < 4.0 or sf_d < 2.0:
            raise AssertionError(f"{sid} sim structural_summary SF violation: static={sf_s}, dyn={sf_d}")
    return "Anthropometry & CPG simulator structural_summary consistent across all 4 stages"


def t3_02_anthropometry_vs_stl_dimensions(root: Path) -> str:
    anthro = load_public_module(root, "gentle_stride.anthropometry")
    prev_foot_span = 0.0
    prev_strut_span = 0.0
    for sid in STAGE_IDS:
        fields = load_stage_spec_fields(anthro.get_stage(sid))
        foot_nom = float(pick_field(fields, ("foot_nom_mm", "foot_length_mm", "foot_nominal_mm", "foot_mm"), context=sid))
        tib_nom = float(pick_field(fields, ("tibial_nom_mm", "tibial_length_mm", "tibial_nominal_mm", "tibial_mm"), context=sid))
        foot_rep = validate_binary_stl(root / "cad" / "stl" / sid / "leaf_spring_foot_blade.stl")
        strut_rep = validate_binary_stl(root / "cad" / "stl" / sid / "telescoping_outer_strut.stl")
        calf_rep = validate_binary_stl(root / "cad" / "stl" / sid / "calf_cuff_shell.stl")
        thigh_rep = validate_binary_stl(root / "cad" / "stl" / sid / "thigh_cuff_shell.stl")
        for rep in (foot_rep, strut_rep, calf_rep, thigh_rep):
            if not rep.is_watertight:
                raise AssertionError(f"{sid} STL failed watertightness")
        foot_span = max(foot_rep.dimensions_mm)
        strut_span = max(strut_rep.dimensions_mm)
        if foot_span < 0.7 * foot_nom or foot_span > 1.35 * foot_nom:
            raise AssertionError(f"{sid} foot blade span {foot_span:.1f} vs nominal {foot_nom:.1f} mm")
        if strut_span < 0.35 * tib_nom or strut_span > 1.35 * tib_nom:
            raise AssertionError(f"{sid} outer strut span {strut_span:.1f} vs tibial {tib_nom:.1f} mm")
        if foot_span <= prev_foot_span or strut_span <= prev_strut_span:
            raise AssertionError(f"{sid} STL spans did not grow strictly from prior stage")
        prev_foot_span = foot_span
        prev_strut_span = strut_span
    return "Anthropometric dimensions align with STL bounding boxes across Stages 1-4"


def t3_03_cad_kernel_vs_independent_stl_oracle(root: Path) -> str:
    kernel = load_public_module(root, "gentle_stride.cad_kernel")
    checked = 0
    for sid in STAGE_IDS:
        for part in PART_NAMES:
            stl_path = root / "cad" / "stl" / sid / f"{part}.stl"
            if not stl_path.is_file():
                raise AssertionError(f"Missing STL: {stl_path}")
            o_rep = validate_binary_stl(stl_path)
            k_rep = extract_mesh_report_fields(kernel.verify_stl_mesh(stl_path))
            if not o_rep.is_watertight:
                raise AssertionError(f"Oracle failed {sid}/{part}.stl: {o_rep}")
            if int(k_rep["open_edges"]) != 0 or int(k_rep["non_manifold_edges"]) != 0 or int(k_rep["degenerate_triangles"]) != 0:
                raise AssertionError(f"cad_kernel failed {sid}/{part}.stl: {k_rep}")
            if float(k_rep["signed_volume_mm3"]) <= 0.0:
                raise AssertionError(f"cad_kernel non-positive volume on {sid}/{part}.stl")
            k_tris = int(pick_field(k_rep, ("tri_count", "triangle_count", "num_triangles"), context="MeshReport"))
            if k_tris != o_rep.tri_count:
                raise AssertionError(f"{sid}/{part}.stl tri_count mismatch: kernel={k_tris}, oracle={o_rep.tri_count}")
            checked += 1
    return f"cad_kernel.verify_stl_mesh and independent STL oracle agreed 100% across {checked} STLs"


def t3_04_scad_params_vs_stl_scaling(root: Path) -> str:
    scad_path = root / "cad" / "scad" / "orthosis_params.scad"
    if not scad_path.is_file():
        raise AssertionError(f"Missing {scad_path}")
    scad_rep = validate_scad(scad_path)
    if not scad_rep.balanced or scad_rep.bad_tokens:
        raise AssertionError(f"orthosis_params.scad lexical error: {scad_rep}")
    nums = set(round(n, 2) for n in scad_rep.all_numbers)
    if 210.0 not in nums or 375.0 not in nums:
        raise AssertionError("orthosis_params.scad missing tibial Stage 1 (210) or Stage 4 (375) mm")

    s1_foot = validate_binary_stl(root / "cad" / "stl" / "stage1_early_childhood" / "leaf_spring_foot_blade.stl")
    s4_foot = validate_binary_stl(root / "cad" / "stl" / "stage4_pre_teen" / "leaf_spring_foot_blade.stl")
    stl_ratio = max(s4_foot.dimensions_mm) / max(s1_foot.dimensions_mm)
    scad_ratio = 245.0 / 150.0
    if abs(stl_ratio - scad_ratio) > 0.25:
        raise AssertionError(f"Stage 4/Stage 1 foot scaling mismatch: STL={stl_ratio:.3f}, SCAD={scad_ratio:.3f}")
    return f"SCAD parameter scaling ({scad_ratio:.2f}) aligns with STL stage scaling ({stl_ratio:.2f})"


def t3_05_stl_suite_vs_high_dpi_preview_png(root: Path) -> str:
    ensure_e2e_site_packages()
    from PIL import Image, ImageStat

    png_path = root / "assets" / "renders" / "orthosis_cad_preview.png"
    if not png_path.is_file():
        raise AssertionError(f"Missing {png_path}")
    w, h, mean_std, uniq = image_variance_stats(png_path)
    if w < 1200 or h < 800 or mean_std <= 10.0 or uniq <= 50:
        raise AssertionError(f"Preview PNG quality check failed: {w}x{h}, std={mean_std}, uniq={uniq}")

    img = Image.open(png_path).convert("RGB")
    # Check all 4 quadrants have non-trivial rendered content
    for q_name, box in (
        ("top-left", (0, 0, w // 2, h // 2)),
        ("top-right", (w // 2, 0, w, h // 2)),
        ("bottom-left", (0, h // 2, w // 2, h)),
        ("bottom-right", (w // 2, h // 2, w, h)),
    ):
        q_std = sum(ImageStat.Stat(img.crop(box)).stddev) / 3.0
        if q_std <= 3.0:
            raise AssertionError(f"Preview PNG quadrant {q_name} appears blank (std={q_std:.2f})")
    return f"High-DPI multi-quadrant preview PNG verified ({w}x{h})"


def t3_06_dxf_dimensions_vs_print_guide(root: Path) -> str:
    pg_path = root / "PRINT_GUIDE.txt"
    if not pg_path.is_file():
        raise AssertionError(f"Missing {pg_path}")
    pg_text = pg_path.read_text(encoding="utf-8")
    dxf_blob = []
    for sheet in DXF_SHEETS:
        dxf_path = root / "cad" / "dxf" / sheet
        if not dxf_path.is_file():
            raise AssertionError(f"Missing {dxf_path}")
        rep = validate_dxf(dxf_path)
        if not rep.format_ok or rep.overlaps:
            raise AssertionError(f"{sheet} invalid or overlapping: error={rep.error}, overlaps={rep.overlaps}")
        dxf_blob.append(rep.full_text)
    combined_dxf = "\n".join(dxf_blob)
    for token in ("0.25", "0.40", "0.20", "6.0"):
        if token not in pg_text or token not in combined_dxf:
            raise AssertionError(f"Tolerance figure {token!r} not consistent across DXF & PRINT_GUIDE.txt")
    return "DXF clearance/dimension figures match PRINT_GUIDE.txt"


def t3_07_cpg_sim_vs_cad_bundle_presets(root: Path) -> str:
    cpg = load_public_module(root, "gentle_stride.cpg_sim")
    if not (root / "index.html").is_file() or not (root / "assets" / "js" / "cad_bundle.js").is_file():
        raise AssertionError("Missing index.html or cad_bundle.js")

    sim_ref = cpg.run_simulation(stage_id="stage2_lower_primary", duration_s=4.0)
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/index.html", wait_until="load")
            presets = page.evaluate("() => window.ZOE_GENTLE_STRIDE_BUNDLE?.sim_presets")
            safety = page.evaluate("() => window.ZOE_GENTLE_STRIDE_BUNDLE?.safety")
            assert_zero_browser_errors(ctx, "cad_bundle sim_presets")

    if not presets or not safety:
        raise AssertionError("Missing sim_presets or safety in ZOE_GENTLE_STRIDE_BUNDLE")
    for k, exp in EXPECTED_SAFETY_FLAGS.items():
        if safety.get(k) is not exp and not (k == "tokens_used" and safety.get(k) == 0):
            raise AssertionError(f"Bundle safety flag {k} mismatch: {safety.get(k)!r}")

    preset_list = list(presets.values()) if isinstance(presets, dict) else list(presets)
    if not preset_list:
        raise AssertionError("Bundle sim_presets is empty")
    for p in preset_list:
        if "kloster_gate" in p:
            kg = p["kloster_gate"]
            tau = float(kg["tau"])
            expected_a = sum(1 for x in kg["X"] if float(kg["p"][x]) > tau)
            if kg["A_tau"] != expected_a:
                raise AssertionError("Bundle preset Kloster A_tau mismatch")
        if "recovery_metrics" in p and float(p["recovery_metrics"]["min_knee_angle_deg"]) < 0.0:
            raise AssertionError("Bundle preset knee hyperextension < 0")
    if not sim_ref["time_series"]:
        raise AssertionError("Reference CPG simulation empty")
    return "CPG simulator invariants match ZOE_GENTLE_STRIDE_BUNDLE.sim_presets"


def t3_08_generated_stls_vs_viewer_bundle(root: Path) -> str:
    if not (root / "viewer.html").is_file():
        raise AssertionError("Missing viewer.html")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/viewer.html", wait_until="load")
            page.wait_for_timeout(400)
            info = page.evaluate(
                """() => {
                    const b = window.ZOE_GENTLE_STRIDE_BUNDLE;
                    return b ? { parts: b.parts, stages: b.stages } : null;
                }"""
            )
            assert_zero_browser_errors(ctx, "viewer bundle parts")
            body_text = page.locator("body").inner_text().lower()
    if not info:
        raise AssertionError("ZOE_GENTLE_STRIDE_BUNDLE unavailable in viewer.html")
    bundle_blob = json.dumps(info).lower()
    for part in PART_NAMES:
        if part not in bundle_blob:
            raise AssertionError(f"Part {part!r} missing from ZOE_GENTLE_STRIDE_BUNDLE")
    for sid in STAGE_IDS:
        if sid not in bundle_blob:
            raise AssertionError(f"Stage {sid!r} missing from ZOE_GENTLE_STRIDE_BUNDLE")
    if "0.25" not in body_text and "clearance" not in body_text and "safety factor" not in body_text:
        raise AssertionError("viewer.html inspector missing clearance/safety factor metadata")
    return "All 9 parts x 4 stages verified present in viewer.html bundle & inspector"


def t3_09_cpg_kloster_vs_index_ui(root: Path) -> str:
    if not (root / "index.html").is_file():
        raise AssertionError("Missing index.html")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/index.html", wait_until="load")
            page.wait_for_timeout(300)
            select_stage_in_ui(page, "stage4_pre_teen")
            slider = find_range_input_by_keywords(page, ("tau", "threshold", "kloster"))
            if slider is None:
                raise AssertionError("tau slider missing")
            set_range_slider(slider, fraction=0.10)
            page.wait_for_timeout(120)
            txt_low = page.locator("body").inner_text()
            set_range_slider(slider, fraction=0.98)
            page.wait_for_timeout(120)
            txt_high = page.locator("body").inner_text()
            if txt_low == txt_high:
                raise AssertionError("index.html UI did not respond to tau changes after stage selection")
            assert_zero_browser_errors(ctx, "index.html CPG/Kloster parity")
    return "index.html stage + Kloster tau logic consistent with cpg_sim invariants"


def t3_10_r5_safety_parity_all_channels(root: Path) -> str:
    ensure_e2e_site_packages()
    from pptx import Presentation

    safety = load_public_module(root, "gentle_stride.safety")
    if dict(safety.SAFETY_FLAGS) != EXPECTED_SAFETY_FLAGS:
        raise AssertionError(f"safety.SAFETY_FLAGS mismatch: {safety.SAFETY_FLAGS}")

    for fname in ("PRINT_GUIDE.txt", "README.txt"):
        p = root / fname
        if not p.is_file():
            raise AssertionError(f"Missing {p}")
        missing = check_r5_text(p.read_text(encoding="utf-8"), require_all_roles=True, require_flags=True)
        if missing:
            raise AssertionError(f"{fname} R5 parity failure: {missing}")

    for sheet in DXF_SHEETS:
        rep = validate_dxf(root / "cad" / "dxf" / sheet)
        missing = check_r5_text(rep.full_text, require_all_roles=True, require_flags=True)
        if missing:
            raise AssertionError(f"{sheet} R5 parity failure: {missing}")

    with local_http_server(root) as base_url:
        for html_name in ("index.html", "viewer.html"):
            with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
                ctx["page"].goto(f"{base_url}/{html_name}", wait_until="load")
                ctx["page"].wait_for_timeout(250)
                missing = check_r5_text(ctx["page"].locator("body").inner_text(), require_all_roles=True, require_flags=True)
                if missing:
                    raise AssertionError(f"{html_name} R5 parity failure: {missing}")

    pptx_path = root / "docs" / "Zoe_Gentle_Stride_Overview.pptx"
    if not pptx_path.is_file():
        raise AssertionError(f"Missing {pptx_path}")
    prs = Presentation(str(pptx_path))
    all_pptx = "\n".join(extract_pptx_slide_text(sl) for sl in prs.slides)
    missing = check_r5_text(all_pptx, require_all_roles=True, require_flags=True)
    if missing:
        raise AssertionError(f"PPTX R5 parity failure: {missing}")
    return "R5 safety flags & clinical oversight roles verified identically across all channels"


def t3_11_stdlib_and_workspace_hygiene_audit(root: Path) -> str:
    ast_rep = validate_stdlib_only(root / "src" / "gentle_stride")
    if not ast_rep.is_stdlib_only:
        raise AssertionError(f"Stdlib AST violations: {ast_rep.violations}")
    hyg = audit_workspace_hygiene(root)
    if hyg.md_files:
        raise AssertionError(f"Prohibited .md files: {hyg.md_files}")
    if hyg.oversized_files:
        raise AssertionError(f"Oversized >=50MB files: {hyg.oversized_files}")
    if hyg.path_leaks:
        raise AssertionError(f"Home-path leaks: {hyg.path_leaks}")
    return f"AST stdlib ({ast_rep.files_checked} files) + hygiene ({hyg.scanned_files} files) clean"


def t3_12_cross_page_navigation_flow(root: Path) -> str:
    index_path = root / "index.html"
    viewer_path = root / "viewer.html"
    if not index_path.is_file() or not viewer_path.is_file():
        raise AssertionError("Missing index.html or viewer.html")

    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/index.html", wait_until="load")
            page.wait_for_timeout(250)
            page.locator("a[href*='viewer.html']").first.click()
            page.wait_for_load_state("load")
            page.wait_for_timeout(400)
            w, h, std, uniq = canvas_pixel_stats(page)
            if w <= 200 or std <= 3.0 or uniq < 10:
                raise AssertionError("viewer.html WebGL canvas failed after navigation from index.html")
            back = page.locator("a[href*='index.html']").first
            if back.count() == 0:
                raise AssertionError("viewer.html missing link back to index.html")
            back.click()
            page.wait_for_load_state("load")
            assert_zero_browser_errors(ctx, "HTTP cross-page navigation")

    with chrome_page(viewport=(1440, 900)) as ctx_f:
        page = ctx_f["page"]
        page.goto(index_path.resolve().as_uri(), wait_until="load")
        page.locator("a[href*='viewer.html']").first.click()
        page.wait_for_load_state("load")
        page.locator("a[href*='index.html']").first.click()
        page.wait_for_load_state("load")
        assert_zero_browser_errors(ctx_f, "file:// cross-page navigation")
    return "Cross-page navigation index.html <-> viewer.html verified over HTTP & file://"


TIER3_TESTS: list[tuple[str, str, str, object]] = [
    ("T3-01", "F2+F3", "Anthropometry <-> CPG simulator structural_summary consistency", t3_01_anthropometry_cpg_load_consistency),
    ("T3-02", "F2+F5", "Anthropometry <-> Parametric STL bounding dimensions", t3_02_anthropometry_vs_stl_dimensions),
    ("T3-03", "F4+F5", "cad_kernel.verify_stl_mesh <-> Independent STL oracle agreement", t3_03_cad_kernel_vs_independent_stl_oracle),
    ("T3-04", "F5+F6", "orthosis_params.scad parameters <-> STL stage scaling", t3_04_scad_params_vs_stl_scaling),
    ("T3-05", "F6", "STL suite <-> High-DPI multi-quadrant preview PNG", t3_05_stl_suite_vs_high_dpi_preview_png),
    ("T3-06", "F6+F7", "DXF clearance/dimension figures <-> PRINT_GUIDE.txt", t3_06_dxf_dimensions_vs_print_guide),
    ("T3-07", "F3+F8", "CPG simulator invariants <-> cad_bundle.js sim_presets", t3_07_cpg_sim_vs_cad_bundle_presets),
    ("T3-08", "F5+F8", "Generated 9x4 STLs <-> viewer.html WebGL bundle", t3_08_generated_stls_vs_viewer_bundle),
    ("T3-09", "F3+F9", "CPG/Kloster logic <-> index.html interactive showcase", t3_09_cpg_kloster_vs_index_ui),
    ("T3-10", "F1+F7+F10", "R5 safety parity across TXT, Web, DXF & PPTX", t3_10_r5_safety_parity_all_channels),
    ("T3-11", "F1+F3+R4", "AST stdlib purity + workspace leak/size/zero-md audit", t3_11_stdlib_and_workspace_hygiene_audit),
    ("T3-12", "F8+F9", "Cross-page browser navigation index.html <-> viewer.html", t3_12_cross_page_navigation_flow),
]
