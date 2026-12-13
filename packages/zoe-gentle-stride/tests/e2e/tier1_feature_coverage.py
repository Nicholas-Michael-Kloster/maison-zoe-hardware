"""Tier 1: Isolated Feature Coverage (56 happy-path E2E tests across F1-F10)."""

from __future__ import annotations

import json
import math
from pathlib import Path
import re
import tempfile

from .oracles import (
    DXF_SHEETS,
    EXPECTED_SAFETY_FLAGS,
    MAX_FILE_BYTES,
    PART_NAMES,
    SCAD_FILES,
    STAGE_IDS,
    assert_zero_browser_errors,
    canvas_pixel_stats,
    check_r5_text,
    chrome_page,
    convert_pptx_to_pngs,
    ensure_e2e_site_packages,
    extract_mesh_report_fields,
    extract_pptx_slide_text,
    find_checkbox_by_keywords,
    find_range_input_by_keywords,
    find_stage_select,
    home_leak_patterns,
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


def _normalize_stages(anthropometry_mod) -> list[tuple[str, dict]]:
    raw = anthropometry_mod.GROWTH_STAGES
    out: list[tuple[str, dict]] = []
    if isinstance(raw, dict):
        for sid, spec in raw.items():
            out.append((sid, load_stage_spec_fields(spec)))
    else:
        for spec in raw:
            fields = load_stage_spec_fields(spec)
            sid = pick_field(fields, ("stage_id", "id", "name"), context="GrowthStageSpec")
            out.append((sid, fields))
    return out


# ---------------------------------------------------------------------------
# F1: R5 Safety & Regulatory Framing (6 tests)
# ---------------------------------------------------------------------------

def t1_f1_01_safety_flags(root: Path) -> str:
    safety = load_public_module(root, "gentle_stride.safety")
    flags = safety.SAFETY_FLAGS
    if not isinstance(flags, dict):
        raise AssertionError(f"SAFETY_FLAGS must be a dict, got {type(flags)}")
    for k, expected in EXPECTED_SAFETY_FLAGS.items():
        if k not in flags:
            raise AssertionError(f"Missing SAFETY_FLAGS key: {k}")
        if flags[k] is not expected and not (isinstance(expected, int) and not isinstance(expected, bool) and flags[k] == expected and type(flags[k]) is int):
            raise AssertionError(f"SAFETY_FLAGS[{k!r}] = {flags[k]!r}, expected {expected!r}")
    return "SAFETY_FLAGS verified exact False/0 values"


def t1_f1_02_notices(root: Path) -> str:
    safety = load_public_module(root, "gentle_stride.safety")
    preclinical = str(safety.PRECLINICAL_NOTICE)
    oversight = str(safety.CLINICAL_OVERSIGHT_DISCLAIMER)
    combined = preclinical + "\n" + oversight
    missing = check_r5_text(combined, require_all_roles=True, require_flags=False)
    if missing:
        raise AssertionError(f"Safety notices missing required R5 content: {missing}")
    lower = oversight.lower()
    if "zero" not in lower and "no " not in lower:
        raise AssertionError("CLINICAL_OVERSIGHT_DISCLAIMER should explicitly negate clinical/actuation claims")
    return "PRECLINICAL_NOTICE & CLINICAL_OVERSIGHT_DISCLAIMER verified"


def t1_f1_03_formatters(root: Path) -> str:
    safety = load_public_module(root, "gentle_stride.safety")
    txt_banner = safety.format_text_banner()
    dxf_lines = safety.format_dxf_notice_lines()
    html_data = safety.format_html_banner_data()
    slide_footer = safety.format_slide_footer()

    if not isinstance(txt_banner, str) or not txt_banner.strip():
        raise AssertionError("format_text_banner() returned empty/non-str")
    if not isinstance(dxf_lines, (list, tuple)) or not dxf_lines:
        raise AssertionError("format_dxf_notice_lines() returned empty/non-sequence")
    if not isinstance(html_data, dict) or not html_data:
        raise AssertionError("format_html_banner_data() returned empty/non-dict")
    if not isinstance(slide_footer, str) or not slide_footer.strip():
        raise AssertionError("format_slide_footer() returned empty/non-str")

    for label, blob in (
        ("format_text_banner", txt_banner),
        ("format_dxf_notice_lines", "\n".join(str(x) for x in dxf_lines)),
        ("format_html_banner_data", json.dumps(html_data)),
        ("format_slide_footer", slide_footer),
    ):
        missing = check_r5_text(blob, require_all_roles=False, require_flags=True)
        if missing:
            raise AssertionError(f"{label} missing R5 items: {missing}")
    return "All 4 safety formatter payloads verified"


def t1_f1_04_cli_safety_json(root: Path) -> str:
    proc = run_cpg_cli(root, ["--json"])
    if proc.returncode != 0:
        raise AssertionError(f"cpg_sim CLI failed ({proc.returncode}): {proc.stderr}")
    data = json.loads(proc.stdout)
    sblock = data.get("safety")
    if not isinstance(sblock, dict):
        raise AssertionError(f"Missing 'safety' block in CLI JSON: keys={list(data.keys())}")
    for k, expected in EXPECTED_SAFETY_FLAGS.items():
        if sblock.get(k) is not expected and not (k == "tokens_used" and sblock.get(k) == 0 and type(sblock.get(k)) is int):
            raise AssertionError(f"CLI JSON safety.{k} = {sblock.get(k)!r}, expected {expected!r}")
    if sblock.get("hardware_output_emitted") is not False:
        raise AssertionError(f"Expected hardware_output_emitted=False, got {sblock.get('hardware_output_emitted')!r}")
    missing = check_r5_text(json.dumps(sblock), require_all_roles=True, require_flags=True)
    if missing:
        raise AssertionError(f"CLI safety JSON missing R5 framing: {missing}")
    return "CLI JSON safety block verified"


def t1_f1_05_text_and_dxf_r5(root: Path) -> str:
    for fname in ("PRINT_GUIDE.txt", "README.txt"):
        fpath = root / fname
        if not fpath.is_file():
            raise AssertionError(f"Missing {fpath}")
        txt = fpath.read_text(encoding="utf-8")
        missing = check_r5_text(txt, require_all_roles=True, require_flags=True)
        if missing:
            raise AssertionError(f"{fname} missing R5 items: {missing}")

    for sheet in DXF_SHEETS:
        dxf_path = root / "cad" / "dxf" / sheet
        if not dxf_path.is_file():
            raise AssertionError(f"Missing DXF sheet: {dxf_path}")
        rep = validate_dxf(dxf_path)
        if not rep.format_ok:
            raise AssertionError(f"{sheet} DXF parse error: {rep.error}")
        missing = check_r5_text(rep.full_text, require_all_roles=True, require_flags=True)
        if missing:
            raise AssertionError(f"{sheet} DXF missing R5 title-block items: {missing}")
    return "PRINT_GUIDE.txt, README.txt, and all 4 DXF sheets contain R5 framing"


def t1_f1_06_html_and_pptx_r5(root: Path) -> str:
    ensure_e2e_site_packages()
    from pptx import Presentation

    for page_name in ("index.html", "viewer.html"):
        if not (root / page_name).is_file():
            raise AssertionError(f"Missing HTML deliverable: {root / page_name}")
    pptx_path = root / "docs" / "Zoe_Gentle_Stride_Overview.pptx"
    if not pptx_path.is_file():
        raise AssertionError(f"Missing presentation: {pptx_path}")

    with local_http_server(root) as base_url:
        for page_name in ("index.html", "viewer.html"):
            with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
                page = ctx["page"]
                page.goto(f"{base_url}/{page_name}", wait_until="load")
                page.wait_for_timeout(300)
                assert_zero_browser_errors(ctx, page_name)
                body_text = page.locator("body").inner_text()
                missing = check_r5_text(body_text, require_all_roles=True, require_flags=True)
                if missing:
                    raise AssertionError(f"{page_name} DOM missing R5 items: {missing}")

    prs = Presentation(str(pptx_path))
    for idx, slide in enumerate(prs.slides):
        blob = extract_pptx_slide_text(slide)
        missing = check_r5_text(blob, require_all_roles=False, require_flags=True)
        if missing:
            raise AssertionError(f"PPTX slide {idx + 1} missing R5 items: {missing}")
    return f"index.html, viewer.html DOM and all {len(prs.slides)} PPTX slides verified for R5"


# ---------------------------------------------------------------------------
# F2: Pediatric Anthropometry & Structural Load/SF (6 tests)
# ---------------------------------------------------------------------------

def t1_f2_01_growth_stages_order(root: Path) -> str:
    anthro = load_public_module(root, "gentle_stride.anthropometry")
    stages = _normalize_stages(anthro)
    if len(stages) != 4:
        raise AssertionError(f"Expected 4 growth stages, got {len(stages)}")
    ids = tuple(sid for sid, _ in stages)
    if ids != STAGE_IDS:
        raise AssertionError(f"Stage order mismatch: got {ids}, expected {STAGE_IDS}")
    expected_masses = (16.0, 25.0, 35.0, 45.0)
    for (sid, fields), exp_m in zip(stages, expected_masses):
        mass = float(pick_field(fields, ("design_mass_kg", "mass_max_kg", "max_mass_kg", "mass_kg"), context=sid))
        if abs(mass - exp_m) > 0.5:
            raise AssertionError(f"{sid} design mass {mass} kg != expected {exp_m} kg")
    return "4 canonical pediatric growth stages verified in order"


def t1_f2_02_get_stage_dimensions(root: Path) -> str:
    anthro = load_public_module(root, "gentle_stride.anthropometry")
    expected = {
        "stage1_early_childhood": (210.0, 185.0, 150.0),
        "stage2_lower_primary": (265.0, 230.0, 185.0),
        "stage3_upper_primary": (320.0, 275.0, 215.0),
        "stage4_pre_teen": (375.0, 320.0, 245.0),
    }
    for sid, (exp_tib, exp_fem, exp_foot) in expected.items():
        fields = load_stage_spec_fields(anthro.get_stage(sid))
        tib = float(pick_field(fields, ("tibial_nom_mm", "tibial_length_mm", "tibial_nominal_mm", "tibial_mm"), context=sid))
        fem = float(pick_field(fields, ("femoral_nom_mm", "femoral_length_mm", "femoral_nominal_mm", "femoral_mm"), context=sid))
        foot = float(pick_field(fields, ("foot_nom_mm", "foot_length_mm", "foot_nominal_mm", "foot_mm"), context=sid))
        if abs(tib - exp_tib) > 1.0 or abs(fem - exp_fem) > 1.0 or abs(foot - exp_foot) > 1.0:
            raise AssertionError(
                f"{sid} geometry mismatch: got ({tib}, {fem}, {foot}), expected ({exp_tib}, {exp_fem}, {exp_foot})"
            )
    return "All 4 stage nominal anthropometric dimensions verified"


def t1_f2_03_interpolate_stage(root: Path) -> str:
    anthro = load_public_module(root, "gentle_stride.anthropometry")
    ages = (3.0, 5.5, 8.5, 11.0)
    prev = None
    for age in ages:
        fields = load_stage_spec_fields(anthro.interpolate_stage(age))
        mass = float(pick_field(fields, ("design_mass_kg", "mass_max_kg", "mass_kg"), context=f"age={age}"))
        tib = float(pick_field(fields, ("tibial_nom_mm", "tibial_length_mm", "tibial_nominal_mm", "tibial_mm"), context=f"age={age}"))
        fem = float(pick_field(fields, ("femoral_nom_mm", "femoral_length_mm", "femoral_nominal_mm", "femoral_mm"), context=f"age={age}"))
        foot = float(pick_field(fields, ("foot_nom_mm", "foot_length_mm", "foot_nominal_mm", "foot_mm"), context=f"age={age}"))
        cur = (mass, tib, fem, foot)
        if prev is not None:
            for idx, label in enumerate(("mass", "tibial", "femoral", "foot")):
                if cur[idx] <= prev[idx]:
                    raise AssertionError(f"Non-monotonic {label} at age {age}: {cur[idx]} <= {prev[idx]}")
        prev = cur
    return "interpolate_stage(3.0, 5.5, 8.5, 11.0) monotonically verified"


def t1_f2_04_structural_loads(root: Path) -> str:
    anthro = load_public_module(root, "gentle_stride.anthropometry")
    for sid in STAGE_IDS:
        spec = anthro.get_stage(sid)
        fields = load_stage_spec_fields(spec)
        mass = float(pick_field(fields, ("design_mass_kg", "mass_max_kg", "mass_kg"), context=sid))
        loads = anthro.compute_structural_loads(spec, dynamic_factor=3.0)
        w_n = float(pick_field(loads, ("W_N", "static_weight_N", "weight_N"), context=sid))
        f_gait = float(pick_field(loads, ("F_gait_N", "gait_peak_N"), context=sid))
        f_dyn = float(pick_field(loads, ("F_dyn_N", "dynamic_stumble_N"), context=sid))
        energy_j = float(
            pick_field(
                loads,
                ("energy_J", "leaf_spring_energy_J", "blade_energy_J", "blade_energy_gait_j", "blade_energy_dyn_j"),
                context=sid,
            )
        )
        torque_margin = float(
            pick_field(
                loads,
                (
                    "knee_stop_torque_margin",
                    "knee_stop_margin_Nm",
                    "knee_stop_sf",
                    "knee_stop_sf_static",
                    "knee_stop_sf_dynamic",
                    "knee_torque_margin_Nm",
                ),
                context=sid,
            )
        )
        expected_w = mass * 9.80665
        if abs(w_n - expected_w) / expected_w > 0.01:
            raise AssertionError(f"{sid} W_N={w_n} deviates >1% from {expected_w}")
        if abs(f_gait - 1.8 * w_n) / (1.8 * w_n) > 0.02:
            raise AssertionError(f"{sid} F_gait_N={f_gait} != 1.8*W_N ({1.8*w_n})")
        if abs(f_dyn - 3.0 * w_n) / (3.0 * w_n) > 0.02:
            raise AssertionError(f"{sid} F_dyn_N={f_dyn} != 3.0*W_N ({3.0*w_n})")
        if energy_j <= 0.0 or torque_margin <= 0.0:
            raise AssertionError(f"{sid} invalid energy_J={energy_j} or torque_margin={torque_margin}")
    return "Structural loads, energy_J, and knee-stop margin verified across all 4 stages"


def t1_f2_05_safety_factors(root: Path) -> str:
    anthro = load_public_module(root, "gentle_stride.anthropometry")
    for sid in STAGE_IDS:
        loads = anthro.compute_structural_loads(anthro.get_stage(sid), dynamic_factor=3.0)
        sf_static = float(pick_field(loads, ("sf_static", "min_sf_static"), context=sid))
        sf_dyn = float(pick_field(loads, ("sf_dynamic", "min_sf_dynamic"), context=sid))
        if sf_static < 4.0:
            raise AssertionError(f"{sid} sf_static={sf_static} < 4.0")
        if sf_dyn < 2.0:
            raise AssertionError(f"{sid} sf_dynamic={sf_dyn} < 2.0")
        for opt_key in ("strut_buckling_sf", "pin_shear_sf", "leaf_spring_sf"):
            if opt_key in loads and float(loads[opt_key]) < 2.0:
                raise AssertionError(f"{sid} {opt_key}={loads[opt_key]} < 2.0")
    return "sf_static >= 4.0 and sf_dynamic >= 2.0 verified across all 4 stages"


def t1_f2_06_tolerance_clearances(root: Path) -> str:
    anthro = load_public_module(root, "gentle_stride.anthropometry")
    loads = anthro.compute_structural_loads(anthro.get_stage("stage2_lower_primary"), dynamic_factor=3.0)
    strut_c = float(pick_field(loads, ("strut_radial_clearance_mm",), context="clearances"))
    pinch_g = float(pick_field(loads, ("pinch_guard_gap_mm",), context="clearances"))
    coupler_c = float(pick_field(loads, ("coupler_clearance_mm",), context="clearances"))
    liner_a = float(pick_field(loads, ("liner_allowance_mm",), context="clearances"))
    if abs(strut_c - 0.25) > 0.02:
        raise AssertionError(f"strut_radial_clearance_mm={strut_c} != 0.25")
    if not (0.0 < pinch_g < 1.0) or abs(pinch_g - 0.40) > 0.05:
        raise AssertionError(f"pinch_guard_gap_mm={pinch_g} expected ~0.40 (< 1.0)")
    if abs(coupler_c - 0.20) > 0.02:
        raise AssertionError(f"coupler_clearance_mm={coupler_c} != 0.20")
    if abs(liner_a - 6.0) > 0.1:
        raise AssertionError(f"liner_allowance_mm={liner_a} != 6.0")
    return "FDM tolerance clearances (0.25, 0.40, 0.20, 6.0 mm) verified"


# ---------------------------------------------------------------------------
# F3: Pure-Stdlib Spinal CPG & Gait-Bridge Simulator (6 tests)
# ---------------------------------------------------------------------------

def t1_f3_01_ast_stdlib_only(root: Path) -> str:
    rep = validate_stdlib_only(root / "src" / "gentle_stride")
    if not rep.is_stdlib_only:
        raise AssertionError(f"Stdlib AST violations in src/gentle_stride: {rep.violations}")
    return f"AST stdlib-only verified across {rep.files_checked} files"


def t1_f3_02_default_run_simulation(root: Path) -> str:
    cpg = load_public_module(root, "gentle_stride.cpg_sim")
    res = cpg.run_simulation()
    for key in ("safety", "stage", "time_series", "recovery_metrics", "kloster_gate"):
        if key not in res:
            raise AssertionError(f"run_simulation() missing key {key!r}")
    if not isinstance(res["time_series"], list) or len(res["time_series"]) < 50:
        raise AssertionError("run_simulation() time_series empty or too short")
    sblock = res["safety"]
    if sblock.get("tokens_used") != 0 or sblock.get("executed") is not False or sblock.get("hardware_output_emitted") is not False:
        raise AssertionError(f"Invalid safety flags in run_simulation(): {sblock}")
    return f"run_simulation() returned {len(res['time_series'])} valid frames"


def t1_f3_03_cpg_oscillation_stance_swing(root: Path) -> str:
    cpg = load_public_module(root, "gentle_stride.cpg_sim")
    res = cpg.run_simulation(stage_id="stage2_lower_primary", duration_s=8.0, cadence_hz=0.95)
    ts = res["time_series"]
    l_stances = [bool(f["l_stance"]) for f in ts]
    r_stances = [bool(f["r_stance"]) for f in ts]
    if not (any(l_stances) and not all(l_stances)):
        raise AssertionError("l_stance failed to alternate between stance and swing")
    if not (any(r_stances) and not all(r_stances)):
        raise AssertionError("r_stance failed to alternate between stance and swing")

    l_flex = [float(f["l_flex"]) for f in ts]
    l_ext = [float(f["l_ext"]) for f in ts]
    r_flex = [float(f["r_flex"]) for f in ts]
    if max(l_flex) - min(l_flex) < 0.2 or max(l_ext) - min(l_ext) < 0.2:
        raise AssertionError("Left flexor/extensor oscillators show insufficient oscillation amplitude")
    if max(r_flex) - min(r_flex) < 0.2:
        raise AssertionError("Right flexor oscillator shows insufficient oscillation amplitude")
    # Anti-phase check: l_flex - r_flex should change sign and swing significantly
    diff_lr = [lf - rf for lf, rf in zip(l_flex, r_flex)]
    if not (min(diff_lr) < -0.1 and max(diff_lr) > 0.1):
        raise AssertionError("Left/right oscillators do not exhibit anti-phase alternation")
    if any(float(f["blade_energy_j"]) < 0.0 for f in ts):
        raise AssertionError("Negative blade_energy_j encountered")
    return "CPG anti-phase oscillation and stance/swing gating verified"


def t1_f3_04_anti_hyperextension(root: Path) -> str:
    cpg = load_public_module(root, "gentle_stride.cpg_sim")
    for sid in STAGE_IDS:
        res = cpg.run_simulation(stage_id=sid, duration_s=8.0, stumble_time_s=3.2, stumble_magnitude=0.65)
        min_knee = float(res["recovery_metrics"]["min_knee_angle_deg"])
        if min_knee < 0.0:
            raise AssertionError(f"{sid} min_knee_angle_deg={min_knee} < 0.0")
        for f in res["time_series"]:
            if float(f["l_knee_deg"]) < 0.0 or float(f["r_knee_deg"]) < 0.0:
                raise AssertionError(f"{sid} knee hyperextension < 0 deg at t={f['t']}")
    return "Anti-hyperextension knee invariant (>= 0 deg) verified across all 4 stages"


def t1_f3_05_stumble_recovery(root: Path) -> str:
    cpg = load_public_module(root, "gentle_stride.cpg_sim")
    res = cpg.run_simulation(
        stage_id="stage2_lower_primary",
        duration_s=10.0,
        stumble_time_s=3.0,
        stumble_magnitude=0.65,
    )
    rm = res["recovery_metrics"]
    if rm.get("stumble_applied") is not True:
        raise AssertionError(f"Expected stumble_applied=True, got {rm}")
    peak = float(rm["peak_phase_error_rad"])
    final = float(rm["final_phase_error_rad"])
    settled = rm["settled_within_cycles"]
    if not (math.isfinite(peak) and math.isfinite(final) and peak > final):
        raise AssertionError(f"Stumble recovery did not decay: peak={peak}, final={final}")
    ts = res["time_series"]
    ts_post = [float(f["phase_error_rad"]) for f in ts if float(f["t"]) >= 3.0]
    ts_final = float(ts[-1]["phase_error_rad"])
    if not ts_post:
        raise AssertionError("No post-stumble frames in time_series")
    ts_peak = max(ts_post)
    if abs(final - ts_final) > 1e-3:
        raise AssertionError(f"recovery_metrics.final_phase_error_rad={final} != time_series final={ts_final}")
    if abs(peak - ts_peak) > 0.15 or ts_peak <= ts_final:
        raise AssertionError(
            f"recovery_metrics.peak_phase_error_rad={peak} inconsistent with time_series post-stumble max={ts_peak} -> final={ts_final}"
        )
    if settled is None or float(settled) <= 0 or float(settled) > 6.0:
        raise AssertionError(f"Unexpected settled_within_cycles={settled}")
    return f"Stumble recovery converged: peak={peak:.3f} -> final={final:.3f} rad in {settled} cycles"


def t1_f3_06_kloster_cli_json(root: Path) -> str:
    proc = run_cpg_cli(root, ["--stage", "stage3_upper_primary", "--stumble-at", "3.0", "--json"])
    if proc.returncode != 0:
        raise AssertionError(f"CLI exited {proc.returncode}: {proc.stderr}")
    data = json.loads(proc.stdout)
    kg = data["kloster_gate"]
    X = kg["X"]
    tau = float(kg["tau"])
    p = kg["p"]
    expected_a = sum(1 for x in X if float(p[x]) > tau)
    if kg["A_tau"] != expected_a:
        raise AssertionError(f"A_tau mismatch: got {kg['A_tau']}, expected {expected_a}")
    ratio = float(kg["ratio"])
    if not (0.0 <= ratio <= 1.0):
        raise AssertionError(f"Kloster ratio out of [0,1]: {ratio}")
    adv = str(kg["advisory_state"])
    if not adv or "prescri" in adv.lower() or "cleared" in adv.lower():
        raise AssertionError(f"Invalid advisory_state: {adv!r}")
    return f"CLI Kloster gate verified: A_tau={expected_a}/{len(X)} (tau={tau})"


# ---------------------------------------------------------------------------
# F4: Pure-Stdlib Closed-Manifold CAD & DXF Kernel (5 tests)
# ---------------------------------------------------------------------------

def t1_f4_01_kernel_verify_stl_mesh(root: Path) -> str:
    kernel = load_public_module(root, "gentle_stride.cad_kernel")
    stl_path = root / "cad" / "stl" / "stage2_lower_primary" / "telescoping_outer_strut.stl"
    if not stl_path.is_file():
        raise AssertionError(f"Missing STL: {stl_path}")
    for arg in (stl_path, stl_path.read_bytes()):
        rep = extract_mesh_report_fields(kernel.verify_stl_mesh(arg))
        if int(rep["open_edges"]) != 0 or int(rep["non_manifold_edges"]) != 0 or int(rep["degenerate_triangles"]) != 0:
            raise AssertionError(f"verify_stl_mesh failed manifoldness: {rep}")
        if float(rep["signed_volume_mm3"]) <= 0.0:
            raise AssertionError(f"verify_stl_mesh non-positive volume: {rep}")
    return "cad_kernel.verify_stl_mesh verified on path & bytes"


def t1_f4_02_oracle_stage2_stls(root: Path) -> str:
    stage_dir = root / "cad" / "stl" / "stage2_lower_primary"
    for part in PART_NAMES:
        stl_path = stage_dir / f"{part}.stl"
        if not stl_path.is_file():
            raise AssertionError(f"Missing Stage 2 STL: {stl_path}")
        rep = validate_binary_stl(stl_path)
        if not rep.is_watertight:
            raise AssertionError(f"{stl_path.name} failed STL oracle: {rep}")
    return "Independent binary STL oracle passed all 9 Stage 2 STLs"


def t1_f4_03_oracle_dxf_structure(root: Path) -> str:
    dxf_path = root / "cad" / "dxf" / "sheet01_general_assembly.dxf"
    if not dxf_path.is_file():
        raise AssertionError(f"Missing DXF: {dxf_path}")
    rep = validate_dxf(dxf_path)
    if not rep.format_ok:
        raise AssertionError(f"DXF format error: {rep.error}")
    if rep.total_geometric_entities <= 10:
        raise AssertionError(f"Too few geometric entities in sheet01: {rep.entity_counts}")
    return f"DXF sheet01 structure valid ({rep.total_geometric_entities} geometric entities)"


def t1_f4_04_oracle_dxf_dimensions_no_overlap(root: Path) -> str:
    for sheet in DXF_SHEETS:
        dxf_path = root / "cad" / "dxf" / sheet
        if not dxf_path.is_file():
            raise AssertionError(f"Missing DXF: {dxf_path}")
        rep = validate_dxf(dxf_path)
        if not rep.format_ok:
            raise AssertionError(f"{sheet} DXF error: {rep.error}")
        dim_count = rep.entity_counts.get("DIMENSION", 0)
        has_r12_dims = rep.dimension_layer_text_count >= 1 and rep.dimension_layer_line_count >= 2
        text_count = rep.entity_counts.get("TEXT", 0) + rep.entity_counts.get("MTEXT", 0)
        if (dim_count < 1 and not has_r12_dims) or text_count < 2:
            raise AssertionError(
                f"{sheet} lacks dimensions/annotations: counts={rep.entity_counts}, "
                f"dim_layer_text={rep.dimension_layer_text_count}, dim_layer_line={rep.dimension_layer_line_count}"
            )
        if rep.overlaps:
            raise AssertionError(f"{sheet} overlapping annotations detected: {rep.overlaps[:5]}")
    return "All 4 DXF sheets have dimensions and zero annotation overlaps"


def t1_f4_05_oracle_dxf_r5_title_blocks(root: Path) -> str:
    for sheet in DXF_SHEETS:
        dxf_path = root / "cad" / "dxf" / sheet
        if not dxf_path.is_file():
            raise AssertionError(f"Missing DXF: {dxf_path}")
        rep = validate_dxf(dxf_path)
        missing = check_r5_text(rep.full_text, require_all_roles=True, require_flags=True)
        if missing:
            raise AssertionError(f"{sheet} title block missing R5 content: {missing}")
    return "All 4 DXF sheets contain R5 title blocks"


# ---------------------------------------------------------------------------
# F5: Parametric Orthosis Parts & Clearances (6 tests)
# ---------------------------------------------------------------------------

def t1_f5_01_generate_stage_parts(root: Path) -> str:
    parts_mod = load_public_module(root, "gentle_stride.cad_parts")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        stl_out = tmp_path / "stl"
        scad_out = tmp_path / "scad"
        stl_out.mkdir()
        scad_out.mkdir()
        res = parts_mod.generate_stage_parts("stage2_lower_primary", stl_out, scad_out)
        for part in PART_NAMES:
            p_stl = stl_out / f"{part}.stl"
            if not p_stl.is_file():
                raise AssertionError(f"generate_stage_parts did not emit {p_stl.name}")
            rep = validate_binary_stl(p_stl)
            if not rep.is_watertight:
                raise AssertionError(f"Emitted {p_stl.name} failed STL oracle: {rep}")
        scad_emitted = list(scad_out.glob("*.scad"))
        if not scad_emitted:
            raise AssertionError("generate_stage_parts did not emit any .scad files")
        if not isinstance(res, dict) or not res:
            raise AssertionError("generate_stage_parts returned empty report")
    return "generate_stage_parts() emitted 9 watertight STLs + SCADs cleanly"


def t1_f5_02_all_36_stls_watertight(root: Path) -> str:
    count = 0
    for sid in STAGE_IDS:
        for part in PART_NAMES:
            stl_path = root / "cad" / "stl" / sid / f"{part}.stl"
            if not stl_path.is_file():
                raise AssertionError(f"Missing STL: {stl_path}")
            rep = validate_binary_stl(stl_path)
            if not rep.is_watertight:
                raise AssertionError(f"{sid}/{part}.stl failed watertightness: {rep}")
            count += 1
    return f"All {count} binary STLs (9 parts x 4 stages) verified watertight"


def t1_f5_03_telescoping_strut_clearance(root: Path) -> str:
    anthro = load_public_module(root, "gentle_stride.anthropometry")
    for sid in STAGE_IDS:
        loads = anthro.compute_structural_loads(anthro.get_stage(sid))
        clearance = float(pick_field(loads, ("strut_radial_clearance_mm",), context=sid))
        if clearance <= 0.0:
            raise AssertionError(f"{sid} non-positive strut_radial_clearance_mm={clearance}")
        outer_rep = validate_binary_stl(root / "cad" / "stl" / sid / "telescoping_outer_strut.stl")
        inner_rep = validate_binary_stl(root / "cad" / "stl" / sid / "telescoping_inner_pylon.stl")
        if not outer_rep.is_watertight or not inner_rep.is_watertight:
            raise AssertionError(f"{sid} strut STL invalid")
        outer_span = sorted(outer_rep.dimensions_mm)
        inner_span = sorted(inner_rep.dimensions_mm)
        if inner_span[0] >= outer_span[0] or inner_span[1] >= outer_span[1]:
            raise AssertionError(f"{sid} inner pylon cross-section {inner_span[:2]} >= outer strut {outer_span[:2]}")
    return "Telescoping strut radial clearance & envelope verified across 4 stages"


def t1_f5_04_knee_hinge_pinch_safety(root: Path) -> str:
    anthro = load_public_module(root, "gentle_stride.anthropometry")
    for sid in STAGE_IDS:
        loads = anthro.compute_structural_loads(anthro.get_stage(sid))
        gap = float(pick_field(loads, ("pinch_guard_gap_mm",), context=sid))
        if not (0.0 < gap < 1.0):
            raise AssertionError(f"{sid} pinch_guard_gap_mm={gap} violates 0 < gap < 1.0 mm")
        for pname in ("knee_hinge_upper_clevis", "knee_hinge_lower_yoke", "knee_zero_pinch_guard"):
            rep = validate_binary_stl(root / "cad" / "stl" / sid / f"{pname}.stl")
            if not rep.is_watertight:
                raise AssertionError(f"{sid}/{pname}.stl failed STL oracle")
    return "Knee hinge & zero-pinch guard (< 1.0 mm) verified across 4 stages"


def t1_f5_05_coupler_and_liner_allowances(root: Path) -> str:
    anthro = load_public_module(root, "gentle_stride.anthropometry")
    for sid in STAGE_IDS:
        loads = anthro.compute_structural_loads(anthro.get_stage(sid))
        coupler_c = float(pick_field(loads, ("coupler_clearance_mm",), context=sid))
        liner_a = float(pick_field(loads, ("liner_allowance_mm",), context=sid))
        if coupler_c <= 0.0:
            raise AssertionError(f"{sid} coupler_clearance_mm={coupler_c} <= 0")
        if liner_a < 6.0 - 1e-6:
            raise AssertionError(f"{sid} liner_allowance_mm={liner_a} < 6.0 mm")
        for pname in ("quick_release_coupler", "calf_cuff_shell", "thigh_cuff_shell"):
            rep = validate_binary_stl(root / "cad" / "stl" / sid / f"{pname}.stl")
            if not rep.is_watertight:
                raise AssertionError(f"{sid}/{pname}.stl failed STL oracle")
            if max(rep.dimensions_mm) < 20.0:
                raise AssertionError(f"{sid}/{pname}.stl unexpectedly tiny: {rep.dimensions_mm}")
    return "Quick-release coupler & 6.0 mm liner cuff allowances verified"


def t1_f5_06_scad_files_complete(root: Path) -> str:
    scad_dir = root / "cad" / "scad"
    for fname in SCAD_FILES:
        fpath = scad_dir / fname
        if not fpath.is_file():
            raise AssertionError(f"Missing SCAD file: {fpath}")
        rep = validate_scad(fpath)
        if not rep.balanced:
            raise AssertionError(f"{fname} unbalanced delimiters: {rep.balance_error}")
        if rep.bad_tokens:
            raise AssertionError(f"{fname} contains invalid tokens: {rep.bad_tokens}")
        if not rep.all_numbers and fname != "assembly.scad":
            raise AssertionError(f"{fname} has no numeric parameter values")
    return f"All {len(SCAD_FILES)} parametric .SCAD files lexically verified"


# ---------------------------------------------------------------------------
# F6: Generated .SCAD, .STL, .DXF & High-DPI PNG (5 tests)
# ---------------------------------------------------------------------------

def t1_f6_01_dxf_sheets_present(root: Path) -> str:
    for sheet in DXF_SHEETS:
        fpath = root / "cad" / "dxf" / sheet
        if not fpath.is_file() or fpath.stat().st_size == 0:
            raise AssertionError(f"Missing or empty DXF sheet: {fpath}")
        rep = validate_dxf(fpath)
        if not rep.format_ok or rep.total_geometric_entities == 0:
            raise AssertionError(f"{sheet} invalid DXF: {rep.error}")
    return "All 4 DXF blueprint sheets exist and parse cleanly"


def t1_f6_02_high_dpi_preview_png(root: Path) -> str:
    png_path = root / "assets" / "renders" / "orthosis_cad_preview.png"
    if not png_path.is_file():
        raise AssertionError(f"Missing CAD preview PNG: {png_path}")
    raw = png_path.read_bytes()
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise AssertionError("orthosis_cad_preview.png lacks PNG magic header")
    w, h, mean_std, unique = image_variance_stats(png_path)
    if w < 1200 or h < 800:
        raise AssertionError(f"Preview PNG resolution too low: {w}x{h} (need >= 1200x800)")
    if mean_std <= 5.0 or unique < 32:
        raise AssertionError(f"Preview PNG appears blank/uniform: std={mean_std:.2f}, unique={unique}")
    return f"CAD preview PNG verified: {w}x{h}, std={mean_std:.1f}, colors={unique}"


def t1_f6_03_stl_size_and_tricount(root: Path) -> str:
    for sid in STAGE_IDS:
        for part in PART_NAMES:
            stl_path = root / "cad" / "stl" / sid / f"{part}.stl"
            if not stl_path.is_file():
                raise AssertionError(f"Missing STL: {stl_path}")
            sz = stl_path.stat().st_size
            if sz >= MAX_FILE_BYTES:
                raise AssertionError(f"{stl_path.name} exceeds 50 MB: {sz}")
            rep = validate_binary_stl(stl_path)
            if rep.tri_count < 100:
                raise AssertionError(f"{sid}/{part}.stl has too few triangles ({rep.tri_count} < 100)")
    return "All 36 STLs are < 50 MB and >= 100 triangles"


def t1_f6_04_scad_stage_params(root: Path) -> str:
    params_path = root / "cad" / "scad" / "orthosis_params.scad"
    if not params_path.is_file():
        raise AssertionError(f"Missing {params_path}")
    rep = validate_scad(params_path)
    nums = set(round(n, 2) for n in rep.all_numbers)
    for expected in (210.0, 265.0, 320.0, 375.0, 150.0, 185.0, 215.0, 245.0):
        if expected not in nums:
            raise AssertionError(f"orthosis_params.scad missing expected dimension {expected} mm")
    return "orthosis_params.scad encodes all 4 pediatric tibial & foot dimensions"


def t1_f6_05_dxf_bounds_inside_border(root: Path) -> str:
    for sheet in DXF_SHEETS:
        dxf_path = root / "cad" / "dxf" / sheet
        if not dxf_path.is_file():
            raise AssertionError(f"Missing {dxf_path}")
        rep = validate_dxf(dxf_path)
        if not rep.format_ok or rep.non_finite_count > 0:
            raise AssertionError(f"{sheet} invalid coords: {rep.error}")
        span_x = rep.bbox_max[0] - rep.bbox_min[0]
        span_y = rep.bbox_max[1] - rep.bbox_min[1]
        if span_x <= 50.0 or span_y <= 50.0 or span_x > 5000.0 or span_y > 5000.0:
            raise AssertionError(f"{sheet} implausible sheet extents: {rep.bbox_min}..{rep.bbox_max}")
        if rep.border_bbox is None:
            raise AssertionError(f"{sheet} missing sheet border rectangle")
        if rep.out_of_border_entities:
            raise AssertionError(
                f"{sheet} entities outside border {rep.border_bbox}: {rep.out_of_border_entities[:5]}"
            )
    return "All 4 DXF sheets bounded cleanly inside sheet border"


# ---------------------------------------------------------------------------
# F7: PRINT_GUIDE.txt & README.txt (5 tests)
# ---------------------------------------------------------------------------

def t1_f7_01_txt_exist_zero_md(root: Path) -> str:
    for fname in ("PRINT_GUIDE.txt", "README.txt"):
        fpath = root / fname
        if not fpath.is_file() or fpath.stat().st_size == 0:
            raise AssertionError(f"Missing or empty {fpath}")
    md_files = [
        str(p.relative_to(root))
        for p in root.rglob("*")
        if p.is_file() and p.suffix.lower() == ".md" and ".git" not in p.parts
    ]
    if md_files:
        raise AssertionError(f"Prohibited .md files found in repo: {md_files}")
    return "PRINT_GUIDE.txt & README.txt exist and zero .md files present"


def t1_f7_02_print_guide_tolerances(root: Path) -> str:
    p = root / "PRINT_GUIDE.txt"
    if not p.is_file():
        raise AssertionError(f"Missing {p}")
    txt = p.read_text(encoding="utf-8")
    for token in ("0.25", "0.40", "0.20", "6.0"):
        if token not in txt:
            raise AssertionError(f"PRINT_GUIDE.txt missing tolerance stack-up figure {token!r}")
    if "tolerance" not in txt.lower():
        raise AssertionError("PRINT_GUIDE.txt missing tolerance discussion")
    return "PRINT_GUIDE.txt documents FDM tolerance stack-ups"


def t1_f7_03_print_guide_loads_sf(root: Path) -> str:
    p = root / "PRINT_GUIDE.txt"
    if not p.is_file():
        raise AssertionError(f"Missing {p}")
    txt = p.read_text(encoding="utf-8")
    lower = txt.lower()
    for mass_tok in ("16", "25", "35", "45"):
        if mass_tok not in txt:
            raise AssertionError(f"PRINT_GUIDE.txt missing stage mass {mass_tok} kg")
    if "4.0" not in txt or "2.0" not in txt:
        raise AssertionError("PRINT_GUIDE.txt missing SF 4.0 / 2.0 thresholds")
    if "petg" not in lower:
        raise AssertionError("PRINT_GUIDE.txt missing PETG / composite material allowable")
    return "PRINT_GUIDE.txt stage load/SF tables verified"


def t1_f7_04_print_guide_bom_assembly(root: Path) -> str:
    p = root / "PRINT_GUIDE.txt"
    if not p.is_file():
        raise AssertionError(f"Missing {p}")
    txt = p.read_text(encoding="utf-8")
    lower = txt.lower()
    for section_kw in ("bill of materials", "assembly"):
        if section_kw not in lower and ("bom" not in lower):
            raise AssertionError(f"PRINT_GUIDE.txt missing {section_kw!r} section")
    for hw_kw in ("liner", "strap", "pin", "m5"):
        if hw_kw not in lower:
            raise AssertionError(f"PRINT_GUIDE.txt BOM/assembly missing {hw_kw!r}")
    if not re.search(r"(?m)^\s*(?:1\.|step\s*1)", lower):
        raise AssertionError("PRINT_GUIDE.txt missing numbered assembly steps")
    return "PRINT_GUIDE.txt BOM & numbered assembly steps verified"


def t1_f7_05_txt_r5_and_no_leaks(root: Path) -> str:
    leaks = home_leak_patterns()
    for fname in ("PRINT_GUIDE.txt", "README.txt"):
        p = root / fname
        if not p.is_file():
            raise AssertionError(f"Missing {p}")
        txt = p.read_text(encoding="utf-8")
        missing = check_r5_text(txt, require_all_roles=True, require_flags=True)
        if missing:
            raise AssertionError(f"{fname} missing R5 items: {missing}")
        for pat in leaks:
            if pat in txt:
                raise AssertionError(f"{fname} contains home-path leak {pat}")
    return "PRINT_GUIDE.txt & README.txt R5-compliant with zero path leaks"


# ---------------------------------------------------------------------------
# F8: Zero-CDN Web Bundle & 3D CAD Viewer (6 tests)
# ---------------------------------------------------------------------------

def t1_f8_01_cad_bundle_export(root: Path) -> str:
    if not (root / "viewer.html").is_file() or not (root / "assets" / "js" / "cad_bundle.js").is_file():
        raise AssertionError("Missing viewer.html or assets/js/cad_bundle.js")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/viewer.html", wait_until="load")
            assert_zero_browser_errors(ctx, "viewer.html bundle check")
            bundle_info = page.evaluate(
                """() => {
                    const b = window.ZOE_GENTLE_STRIDE_BUNDLE;
                    if (!b) return null;
                    return {
                        keys: Object.keys(b),
                        stageCount: Array.isArray(b.stages) ? b.stages.length : Object.keys(b.stages || {}).length,
                        partCount: Array.isArray(b.parts) ? b.parts.length : Object.keys(b.parts || {}).length,
                    };
                }"""
            )
            if not bundle_info:
                raise AssertionError("window.ZOE_GENTLE_STRIDE_BUNDLE undefined")
            for k in ("safety", "stages", "parts", "sim_presets", "bom"):
                if k not in bundle_info["keys"]:
                    raise AssertionError(f"ZOE_GENTLE_STRIDE_BUNDLE missing key {k!r}: {bundle_info['keys']}")
            if bundle_info["stageCount"] != 4 or bundle_info["partCount"] < 9:
                raise AssertionError(f"Unexpected bundle counts: {bundle_info}")
    return "window.ZOE_GENTLE_STRIDE_BUNDLE verified in headless Chrome"


def t1_f8_02_viewer_file_and_http_zero_cdn(root: Path) -> str:
    viewer_path = root / "viewer.html"
    if not viewer_path.is_file():
        raise AssertionError(f"Missing {viewer_path}")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            resp = ctx["page"].goto(f"{base_url}/viewer.html", wait_until="load")
            if resp is None or resp.status != 200:
                raise AssertionError(f"HTTP status for viewer.html: {resp.status if resp else None}")
            ctx["page"].wait_for_timeout(300)
            assert_zero_browser_errors(ctx, "viewer.html HTTP")
    with chrome_page(viewport=(1440, 900)) as ctx:
        ctx["page"].goto(viewer_path.resolve().as_uri(), wait_until="load")
        ctx["page"].wait_for_timeout(300)
        assert_zero_browser_errors(ctx, "viewer.html file://")
    return "viewer.html loads cleanly over HTTP & file:// with zero CDN requests"


def t1_f8_03_viewer_webgl_nonblank(root: Path) -> str:
    viewer_path = root / "viewer.html"
    if not viewer_path.is_file():
        raise AssertionError(f"Missing {viewer_path}")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/viewer.html", wait_until="load")
            page.wait_for_timeout(500)
            assert_zero_browser_errors(ctx, "viewer.html WebGL")
            w, h, std, uniq = canvas_pixel_stats(page)
            if w <= 300 or h <= 300:
                raise AssertionError(f"WebGL canvas too small: {w}x{h}")
            if std <= 3.0 or uniq < 12:
                raise AssertionError(f"WebGL canvas appears blank: std={std:.2f}, unique={uniq}")
    return f"viewer.html WebGL canvas rendered non-blank ({w:.0f}x{h:.0f}, colors={uniq})"


def t1_f8_04_viewer_zero_autoplay(root: Path) -> str:
    viewer_path = root / "viewer.html"
    if not viewer_path.is_file():
        raise AssertionError(f"Missing {viewer_path}")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/viewer.html", wait_until="load")
            page.wait_for_timeout(300)
            media_auto = page.locator("audio[autoplay], video[autoplay]").count()
            if media_auto > 0:
                raise AssertionError(f"Found {media_auto} autoplay media elements")
            snap1 = page.locator("canvas").first.screenshot()
            page.wait_for_timeout(1200)
            snap2 = page.locator("canvas").first.screenshot()
            if snap1 != snap2:
                raise AssertionError("viewer.html canvas mutated during 1200ms idle (autoplay detected)")
            assert_zero_browser_errors(ctx, "viewer.html zero autoplay")
    return "viewer.html zero autoplay confirmed (1200ms stationary canvas)"


def t1_f8_05_viewer_interactive_controls(root: Path) -> str:
    viewer_path = root / "viewer.html"
    if not viewer_path.is_file():
        raise AssertionError(f"Missing {viewer_path}")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/viewer.html", wait_until="load")
            page.wait_for_timeout(400)
            before_text = page.locator("body").inner_text()
            png_initial = page.locator("canvas").first.screenshot()

            select_stage_in_ui(page, "stage4_pre_teen")
            page.wait_for_timeout(200)
            after_stage_text = page.locator("body").inner_text()
            if after_stage_text == before_text:
                raise AssertionError("Stage switch in viewer.html did not update inspector text")
            png_after_stage = page.locator("canvas").first.screenshot()
            if png_after_stage == png_initial:
                raise AssertionError("Stage switch in viewer.html did not update WebGL canvas")

            explode = find_range_input_by_keywords(page, ("explode", "spread"))
            if explode is None:
                raise AssertionError("Explode slider not found in viewer.html")
            set_range_slider(explode, fraction=0.6)
            page.wait_for_timeout(200)
            png_after_explode = page.locator("canvas").first.screenshot()
            if png_after_explode == png_after_stage:
                raise AssertionError("Explode slider in viewer.html did not update WebGL canvas")

            wireframe = find_checkbox_by_keywords(page, ("wireframe",))
            if wireframe is None:
                raise AssertionError("Wireframe toggle not found in viewer.html")
            wireframe.click()
            page.wait_for_timeout(200)
            png_after_wireframe = page.locator("canvas").first.screenshot()
            if png_after_wireframe == png_after_explode:
                raise AssertionError("Wireframe toggle in viewer.html did not update WebGL canvas")

            part_toggle = find_checkbox_by_keywords(page, ("cuff", "strut", "blade", "coupler"))
            if part_toggle is None:
                raise AssertionError("Part visibility toggle not found in viewer.html")
            part_toggle.click()
            page.wait_for_timeout(250)
            png_after_part = page.locator("canvas").first.screenshot()
            if png_after_part == png_after_wireframe:
                raise AssertionError("Part visibility toggle in viewer.html did not update WebGL canvas")
            assert_zero_browser_errors(ctx, "viewer.html controls")
    return "viewer.html stage, explode, wireframe, and part controls verified"


def t1_f8_06_viewer_orbit_zoom_presets(root: Path) -> str:
    viewer_path = root / "viewer.html"
    if not viewer_path.is_file():
        raise AssertionError(f"Missing {viewer_path}")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/viewer.html", wait_until="load")
            page.wait_for_timeout(400)
            canvas = page.locator("canvas").first
            box = canvas.bounding_box()
            if not box:
                raise AssertionError("Canvas missing")
            snap1 = canvas.screenshot()
            cx = box["x"] + box["width"] * 0.5
            cy = box["y"] + box["height"] * 0.5
            page.mouse.move(cx, cy)
            page.mouse.down()
            page.mouse.move(cx + 90, cy - 45, steps=6)
            page.mouse.up()
            page.mouse.wheel(0, -180)
            page.wait_for_timeout(250)
            snap2 = canvas.screenshot()
            if snap1 == snap2:
                raise AssertionError("Mouse drag/wheel did not update viewer camera")

            preset_btn = page.locator("button").filter(has_text=re.compile(r"\b(front|side|top|iso)\b", re.I))
            if preset_btn.count() == 0:
                raise AssertionError("No camera preset buttons (Iso/Front/Side/Top) found in viewer.html")
            preset_btn.first.click()
            page.wait_for_timeout(200)
            assert_zero_browser_errors(ctx, "viewer.html orbit/presets")
    return "viewer.html orbit, zoom, and preset view controls verified"


# ---------------------------------------------------------------------------
# F9: Zero-CDN Gait & CPG Showcase (6 tests)
# ---------------------------------------------------------------------------

def t1_f9_01_index_file_and_http_zero_cdn(root: Path) -> str:
    index_path = root / "index.html"
    if not index_path.is_file():
        raise AssertionError(f"Missing {index_path}")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            resp = ctx["page"].goto(f"{base_url}/index.html", wait_until="load")
            if resp is None or resp.status != 200:
                raise AssertionError(f"HTTP status for index.html: {resp.status if resp else None}")
            ctx["page"].wait_for_timeout(300)
            assert_zero_browser_errors(ctx, "index.html HTTP")
    with chrome_page(viewport=(1440, 900)) as ctx:
        ctx["page"].goto(index_path.resolve().as_uri(), wait_until="load")
        ctx["page"].wait_for_timeout(300)
        assert_zero_browser_errors(ctx, "index.html file://")
    return "index.html loads cleanly over HTTP & file:// with zero CDN requests"


def t1_f9_02_index_zero_autoplay(root: Path) -> str:
    index_path = root / "index.html"
    if not index_path.is_file():
        raise AssertionError(f"Missing {index_path}")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/index.html", wait_until="load")
            page.wait_for_timeout(250)
            if page.locator("audio[autoplay], video[autoplay]").count() > 0:
                raise AssertionError("index.html contains autoplay media tags")
            play_btns = page.locator("button").filter(has_text=re.compile(r"\b(play|start)\b", re.I))
            if play_btns.count() == 0:
                raise AssertionError("index.html missing Play/Start button on paused initial load")
            snap1 = page.locator("canvas").first.screenshot()
            body1 = page.locator("body").inner_text()
            page.wait_for_timeout(1200)
            snap2 = page.locator("canvas").first.screenshot()
            body2 = page.locator("body").inner_text()
            if snap1 != snap2:
                raise AssertionError("index.html canvas changed while idle (autoplay detected)")
            if body1 != body2:
                raise AssertionError("index.html DOM time/phase readout changed while idle (text autoplay detected)")
            assert_zero_browser_errors(ctx, "index.html zero autoplay")
    return "index.html zero autoplay confirmed"


def t1_f9_03_index_play_pause(root: Path) -> str:
    index_path = root / "index.html"
    if not index_path.is_file():
        raise AssertionError(f"Missing {index_path}")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/index.html", wait_until="load")
            page.wait_for_timeout(250)
            play_btn = page.locator("button").filter(has_text=re.compile(r"\b(play|start)\b", re.I)).first
            snap_initial = page.locator("canvas").first.screenshot()
            play_btn.click()
            page.wait_for_timeout(800)
            snap_playing = page.locator("canvas").first.screenshot()
            if snap_playing == snap_initial:
                raise AssertionError("Clicking Play did not animate gait/CPG canvas")
            pause_btn = page.locator("button").filter(has_text=re.compile(r"\bpause\b", re.I))
            if pause_btn.count() > 0:
                pause_btn.first.click()
            else:
                play_btn.click()
            page.wait_for_timeout(150)
            snap_paused_1 = page.locator("canvas").first.screenshot()
            page.wait_for_timeout(600)
            snap_paused_2 = page.locator("canvas").first.screenshot()
            if snap_paused_1 != snap_paused_2:
                raise AssertionError("Canvas continued animating after Pause")
            assert_zero_browser_errors(ctx, "index.html play/pause")
    return "index.html Play/Pause verified"


def t1_f9_04_index_stumble_button(root: Path) -> str:
    index_path = root / "index.html"
    if not index_path.is_file():
        raise AssertionError(f"Missing {index_path}")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/index.html", wait_until="load")
            page.wait_for_timeout(250)
            play_btn = page.locator("button").filter(has_text=re.compile(r"\b(play|start)\b", re.I)).first
            play_btn.click()
            page.wait_for_timeout(300)
            stumble_btn = page.locator("button").filter(has_text=re.compile(r"stumble|perturb", re.I))
            if stumble_btn.count() == 0:
                raise AssertionError("Stumble trigger button not found in index.html")
            non_btn_js = """() => {
                const clone = document.body.cloneNode(true);
                clone.querySelectorAll('button').forEach(b => b.remove());
                return clone.innerText || '';
            }"""
            base1 = page.evaluate(non_btn_js)
            page.wait_for_timeout(250)
            base2 = page.evaluate(non_btn_js)
            pre_png = page.locator("canvas").first.screenshot()

            stumble_btn.first.click()
            page.wait_for_timeout(150)
            post_150 = page.evaluate(non_btn_js)
            page.wait_for_timeout(350)
            post_500 = page.evaluate(non_btn_js)
            post_png = page.locator("canvas").first.screenshot()

            txt = page.locator("body").inner_text()
            if "nan" in txt.lower() or "undefined" in txt.lower():
                raise AssertionError("NaN/undefined appeared in index.html after Stumble")

            post_lower = post_500.lower()
            if not any(kw in post_lower for kw in ("stumble", "recovery", "perturb", "phase error", "phase_error")):
                raise AssertionError("No stumble/phase-recovery readout visible outside button labels after Stumble")

            rel_pat = re.compile(r"\b(?:stumble\w*|perturb\w*|recovery|peak|phase[\s_]*error|settle\w*|shock)\b", re.I)
            time_pat = re.compile(r"\b(?:t|time|elapsed)\s*[:=]\s*[-+]?\d+(?:\.\d+)?\s*(?:s|sec|ms)?\b", re.I)
            num_pat = re.compile(r"[-+]?\d+(?:\.\d+)?")

            def _extract_rel_segments(text: str) -> list[str]:
                segs: list[str] = []
                for chunk in re.split(r"[\n|;]+", text):
                    cleaned = time_pat.sub("", chunk).strip()
                    if cleaned and rel_pat.search(cleaned):
                        segs.append(cleaned)
                return segs

            def _status_tokens(segs: list[str]) -> list[str]:
                return [num_pat.sub("#", s).strip().lower() for s in segs]

            def _rel_numbers(segs: list[str]) -> list[float]:
                vals: list[float] = []
                for s in segs:
                    for m in num_pat.finditer(s):
                        vals.append(float(m.group(0)))
                return vals

            b1_segs = _extract_rel_segments(base1)
            b2_segs = _extract_rel_segments(base2)
            p1_segs = _extract_rel_segments(post_150)
            p2_segs = _extract_rel_segments(post_500)

            status_changed = (
                _status_tokens(p1_segs) != _status_tokens(b2_segs)
                or _status_tokens(p2_segs) != _status_tokens(b2_segs)
            )

            b1_nums = _rel_numbers(b1_segs)
            b2_nums = _rel_numbers(b2_segs)
            baseline_delta = (
                max((abs(a - b) for a, b in zip(b1_nums, b2_nums)), default=0.0)
                if len(b1_nums) == len(b2_nums)
                else 0.0
            )
            min_jump = max(0.05, 2.0 * baseline_delta)
            numeric_jumped = False
            for p_nums in (_rel_numbers(p1_segs), _rel_numbers(p2_segs)):
                if len(p_nums) == len(b2_nums) and any(abs(p - b) >= min_jump for p, b in zip(p_nums, b2_nums)):
                    numeric_jumped = True
                    break

            if not (p1_segs or p2_segs) or not (status_changed or numeric_jumped):
                raise AssertionError("Clicking Stumble produced no observable stumble-status or phase-error jump")
            if post_png == pre_png and post_500 == base2:
                raise AssertionError("Clicking Stumble produced no canvas or DOM delta")
            assert_zero_browser_errors(ctx, "index.html stumble")
    return "index.html Stumble perturbation verified"


def t1_f9_05_index_kloster_display(root: Path) -> str:
    index_path = root / "index.html"
    if not index_path.is_file():
        raise AssertionError(f"Missing {index_path}")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/index.html", wait_until="load")
            page.wait_for_timeout(300)
            body_before = page.locator("body").inner_text()
            if "a_tau" not in body_before.lower() and "aτ" not in body_before.lower() and "kloster" not in body_before.lower():
                raise AssertionError("Kloster A_tau(p) readout missing from index.html")
            tau_slider = find_range_input_by_keywords(page, ("tau", "threshold", "kloster"))
            if tau_slider is None:
                raise AssertionError("Kloster tau slider missing from index.html")
            set_range_slider(tau_slider, fraction=0.95)
            page.wait_for_timeout(200)
            body_after = page.locator("body").inner_text()
            if body_after == body_before:
                raise AssertionError("Adjusting tau slider did not update Kloster display")
            assert_zero_browser_errors(ctx, "index.html Kloster display")
    return "index.html Kloster A_tau(p) bars & tau slider verified"


def t1_f9_06_index_safety_and_viewer_link(root: Path) -> str:
    index_path = root / "index.html"
    if not index_path.is_file():
        raise AssertionError(f"Missing {index_path}")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/index.html", wait_until="load")
            page.wait_for_timeout(300)
            body_txt = page.locator("body").inner_text()
            missing = check_r5_text(body_txt, require_all_roles=True, require_flags=True)
            if missing:
                raise AssertionError(f"index.html R5 banner missing: {missing}")
            link = page.locator("a[href*='viewer.html']").first
            if link.count() == 0:
                raise AssertionError("Navigation link to viewer.html missing in index.html")
            link.click()
            page.wait_for_load_state("load")
            if "viewer.html" not in page.url:
                raise AssertionError(f"Navigation failed, url={page.url}")
            assert_zero_browser_errors(ctx, "index.html -> viewer.html nav")
    return "index.html R5 banner & viewer.html navigation verified"


# ---------------------------------------------------------------------------
# F10: Publication-Grade .pptx Presentation (5 tests)
# ---------------------------------------------------------------------------

def t1_f10_01_pptx_opens_16x9(root: Path) -> str:
    ensure_e2e_site_packages()
    from pptx import Presentation

    pptx_path = root / "docs" / "Zoe_Gentle_Stride_Overview.pptx"
    if not pptx_path.is_file():
        raise AssertionError(f"Missing {pptx_path}")
    prs = Presentation(str(pptx_path))
    w_in = prs.slide_width / 914400.0
    h_in = prs.slide_height / 914400.0
    if abs(w_in - 13.333) > 0.08 or abs(h_in - 7.5) > 0.08:
        raise AssertionError(f"Expected 16:9 (13.333x7.5 in), got {w_in:.3f}x{h_in:.3f} in")
    if len(prs.slides) < 8:
        raise AssertionError(f"Expected >= 8 slides, got {len(prs.slides)}")
    return f"PPTX verified 16:9 ({w_in:.3f}x{h_in:.3f} in) with {len(prs.slides)} slides"


def t1_f10_02_pptx_pillars_and_r5_slide(root: Path) -> str:
    ensure_e2e_site_packages()
    from pptx import Presentation

    pptx_path = root / "docs" / "Zoe_Gentle_Stride_Overview.pptx"
    if not pptx_path.is_file():
        raise AssertionError(f"Missing {pptx_path}")
    prs = Presentation(str(pptx_path))
    all_text = [extract_pptx_slide_text(slide) for slide in prs.slides]
    blob = "\n".join(all_text).lower()
    required_topics = (
        ("growth stages", ("stage 1", "stage 4", "early childhood", "pre-teen")),
        ("CAD subassemblies", ("leaf-spring", "leaf spring", "knee hinge", "telescoping")),
        ("tolerance/SF", ("safety factor", "tolerance")),
        ("CPG + Kloster", ("cpg", "kloster")),
        ("zero-CDN web viewer", ("zero-cdn", "webgl", "viewer.html")),
        ("R5 oversight", ("pediatric neurologist", "fda/irb")),
    )
    for label, kws in required_topics:
        if not any(kw in blob for kw in kws):
            raise AssertionError(f"PPTX missing required technical pillar: {label}")
    return "PPTX covers all required technical pillars and R5 safety"


def t1_f10_03_pptx_r5_footer_every_slide(root: Path) -> str:
    ensure_e2e_site_packages()
    from pptx import Presentation

    pptx_path = root / "docs" / "Zoe_Gentle_Stride_Overview.pptx"
    if not pptx_path.is_file():
        raise AssertionError(f"Missing {pptx_path}")
    prs = Presentation(str(pptx_path))
    for idx, slide in enumerate(prs.slides):
        missing = check_r5_text(extract_pptx_slide_text(slide), require_all_roles=False, require_flags=True)
        if missing:
            raise AssertionError(f"Slide {idx + 1} missing R5 footer/flags: {missing}")
    return f"All {len(prs.slides)} PPTX slides contain R5 footer & False/0 flags"


def t1_f10_04_libreoffice_pdf_export(root: Path) -> str:
    pptx_path = root / "docs" / "Zoe_Gentle_Stride_Overview.pptx"
    if not pptx_path.is_file():
        raise AssertionError(f"Missing {pptx_path}")
    with tempfile.TemporaryDirectory() as tmp:
        pdf_path, _ = convert_pptx_to_pngs(pptx_path, Path(tmp))
        sz = pdf_path.stat().st_size
    return f"LibreOffice PDF export succeeded ({sz} bytes)"


def t1_f10_05_pdftoppm_slide_pngs(root: Path) -> str:
    ensure_e2e_site_packages()
    from pptx import Presentation

    pptx_path = root / "docs" / "Zoe_Gentle_Stride_Overview.pptx"
    if not pptx_path.is_file():
        raise AssertionError(f"Missing {pptx_path}")
    prs = Presentation(str(pptx_path))
    expected_count = len(prs.slides)
    with tempfile.TemporaryDirectory() as tmp:
        _, pngs = convert_pptx_to_pngs(pptx_path, Path(tmp))
        if len(pngs) != expected_count:
            raise AssertionError(f"Rendered {len(pngs)} PNGs != {expected_count} slides")
        for p in pngs:
            w, h, mean_std, uniq = image_variance_stats(p)
            if w < 1500 or h < 800:
                raise AssertionError(f"{p.name} too small: {w}x{h}")
            if mean_std <= 3.0 or uniq < 10:
                raise AssertionError(f"{p.name} appears blank: std={mean_std:.2f}, colors={uniq}")
    return f"pdftoppm rendered all {expected_count} non-blank slide PNGs cleanly"


TIER1_TESTS: list[tuple[str, str, str, object]] = [
    ("T1-F1-01", "F1", "Canonical SAFETY_FLAGS exact False/0 values", t1_f1_01_safety_flags),
    ("T1-F1-02", "F1", "Preclinical notice & clinical oversight disclaimer strings", t1_f1_02_notices),
    ("T1-F1-03", "F1", "Safety formatter functions return compliant payloads", t1_f1_03_formatters),
    ("T1-F1-04", "F1", "Simulator CLI JSON embeds R5 safety flags & notices", t1_f1_04_cli_safety_json),
    ("T1-F1-05", "F1", "Text & DXF deliverables embed R5 notices", t1_f1_05_text_and_dxf_r5),
    ("T1-F1-06", "F1", "HTML pages & PPTX slides embed R5 notices", t1_f1_06_html_and_pptx_r5),
    ("T1-F2-01", "F2", "4 canonical pediatric growth stages exist in order", t1_f2_01_growth_stages_order),
    ("T1-F2-02", "F2", "get_stage() returns exact anthropometric geometry", t1_f2_02_get_stage_dimensions),
    ("T1-F2-03", "F2", "interpolate_stage(age_years) produces monotonic specs", t1_f2_03_interpolate_stage),
    ("T1-F2-04", "F2", "compute_structural_loads() formulas across all 4 stages", t1_f2_04_structural_loads),
    ("T1-F2-05", "F2", "Static >= 4.0 & dynamic >= 2.0 safety factors", t1_f2_05_safety_factors),
    ("T1-F2-06", "F2", "Worst-case FDM tolerance clearances match spec", t1_f2_06_tolerance_clearances),
    ("T1-F3-01", "F3", "Pure /usr/bin/python3 stdlib AST compliance", t1_f3_01_ast_stdlib_only),
    ("T1-F3-02", "F3", "Default run_simulation() returns valid schema", t1_f3_02_default_run_simulation),
    ("T1-F3-03", "F3", "L/R flexor-extensor oscillation & stance/swing gating", t1_f3_03_cpg_oscillation_stance_swing),
    ("T1-F3-04", "F3", "Anti-hyperextension knee invariant (>= 0 deg)", t1_f3_04_anti_hyperextension),
    ("T1-F3-05", "F3", "Stumble-perturbation recovery converges cleanly", t1_f3_05_stumble_recovery),
    ("T1-F3-06", "F3", "Kloster A_tau(p) gating math & CLI --json execution", t1_f3_06_kloster_cli_json),
    ("T1-F4-01", "F4", "verify_stl_mesh accepts valid generated binary STL", t1_f4_01_kernel_verify_stl_mesh),
    ("T1-F4-02", "F4", "Independent binary STL oracle validates Stage 2 STLs", t1_f4_02_oracle_stage2_stls),
    ("T1-F4-03", "F4", "Independent DXF oracle validates R12/R2000 structure & EOF", t1_f4_03_oracle_dxf_structure),
    ("T1-F4-04", "F4", "Independent DXF oracle verifies dimensioned views & no overlap", t1_f4_04_oracle_dxf_dimensions_no_overlap),
    ("T1-F4-05", "F4", "Independent DXF oracle verifies R5 title block per sheet", t1_f4_05_oracle_dxf_r5_title_blocks),
    ("T1-F5-01", "F5", "generate_stage_parts() emits 9 STLs + SCADs + report", t1_f5_01_generate_stage_parts),
    ("T1-F5-02", "F5", "All 9 parts x 4 stages (36 STLs) exist & watertight", t1_f5_02_all_36_stls_watertight),
    ("T1-F5-03", "F5", "Telescoping outer strut & inner pylon radial clearance", t1_f5_03_telescoping_strut_clearance),
    ("T1-F5-04", "F5", "Knee hinge clevis, yoke & zero-pinch guard < 1.0 mm", t1_f5_04_knee_hinge_pinch_safety),
    ("T1-F5-05", "F5", "Quick-release coupler & 6.0 mm liner cuff allowances", t1_f5_05_coupler_and_liner_allowances),
    ("T1-F5-06", "F5", "Parametric .SCAD files match 9 parts + params + assembly", t1_f5_06_scad_files_complete),
    ("T1-F6-01", "F6", "All 4 .DXF blueprint sheets exist with expected filenames", t1_f6_01_dxf_sheets_present),
    ("T1-F6-02", "F6", "High-DPI CAD preview PNG meets resolution & variance", t1_f6_02_high_dpi_preview_png),
    ("T1-F6-03", "F6", "Every generated STL < 50 MB and >= 100 triangles", t1_f6_03_stl_size_and_tricount),
    ("T1-F6-04", "F6", "orthosis_params.scad encodes all 4 pediatric growth stages", t1_f6_04_scad_stage_params),
    ("T1-F6-05", "F6", "DXF geometry stays inside valid sheet extents", t1_f6_05_dxf_bounds_inside_border),
    ("T1-F7-01", "F7", "PRINT_GUIDE.txt & README.txt exist and zero .md files", t1_f7_01_txt_exist_zero_md),
    ("T1-F7-02", "F7", "PRINT_GUIDE.txt documents FDM tolerance stack-ups", t1_f7_02_print_guide_tolerances),
    ("T1-F7-03", "F7", "PRINT_GUIDE.txt includes static & dynamic load/SF tables", t1_f7_03_print_guide_loads_sf),
    ("T1-F7-04", "F7", "PRINT_GUIDE.txt contains complete BOM & assembly steps", t1_f7_04_print_guide_bom_assembly),
    ("T1-F7-05", "F7", "PRINT_GUIDE.txt & README.txt carry R5 notices & no leaks", t1_f7_05_txt_r5_and_no_leaks),
    ("T1-F8-01", "F8", "cad_bundle.js exports complete ZOE_GENTLE_STRIDE_BUNDLE", t1_f8_01_cad_bundle_export),
    ("T1-F8-02", "F8", "viewer.html loads cleanly over file:// & HTTP zero CDN", t1_f8_02_viewer_file_and_http_zero_cdn),
    ("T1-F8-03", "F8", "viewer.html WebGL 3D CAD canvas renders non-blank", t1_f8_03_viewer_webgl_nonblank),
    ("T1-F8-04", "F8", "viewer.html zero autoplay on initial load", t1_f8_04_viewer_zero_autoplay),
    ("T1-F8-05", "F8", "viewer.html stage, explode, wireframe & part toggles work", t1_f8_05_viewer_interactive_controls),
    ("T1-F8-06", "F8", "viewer.html orbit/pan/zoom & view preset buttons work", t1_f8_06_viewer_orbit_zoom_presets),
    ("T1-F9-01", "F9", "index.html loads cleanly over file:// & HTTP zero CDN", t1_f9_01_index_file_and_http_zero_cdn),
    ("T1-F9-02", "F9", "index.html zero autoplay on initial load", t1_f9_02_index_zero_autoplay),
    ("T1-F9-03", "F9", "index.html manual Play/Pause animates gait & CPG", t1_f9_03_index_play_pause),
    ("T1-F9-04", "F9", "index.html Stumble button triggers phase recovery", t1_f9_04_index_stumble_button),
    ("T1-F9-05", "F9", "index.html Kloster A_tau(p) bars & tau slider update", t1_f9_05_index_kloster_display),
    ("T1-F9-06", "F9", "index.html R5 banner & link to viewer.html functional", t1_f9_06_index_safety_and_viewer_link),
    ("T1-F10-01", "F10", "PPTX file opens with python-pptx and is 16:9 (>=8 slides)", t1_f10_01_pptx_opens_16x9),
    ("T1-F10-02", "F10", "PPTX covers core technical pillars & R5 safety slide", t1_f10_02_pptx_pillars_and_r5_slide),
    ("T1-F10-03", "F10", "R5 footer & False/0 flags appear on EVERY slide", t1_f10_03_pptx_r5_footer_every_slide),
    ("T1-F10-04", "F10", "LibreOffice headless converts PPTX cleanly to PDF", t1_f10_04_libreoffice_pdf_export),
    ("T1-F10-05", "F10", "pdftoppm renders 1 non-blank high-res PNG per slide", t1_f10_05_pdftoppm_slide_pngs),
]
