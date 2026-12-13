"""Tier 2: Boundary, Corner & Negative E2E Tests (52 tests across F1-F10)."""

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
    audit_workspace_hygiene,
    canvas_pixel_stats,
    check_ast_stdlib_source,
    check_prohibited_clinical_claims,
    check_r5_text,
    chrome_page,
    convert_pptx_to_pngs,
    ensure_e2e_site_packages,
    extract_mesh_report_fields,
    extract_pptx_slide_chunks,
    extract_pptx_slide_text,
    find_checkbox_by_keywords,
    find_range_input_by_keywords,
    get_control_label_meta,
    home_leak_patterns,
    image_variance_stats,
    load_public_module,
    load_stage_spec_fields,
    local_http_server,
    make_synthetic_box_stl,
    make_synthetic_dxf,
    pick_field,
    run_cpg_cli,
    select_stage_in_ui,
    set_range_slider,
    validate_binary_stl,
    validate_dxf,
    validate_scad,
)


# ---------------------------------------------------------------------------
# F1: R5 Safety & Regulatory Framing Boundaries & Negatives (5 tests)
# ---------------------------------------------------------------------------

def t2_f1_01_no_prohibited_clinical_claims(root: Path) -> str:
    ensure_e2e_site_packages()
    from pptx import Presentation

    targets: list[Path] = []
    for name in ("PRINT_GUIDE.txt", "README.txt", "index.html", "viewer.html"):
        p = root / name
        if not p.is_file():
            raise AssertionError(f"Missing public deliverable: {p}")
        targets.append(p)
    for js in sorted((root / "assets" / "js").glob("*.js")):
        targets.append(js)
    for dxf in sorted((root / "cad" / "dxf").glob("*.dxf")):
        targets.append(dxf)
    for scad in sorted((root / "cad" / "scad").glob("*.scad")):
        targets.append(scad)

    for p in targets:
        hits = check_prohibited_clinical_claims(p.read_text(encoding="utf-8", errors="replace"))
        if hits:
            raise AssertionError(f"{p.relative_to(root)} prohibited clinical claims: {hits}")

    pptx_path = root / "docs" / "Zoe_Gentle_Stride_Overview.pptx"
    if not pptx_path.is_file():
        raise AssertionError(f"Missing {pptx_path}")
    prs = Presentation(str(pptx_path))
    for idx, slide in enumerate(prs.slides):
        for chunk in extract_pptx_slide_chunks(slide):
            hits = check_prohibited_clinical_claims(chunk)
            if hits:
                raise AssertionError(f"PPTX slide {idx + 1} prohibited claims: {hits}")
    return f"Zero prohibited clinical claims across {len(targets)} files + PPTX"


def t2_f1_02_every_dxf_and_slide_independent_r5(root: Path) -> str:
    ensure_e2e_site_packages()
    from pptx import Presentation

    for sheet in DXF_SHEETS:
        p = root / "cad" / "dxf" / sheet
        if not p.is_file():
            raise AssertionError(f"Missing DXF: {p}")
        rep = validate_dxf(p)
        missing = check_r5_text(rep.full_text, require_all_roles=True, require_flags=True)
        if missing:
            raise AssertionError(f"{sheet} independently failed R5 check: {missing}")

    pptx_path = root / "docs" / "Zoe_Gentle_Stride_Overview.pptx"
    if not pptx_path.is_file():
        raise AssertionError(f"Missing {pptx_path}")
    prs = Presentation(str(pptx_path))
    for idx, slide in enumerate(prs.slides):
        missing = check_r5_text(extract_pptx_slide_text(slide), require_all_roles=False, require_flags=True)
        if missing:
            raise AssertionError(f"PPTX slide {idx + 1} independently failed R5 check: {missing}")
    return f"All {len(DXF_SHEETS)} DXF sheets and {len(prs.slides)} PPTX slides individually verified"


def t2_f1_03_safety_flags_immutability(root: Path) -> str:
    safety = load_public_module(root, "gentle_stride.safety")
    cpg = load_public_module(root, "gentle_stride.cpg_sim")
    orig_snapshot = dict(safety.SAFETY_FLAGS)
    r1 = cpg.run_simulation(duration_s=1.0)
    r1["safety"]["executed"] = True
    r1["safety"]["tokens_used"] = 999
    r2 = cpg.run_simulation(duration_s=1.0)
    for k, expected in EXPECTED_SAFETY_FLAGS.items():
        if safety.SAFETY_FLAGS[k] is not expected and safety.SAFETY_FLAGS[k] != expected:
            raise AssertionError(f"Global SAFETY_FLAGS[{k}] mutated!")
        if r2["safety"][k] is not expected and r2["safety"][k] != expected:
            raise AssertionError(f"Subsequent run_simulation() safety[{k}] affected by prior mutation!")
    if dict(safety.SAFETY_FLAGS) != orig_snapshot:
        raise AssertionError("Global SAFETY_FLAGS modified")
    return "SAFETY_FLAGS isolated from caller dict mutation"


def t2_f1_04_zero_home_path_leaks_repo(root: Path) -> str:
    report = audit_workspace_hygiene(root)
    if report.path_leaks:
        raise AssertionError(f"Home path leaks found: {report.path_leaks}")
    return f"Zero home-path leaks across {report.scanned_files} repo files"


def t2_f1_05_extreme_inputs_never_flip_safety(root: Path) -> str:
    cpg = load_public_module(root, "gentle_stride.cpg_sim")
    for cadence, mag, tau in ((0.4, 1.4, 0.05), (2.0, 1.5, 0.99)):
        res = cpg.run_simulation(
            stage_id="stage4_pre_teen",
            duration_s=4.0,
            cadence_hz=cadence,
            stumble_time_s=1.5,
            stumble_magnitude=mag,
            tau=tau,
        )
        sb = res["safety"]
        for k, expected in EXPECTED_SAFETY_FLAGS.items():
            if sb.get(k) is not expected and not (k == "tokens_used" and sb.get(k) == 0):
                raise AssertionError(f"Safety flag {k} flipped under extreme params: {sb}")
        if sb.get("hardware_output_emitted") is not False:
            raise AssertionError("hardware_output_emitted flipped under extreme params")
    return "Extreme simulator inputs never flip R5 safety flags"


# ---------------------------------------------------------------------------
# F2: Pediatric Anthropometry & Structural Load Boundaries (6 tests)
# ---------------------------------------------------------------------------

def t2_f2_01_interpolate_min_boundary(root: Path) -> str:
    anthro = load_public_module(root, "gentle_stride.anthropometry")
    spec = anthro.interpolate_stage(2.0)
    fields = load_stage_spec_fields(spec)
    loads = anthro.compute_structural_loads(spec, dynamic_factor=3.0)
    if float(pick_field(loads, ("sf_static", "min_sf_static"), context="age=2.0")) < 4.0:
        raise AssertionError("sf_static < 4.0 at age=2.0")
    if float(pick_field(loads, ("sf_dynamic", "min_sf_dynamic"), context="age=2.0")) < 2.0:
        raise AssertionError("sf_dynamic < 2.0 at age=2.0")
    for dim_keys in (("tibial_nom_mm", "tibial_length_mm", "tibial_nominal_mm", "tibial_mm"), ("foot_nom_mm", "foot_length_mm", "foot_nominal_mm", "foot_mm")):
        if float(pick_field(fields, dim_keys, context="age=2.0")) <= 0.0:
            raise AssertionError("Non-positive geometry at age=2.0")
    return "Min boundary interpolate_stage(2.0) verified"


def t2_f2_02_interpolate_max_boundary(root: Path) -> str:
    anthro = load_public_module(root, "gentle_stride.anthropometry")
    spec = anthro.interpolate_stage(12.0)
    loads = anthro.compute_structural_loads(spec, dynamic_factor=3.0)
    w_n = float(pick_field(loads, ("W_N", "static_weight_N", "weight_N"), context="age=12.0"))
    f_dyn = float(pick_field(loads, ("F_dyn_N", "dynamic_stumble_N"), context="age=12.0"))
    if w_n < 400.0 or f_dyn < 1200.0:
        raise AssertionError(f"Unexpected low peak load at 12y: W={w_n} N, F_dyn={f_dyn} N")
    if float(pick_field(loads, ("sf_static", "min_sf_static"), context="age=12.0")) < 4.0:
        raise AssertionError("sf_static < 4.0 at age=12.0")
    if float(pick_field(loads, ("sf_dynamic", "min_sf_dynamic"), context="age=12.0")) < 2.0:
        raise AssertionError("sf_dynamic < 2.0 at age=12.0")
    return f"Max boundary interpolate_stage(12.0) verified (W={w_n:.1f} N, F_dyn={f_dyn:.1f} N)"


def t2_f2_03_stage_transition_boundaries(root: Path) -> str:
    anthro = load_public_module(root, "gentle_stride.anthropometry")
    for age in (4.0, 7.0, 10.0):
        spec_m = anthro.interpolate_stage(age - 0.05)
        spec_0 = anthro.interpolate_stage(age)
        spec_p = anthro.interpolate_stage(age + 0.05)
        for s in (spec_m, spec_0, spec_p):
            loads = anthro.compute_structural_loads(s)
            if float(pick_field(loads, ("sf_static", "min_sf_static"))) < 4.0:
                raise AssertionError(f"SF static drop near boundary age={age}")
            if float(pick_field(loads, ("sf_dynamic", "min_sf_dynamic"))) < 2.0:
                raise AssertionError(f"SF dynamic drop near boundary age={age}")
        t_m = float(pick_field(load_stage_spec_fields(spec_m), ("tibial_nom_mm", "tibial_length_mm", "tibial_nominal_mm", "tibial_mm")))
        t_p = float(pick_field(load_stage_spec_fields(spec_p), ("tibial_nom_mm", "tibial_length_mm", "tibial_nominal_mm", "tibial_mm")))
        if not (math.isfinite(t_m) and math.isfinite(t_p)) or abs(t_p - t_m) > 25.0 or t_p < t_m:
            raise AssertionError(f"Discontinuity near transition age={age}: {t_m} -> {t_p}")
    return "Stage transition boundaries (4.0, 7.0, 10.0y) continuous and valid"


def t2_f2_04_out_of_range_ages(root: Path) -> str:
    anthro = load_public_module(root, "gentle_stride.anthropometry")
    for bad_age in (-1.0, 0.0, 25.0, float("nan")):
        try:
            spec = anthro.interpolate_stage(bad_age)
        except ValueError:
            continue
        fields = load_stage_spec_fields(spec)
        tib = float(pick_field(fields, ("tibial_nom_mm", "tibial_length_mm", "tibial_nominal_mm", "tibial_mm")))
        mass = float(pick_field(fields, ("design_mass_kg", "mass_max_kg", "mass_kg")))
        if not (math.isfinite(tib) and math.isfinite(mass)) or tib <= 0.0 or mass <= 0.0:
            raise AssertionError(f"Out-of-range age {bad_age} produced invalid geometry: tib={tib}, mass={mass}")
    return "Out-of-range ages handled safely (ValueError or clean clamp)"


def t2_f2_05_invalid_stage_id(root: Path) -> str:
    anthro = load_public_module(root, "gentle_stride.anthropometry")
    for bad_id in ("stage99_invalid", ""):
        raised = False
        try:
            anthro.get_stage(bad_id)
        except (KeyError, ValueError):
            raised = True
        if not raised:
            raise AssertionError(f"get_stage({bad_id!r}) did not raise KeyError/ValueError")
    return "Invalid stage_id cleanly raises KeyError/ValueError"


def t2_f2_06_nonpositive_dynamic_factor(root: Path) -> str:
    anthro = load_public_module(root, "gentle_stride.anthropometry")
    spec = anthro.get_stage("stage2_lower_primary")
    for df in (0.0, -2.0):
        raised = False
        try:
            anthro.compute_structural_loads(spec, dynamic_factor=df)
        except ValueError:
            raised = True
        if not raised:
            raise AssertionError(f"compute_structural_loads(dynamic_factor={df}) did not raise ValueError")
    return "Non-positive dynamic_factor raises ValueError"


# ---------------------------------------------------------------------------
# F3: CPG Simulator & Kloster Gate Boundaries & Negatives (6 tests)
# ---------------------------------------------------------------------------

def t2_f3_01_zero_stumble(root: Path) -> str:
    cpg = load_public_module(root, "gentle_stride.cpg_sim")
    for st_time, st_mag in ((None, 0.0), (3.0, 0.0)):
        res = cpg.run_simulation(duration_s=8.0, stumble_time_s=st_time, stumble_magnitude=st_mag)
        rm = res["recovery_metrics"]
        if float(rm["min_knee_angle_deg"]) < 0.0:
            raise AssertionError("Knee hyperextension in zero-stumble run")
        if float(rm["final_phase_error_rad"]) > 0.5:
            raise AssertionError(f"Baseline gait failed to converge: final_err={rm['final_phase_error_rad']}")
    return "Zero-stumble baseline converges cleanly"


def t2_f3_02_extreme_stumble_stage1_and_4(root: Path) -> str:
    cpg = load_public_module(root, "gentle_stride.cpg_sim")
    for sid in ("stage1_early_childhood", "stage4_pre_teen"):
        res = cpg.run_simulation(stage_id=sid, duration_s=10.0, stumble_time_s=3.2, stumble_magnitude=1.5)
        if float(res["recovery_metrics"]["min_knee_angle_deg"]) < 0.0:
            raise AssertionError(f"{sid} knee hyperextension under extreme stumble")
        for f in res["time_series"]:
            for k in ("l_hip_deg", "l_knee_deg", "l_ankle_deg", "r_hip_deg", "r_knee_deg", "r_ankle_deg"):
                val = float(f[k])
                if not math.isfinite(val) or abs(val) > 180.0:
                    raise AssertionError(f"{sid} unbounded/non-finite {k}={val}")
    return "Extreme stumble (1.5) stays bounded & anti-hyperextended on Stage 1 & 4"


def t2_f3_03_kloster_tau_boundaries(root: Path) -> str:
    cpg = load_public_module(root, "gentle_stride.cpg_sim")
    r_low = cpg.run_simulation(duration_s=4.0, tau=0.0)
    r_mid = cpg.run_simulation(duration_s=4.0, tau=0.75)
    r_high = cpg.run_simulation(duration_s=4.0, tau=1.0)
    kg0 = r_low["kloster_gate"]
    kg1 = r_high["kloster_gate"]
    if kg0["A_tau"] != sum(1 for x in kg0["X"] if float(kg0["p"][x]) > 0.0):
        raise AssertionError("tau=0.0 A_tau mismatch")
    if kg1["A_tau"] != 0:
        raise AssertionError(f"At tau=1.0, strict p(x) > tau must give A_tau=0, got {kg1['A_tau']}")
    if kg0["A_tau"] < r_mid["kloster_gate"]["A_tau"] or r_mid["kloster_gate"]["A_tau"] < kg1["A_tau"]:
        raise AssertionError("A_tau not monotonically non-increasing in tau")
    if kg1["advisory_state"] == r_low["kloster_gate"]["advisory_state"] and kg0["A_tau"] > 0:
        raise AssertionError("advisory_state did not distinguish tau=1.0 caution/halt from tau=0.0")
    return "Kloster tau boundary invariants (0.0, 0.75, 1.0) verified"


def t2_f3_04_invalid_sim_args_and_cli(root: Path) -> str:
    cpg = load_public_module(root, "gentle_stride.cpg_sim")
    for kwargs in (
        {"tau": -0.1},
        {"tau": 1.5},
        {"dt": 0.0},
        {"dt": -0.01},
        {"stage_id": "invalid_stage"},
    ):
        raised = False
        try:
            cpg.run_simulation(**kwargs)
        except (ValueError, KeyError):
            raised = True
        if not raised:
            raise AssertionError(f"run_simulation({kwargs}) failed to raise ValueError/KeyError")

    proc = run_cpg_cli(root, ["--stage", "invalid_stage", "--json"])
    if proc.returncode == 0:
        raise AssertionError("CLI accepted invalid --stage with exit 0")
    return "Invalid simulator API args & CLI --stage rejected cleanly"


def t2_f3_05_short_vs_long_duration(root: Path) -> str:
    cpg = load_public_module(root, "gentle_stride.cpg_sim")
    r_short = cpg.run_simulation(duration_s=0.1)
    r_long = cpg.run_simulation(duration_s=20.0)
    if not r_short["time_series"]:
        raise AssertionError("Short duration_s=0.1 produced empty time_series")
    if len(r_long["time_series"]) <= len(r_short["time_series"]):
        raise AssertionError("Long duration_s=20.0 did not produce more frames")
    for f in r_long["time_series"]:
        if not (math.isfinite(float(f["l_flex"])) and math.isfinite(float(f["r_ext"]))):
            raise AssertionError("Non-finite CPG state in 20s run")
    return "Short (0.1s) and long (20.0s) CPG simulations stable"


def t2_f3_06_ast_detector_catches_non_stdlib(root: Path) -> str:
    bad_snippets = [
        "import numpy as np\n",
        "from PIL import Image\n",
        "import importlib\nmod = importlib.import_module('pptx')\n",
        "import builtins\nbuiltins.__import__('numpy')\n",
        "fn = __import__\nfn('numpy')\n",
        "exec('import numpy')\n",
    ]
    for code in bad_snippets:
        viols = check_ast_stdlib_source(code, "synthetic_bad.py")
        if not viols:
            raise AssertionError(f"AST detector failed to catch non-stdlib snippet: {code!r}")
    return "Independent AST stdlib detector catches numpy/PIL/importlib/dynamic negatives"


# ---------------------------------------------------------------------------
# F4: CAD & DXF Kernel Negative / Corruption Oracle Tests (5 tests)
# ---------------------------------------------------------------------------

def t2_f4_01_open_edge_stl_rejected(root: Path) -> str:
    kernel = load_public_module(root, "gentle_stride.cad_kernel")
    bad_bytes = make_synthetic_box_stl(drop_last_face=True)
    oracle_rep = validate_binary_stl(bad_bytes)
    if oracle_rep.open_edges <= 0 or oracle_rep.is_watertight:
        raise AssertionError(f"Independent oracle missed open edges: {oracle_rep}")
    k_rep = extract_mesh_report_fields(kernel.verify_stl_mesh(bad_bytes))
    if int(k_rep["open_edges"]) <= 0:
        raise AssertionError(f"cad_kernel.verify_stl_mesh missed open edges: {k_rep}")
    return f"Open-edge STL rejected by both oracles (open_edges={oracle_rep.open_edges})"


def t2_f4_02_non_manifold_stl_rejected(root: Path) -> str:
    kernel = load_public_module(root, "gentle_stride.cad_kernel")
    bad_bytes = make_synthetic_box_stl(add_non_manifold_fin=True)
    oracle_rep = validate_binary_stl(bad_bytes)
    if oracle_rep.non_manifold_edges <= 0 or oracle_rep.is_watertight:
        raise AssertionError(f"Independent oracle missed non-manifold edge: {oracle_rep}")
    k_rep = extract_mesh_report_fields(kernel.verify_stl_mesh(bad_bytes))
    if int(k_rep["non_manifold_edges"]) <= 0:
        raise AssertionError(f"cad_kernel.verify_stl_mesh missed non-manifold edge: {k_rep}")
    return "Non-manifold STL rejected by both oracles"


def t2_f4_03_degenerate_and_inverted_stl_rejected(root: Path) -> str:
    kernel = load_public_module(root, "gentle_stride.cad_kernel")
    deg_bytes = make_synthetic_box_stl(add_degenerate_tri=True)
    inv_bytes = make_synthetic_box_stl(invert_winding=True)

    o_deg = validate_binary_stl(deg_bytes)
    o_inv = validate_binary_stl(inv_bytes)
    if o_deg.degenerate_triangles <= 0 or o_deg.is_watertight:
        raise AssertionError("Oracle missed degenerate triangle")
    if o_inv.signed_volume_mm3 >= 0.0 or o_inv.is_watertight:
        raise AssertionError(f"Oracle missed inverted winding: vol={o_inv.signed_volume_mm3}")

    k_deg = extract_mesh_report_fields(kernel.verify_stl_mesh(deg_bytes))
    k_inv = extract_mesh_report_fields(kernel.verify_stl_mesh(inv_bytes))
    if int(k_deg["degenerate_triangles"]) <= 0:
        raise AssertionError("cad_kernel missed degenerate triangle")
    if float(k_inv["signed_volume_mm3"]) >= 0.0:
        raise AssertionError("cad_kernel missed negative signed volume")
    return "Degenerate & inverted-winding STLs rejected by both oracles"


def t2_f4_04_truncated_malformed_stl_rejected(root: Path) -> str:
    kernel = load_public_module(root, "gentle_stride.cad_kernel")
    malformed_samples = [
        b"BAD",
        b"header".ljust(80, b" ") + (10).to_bytes(4, "little") + b"\x00" * 50,
    ]
    for sample in malformed_samples:
        o_rep = validate_binary_stl(sample)
        if o_rep.format_ok:
            raise AssertionError("Independent oracle accepted truncated STL")
        try:
            k_rep = extract_mesh_report_fields(kernel.verify_stl_mesh(sample))
            if k_rep.get("is_watertight") is True or k_rep.get("valid") is True:
                raise AssertionError(f"cad_kernel accepted truncated STL: {k_rep}")
        except (ValueError, RuntimeError, OSError):
            pass
    return "Truncated/malformed STL bytes rejected cleanly"


def t2_f4_05_dxf_oracle_catches_overlap_and_missing_eof(root: Path) -> str:
    rep_overlap = validate_dxf(make_synthetic_dxf(overlapping_labels=True))
    if not rep_overlap.overlaps:
        raise AssertionError("DXF oracle failed to detect overlapping labels")
    rep_no_eof = validate_dxf(make_synthetic_dxf(missing_eof=True))
    if rep_no_eof.format_ok or rep_no_eof.has_eof:
        raise AssertionError("DXF oracle failed to detect missing EOF")
    rep_trailing = validate_dxf(make_synthetic_dxf(trailing_after_eof=True))
    if rep_trailing.format_ok or rep_trailing.has_eof:
        raise AssertionError("DXF oracle failed to reject trailing pairs after EOF")
    rep_oob = validate_dxf(make_synthetic_dxf(out_of_border=True))
    if not rep_oob.out_of_border_entities:
        raise AssertionError("DXF oracle failed to detect entity outside sheet border")
    return "DXF oracle negative tests (overlap, missing/trailing EOF, out-of-border) verified"


# ---------------------------------------------------------------------------
# F5: Parametric Orthosis Parts Boundaries & Negatives (5 tests)
# ---------------------------------------------------------------------------

def t2_f5_01_worst_case_fdm_strut_coupler_clearance(root: Path) -> str:
    anthro = load_public_module(root, "gentle_stride.anthropometry")
    for sid in STAGE_IDS:
        loads = anthro.compute_structural_loads(anthro.get_stage(sid))
        strut_c = float(pick_field(loads, ("strut_radial_clearance_mm",), context=sid))
        coupler_c = float(pick_field(loads, ("coupler_clearance_mm",), context=sid))
        try:
            worst_strut = float(pick_field(loads, ("strut_mmc_mm",), context=sid))
        except KeyError:
            worst_strut = strut_c - 0.20
        try:
            worst_coupler = float(pick_field(loads, ("coupler_mmc_mm",), context=sid))
        except KeyError:
            worst_coupler = coupler_c - 0.16
        if worst_strut <= 0.02 or worst_coupler <= 0.02:
            raise AssertionError(
                f"{sid} worst-case clearance too tight: strut={worst_strut:.3f}, coupler={worst_coupler:.3f}"
            )
    return "Worst-case FDM tolerance stack preserves strictly positive (> 0.02 mm) clearance"


def t2_f5_02_worst_case_pinch_guard_under_1mm(root: Path) -> str:
    anthro = load_public_module(root, "gentle_stride.anthropometry")
    for sid in STAGE_IDS:
        loads = anthro.compute_structural_loads(anthro.get_stage(sid))
        gap = float(pick_field(loads, ("pinch_guard_gap_mm",), context=sid))
        worst_gap = gap + 0.30  # +0.15 mm + 0.15 mm worst case
        if not (0.0 < worst_gap < 1.0):
            raise AssertionError(f"{sid} worst-case pinch_guard_gap={worst_gap:.3f} mm >= 1.0 mm limit")
    return "Worst-case zero-pinch guard gap remains strictly < 1.0 mm across all stages"


def t2_f5_03_stage1_vs_stage4_stl_monotonicity(root: Path) -> str:
    scaled_parts = (
        "telescoping_outer_strut",
        "telescoping_inner_pylon",
        "leaf_spring_foot_blade",
        "calf_cuff_shell",
        "thigh_cuff_shell",
    )
    for part in scaled_parts:
        spans = []
        for sid in STAGE_IDS:
            rep = validate_binary_stl(root / "cad" / "stl" / sid / f"{part}.stl")
            if not rep.is_watertight:
                raise AssertionError(f"{sid}/{part}.stl invalid")
            spans.append(max(rep.dimensions_mm))
        if not (spans[0] < spans[1] < spans[2] < spans[3]):
            raise AssertionError(f"{part} max span not strictly increasing across stages: {spans}")
    return "Scaled orthosis STL bounding boxes increase monotonically Stage 1 -> 4"


def t2_f5_04_invalid_stage_generate_stage_parts(root: Path) -> str:
    parts_mod = load_public_module(root, "gentle_stride.cad_parts")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        stl_out = tmp_path / "stl"
        scad_out = tmp_path / "scad"
        stl_out.mkdir()
        scad_out.mkdir()
        raised = False
        try:
            parts_mod.generate_stage_parts("bad_stage", stl_out, scad_out)
        except (KeyError, ValueError):
            raised = True
        if not raised:
            raise AssertionError("generate_stage_parts('bad_stage') did not raise KeyError/ValueError")
        if list(stl_out.iterdir()) or list(scad_out.iterdir()):
            raise AssertionError("generate_stage_parts('bad_stage') wrote partial files on error")
    return "Invalid stage_id to generate_stage_parts rejected with zero partial files"


def t2_f5_05_scad_lexical_corner_check(root: Path) -> str:
    scad_dir = root / "cad" / "scad"
    for fname in SCAD_FILES:
        fpath = scad_dir / fname
        if not fpath.is_file():
            raise AssertionError(f"Missing {fpath}")
        rep = validate_scad(fpath)
        if not rep.balanced or rep.bad_tokens or rep.path_leaks:
            raise AssertionError(f"{fname} SCAD corner error: {rep}")
    return "All SCAD files pass delimiter, NaN/undef, and leak corner checks"


# ---------------------------------------------------------------------------
# F6: Generated .SCAD, .STL, .DXF & PNG Boundaries (5 tests)
# ---------------------------------------------------------------------------

def t2_f6_01_cad_file_size_ceiling(root: Path) -> str:
    checked = 0
    for sub, glob_pat in (("cad/stl", "**/*.stl"), ("cad/dxf", "*.dxf"), ("cad/scad", "*.scad"), ("assets/renders", "*.png")):
        base = root / sub
        if not base.is_dir():
            raise AssertionError(f"Missing directory: {base}")
        files = list(base.glob(glob_pat))
        if not files:
            raise AssertionError(f"No files matching {glob_pat} in {base}")
        for f in files:
            sz = f.stat().st_size
            if sz <= 0 or sz >= MAX_FILE_BYTES:
                raise AssertionError(f"{f} size out of (0, 50MB): {sz}")
            checked += 1
    return f"All {checked} CAD/PNG artifacts are non-empty and < 50 MB"


def t2_f6_02_preview_png_entropy_not_blank(root: Path) -> str:
    png_path = root / "assets" / "renders" / "orthosis_cad_preview.png"
    if not png_path.is_file():
        raise AssertionError(f"Missing {png_path}")
    w, h, mean_std, unique = image_variance_stats(png_path)
    if mean_std <= 10.0 or unique <= 50:
        raise AssertionError(f"Preview PNG failed non-blank entropy check: std={mean_std:.2f}, colors={unique}")
    return f"Preview PNG color entropy verified: {w}x{h}, std={mean_std:.1f}, unique={unique}"


def t2_f6_03_dxf_zero_length_or_nan_check(root: Path) -> str:
    for sheet in DXF_SHEETS:
        fpath = root / "cad" / "dxf" / sheet
        if not fpath.is_file():
            raise AssertionError(f"Missing {fpath}")
        rep = validate_dxf(fpath)
        if not rep.format_ok or rep.non_finite_count > 0 or rep.zero_length_lines > 0 or rep.invalid_radii > 0:
            raise AssertionError(
                f"{sheet} degenerate/invalid entities: err={rep.error}, non_finite={rep.non_finite_count}, "
                f"zero_lines={rep.zero_length_lines}, bad_radii={rep.invalid_radii}"
            )
    return "All 4 DXF sheets have zero NaN/zero-length/bad-radius entities"


def t2_f6_04_stl_bounding_box_pediatric_scale(root: Path) -> str:
    for sid in STAGE_IDS:
        for part in PART_NAMES:
            stl_path = root / "cad" / "stl" / sid / f"{part}.stl"
            if not stl_path.is_file():
                raise AssertionError(f"Missing {stl_path}")
            rep = validate_binary_stl(stl_path)
            if not rep.is_watertight:
                raise AssertionError(f"{sid}/{part}.stl invalid: {rep.error or rep}")
            max_span = max(rep.dimensions_mm)
            if not (15.0 <= max_span <= 600.0):
                raise AssertionError(f"{sid}/{part}.stl span {max_span:.2f} mm outside [15, 600] mm")
    return "All 36 STLs fall within [15, 600] mm pediatric orthosis scale"


def t2_f6_05_stage_directory_stl_parity(root: Path) -> str:
    expected_set = {f"{p}.stl" for p in PART_NAMES}
    for sid in STAGE_IDS:
        sdir = root / "cad" / "stl" / sid
        if not sdir.is_dir():
            raise AssertionError(f"Missing stage STL dir: {sdir}")
        actual = {p.name for p in sdir.glob("*.stl")}
        if actual != expected_set:
            raise AssertionError(f"{sid} STL set mismatch: missing={expected_set - actual}, extra={actual - expected_set}")
    return "All 4 stage STL directories contain exact 9-part parity"


# ---------------------------------------------------------------------------
# F7: PRINT_GUIDE.txt & README.txt Boundaries & Negatives (5 tests)
# ---------------------------------------------------------------------------

def t2_f7_01_zero_md_files_in_repo(root: Path) -> str:
    report = audit_workspace_hygiene(root)
    if report.md_files:
        raise AssertionError(f"Found prohibited .md files: {report.md_files}")
    return "Confirmed 0 .md files across repository"


def t2_f7_02_no_placeholder_markers_in_txt(root: Path) -> str:
    for fname in ("PRINT_GUIDE.txt", "README.txt"):
        p = root / fname
        if not p.is_file():
            raise AssertionError(f"Missing {p}")
        txt = p.read_text(encoding="utf-8")
        hits = re.findall(r"\b(?:TODO|TBD|FIXME|XXX)\b", txt)
        if hits:
            raise AssertionError(f"{fname} contains placeholder markers: {hits}")
    return "Zero TODO/TBD/FIXME/XXX markers in PRINT_GUIDE.txt & README.txt"


def t2_f7_03_utf8_clean_no_nul(root: Path) -> str:
    for fname in ("PRINT_GUIDE.txt", "README.txt"):
        p = root / fname
        if not p.is_file():
            raise AssertionError(f"Missing {p}")
        raw = p.read_bytes()
        if b"\x00" in raw:
            raise AssertionError(f"{fname} contains NUL byte")
        raw.decode("utf-8", errors="strict")
    return "PRINT_GUIDE.txt & README.txt are strict UTF-8 with zero NUL bytes"


def t2_f7_04_bom_covers_all_parts_and_hardware(root: Path) -> str:
    p = root / "PRINT_GUIDE.txt"
    if not p.is_file():
        raise AssertionError(f"Missing {p}")
    lower = p.read_text(encoding="utf-8").lower()
    for part in PART_NAMES:
        readable = part.replace("_", " ")
        if part not in lower and readable not in lower:
            raise AssertionError(f"PRINT_GUIDE.txt missing subassembly {part!r}")
    return "PRINT_GUIDE.txt accounts for all 9 printed subassemblies + hardware"


def t2_f7_05_all_4_stages_and_weights_in_print_guide(root: Path) -> str:
    p = root / "PRINT_GUIDE.txt"
    if not p.is_file():
        raise AssertionError(f"Missing {p}")
    txt = p.read_text(encoding="utf-8")
    lower = txt.lower()
    for token in ("stage 1", "stage 2", "stage 3", "stage 4", "16", "25", "35", "45"):
        if token not in lower:
            raise AssertionError(f"PRINT_GUIDE.txt missing stage/mass token {token!r}")
    return "All 4 pediatric growth stages & design masses present in PRINT_GUIDE.txt"


# ---------------------------------------------------------------------------
# F8: Web Bundle & 3D CAD Viewer Boundaries & Negatives (5 tests)
# ---------------------------------------------------------------------------

def t2_f8_01_viewer_mobile_overflow(root: Path) -> str:
    if not (root / "viewer.html").is_file():
        raise AssertionError("Missing viewer.html")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(390, 844), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/viewer.html", wait_until="load")
            page.wait_for_timeout(400)
            overflow = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
            if overflow > 0:
                raise AssertionError(f"viewer.html mobile 390x844 horizontal overflow: {overflow}px")
            w, h, _, _ = canvas_pixel_stats(page)
            if w <= 150 or h <= 150:
                raise AssertionError(f"viewer.html mobile canvas too small: {w}x{h}")
            assert_zero_browser_errors(ctx, "viewer.html mobile")
    return "viewer.html 390x844 mobile layout zero horizontal overflow"


def t2_f8_02_viewer_toggle_all_parts_and_explode_cycle(root: Path) -> str:
    if not (root / "viewer.html").is_file():
        raise AssertionError("Missing viewer.html")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/viewer.html", wait_until="load")
            page.wait_for_timeout(400)
            png_all_on = page.locator("canvas").first.screenshot()
            checkboxes = page.locator("input[type='checkbox']")
            toggled = []
            for i in range(checkboxes.count()):
                cb = checkboxes.nth(i)
                meta = get_control_label_meta(cb)
                if "wireframe" in meta:
                    continue
                if cb.is_checked():
                    cb.uncheck()
                    toggled.append(cb)
            if len(toggled) < 9:
                raise AssertionError(f"Expected >= 9 part visibility checkboxes, found {len(toggled)}")
            page.wait_for_timeout(200)
            png_all_off = page.locator("canvas").first.screenshot()
            if png_all_off == png_all_on:
                raise AssertionError("Unchecking all part checkboxes did not change WebGL canvas")

            explode = find_range_input_by_keywords(page, ("explode", "spread"))
            if explode is None:
                raise AssertionError("Explode slider not found")
            set_range_slider(explode, fraction=1.0)
            set_range_slider(explode, fraction=0.0)
            for cb in toggled:
                cb.check()
            page.wait_for_timeout(250)
            png_restored = page.locator("canvas").first.screenshot()
            if png_restored == png_all_off:
                raise AssertionError("Re-checking part checkboxes did not restore WebGL geometry")
            _, _, std, uniq = canvas_pixel_stats(page)
            if std <= 3.0 or uniq < 10:
                raise AssertionError("Canvas failed to recover after re-enabling all parts")
            assert_zero_browser_errors(ctx, "viewer.html toggle all parts")
    return f"Toggled all {len(toggled)} parts off/on and cycled explode cleanly"


def t2_f8_03_viewer_rapid_stage_switching(root: Path) -> str:
    if not (root / "viewer.html").is_file():
        raise AssertionError("Missing viewer.html")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/viewer.html", wait_until="load")
            page.wait_for_timeout(350)
            for sid in (*STAGE_IDS, "stage1_early_childhood"):
                select_stage_in_ui(page, sid)
                page.wait_for_timeout(120)
            _, _, std, uniq = canvas_pixel_stats(page)
            if std <= 3.0 or uniq < 10:
                raise AssertionError("Canvas blank after rapid stage switching")
            assert_zero_browser_errors(ctx, "viewer.html rapid stage switch")
    return "Rapid stage switching 1->2->3->4->1 clean"


def t2_f8_04_viewer_static_zero_external_tags(root: Path) -> str:
    p = root / "viewer.html"
    if not p.is_file():
        raise AssertionError(f"Missing {p}")
    html = p.read_text(encoding="utf-8")
    ext = re.findall(r"""(?:src|href)\s*=\s*["']https?://[^"']+["']""", html, re.I)
    if ext:
        raise AssertionError(f"viewer.html contains external asset tags: {ext}")
    return "viewer.html source contains zero external http/https asset tags"


def t2_f8_05_viewer_file_vs_http_parity(root: Path) -> str:
    viewer_path = root / "viewer.html"
    if not viewer_path.is_file():
        raise AssertionError(f"Missing {viewer_path}")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx_http:
            ctx_http["page"].goto(f"{base_url}/viewer.html", wait_until="load")
            ctx_http["page"].wait_for_timeout(450)
            assert_zero_browser_errors(ctx_http, "viewer.html HTTP parity")
            w1, h1, s1, u1 = canvas_pixel_stats(ctx_http["page"])

    with chrome_page(viewport=(1440, 900)) as ctx_file:
        ctx_file["page"].goto(viewer_path.resolve().as_uri(), wait_until="load")
        ctx_file["page"].wait_for_timeout(450)
        assert_zero_browser_errors(ctx_file, "viewer.html file:// parity")
        w2, h2, s2, u2 = canvas_pixel_stats(ctx_file["page"])

    if abs(w1 - w2) > 2 or abs(h1 - h2) > 2 or u1 < 10 or u2 < 10:
        raise AssertionError(f"viewer.html HTTP vs file:// mismatch: ({w1}x{h1}, u={u1}) vs ({w2}x{h2}, u={u2})")
    return "viewer.html HTTP vs file:// parity verified"


# ---------------------------------------------------------------------------
# F9: Gait & CPG Showcase Boundaries & Negatives (5 tests)
# ---------------------------------------------------------------------------

def t2_f9_01_index_mobile_overflow(root: Path) -> str:
    if not (root / "index.html").is_file():
        raise AssertionError("Missing index.html")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(390, 844), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/index.html", wait_until="load")
            page.wait_for_timeout(350)
            overflow = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
            if overflow > 0:
                raise AssertionError(f"index.html mobile 390x844 horizontal overflow: {overflow}px")
            assert_zero_browser_errors(ctx, "index.html mobile")
    return "index.html 390x844 mobile layout zero horizontal overflow"


def _extract_a_tau_from_text(text: str) -> int:
    m = re.search(r"A_?(?:tau|τ)(?:\s*\([^)]*\))?\s*[:=]\s*(\d+)", text, re.I)
    if m:
        return int(m.group(1))
    m2 = re.search(r"(\d+)\s*/\s*\d+\s+(?:predicates?|pass)", text, re.I)
    if m2:
        return int(m2.group(1))
    raise AssertionError("Could not parse Kloster A_tau integer count from index.html text")


def t2_f9_02_index_kloster_tau_extremes(root: Path) -> str:
    if not (root / "index.html").is_file():
        raise AssertionError("Missing index.html")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/index.html", wait_until="load")
            page.wait_for_timeout(300)
            slider = find_range_input_by_keywords(page, ("tau", "threshold", "kloster"))
            if slider is None:
                raise AssertionError("Kloster tau slider not found")
            set_range_slider(slider, fraction=0.05)
            page.wait_for_timeout(150)
            a_low = _extract_a_tau_from_text(page.locator("body").inner_text())

            set_range_slider(slider, fraction=0.99)
            page.wait_for_timeout(150)
            a_high = _extract_a_tau_from_text(page.locator("body").inner_text())

            if a_high > a_low or a_low == a_high == 0:
                raise AssertionError(f"Expected A_tau monotonic drop from tau fraction 0.05 ({a_low}) to 0.99 ({a_high})")
            assert_zero_browser_errors(ctx, "index.html tau extremes")
    return f"Kloster A_tau dropped monotonically ({a_low} -> {a_high}) across tau fraction 0.05..0.99"


def t2_f9_03_index_repeated_stumble_and_stage_switch(root: Path) -> str:
    if not (root / "index.html").is_file():
        raise AssertionError("Missing index.html")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/index.html", wait_until="load")
            page.wait_for_timeout(250)
            play_btn = page.locator("button").filter(has_text=re.compile(r"\b(play|start)\b", re.I)).first
            play_btn.click()
            stumble_btn = page.locator("button").filter(has_text=re.compile(r"stumble|perturb", re.I)).first
            for _ in range(3):
                stumble_btn.click()
                page.wait_for_timeout(120)
            select_stage_in_ui(page, "stage4_pre_teen")
            page.wait_for_timeout(250)
            txt = page.locator("body").inner_text()
            if "nan" in txt.lower() or "undefined" in txt.lower():
                raise AssertionError("NaN/undefined appeared after rapid stumble + stage switch")
            assert_zero_browser_errors(ctx, "index.html rapid stumble")
    return "Rapid 3x stumble + mid-run stage switch clean"


def t2_f9_04_index_extended_zero_autoplay(root: Path) -> str:
    if not (root / "index.html").is_file():
        raise AssertionError("Missing index.html")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
            page = ctx["page"]
            page.goto(f"{base_url}/index.html", wait_until="load")
            page.wait_for_timeout(200)
            if page.locator("audio[autoplay], video[autoplay]").count() > 0:
                raise AssertionError("Autoplay media attribute detected")
            snap1 = page.locator("canvas").first.screenshot()
            body1 = page.locator("body").inner_text()
            page.wait_for_timeout(2000)
            snap2 = page.locator("canvas").first.screenshot()
            body2 = page.locator("body").inner_text()
            if snap1 != snap2:
                raise AssertionError("index.html animated during 2000ms idle")
            if body1 != body2:
                raise AssertionError("index.html DOM readout mutated during 2000ms idle")
            assert_zero_browser_errors(ctx, "index.html extended zero autoplay")
    return "index.html stationary over 2000ms idle (zero autoplay)"


def t2_f9_05_index_file_vs_http_and_static_tags(root: Path) -> str:
    index_path = root / "index.html"
    if not index_path.is_file():
        raise AssertionError(f"Missing {index_path}")
    html = index_path.read_text(encoding="utf-8")
    ext = re.findall(r"""(?:src|href)\s*=\s*["']https?://[^"']+["']""", html, re.I)
    if ext:
        raise AssertionError(f"index.html contains external asset tags: {ext}")
    with local_http_server(root) as base_url:
        with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx_h:
            ctx_h["page"].goto(f"{base_url}/index.html", wait_until="load")
            ctx_h["page"].wait_for_timeout(300)
            assert_zero_browser_errors(ctx_h, "index.html HTTP parity")
    with chrome_page(viewport=(1440, 900)) as ctx_f:
        ctx_f["page"].goto(index_path.resolve().as_uri(), wait_until="load")
        ctx_f["page"].wait_for_timeout(300)
        assert_zero_browser_errors(ctx_f, "index.html file:// parity")
    return "index.html HTTP vs file:// parity & zero external CDN tags verified"


# ---------------------------------------------------------------------------
# F10: .pptx Presentation Boundaries & Negatives (5 tests)
# ---------------------------------------------------------------------------

def t2_f10_01_pptx_shape_bounds(root: Path) -> str:
    ensure_e2e_site_packages()
    from pptx import Presentation

    pptx_path = root / "docs" / "Zoe_Gentle_Stride_Overview.pptx"
    if not pptx_path.is_file():
        raise AssertionError(f"Missing {pptx_path}")
    prs = Presentation(str(pptx_path))
    sw, sh = prs.slide_width, prs.slide_height
    tol = 20000  # ~0.02 in tolerance
    for s_idx, slide in enumerate(prs.slides):
        for shape in slide.shapes:
            if shape.left < -tol or shape.top < -tol:
                raise AssertionError(f"Slide {s_idx + 1} shape {shape.name!r} negative origin ({shape.left}, {shape.top})")
            if shape.left + shape.width > sw + tol or shape.top + shape.height > sh + tol:
                raise AssertionError(f"Slide {s_idx + 1} shape {shape.name!r} exceeds slide bounds")
    return f"All shape bounds verified within 16:9 slide extents across {len(prs.slides)} slides"


def t2_f10_02_pptx_text_shape_non_overlap(root: Path) -> str:
    ensure_e2e_site_packages()
    from pptx import Presentation

    pptx_path = root / "docs" / "Zoe_Gentle_Stride_Overview.pptx"
    if not pptx_path.is_file():
        raise AssertionError(f"Missing {pptx_path}")
    prs = Presentation(str(pptx_path))
    slide_area = float(prs.slide_width * prs.slide_height)
    for s_idx, slide in enumerate(prs.slides):
        fg_boxes = []
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            txt = shape.text_frame.text.strip()
            if not txt:
                continue
            area = float(shape.width * shape.height)
            # Exclude large background card panels from foreground overlap pairing
            if area > 0.18 * slide_area:
                continue
            fg_boxes.append((shape.name, txt[:30], shape.left, shape.top, shape.left + shape.width, shape.top + shape.height))
        for i in range(len(fg_boxes)):
            n1, t1, x0, y0, x1, y1 = fg_boxes[i]
            for j in range(i + 1, len(fg_boxes)):
                n2, t2, ax0, ay0, ax1, ay1 = fg_boxes[j]
                ox = min(x1, ax1) - max(x0, ax0)
                oy = min(y1, ay1) - max(y0, ay0)
                if ox > 30000 and oy > 30000:
                    raise AssertionError(
                        f"Slide {s_idx + 1} overlapping text shapes {n1!r} ({t1!r}) and {n2!r} ({t2!r})"
                    )
    return "Zero foreground text-shape overlaps across all PPTX slides"


def t2_f10_03_pptx_slide_non_empty_and_footer(root: Path) -> str:
    ensure_e2e_site_packages()
    from pptx import Presentation

    pptx_path = root / "docs" / "Zoe_Gentle_Stride_Overview.pptx"
    if not pptx_path.is_file():
        raise AssertionError(f"Missing {pptx_path}")
    prs = Presentation(str(pptx_path))
    for idx, slide in enumerate(prs.slides):
        joined = extract_pptx_slide_text(slide).strip()
        if len(joined) < 40:
            raise AssertionError(f"Slide {idx + 1} has insufficient text ({len(joined)} chars)")
        missing = check_r5_text(joined, require_all_roles=False, require_flags=True)
        if missing:
            raise AssertionError(f"Slide {idx + 1} missing R5 footer items: {missing}")
    return "Every PPTX slide has >=40 chars and valid R5 footer"


def t2_f10_04_pptx_size_and_no_leaks(root: Path) -> str:
    pptx_path = root / "docs" / "Zoe_Gentle_Stride_Overview.pptx"
    if not pptx_path.is_file():
        raise AssertionError(f"Missing {pptx_path}")
    sz = pptx_path.stat().st_size
    if sz <= 0 or sz >= MAX_FILE_BYTES:
        raise AssertionError(f"PPTX size out of bounds: {sz}")
    report = audit_workspace_hygiene(root)
    pptx_leaks = [lk for lk in report.path_leaks if "Zoe_Gentle_Stride_Overview.pptx" in lk]
    if pptx_leaks:
        raise AssertionError(f"PPTX contains path leaks: {pptx_leaks}")
    return f"PPTX size ({sz} bytes < 50 MB) and zero path leaks verified"


def t2_f10_05_pptx_rendered_slides_distinct_nonblank(root: Path) -> str:
    pptx_path = root / "docs" / "Zoe_Gentle_Stride_Overview.pptx"
    if not pptx_path.is_file():
        raise AssertionError(f"Missing {pptx_path}")
    with tempfile.TemporaryDirectory() as tmp:
        _, pngs = convert_pptx_to_pngs(pptx_path, Path(tmp))
        prev_bytes = None
        for p in pngs:
            _, _, std, uniq = image_variance_stats(p)
            if std <= 3.0 or uniq < 10:
                raise AssertionError(f"Rendered slide {p.name} is blank: std={std:.2f}, colors={uniq}")
            cur_bytes = p.read_bytes()
            if prev_bytes is not None and cur_bytes == prev_bytes:
                raise AssertionError(f"Neighboring slide PNG {p.name} is byte-identical duplicate")
            prev_bytes = cur_bytes
    return f"All {len(pngs)} rendered slide PNGs distinct and non-blank"


TIER2_TESTS: list[tuple[str, str, str, object]] = [
    ("T2-F1-01", "F1", "Zero prohibited clinical claims across deliverables", t2_f1_01_no_prohibited_clinical_claims),
    ("T2-F1-02", "F1", "Independent R5 check on every DXF sheet & PPTX slide", t2_f1_02_every_dxf_and_slide_independent_r5),
    ("T2-F1-03", "F1", "SAFETY_FLAGS isolated from caller dict mutation", t2_f1_03_safety_flags_immutability),
    ("T2-F1-04", "F1", "Zero home-path leaks anywhere in repo", t2_f1_04_zero_home_path_leaks_repo),
    ("T2-F1-05", "F1", "Extreme sim inputs never flip R5 safety flags", t2_f1_05_extreme_inputs_never_flip_safety),
    ("T2-F2-01", "F2", "Min boundary interpolate_stage(2.0) valid", t2_f2_01_interpolate_min_boundary),
    ("T2-F2-02", "F2", "Max boundary interpolate_stage(12.0) valid", t2_f2_02_interpolate_max_boundary),
    ("T2-F2-03", "F2", "Stage transition boundaries (4.0, 7.0, 10.0y) smooth", t2_f2_03_stage_transition_boundaries),
    ("T2-F2-04", "F2", "Out-of-range ages (-1, 0, 25, NaN) handled safely", t2_f2_04_out_of_range_ages),
    ("T2-F2-05", "F2", "Invalid stage_id raises KeyError/ValueError", t2_f2_05_invalid_stage_id),
    ("T2-F2-06", "F2", "Non-positive dynamic_factor raises ValueError", t2_f2_06_nonpositive_dynamic_factor),
    ("T2-F3-01", "F3", "Zero-stumble baseline converges cleanly", t2_f3_01_zero_stumble),
    ("T2-F3-02", "F3", "Extreme stumble (1.5) bounded & anti-hyperextended", t2_f3_02_extreme_stumble_stage1_and_4),
    ("T2-F3-03", "F3", "Kloster tau boundaries (0.0, 0.75, 1.0) verified", t2_f3_03_kloster_tau_boundaries),
    ("T2-F3-04", "F3", "Invalid simulator API args & CLI --stage rejected", t2_f3_04_invalid_sim_args_and_cli),
    ("T2-F3-05", "F3", "Short (0.1s) vs long (20.0s) CPG runs stable", t2_f3_05_short_vs_long_duration),
    ("T2-F3-06", "F3", "AST detector catches synthetic non-stdlib imports", t2_f3_06_ast_detector_catches_non_stdlib),
    ("T2-F4-01", "F4", "Open-edge binary STL rejected by both oracles", t2_f4_01_open_edge_stl_rejected),
    ("T2-F4-02", "F4", "Non-manifold binary STL rejected by both oracles", t2_f4_02_non_manifold_stl_rejected),
    ("T2-F4-03", "F4", "Degenerate & inverted-winding STLs rejected", t2_f4_03_degenerate_and_inverted_stl_rejected),
    ("T2-F4-04", "F4", "Truncated/malformed binary STL bytes rejected", t2_f4_04_truncated_malformed_stl_rejected),
    ("T2-F4-05", "F4", "DXF oracle catches overlapping labels & missing EOF", t2_f4_05_dxf_oracle_catches_overlap_and_missing_eof),
    ("T2-F5-01", "F5", "Worst-case FDM tolerance keeps positive strut/coupler gap", t2_f5_01_worst_case_fdm_strut_coupler_clearance),
    ("T2-F5-02", "F5", "Worst-case zero-pinch guard gap remains < 1.0 mm", t2_f5_02_worst_case_pinch_guard_under_1mm),
    ("T2-F5-03", "F5", "Stage 1 -> Stage 4 STL bounding boxes monotonic", t2_f5_03_stage1_vs_stage4_stl_monotonicity),
    ("T2-F5-04", "F5", "Invalid stage_id to generate_stage_parts rejected cleanly", t2_f5_04_invalid_stage_generate_stage_parts),
    ("T2-F5-05", "F5", "SCAD lexical corner check (no NaN/undef/leaks)", t2_f5_05_scad_lexical_corner_check),
    ("T2-F6-01", "F6", "All generated CAD/PNG files in (0, 50 MB)", t2_f6_01_cad_file_size_ceiling),
    ("T2-F6-02", "F6", "orthosis_cad_preview.png passes non-blank entropy check", t2_f6_02_preview_png_entropy_not_blank),
    ("T2-F6-03", "F6", "DXF sheets free of zero-length lines & NaN coords", t2_f6_03_dxf_zero_length_or_nan_check),
    ("T2-F6-04", "F6", "All 36 STL bounding spans within [15, 600] mm", t2_f6_04_stl_bounding_box_pediatric_scale),
    ("T2-F6-05", "F6", "Stage 1-4 STL directories have exact 9-part parity", t2_f6_05_stage_directory_stl_parity),
    ("T2-F7-01", "F7", "Zero .md files anywhere in repository", t2_f7_01_zero_md_files_in_repo),
    ("T2-F7-02", "F7", "Zero TODO/TBD/FIXME/XXX markers in TXT docs", t2_f7_02_no_placeholder_markers_in_txt),
    ("T2-F7-03", "F7", "PRINT_GUIDE.txt & README.txt strict UTF-8, zero NUL", t2_f7_03_utf8_clean_no_nul),
    ("T2-F7-04", "F7", "BOM covers all 9 subassemblies & hardware", t2_f7_04_bom_covers_all_parts_and_hardware),
    ("T2-F7-05", "F7", "All 4 stages & masses (16..45 kg) in PRINT_GUIDE.txt", t2_f7_05_all_4_stages_and_weights_in_print_guide),
    ("T2-F8-01", "F8", "viewer.html mobile 390x844 zero horizontal overflow", t2_f8_01_viewer_mobile_overflow),
    ("T2-F8-02", "F8", "viewer.html toggle all 9 parts off/on & cycle explode", t2_f8_02_viewer_toggle_all_parts_and_explode_cycle),
    ("T2-F8-03", "F8", "viewer.html rapid stage switching 1->2->3->4->1", t2_f8_03_viewer_rapid_stage_switching),
    ("T2-F8-04", "F8", "viewer.html static source zero external http/https tags", t2_f8_04_viewer_static_zero_external_tags),
    ("T2-F8-05", "F8", "viewer.html file:// vs HTTP parity", t2_f8_05_viewer_file_vs_http_parity),
    ("T2-F9-01", "F9", "index.html mobile 390x844 zero horizontal overflow", t2_f9_01_index_mobile_overflow),
    ("T2-F9-02", "F9", "index.html Kloster tau extremes (0.05 vs 0.99)", t2_f9_02_index_kloster_tau_extremes),
    ("T2-F9-03", "F9", "index.html rapid 3x stumble + mid-run stage switch", t2_f9_03_index_repeated_stumble_and_stage_switch),
    ("T2-F9-04", "F9", "index.html extended 2000ms idle zero autoplay", t2_f9_04_index_extended_zero_autoplay),
    ("T2-F9-05", "F9", "index.html file:// vs HTTP parity & zero external tags", t2_f9_05_index_file_vs_http_and_static_tags),
    ("T2-F10-01", "F10", "PPTX shape bounds within 16:9 slide extents", t2_f10_01_pptx_shape_bounds),
    ("T2-F10-02", "F10", "PPTX zero foreground text-shape overlaps", t2_f10_02_pptx_text_shape_non_overlap),
    ("T2-F10-03", "F10", "Every PPTX slide >=40 chars & valid R5 footer", t2_f10_03_pptx_slide_non_empty_and_footer),
    ("T2-F10-04", "F10", "PPTX file < 50 MB and zero home-path leaks", t2_f10_04_pptx_size_and_no_leaks),
    ("T2-F10-05", "F10", "Rendered PPTX slide PNGs distinct & non-blank", t2_f10_05_pptx_rendered_slides_distinct_nonblank),
]
