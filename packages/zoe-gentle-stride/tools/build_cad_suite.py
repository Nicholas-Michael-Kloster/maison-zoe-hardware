#!/usr/bin/env python3
"""Build and verify the complete zoe-gentle-stride M2 CAD suite & engineering docs.

Pure /usr/bin/python3 stdlib + gentle_stride only. Generates:
  - 36 verified watertight binary .STL parts (4 pediatric stages x 9 parts)
  - 11 parametric .SCAD sources under cad/scad/ (DEFAULT_STAGE_ID = stage2_lower_primary)
  - 4 canonical AutoCAD R12 .DXF sheets under cad/dxf/ + 16 per-stage sheets
  - PRINT_GUIDE.txt (dynamically derived from safety, anthropometry, cad_parts)
  - README.txt (plain-text repository overview and CLI usage)

Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from gentle_stride.anthropometry import (  # noqa: E402
    COUPLER_CLEARANCE_MM,
    COUPLER_TOL_MM,
    E_BLADE_PA,
    E_STRUT_PA,
    GAIT_LOAD_FACTOR,
    GROWTH_STAGES,
    LINER_ALLOWANCE_MM,
    PINCH_GUARD_GAP_MM,
    PINCH_GUARD_TOL_MM,
    SFLEX_BLADE_PA,
    STRUT_RADIAL_CLEARANCE_MM,
    STRUT_RADIAL_TOL_MM,
    SY_BEARING_FDM_PA,
    SY_STRUT_PA,
    TAU_Y_PIN_PA,
    TAU_Y_STOP_PA,
    compute_structural_loads,
    get_stage,
)
from gentle_stride.cad_kernel import verify_stl_mesh  # noqa: E402
from gentle_stride.cad_parts import (  # noqa: E402
    PART_NAMES,
    derive_stage_geometry,
    generate_stage_parts,
)
from gentle_stride.dxf_writer import (  # noqa: E402
    generate_all_dxf_sheets,
    validate_dxf_text,
)
from gentle_stride.safety import (  # noqa: E402
    CLINICAL_OVERSIGHT_DISCLAIMER,
    OVERSIGHT_ROLES,
    PRECLINICAL_NOTICE,
    PROJECT_CLASSIFICATION,
    SAFETY_FLAGS,
    build_safety_metadata,
    format_flags_inline,
    format_text_banner,
)

MAX_FILE_BYTES = 50 * 1024 * 1024
FORBIDDEN_PATH_TOKENS = ("/home/", "/Users/", "\\Users\\")
EXPECTED_SCAD_FILES = (
    "orthosis_params.scad",
    *(f"{name}.scad" for name in PART_NAMES),
    "assembly.scad",
)
EXPECTED_DXF_FILES = (
    "sheet01_general_assembly.dxf",
    "sheet02_telescoping_struts_coupler.dxf",
    "sheet03_knee_hinge_zero_pinch_guard.dxf",
    "sheet04_leaf_spring_blade_cuffs.dxf",
)


def _check_no_path_leaks(text: str, label: str) -> None:
    for token in FORBIDDEN_PATH_TOKENS:
        if token in text:
            raise RuntimeError(f"Path leak token {token!r} detected in {label}")


def _build_print_guide_text(
    stage_results: dict[str, dict[str, Any]],
    loads_by_stage: dict[str, dict[str, Any]],
) -> str:
    banner = format_text_banner(width=96)
    lines: list[str] = []
    lines.append("ZOE-GENTLE-STRIDE: PEDIATRIC ASSISTIVE ORTHOSIS PRINT, TOLERANCE & ASSEMBLY GUIDE")
    lines.append("=" * 96)
    lines.append(banner)
    lines.append("")
    lines.append("1. REGULATORY FRAMING, CLASSIFICATION & SAFETY FLAGS")
    lines.append("-" * 96)
    lines.append(f"Classification : {PROJECT_CLASSIFICATION}")
    lines.append(f"Notice         : {PRECLINICAL_NOTICE}")
    lines.append(f"Oversight      : {CLINICAL_OVERSIGHT_DISCLAIMER}")
    lines.append(f"Oversight Roles: {', '.join(OVERSIGHT_ROLES)}")
    lines.append(f"Safety Flags   : {format_flags_inline()} | hardware_output_emitted=False")
    lines.append("")
    lines.append("2. 4-STAGE PEDIATRIC GROWTH ANTHROPOMETRY & PARAMETRIC GEOMETRY")
    lines.append("-" * 96)
    lines.append(
        "Continuous interpolation is supported across [2.0, 12.5] years via "
        "gentle_stride.anthropometry.interpolate_stage(age_years)."
    )
    lines.append(
        "Stages: Stage 1 (Early Childhood, 12-16 kg), Stage 2 (Lower Primary, 17-25 kg), "
        "Stage 3 (Upper Primary, 25-35 kg), Stage 4 (Pre-Teen, 35-45 kg)."
    )
    lines.append("")
    lines.append(
        "Stage ID                | Age(yr) | Mass(kg) | Tibial(mm) [min-max] | Femoral(mm) [min-max] | "
        "Foot(mm) [min-max] | Calf ID(mm) | Thigh ID(mm) | Cadence(Hz)"
    )
    lines.append("-" * 155)
    for spec in GROWTH_STAGES:
        lines.append(
            f"{spec.stage_id:<23} | "
            f"{spec.age_min_yr:>3.1f}-{spec.age_max_yr:<4.1f}| "
            f"{spec.mass_min_kg:>4.0f}-{spec.mass_max_kg:<4.0f}| "
            f"{spec.tibial_nom_mm:>5.1f} [{spec.tibial_min_mm:>5.1f}-{spec.tibial_max_mm:>5.1f}] | "
            f"{spec.femoral_nom_mm:>5.1f} [{spec.femoral_min_mm:>5.1f}-{spec.femoral_max_mm:>5.1f}]  | "
            f"{spec.foot_nom_mm:>5.1f} [{spec.foot_min_mm:>5.1f}-{spec.foot_max_mm:>5.1f}] | "
            f"{spec.cuff_calf_inner_diam_mm:>6.1f} ({spec.calf_limb_diam_mm:>4.1f})| "
            f"{spec.cuff_thigh_inner_diam_mm:>6.1f} ({spec.thigh_limb_diam_mm:>5.1f})| "
            f"{spec.nominal_cadence_hz:>6.2f}"
        )
    lines.append("")
    lines.append(
        "Stage ID                | OuterStrut(mm) | InnerPylon(mm) | L_outer(mm) | L_inner(mm) | "
        "Pin(mm) | Yoke t(mm) | ClevisGap(mm) | Knuckle R(mm) | Guard R_in/R_out | Blade WxT(mm)"
    )
    lines.append("-" * 165)
    for spec in GROWTH_STAGES:
        g = derive_stage_geometry(spec)
        lines.append(
            f"{spec.stage_id:<23} | "
            f"OD {spec.outer_strut_od_mm:>4.1f}       | "
            f"OD {spec.inner_pylon_od_mm:>4.1f}/ID {spec.inner_pylon_id_mm:>4.1f}| "
            f"{g.l_outer_strut:>10.2f}  | "
            f"{g.l_inner_pylon:>10.2f}  | "
            f"{spec.pin_diam_mm:>6.1f}  | "
            f"{g.t_yoke:>9.2f}  | "
            f"{g.clevis_gap:>12.2f}  | "
            f"{g.r_knuckle:>12.2f}  | "
            f"{g.r_guard_in:>6.2f} / {g.r_guard_out:<6.2f}  | "
            f"{spec.blade_width_mm:>4.1f} x {spec.blade_thickness_mm:<4.1f}"
        )
    lines.append("")
    lines.append("3. RIGOROUS FDM DIMENSIONAL TOLERANCE STACK-UPS & STL-MEASURED CLEARANCES")
    lines.append("-" * 96)
    lines.append(
        "Joint-specific bilateral FDM tolerances from gentle_stride.anthropometry are combined with the "
        "general +/-0.15 mm FDM process envelope (PINCH_GUARD_TOL_MM = 0.15 mm) for clevis thrust and pin bores."
    )
    lines.append("")
    ref_tol = loads_by_stage["stage2_lower_primary"]["tolerances"]
    ref_geom = derive_stage_geometry(get_stage("stage2_lower_primary"))
    lines.append(
        "Mating Interface                         | Nominal(mm) | Bilateral Tol(mm)  | Stack(mm) | "
        "MMC Tightest | LMC Loosest  | Acceptance Criterion"
    )
    lines.append("-" * 142)
    lines.append(
        f"Telescoping D-Strut Radial Fit           | "
        f"{STRUT_RADIAL_CLEARANCE_MM:>10.2f}  | +/-{STRUT_RADIAL_TOL_MM:<5.2f}/surface  | +/-{2*STRUT_RADIAL_TOL_MM:<6.2f} | "
        f"{ref_tol['strut_mmc_mm']:>11.2f}  | {ref_tol['strut_lmc_mm']:>11.2f}  | Smooth slide; D-flat anti-rotation"
    )
    lines.append(
        f"Zero-Pinch Knee Guard Shroud Gap         | "
        f"{PINCH_GUARD_GAP_MM:>10.2f}  | +/-{PINCH_GUARD_TOL_MM:<5.2f}/surface  | +/-{2*PINCH_GUARD_TOL_MM:<6.2f} | "
        f"{ref_tol['pinch_guard_mmc_mm']:>11.2f}  | {ref_tol['pinch_guard_lmc_mm']:>11.2f}  | > 0.00 mm motion; < 1.00 mm pinch limit"
    )
    lines.append(
        f"Quick-Release Coupler Socket/Spigot      | "
        f"{COUPLER_CLEARANCE_MM:>10.2f}  | +/-{COUPLER_TOL_MM:<5.2f}/surface  | +/-{2*COUPLER_TOL_MM:<6.2f} | "
        f"{ref_tol['coupler_mmc_mm']:>11.2f}  | {ref_tol['coupler_lmc_mm']:>11.2f}  | Zero rattle after cross-pin lock"
    )
    lines.append(
        f"Knee Clevis Axial Thrust (per side)      | "
        f"{ref_geom.hinge_axial_clearance:>10.2f}  | +/-0.15 FDM env.   | +/-0.15   | "
        f"{ref_geom.hinge_axial_clearance - 0.15:>11.2f}  | {ref_geom.hinge_axial_clearance + 0.15:>11.2f}  | >= 0.15 mm/side feeler check (no bind)"
    )
    lines.append(
        f"Knee Clevis Axial Thrust (total 2-side)  | "
        f"{2*ref_geom.hinge_axial_clearance:>10.2f}  | +/-0.15 FDM/side   | +/-0.30   | "
        f"{2*ref_geom.hinge_axial_clearance - 0.30:>11.2f}  | {2*ref_geom.hinge_axial_clearance + 0.30:>11.2f}  | Clevis gap = t_yoke + 0.60 mm nominal"
    )
    lines.append(
        f"Hinge Pin Bore Radial Clearance          | "
        f"{0.10:>10.2f}  | +/-0.15 FDM bore   | +/-0.15   | "
        f"{-0.05:>11.2f}  | {0.25:>11.2f}  | Ream bore to pin_diam + 0.20 mm if tight"
    )
    lines.append(
        f"Breathable Liner Allowance (radial)      | "
        f"{LINER_ALLOWANCE_MM:>10.2f}  | +12.0 mm diametral | +/-0.15   | "
        f"{LINER_ALLOWANCE_MM - 0.15:>11.2f}  | {LINER_ALLOWANCE_MM + 0.15:>11.2f}  | 6.0 mm EVA/neoprene liner clearance"
    )
    lines.append("")
    lines.append("STL-Measured Mating Clearances Across All 4 Stages (from verified binary .STL meshes):")
    lines.append(
        "Stage ID                | StrutRad(mm) | PinchGap(mm) | Coupler(mm) | HingeAxial(mm) | "
        "PinRad(mm) | CalfLiner(mm) | ThighLiner(mm)"
    )
    lines.append("-" * 130)
    for spec in GROWTH_STAGES:
        clr = stage_results[spec.stage_id]["clearances"]
        lines.append(
            f"{spec.stage_id:<23} | "
            f"{clr['strut_radial_clearance_measured_mm']:>11.3f}  | "
            f"{clr['pinch_guard_gap_measured_mm']:>11.3f}  | "
            f"{clr['coupler_clearance_measured_mm']:>10.3f}  | "
            f"{clr['hinge_axial_clearance_mm']:>13.3f}  | "
            f"{clr['hinge_pin_radial_clearance_mm']:>9.3f}  | "
            f"{clr['calf_liner_measured_mm']:>12.3f}  | "
            f"{clr['thigh_liner_measured_mm']:>13.3f}"
        )
    lines.append("")
    lines.append("4. MATERIAL ALLOWABLES, STATIC (1.0W), GAIT PEAK (1.8W) & DYNAMIC STUMBLE (3.0W) LOADS")
    lines.append("-" * 96)
    lines.append(
        f"  - 6061-T6 Al Strut/Stop    : E = {E_STRUT_PA/1e9:.1f} GPa, Sy = {SY_STRUT_PA/1e6:.1f} MPa, "
        f"Tau_y_stop = {TAU_Y_STOP_PA/1e6:.2f} MPa"
    )
    lines.append(f"  - 304 SS Hinge/Index Pins  : Tau_y_pin = {TAU_Y_PIN_PA/1e6:.2f} MPa (double shear)")
    lines.append(f"  - PETG-CF FDM Clevis Ear   : Sy_bearing = {SY_BEARING_FDM_PA/1e6:.1f} MPa")
    lines.append(
        f"  - Carbon/PETG Foot Blade   : E_flex = {E_BLADE_PA/1e9:.1f} GPa, "
        f"S_flex = {SFLEX_BLADE_PA/1e6:.1f} MPa (cantilever L = 0.60 * foot_nom)"
    )
    lines.append(
        f"  - Design Load Cases        : Static = 1.00 * W, Gait Peak = {GAIT_LOAD_FACTOR:.2f} * W, "
        "Dynamic Stumble = 3.00 * W; required SF_static >= 4.00, SF_dynamic >= 2.00"
    )
    lines.append("")
    lines.append(
        "Stage ID                | Mass(kg) | W(N)   | F_gait(N) | F_dyn(N) | P_cr(N)  | "
        "BuckSF(S/D)  | PinSF(S/D)   | BearSF(S/D)  | BladeSF(S/D) | StopSF(S/D)  | MinSF(S/D)"
    )
    lines.append("-" * 165)
    for spec in GROWTH_STAGES:
        ld = loads_by_stage[spec.stage_id]
        lines.append(
            f"{spec.stage_id:<23} | "
            f"{ld['design_mass_kg']:>7.1f}  | "
            f"{ld['W_N']:>6.2f} | "
            f"{ld['F_gait_N']:>9.2f} | "
            f"{ld['F_dyn_N']:>8.2f} | "
            f"{ld['buckling_critical_N']:>8.1f} | "
            f"{ld['buckling_sf_static']:>5.2f}/{ld['buckling_sf_dynamic']:<5.2f} | "
            f"{ld['pin_shear_sf_static']:>5.2f}/{ld['pin_shear_sf_dynamic']:<5.2f} | "
            f"{ld['bearing_sf_static']:>5.2f}/{ld['bearing_sf_dynamic']:<5.2f} | "
            f"{ld['blade_sf_static']:>5.2f}/{ld['blade_sf_dynamic']:<5.2f} | "
            f"{ld['knee_stop_sf_static']:>5.2f}/{ld['knee_stop_sf_dynamic']:<5.2f} | "
            f"{ld['sf_static']:>4.2f}/{ld['sf_dynamic']:<4.2f}"
        )
    lines.append("")
    lines.append("Leaf-Spring Foot Blade Energy Return & Knee-Stop Torque Capacity:")
    lines.append(
        "Stage ID                | BladeSig_S/D(MPa) | Defl_gait(mm) | Defl_dyn(mm) | "
        "Energy_gait(J) | Energy_dyn(J) | StopCap(Nm) | StopDyn(Nm)"
    )
    lines.append("-" * 140)
    for spec in GROWTH_STAGES:
        ld = loads_by_stage[spec.stage_id]
        lines.append(
            f"{spec.stage_id:<23} | "
            f"{ld['blade_stress_static_MPa']:>6.2f} / {ld['blade_stress_dyn_MPa']:<7.2f} | "
            f"{ld['blade_deflection_gait_mm']:>12.2f}  | "
            f"{ld['blade_deflection_dyn_mm']:>11.2f}  | "
            f"{ld['blade_energy_gait_j']:>13.3f}  | "
            f"{ld['blade_energy_dyn_j']:>12.3f}  | "
            f"{ld['knee_stop_torque_cap_Nm']:>10.2f}  | "
            f"{ld['knee_stop_torque_dyn_Nm']:>10.2f}"
        )
    lines.append("")
    lines.append("5. COMPLETE BILL OF MATERIALS (BOM — PER UNILATERAL PROTOTYPE ASSEMBLY)")
    lines.append("-" * 96)
    lines.append("A. 3D-Printed Modular Parts (9 verified STL files under cad/stl/<stage_id>/):")
    part_materials = {
        "telescoping_outer_strut": ("PETG-CF (or 6061-T6 option)", "4 walls, 50% gyroid"),
        "telescoping_inner_pylon": ("PETG-CF (or 6061-T6 option)", "5 walls, 60% gyroid"),
        "leaf_spring_foot_blade": ("PA12-CF / Carbon-PETG", "6 walls, 100% linear along X/Y"),
        "knee_hinge_upper_clevis": ("PETG-CF / PA12-CF", "6 walls, 100% infill"),
        "knee_hinge_lower_yoke": ("PETG-CF / PA12-CF", "6 walls, 100% infill"),
        "knee_zero_pinch_guard": ("PETG-CF / Tough PETG", "4 walls, 40% gyroid"),
        "quick_release_coupler": ("PETG-CF / PA12-CF", "6 walls, 100% infill"),
        "calf_cuff_shell": ("PETG / Medical-grade PETG", "4 walls, 40% gyroid"),
        "thigh_cuff_shell": ("PETG / Medical-grade PETG", "4 walls, 40% gyroid"),
    }
    for idx, part_name in enumerate(PART_NAMES, start=1):
        mat, fill = part_materials[part_name]
        lines.append(f"  [{idx}] 1x {part_name}.stl  | Material: {mat:<27} | Slicer: {fill}")
    lines.append("")
    lines.append("B. Metallic Hardware & Fasteners (Stage-Indexed Pin Lengths):")
    for spec in GROWTH_STAGES:
        g = derive_stage_geometry(spec)
        pin_len = g.clevis_gap + 2.0 * spec.clevis_ear_wall_mm + 6.0
        coupler_pin_len = 2.0 * (g.r_socket_in + 6.7)
        lines.append(
            f"  - {spec.stage_id:<22}: 1x 304 SS Knee Clevis Pin D={spec.pin_diam_mm:.1f}mm L>={pin_len:.1f}mm; "
            f"2x 304 SS Ball-Lock Index Pins D={spec.pin_diam_mm:.1f}mm (10.0 mm pitch); "
            f"1x 304 SS Coupler Cross-Pin D={spec.pin_diam_mm:.1f}mm L>={coupler_pin_len:.1f}mm; "
            f"opt. 6061-T6 Tube OD {spec.outer_strut_od_mm:.1f}/{spec.inner_pylon_od_mm:.1f}mm"
        )
    lines.append("  - Common Fasteners (all stages):")
    lines.append("    * 2x M5 x 20 mm 304 SS Socket Head Cap Screws + 2x M5 Nylock Nuts + 4x M5 Washers (foot blade mount)")
    lines.append("    * 2x M4 x 16 mm 304 SS Socket Head Cap Screws + 2x M4 Nylock Nuts (outer strut lower pinch clamp)")
    lines.append("    * 2x M3 Retaining E-clips or cross-cotter pins (for 304 SS knee clevis pin retention)")
    lines.append("")
    lines.append("C. Elastomers, Breathable Liners & Straps:")
    lines.append("  - 1x Shore 70A-80A Polyurethane/TPU Flexion Damper Plug (fits lower yoke bore r >= 2.5 mm)")
    lines.append("  - 2x 6.0 mm Breathable Perforated Closed-Cell EVA/Neoprene Liners (calf & thigh cuffs)")
    lines.append("  - 4x 25.0 mm Wide Nylon Hook-and-Loop Straps with D-rings (2 per cuff through 4x strap slots)")
    lines.append("")
    lines.append("6. PRINT ORIENTATION, SLICER SETTINGS & MATERIAL RECOMMENDATIONS")
    lines.append("-" * 96)
    lines.append("  - Nozzle       : 0.40 mm Hardened Steel (required for CF-filled filaments)")
    lines.append("  - Layer Height : 0.16 mm (knee clevis/yoke/guard, coupler, leaf-spring blade); 0.20 mm (struts, cuffs)")
    lines.append("  - Orientations :")
    lines.append("    * leaf_spring_foot_blade : SIDE-ON in XY plane so continuous perimeters follow heel-to-toe curve")
    lines.append("    * telescoping_outer_strut / inner_pylon / quick_release_coupler : VERTICAL (+Z) with 8 mm brim")
    lines.append("    * knee_hinge_upper_clevis / lower_yoke / knee_zero_pinch_guard : LATERAL X-cheek down for round bores")
    lines.append("    * calf_cuff_shell / thigh_cuff_shell : VERTICAL (+Z) with 8 mm brim, zero supports")
    lines.append("  - Supports     : None required except minimal tree support under upper clevis cross-bridge if bridged")
    lines.append("")
    lines.append("7. POST-PROCESSING & PRE-ASSEMBLY INSPECTION CHECKLIST")
    lines.append("-" * 96)
    lines.append("  [ ] Remove brims cleanly; deburr D-profile flats on outer strut ID & inner pylon OD with 400-grit wet paper.")
    lines.append("  [ ] Check clevis & yoke pin bores with pin gauge (pin_diam_mm + 0.20 mm); ream cleanly if under-sized.")
    lines.append("  [ ] Verify clevis-to-yoke axial gap with feeler gauge: nominal 0.30 mm/side (minimum >= 0.15 mm/side).")
    lines.append("  [ ] Verify zero-pinch guard shroud gap around knuckle: nominal 0.40 mm (< 1.00 mm pediatric pinch limit).")
    lines.append("  [ ] Verify telescoping pylon slides through all 5x 10.0 mm pitch indexing holes with zero bind.")
    lines.append("  [ ] Inspect leaf-spring blade and clevis ears under bright light for zero delamination or layer splits.")
    lines.append("")
    lines.append("8. STEP-BY-STEP ASSEMBLY INSTRUCTIONS (BENCH / MANNEQUIN RESEARCH PROTOTYPE ONLY)")
    lines.append("-" * 96)
    lines.append("  Step 1: Slide telescoping_inner_pylon (+Z) into telescoping_outer_strut matching D-flat orientation;")
    lines.append("          align 10.0 mm indexing holes, install 2x M4 clamp screws at lower relief collar and 2x index pins.")
    lines.append("  Step 2: Bolt leaf_spring_foot_blade shank to quick_release_coupler +Y pad using 2x M5 x 20 mm SHCS,")
    lines.append("          washers, and M5 nylock nuts (verify heel-to-toe orientation forward along +Y).")
    lines.append("  Step 3: Seat quick_release_coupler socket onto inner pylon bottom circular spigot (2-deg vernier index)")
    lines.append("          and insert the 304 SS coupler cross-pin.")
    lines.append("  Step 4: Press Shore 70A-80A elastomer damper plug into knee_hinge_lower_yoke damper bore; insert lower yoke")
    lines.append("          tongue between knee_hinge_upper_clevis cheeks (nominal 0.30 mm/side axial clearance).")
    lines.append("  Step 5: Position knee_zero_pinch_guard astride upper clevis cheeks covering the +Y anterior knuckle seam")
    lines.append("          (0.40 mm shroud gap); insert 304 SS clevis pin and lock retaining E-clips.")
    lines.append("  Step 6: Cycle knee joint smoothly across 0-115 deg flexion: confirm 0 deg anterior stop blocks hyperextension")
    lines.append("          (min_knee_angle >= 0 deg) and pinch guard maintains < 1.00 mm clearance throughout travel.")
    lines.append("  Step 7: Mount calf_cuff_shell onto outer strut at 0.54 * tibial_nom_mm and thigh_cuff_shell onto upper")
    lines.append("          femoral extension at tibial_nom_mm + 0.45 * femoral_nom_mm (posterior +180 deg wrap).")
    lines.append("  Step 8: Line both cuffs with 6.0 mm breathable EVA/neoprene pads, thread 4x 25.0 mm hook-and-loop straps,")
    lines.append("          and perform bench load/articulation verification ONLY (NEVER fit to a child without CPO/MD oversight).")
    lines.append("")
    lines.append("=" * 96)
    lines.append(f"END OF PRINT_GUIDE.txt | {format_flags_inline()} | hardware_output_emitted=False")
    return "\n".join(lines) + "\n"


def _build_readme_text(
    stage_results: dict[str, dict[str, Any]],
    loads_by_stage: dict[str, dict[str, Any]],
) -> str:
    min_sf_static = min(loads_by_stage[s.stage_id]["sf_static"] for s in GROWTH_STAGES)
    min_sf_dyn = min(loads_by_stage[s.stage_id]["sf_dynamic"] for s in GROWTH_STAGES)
    total_stls = sum(len(res["parts"]) for res in stage_results.values())

    lines: list[str] = [
        "ZOE-GENTLE-STRIDE",
        "=================",
        format_text_banner(width=96),
        "",
        "1. PROJECT OVERVIEW",
        "-------------------",
        "zoe-gentle-stride is an open-hardware engineering CAD suite and pure-stdlib computational",
        "spinal-cord Central Pattern Generator (CPG) & gait-bridge simulator for a modular, growth-",
        "adjustable pediatric Knee-Ankle-Foot Orthosis (KAFO) research prototype spanning 4 stages",
        "(early childhood 2-4 yrs / 12-16 kg through pre-teen 10-12+ yrs / 35-45 kg).",
        "",
        "2. REPOSITORY STRUCTURE (ZERO .md FILES)",
        "----------------------------------------",
        "  src/gentle_stride/   Pure /usr/bin/python3 stdlib core (safety, anthropometry, cpg_sim,",
        "                       cad_kernel, cad_parts, dxf_writer)",
        "  tools/               CAD suite builder (build_cad_suite.py), preview renderer",
        "                       (render_preview.py), web bundler, PPTX builder",
        "  cad/stl/<stage_id>/  36 watertight binary .STL parts (4 stages x 9 modular parts)",
        "  cad/scad/            11 parametric OpenSCAD sources (DEFAULT_STAGE_ID = stage2_lower_primary)",
        "  cad/dxf/             4 canonical R12 .DXF sheets + 16 per-stage sheets (20 validated DXFs)",
        "  assets/renders/      High-DPI multi-view CAD preview PNG (orthosis_cad_preview.png)",
        "  tests/unit/          Automated pure-stdlib, structural, CPG, STL, and DXF unit tests",
        "  PRINT_GUIDE.txt      Tolerance stack-ups, load/SF tables, BOM, and 8-step assembly guide",
        "",
        "3. VERIFIED ENGINEERING SUMMARY",
        "-------------------------------",
        f"  - Verified watertight .STL meshes : {total_stls} / {total_stls} (open=0, non-manifold=0, degenerate=0)",
        f"  - Minimum governing static SF     : {min_sf_static:.2f} (requirement >= 4.00 at 1.0W)",
        f"  - Minimum governing dynamic SF    : {min_sf_dyn:.2f} (requirement >= 2.00 at 3.0W stumble)",
        f"  - Zero-pinch knee guard gap       : {PINCH_GUARD_GAP_MM:.2f} mm nominal (< 1.00 mm pediatric limit)",
        f"  - Breathable cuff liner allowance : {LINER_ALLOWANCE_MM:.1f} mm radial (+12.0 mm diametral)",
        "",
        "4. QUICK COMMANDS (FROM REPOSITORY ROOT)",
        "----------------------------------------",
        "  Rebuild CAD, DXF & TXT guides :",
        "    /usr/bin/python3 tools/build_cad_suite.py --json",
        "  Render high-DPI CAD preview PNG:",
        "    /usr/bin/python3 tools/render_preview.py",
        "  Run CPG & Kloster A_tau(p) CLI:",
        "    PYTHONPATH=src /usr/bin/python3 -m gentle_stride.cpg_sim --stage stage2_lower_primary --stumble-at 3.0 --json",
        "  Run unit test suite:",
        "    PYTHONPATH=src /usr/bin/python3 -m unittest discover -s tests/unit -p \"test_*.py\" -v",
        "",
        "5. SAFETY & REGULATORY INVARIANTS",
        "---------------------------------",
        f"  {PRECLINICAL_NOTICE}",
        f"  {CLINICAL_OVERSIGHT_DISCLAIMER}",
        f"  FLAGS: {format_flags_inline()} | hardware_output_emitted=False",
        "",
    ]
    return "\n".join(lines)


def build_cad_suite(
    repo_root: Path,
    default_stage: str = "stage2_lower_primary",
    per_stage_dxf: bool = True,
    skip_docs: bool = False,
) -> dict[str, Any]:
    """Generate and verify all M2 CAD, DXF, SCAD, and TXT deliverables."""
    get_stage(default_stage)  # validate stage_id early

    cad_dir = repo_root / "cad"
    stl_root = cad_dir / "stl"
    scad_dir = cad_dir / "scad"
    dxf_root = cad_dir / "dxf"

    # Run non-default stages first, then default_stage last so orthosis_params.scad
    # retains DEFAULT_STAGE_ID = default_stage using only public generate_stage_parts().
    ordered_stages = [s for s in GROWTH_STAGES if s.stage_id != default_stage] + [
        get_stage(default_stage)
    ]

    stage_results: dict[str, dict[str, Any]] = {}
    loads_by_stage: dict[str, dict[str, Any]] = {}
    stl_count = 0
    stl_reports_summary: dict[str, dict[str, Any]] = {}

    for spec in ordered_stages:
        res = generate_stage_parts(
            spec.stage_id,
            stl_root / spec.stage_id,
            scad_dir,
        )
        if not res["all_watertight"]:
            raise RuntimeError(f"Non-watertight STL generated in {spec.stage_id}")
        if res["safety"] != SAFETY_FLAGS:
            raise RuntimeError(f"Safety flags mismatch in {spec.stage_id}: {res['safety']}")
        stage_results[spec.stage_id] = res
        loads_by_stage[spec.stage_id] = compute_structural_loads(spec, dynamic_factor=3.0)

    # Re-verify all 36 on-disk STL files in canonical stage order
    prev_foot_span = 0.0
    for spec in GROWTH_STAGES:
        res = stage_results[spec.stage_id]
        g = derive_stage_geometry(spec)
        if set(res["parts"].keys()) != set(PART_NAMES):
            raise RuntimeError(f"Part set mismatch for {spec.stage_id}")

        stage_tri_total = 0
        for part_name in PART_NAMES:
            stl_path = stl_root / spec.stage_id / f"{part_name}.stl"
            if not stl_path.exists():
                raise RuntimeError(f"Missing STL file: {stl_path}")
            fsize = stl_path.stat().st_size
            if fsize <= 84 or fsize >= MAX_FILE_BYTES:
                raise RuntimeError(f"Invalid STL file size ({fsize} bytes): {stl_path}")
            rep = verify_stl_mesh(stl_path)
            if not rep.is_watertight:
                raise RuntimeError(f"Disk STL not watertight: {stl_path} -> {rep}")
            if (
                rep.open_edges != 0
                or rep.non_manifold_edges != 0
                or rep.degenerate_triangles != 0
                or rep.signed_volume_mm3 <= 0.0
                or rep.actual_file_bytes != 84 + 50 * rep.triangle_count
            ):
                raise RuntimeError(f"STL topology check failed for {stl_path}: {rep}")
            _check_no_path_leaks(rep.header_text, str(stl_path))
            stl_count += 1
            stage_tri_total += rep.triangle_count

        clr = res["clearances"]
        if clr["strut_radial_clearance_measured_mm"] <= 0.15:
            raise RuntimeError(f"Strut radial clearance too small in {spec.stage_id}: {clr}")
        if not (0.0 < clr["pinch_guard_gap_measured_mm"] < 1.0):
            raise RuntimeError(f"Pinch guard gap out of bounds in {spec.stage_id}: {clr}")
        if clr["coupler_clearance_measured_mm"] <= 0.10:
            raise RuntimeError(f"Coupler clearance too small in {spec.stage_id}: {clr}")
        if clr["hinge_axial_clearance_mm"] != 0.30 or clr["hinge_pin_radial_clearance_mm"] <= 0.0:
            raise RuntimeError(f"Hinge clearance invalid in {spec.stage_id}: {clr}")
        if abs(clr["calf_liner_measured_mm"] - 6.0) >= 1e-3 or abs(clr["thigh_liner_measured_mm"] - 6.0) >= 1e-3:
            raise RuntimeError(f"Liner allowance mismatch in {spec.stage_id}: {clr}")

        # Axial telescoping envelope checks
        z_coupler_top = res["parts"]["quick_release_coupler"]["assembly_offset_mm"][2] + g.h_coupler
        z_outer_start = res["parts"]["telescoping_outer_strut"]["assembly_offset_mm"][2]
        z_outer_top = z_outer_start + g.l_outer_strut
        z_inner_start = res["parts"]["telescoping_inner_pylon"]["assembly_offset_mm"][2]
        z_inner_top = z_inner_start + g.l_inner_pylon
        z_yoke_bot = spec.tibial_nom_mm - (g.r_knuckle + 22.0)
        if not (z_outer_start > z_coupler_top + 0.5 and z_outer_top <= z_yoke_bot - 0.50):
            raise RuntimeError(f"Axial outer strut envelope violated in {spec.stage_id}")
        if not (z_inner_top <= z_outer_top and z_inner_top - z_outer_start > 50.0):
            raise RuntimeError(f"Axial inner pylon telescoping overlap violated in {spec.stage_id}")

        blade_rep = res["parts"]["leaf_spring_foot_blade"]["report"]
        foot_span = blade_rep.bbox_max[1] - blade_rep.bbox_min[1]
        if foot_span <= prev_foot_span:
            raise RuntimeError(f"Non-monotonic foot span at {spec.stage_id}: {foot_span} <= {prev_foot_span}")
        prev_foot_span = foot_span

        stl_reports_summary[spec.stage_id] = {
            "parts": len(PART_NAMES),
            "triangles_total": stage_tri_total,
            "clearances": clr,
            "sf_static": round(loads_by_stage[spec.stage_id]["sf_static"], 3),
            "sf_dynamic": round(loads_by_stage[spec.stage_id]["sf_dynamic"], 3),
        }

    if stl_count != 4 * len(PART_NAMES):
        raise RuntimeError(f"Expected 36 STLs, verified {stl_count}")

    # Verify all 11 SCAD files
    scad_files = sorted(p.name for p in scad_dir.glob("*.scad"))
    if set(scad_files) != set(EXPECTED_SCAD_FILES):
        raise RuntimeError(f"Unexpected SCAD file set: {scad_files}")
    for fname in EXPECTED_SCAD_FILES:
        spath = scad_dir / fname
        if spath.stat().st_size >= MAX_FILE_BYTES or spath.stat().st_size <= 50:
            raise RuntimeError(f"Invalid SCAD file size: {spath}")
        stxt = spath.read_text(encoding="utf-8")
        _check_no_path_leaks(stxt, str(spath))
        if PROJECT_CLASSIFICATION not in stxt or format_flags_inline() not in stxt:
            raise RuntimeError(f"Missing R5 header/flags in {spath}")
    params_txt = (scad_dir / "orthosis_params.scad").read_text(encoding="utf-8")
    if f'DEFAULT_STAGE_ID = "{default_stage}"' not in params_txt:
        raise RuntimeError(f"orthosis_params.scad missing DEFAULT_STAGE_ID = {default_stage!r}")
    for spec in GROWTH_STAGES:
        if spec.stage_id not in params_txt:
            raise RuntimeError(f"orthosis_params.scad missing stage row {spec.stage_id}")

    # Generate and independently verify DXF sheets
    dxf_paths: list[Path] = []
    root_dxf = generate_all_dxf_sheets(dxf_root, stage_id=default_stage)
    if not root_dxf["all_valid"]:
        raise RuntimeError("Root DXF generation failed validation")
    for fname in EXPECTED_DXF_FILES:
        dxf_paths.append(dxf_root / fname)

    if per_stage_dxf:
        for spec in GROWTH_STAGES:
            stage_dxf = generate_all_dxf_sheets(dxf_root / spec.stage_id, stage_id=spec.stage_id)
            if not stage_dxf["all_valid"]:
                raise RuntimeError(f"Per-stage DXF generation failed for {spec.stage_id}")
            for fname in EXPECTED_DXF_FILES:
                dxf_paths.append(dxf_root / spec.stage_id / fname)

    for dpath in dxf_paths:
        if not dpath.exists() or dpath.stat().st_size >= MAX_FILE_BYTES:
            raise RuntimeError(f"Missing or oversized DXF: {dpath}")
        dtxt = dpath.read_text(encoding="ascii")
        _check_no_path_leaks(dtxt, str(dpath))
        drep = validate_dxf_text(dtxt)
        if not (
            drep.is_valid
            and drep.is_ascii
            and drep.even_line_count
            and drep.has_required_sections
            and drep.has_required_layers
            and drep.overlapping_dimension_count == 0
            and drep.overlapping_text_count == 0
            and drep.out_of_bounds_count == 0
            and drep.invalid_geometry_count == 0
            and drep.unclosed_polylines == 0
            and not drep.has_non_finite
            and not drep.has_path_leak
            and drep.has_r5_notice
        ):
            raise RuntimeError(f"DXF integrity check failed for {dpath}: {drep}")

    docs_written: list[str] = []
    if not skip_docs:
        print_guide_path = repo_root / "PRINT_GUIDE.txt"
        readme_path = repo_root / "README.txt"
        pg_txt = _build_print_guide_text(stage_results, loads_by_stage)
        rm_txt = _build_readme_text(stage_results, loads_by_stage)
        _check_no_path_leaks(pg_txt, "PRINT_GUIDE.txt")
        _check_no_path_leaks(rm_txt, "README.txt")
        print_guide_path.write_text(pg_txt, encoding="utf-8")
        readme_path.write_text(rm_txt, encoding="utf-8")

        for doc_path in (print_guide_path, readme_path):
            txt = doc_path.read_text(encoding="utf-8")
            if doc_path.stat().st_size >= MAX_FILE_BYTES:
                raise RuntimeError(f"Oversized doc file: {doc_path}")
            if PRECLINICAL_NOTICE not in txt:
                raise RuntimeError(f"Missing PRECLINICAL_NOTICE in {doc_path.name}")
            for role in OVERSIGHT_ROLES:
                if role not in txt:
                    raise RuntimeError(f"Missing oversight role {role!r} in {doc_path.name}")
            for k, v in SAFETY_FLAGS.items():
                if f"{k}={v}" not in txt:
                    raise RuntimeError(f"Missing safety flag {k}={v} in {doc_path.name}")
            docs_written.append(str(doc_path.relative_to(repo_root)))

    # Repo-wide R5 hygiene audit: zero .md files, zero path leaks in tools/cad/docs
    md_files = [
        str(p.relative_to(repo_root))
        for p in repo_root.rglob("*.md")
        if ".pytest_cache" not in p.parts and ".git" not in p.parts
    ]
    if md_files:
        raise RuntimeError(f"Forbidden .md files found in repo: {md_files}")

    return {
        "safety": build_safety_metadata(hardware_output_emitted=False),
        "default_stage": default_stage,
        "stl_count": stl_count,
        "scad_count": len(EXPECTED_SCAD_FILES),
        "dxf_count": len(dxf_paths),
        "all_watertight": True,
        "all_dxf_valid": True,
        "docs_written": docs_written,
        "md_files_count": len(md_files),
        "stages": stl_reports_summary,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build and verify zoe-gentle-stride 4-stage CAD suite, DXFs, and TXT guides."
    )
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    parser.add_argument("--default-stage", default="stage2_lower_primary")
    parser.add_argument(
        "--per-stage-dxf",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Also generate per-stage DXFs under cad/dxf/<stage_id>/",
    )
    parser.add_argument("--skip-docs", action="store_true", default=False)
    parser.add_argument("--json", action="store_true", default=False)
    args = parser.parse_args(argv)

    summary = build_cad_suite(
        repo_root=args.repo_root.resolve(),
        default_stage=args.default_stage,
        per_stage_dxf=args.per_stage_dxf,
        skip_docs=args.skip_docs,
    )
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(format_text_banner(width=88))
        print(
            f"Built & verified: {summary['stl_count']} STLs, {summary['scad_count']} SCADs, "
            f"{summary['dxf_count']} DXFs, docs={summary['docs_written']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
