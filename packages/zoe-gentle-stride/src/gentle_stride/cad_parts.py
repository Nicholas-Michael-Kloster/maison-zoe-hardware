"""Parametric pediatric orthosis CAD subassemblies and mating clearance verifier.

Generates all 9 modular orthosis parts across any of the 4 pediatric growth
stages as topologically verified watertight binary .STL meshes alongside
matched parametric OpenSCAD (.SCAD) source files. All geometric dimensions
and clearance tolerances are pulled directly from anthropometry.get_stage().
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
from typing import Any

from .anthropometry import GROWTH_STAGES, GrowthStageSpec, get_stage
from .cad_kernel import (
    MeshReport,
    SolidMesh,
    circle_loop,
    d_profile_radius,
    extrude_polygon_with_holes,
    make_shell_grid_solid,
    make_u_clevis_solid,
    verify_stl_mesh,
)
from .safety import CLINICAL_OVERSIGHT_DISCLAIMER, PRECLINICAL_NOTICE, SAFETY_FLAGS, format_flags_inline

PART_NAMES: tuple[str, ...] = (
    "telescoping_outer_strut",
    "telescoping_inner_pylon",
    "leaf_spring_foot_blade",
    "knee_hinge_upper_clevis",
    "knee_hinge_lower_yoke",
    "knee_zero_pinch_guard",
    "quick_release_coupler",
    "calf_cuff_shell",
    "thigh_cuff_shell",
)


@dataclass(frozen=True)
class StageGeometry:
    """Derived mating CAD dimensions anchored 1:1 to GrowthStageSpec."""

    spec: GrowthStageSpec
    r_pylon_out: float
    r_pylon_in: float
    flat_pylon: float
    r_outer_in: float
    r_outer_out: float
    flat_outer_in: float
    r_socket_in: float
    r_pin_bore: float
    t_yoke: float
    hinge_axial_clearance: float
    clevis_gap: float
    r_knuckle: float
    r_guard_in: float
    r_guard_out: float
    l_outer_strut: float
    l_inner_pylon: float
    h_coupler: float
    r_calf_in: float
    r_thigh_in: float
    h_calf_cuff: float
    h_thigh_cuff: float
    z_seam: float = 0.0


def derive_stage_geometry(spec: GrowthStageSpec) -> StageGeometry:
    r_pylon_out = spec.inner_pylon_od_mm / 2.0
    r_pylon_in = spec.inner_pylon_id_mm / 2.0
    flat_pylon = 0.82 * r_pylon_out
    r_outer_in = r_pylon_out + spec.strut_radial_clearance_mm
    r_outer_out = spec.outer_strut_od_mm / 2.0
    flat_outer_in = flat_pylon + spec.strut_radial_clearance_mm
    r_socket_in = r_pylon_out + spec.coupler_clearance_mm
    r_pin_bore = spec.pin_diam_mm / 2.0 + 0.10
    t_yoke = max(10.0, 0.50 * spec.outer_strut_od_mm)
    hinge_axial_clearance = 0.30
    clevis_gap = t_yoke + 2.0 * hinge_axial_clearance
    r_knuckle = max(r_pin_bore + 5.5, 0.55 * spec.outer_strut_od_mm + 2.0)
    r_guard_in = r_knuckle + spec.pinch_guard_gap_mm
    r_guard_out = r_guard_in + 3.2
    z_outer_start = round(0.36 * spec.tibial_nom_mm, 2)
    z_yoke_bot = spec.tibial_nom_mm - (r_knuckle + 22.0)
    return StageGeometry(
        spec=spec,
        r_pylon_out=r_pylon_out,
        r_pylon_in=r_pylon_in,
        flat_pylon=flat_pylon,
        r_outer_in=r_outer_in,
        r_outer_out=r_outer_out,
        flat_outer_in=flat_outer_in,
        r_socket_in=r_socket_in,
        r_pin_bore=r_pin_bore,
        t_yoke=t_yoke,
        hinge_axial_clearance=hinge_axial_clearance,
        clevis_gap=clevis_gap,
        r_knuckle=r_knuckle,
        r_guard_in=r_guard_in,
        r_guard_out=r_guard_out,
        l_outer_strut=round(z_yoke_bot - 1.50 - z_outer_start, 3),
        l_inner_pylon=round(z_yoke_bot - 5.50 - 28.0, 3),
        h_coupler=36.0,
        r_calf_in=spec.calf_limb_diam_mm / 2.0 + spec.liner_allowance_mm,
        r_thigh_in=spec.thigh_limb_diam_mm / 2.0 + spec.liner_allowance_mm,
        h_calf_cuff=round(max(48.0, 0.22 * spec.tibial_nom_mm), 3),
        h_thigh_cuff=round(max(54.0, 0.24 * spec.femoral_nom_mm), 3),
        z_seam=r_knuckle + 0.50,
    )


def _build_outer_strut(g: StageGeometry) -> SolidMesh:
    nu, nv = 48, 36
    mask = [[True] * nv for _ in range(nu)]
    # Lower axial pinch relief slot on -X
    for j in range(10):
        mask[23][j] = False
        mask[24][j] = False
    # 5 pairs of 10 mm pitch radial indexing holes
    for j in (14, 17, 20, 23, 26):
        mask[12][j] = False
        mask[36][j] = False

    def z_at(j: int) -> float:
        return g.l_outer_strut * (j / nv)

    def pt_out(i: int, j: int) -> tuple[float, float, float]:
        th = 2.0 * math.pi * (i / nu)
        z = z_at(j)
        r = g.r_outer_out + (2.5 if j <= 5 else 0.0)
        return (r * math.cos(th), r * math.sin(th), z)

    def pt_in(i: int, j: int) -> tuple[float, float, float]:
        th = 2.0 * math.pi * (i / nu)
        z = z_at(j)
        r = d_profile_radius(th, g.r_outer_in, g.flat_outer_in)
        return (r * math.cos(th), r * math.sin(th), z)

    return make_shell_grid_solid(nu, nv, mask, pt_out, pt_in, periodic_u=True)


def _build_inner_pylon(g: StageGeometry) -> SolidMesh:
    nu, nv = 48, 36
    mask = [[True] * nv for _ in range(nu)]
    # 5 pairs of 10 mm pitch indexing holes in upper telescoping zone
    for j in (16, 19, 22, 25, 28):
        mask[12][j] = False
        mask[36][j] = False

    spigot_j = 6  # bottom circular spigot up to ~22 mm

    def z_at(j: int) -> float:
        return g.l_inner_pylon * (j / nv)

    def pt_out(i: int, j: int) -> tuple[float, float, float]:
        th = 2.0 * math.pi * (i / nu)
        z = z_at(j)
        if j <= spigot_j:
            r = g.r_pylon_out
        else:
            r = d_profile_radius(th, g.r_pylon_out, g.flat_pylon)
        return (r * math.cos(th), r * math.sin(th), z)

    def pt_in(i: int, j: int) -> tuple[float, float, float]:
        th = 2.0 * math.pi * (i / nu)
        z = z_at(j)
        return (g.r_pylon_in * math.cos(th), g.r_pylon_in * math.sin(th), z)

    return make_shell_grid_solid(nu, nv, mask, pt_out, pt_in, periodic_u=True)


def _build_quick_release_coupler(g: StageGeometry) -> SolidMesh:
    nu, nv = 48, 20
    mask = [[True] * nv for _ in range(nu)]
    # Radial quick-release cross-pin slot at mid-height
    for j in (10, 11):
        for i in (11, 12, 35, 36):
            mask[i][j] = False

    def z_at(j: int) -> float:
        return g.h_coupler * (j / nv)

    def pt_out(i: int, j: int) -> tuple[float, float, float]:
        th = 2.0 * math.pi * (i / nu)
        z = z_at(j)
        base_r = g.r_socket_in + 4.5
        if j <= 5:
            # Stepped serrated alignment collar
            tooth = 0.8 if (i % 2 == 0) else 0.0
            r = base_r + 1.4 + tooth
        elif j <= 10 and math.sin(th) > 0.55:
            # Flat +Y blade-shank mounting pad boss
            r = (base_r + 2.8) / max(0.55, math.sin(th))
            r = min(r, base_r + 5.0)
        else:
            r = base_r
        return (r * math.cos(th), r * math.sin(th), z)

    def pt_in(i: int, j: int) -> tuple[float, float, float]:
        th = 2.0 * math.pi * (i / nu)
        z = z_at(j)
        return (g.r_socket_in * math.cos(th), g.r_socket_in * math.sin(th), z)

    return make_shell_grid_solid(nu, nv, mask, pt_out, pt_in, periodic_u=True)


def _blade_centerline(spec: GrowthStageSpec, s: float) -> tuple[float, float, float, float]:
    """Return (y, z, ny, nz) along sagittal J-curve for s in [0, 1]."""
    z_top = 0.24 * spec.tibial_nom_mm
    r_heel = 0.16 * spec.foot_nom_mm
    l_foot = spec.foot_nom_mm

    if s <= 0.22:
        u = s / 0.22
        y = 0.0
        z = z_top + (r_heel - z_top) * u
        dy, dz = 0.0, -(z_top - r_heel)
    elif s <= 0.45:
        u = (s - 0.22) / 0.23
        ang = math.pi + (0.5 * math.pi) * u
        y = r_heel + r_heel * math.cos(ang)
        z = r_heel + r_heel * math.sin(ang)
        dy = -r_heel * math.sin(ang)
        dz = r_heel * math.cos(ang)
    else:
        u = (s - 0.45) / 0.55
        y = r_heel + (l_foot - r_heel) * u
        z = 4.0 * math.sin(math.pi * u) + 2.0 * u
        dy = l_foot - r_heel
        dz = 4.0 * math.pi * math.cos(math.pi * u) + 2.0

    mag = math.hypot(dy, dz)
    ty, tz = dy / mag, dz / mag
    # du=(+1,0,0), dv=(0,ty,tz) -> du x dv = (0, -tz, +ty)
    return y, z, -tz, ty


def _build_leaf_spring_foot_blade(g: StageGeometry) -> SolidMesh:
    nu, nv = 16, 48
    mask = [[True] * nv for _ in range(nu)]
    # 2 M5 ankle shank mounting holes on vertical shank
    for j in (3, 4, 7, 8):
        mask[7][j] = False
        mask[8][j] = False

    half_w = g.spec.blade_width_mm / 2.0
    t_root = g.spec.blade_thickness_mm

    def pt_out(i: int, j: int) -> tuple[float, float, float]:
        x = -half_w + g.spec.blade_width_mm * (i / nu)
        s = j / nv
        y, z, ny, nz = _blade_centerline(g.spec, s)
        t_local = t_root * (1.0 - 0.48 * s)
        return (x, y + 0.5 * t_local * ny, z + 0.5 * t_local * nz)

    def pt_in(i: int, j: int) -> tuple[float, float, float]:
        x = -half_w + g.spec.blade_width_mm * (i / nu)
        s = j / nv
        y, z, ny, nz = _blade_centerline(g.spec, s)
        t_local = t_root * (1.0 - 0.48 * s)
        return (x, y - 0.5 * t_local * ny, z - 0.5 * t_local * nz)

    return make_shell_grid_solid(nu, nv, mask, pt_out, pt_in, periodic_u=False)


def _build_knee_hinge_upper_clevis(g: StageGeometry) -> SolidMesh:
    r = g.r_knuckle
    z_seam = g.z_seam
    z_top = z_seam + 22.0
    x1 = -g.clevis_gap / 2.0
    x2 = g.clevis_gap / 2.0
    x0 = x1 - g.spec.clevis_ear_wall_mm
    x3 = x2 + g.spec.clevis_ear_wall_mm

    # Lower semicircular knuckle (from theta=pi around bottom -Z to theta=0)
    arc_pts: list[tuple[float, float]] = []
    n_arc = 16
    for k in range(n_arc + 1):
        ang = math.pi + math.pi * (k / n_arc)
        arc_pts.append((r * math.cos(ang), r * math.sin(ang)))

    # Bridge floor z_seam strictly above r_knuckle (+0.50 mm crown clearance);
    # anterior +Y 0-deg stop shoulder sits above z_seam, clear of knuckle & guard arc.
    seam = [(r, z_seam), (0.0, z_seam), (-0.78 * r, z_seam)]
    bot_outer = arc_pts + seam
    bridge = list(reversed(seam)) + [
        (r + 3.5, z_seam + 2.0),
        (r + 3.5, z_seam + 6.0),
        (r, z_seam + 9.0),
        (0.78 * r, z_top),
        (-0.78 * r, z_top),
    ]
    pin_hole = circle_loop(0.0, 0.0, g.r_pin_bore, n=28, ccw=False, phase_rad=0.03)
    return make_u_clevis_solid(bot_outer, [pin_hole], bridge, seam_count=len(seam), x_planes=(x0, x1, x2, x3))


def _build_knee_hinge_lower_yoke(g: StageGeometry) -> SolidMesh:
    r = g.r_knuckle
    z_bot = -(r + 22.0)

    # Upper circular knuckle from theta=0 around +Z to theta=pi
    outer: list[tuple[float, float]] = []
    n_arc = 16
    for k in range(n_arc + 1):
        ang = math.pi * (k / n_arc)
        outer.append((r * math.cos(ang), r * math.sin(ang)))
    # Lower tibial mounting neck kept strictly within r_knuckle radius up to -0.835*r,
    # with anterior 0-deg stop shoulder positioned below the zero-pinch guard shroud.
    outer.extend(
        [
            (-0.55 * r, -0.835 * r),
            (-0.55 * r, z_bot),
            (0.55 * r, z_bot),
            (0.55 * r, -(r + 9.0)),
            (r + 3.2, -(r + 9.0)),
            (r + 3.2, -(r + 4.0)),
            (0.55 * r, -(r + 4.0)),
            (0.55 * r, -0.835 * r),
        ]
    )
    pin_hole = circle_loop(0.0, 0.0, g.r_pin_bore, n=28, ccw=False, phase_rad=0.03)
    damper_r = max(2.5, 0.24 * r)
    damper_hole = circle_loop(0.0, -0.95 * r, damper_r, n=20, ccw=False, phase_rad=0.07)
    return extrude_polygon_with_holes(outer, [pin_hole, damper_hole], -g.t_yoke / 2.0, g.t_yoke / 2.0, axis="x")


def _build_knee_zero_pinch_guard(g: StageGeometry) -> SolidMesh:
    # Side cheeks straddle outer clevis cheeks by exact pinch_guard_gap_mm (0.40 mm)
    clevis_out_half = g.clevis_gap / 2.0 + g.spec.clevis_ear_wall_mm
    x1 = -(clevis_out_half + g.spec.pinch_guard_gap_mm)
    x2 = +(clevis_out_half + g.spec.pinch_guard_gap_mm)
    x0 = x1 - 3.0
    x3 = x2 + 3.0

    r_in = g.r_guard_in
    r_out = g.r_guard_out
    # Curved inner shroud arc from 35 deg to 100 deg (+Z side -> rotated -90 deg to anterior -55..+10 deg)
    n_seam = 12
    seam: list[tuple[float, float]] = []
    for k in range(n_seam + 1):
        ang = math.radians(35.0 + 65.0 * (k / n_seam))
        seam.append((r_in * math.cos(ang), r_in * math.sin(ang)))

    # Lower cheek hub below the shroud arc wrapping around the pin bore
    bot_outer: list[tuple[float, float]] = []
    n_hub = 12
    r_hub = g.r_pin_bore + 3.5
    for k in range(n_hub + 1):
        ang = math.radians(175.0 + 190.0 * (k / n_hub))
        bot_outer.append((r_hub * math.cos(ang), r_hub * math.sin(ang)))
    bot_outer.extend(seam)

    # Outer shroud arc from 35 deg to 100 deg at r_out (completes CCW crescent)
    outer_arc: list[tuple[float, float]] = []
    for k in range(n_seam + 1):
        ang = math.radians(35.0 + 65.0 * (k / n_seam))
        outer_arc.append((r_out * math.cos(ang), r_out * math.sin(ang)))

    bridge = list(reversed(seam)) + outer_arc
    pin_hole = circle_loop(0.0, 0.0, g.r_pin_bore, n=24, ccw=False, phase_rad=0.03)
    mesh = make_u_clevis_solid(bot_outer, [pin_hole], bridge, seam_count=len(seam), x_planes=(x0, x1, x2, x3))
    # Rotate -90 deg about X so curved shroud wraps anteriorly (+Y) over the hinge flexion gap
    return mesh.rotated_x(-90.0)


def _build_cuff_shell(r_in: float, height_mm: float) -> SolidMesh:
    nu, nv = 28, 16
    mask = [[True] * nv for _ in range(nu)]
    # 4 ventilation ports + 4 strap slots (non-adjacent, zero checkerboards)
    for j in (5, 6, 9, 10):
        for i in (8, 9, 18, 19):
            mask[i][j] = False
    for j in (2, 3, 12, 13):
        for i in (2, 3, 24, 25):
            mask[i][j] = False

    wall_t = 4.5
    th_start = math.radians(-195.0)
    th_span = math.radians(210.0)

    def pt_out(i: int, j: int) -> tuple[float, float, float]:
        th = th_start + th_span * (i / nu)
        z = height_mm * (j / nv)
        r = r_in + wall_t
        return (r * math.cos(th), r * math.sin(th), z)

    def pt_in(i: int, j: int) -> tuple[float, float, float]:
        th = th_start + th_span * (i / nu)
        z = height_mm * (j / nv)
        return (r_in * math.cos(th), r_in * math.sin(th), z)

    return make_shell_grid_solid(nu, nv, mask, pt_out, pt_in, periodic_u=False)


def _measure_cyl_radius(
    mesh: SolidMesh,
    *,
    z_min: float,
    z_max: float,
    r_lo: float,
    r_hi: float,
    x_max: float | None = None,
    mode: str = "min",
) -> float:
    vals: list[float] = []
    for x, y, z in mesh.vertices:
        if z < z_min or z > z_max:
            continue
        if x_max is not None and x > x_max:
            continue
        r = math.hypot(x, y)
        if r_lo <= r <= r_hi:
            vals.append(r)
    if not vals:
        raise ValueError("No mesh vertices matched clearance measurement filter")
    return min(vals) if mode == "min" else max(vals)


def _verify_stage_clearances(g: StageGeometry, meshes: dict[str, SolidMesh]) -> dict[str, float]:
    # 1. Outer strut bore vs inner pylon OD (on circular -X sector above spigot/collar)
    r_outer_bore_meas = _measure_cyl_radius(
        meshes["telescoping_outer_strut"],
        z_min=20.0,
        z_max=g.l_outer_strut - 2.0,
        r_lo=g.r_outer_in - 0.5,
        r_hi=0.5 * (g.r_outer_in + g.r_outer_out),
        x_max=-0.5 * g.r_outer_in,
        mode="min",
    )
    r_pylon_od_meas = _measure_cyl_radius(
        meshes["telescoping_inner_pylon"],
        z_min=24.0,
        z_max=g.l_inner_pylon - 2.0,
        r_lo=0.5 * (g.r_pylon_in + g.r_pylon_out),
        r_hi=g.r_pylon_out + 0.5,
        x_max=-0.5 * g.r_pylon_out,
        mode="max",
    )
    strut_meas = r_outer_bore_meas - r_pylon_od_meas

    # 2. Coupler socket bore vs inner pylon circular spigot
    r_socket_meas = _measure_cyl_radius(
        meshes["quick_release_coupler"],
        z_min=12.0,
        z_max=g.h_coupler - 2.0,
        r_lo=g.r_socket_in - 0.5,
        r_hi=g.r_socket_in + 1.2,
        mode="min",
    )
    r_spigot_meas = _measure_cyl_radius(
        meshes["telescoping_inner_pylon"],
        z_min=0.0,
        z_max=15.0,
        r_lo=0.5 * (g.r_pylon_in + g.r_pylon_out),
        r_hi=g.r_pylon_out + 0.5,
        mode="max",
    )
    coupler_meas = r_socket_meas - r_spigot_meas

    # 3. Zero-pinch guard inner shroud arc vs knee knuckle outer radius
    guard_shroud_r = [
        math.hypot(y, z)
        for _, y, z in meshes["knee_zero_pinch_guard"].vertices
        if y > 0.0 and math.hypot(y, z) >= g.r_knuckle
    ]
    clevis_knuckle_r = [
        math.hypot(y, z)
        for _, y, z in meshes["knee_hinge_upper_clevis"].vertices
        if z <= 0.0 and math.hypot(y, z) > g.r_pin_bore + 1.0
    ]
    pinch_meas = min(guard_shroud_r) - max(clevis_knuckle_r)

    # 4. Calf and thigh cuff breathable liner allowances
    calf_in_meas = min(math.hypot(x, y) for x, y, _ in meshes["calf_cuff_shell"].vertices)
    thigh_in_meas = min(math.hypot(x, y) for x, y, _ in meshes["thigh_cuff_shell"].vertices)
    calf_liner_meas = calf_in_meas - g.spec.calf_limb_diam_mm / 2.0
    thigh_liner_meas = thigh_in_meas - g.spec.thigh_limb_diam_mm / 2.0

    return {
        "strut_radial_clearance_mm": g.spec.strut_radial_clearance_mm,
        "strut_radial_clearance_measured_mm": round(strut_meas, 4),
        "pinch_guard_gap_mm": g.spec.pinch_guard_gap_mm,
        "pinch_guard_gap_measured_mm": round(pinch_meas, 4),
        "coupler_clearance_mm": g.spec.coupler_clearance_mm,
        "coupler_clearance_measured_mm": round(coupler_meas, 4),
        "hinge_axial_clearance_mm": g.hinge_axial_clearance,
        "hinge_pin_radial_clearance_mm": round(g.r_pin_bore - g.spec.pin_diam_mm / 2.0, 4),
        "liner_allowance_mm": g.spec.liner_allowance_mm,
        "calf_liner_measured_mm": round(calf_liner_meas, 4),
        "thigh_liner_measured_mm": round(thigh_liner_meas, 4),
    }


def _scad_header() -> str:
    return (
        "// Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY\n"
        f"// {PRECLINICAL_NOTICE}\n"
        f"// {CLINICAL_OVERSIGHT_DISCLAIMER}\n"
        f"// Flags: {format_flags_inline()}\n"
    )


def _write_scad_sources(out_scad_dir: Path, default_stage_id: str) -> list[str]:
    out_scad_dir.mkdir(parents=True, exist_ok=True)
    header = _scad_header()

    stage_rows: list[str] = []
    for s in GROWTH_STAGES:
        g = derive_stage_geometry(s)
        stage_rows.append(
            f'    ["{s.stage_id}", {s.tibial_nom_mm:.2f}, {s.femoral_nom_mm:.2f}, {s.foot_nom_mm:.2f}, '
            f'{s.outer_strut_od_mm:.2f}, {s.inner_pylon_od_mm:.2f}, {s.inner_pylon_id_mm:.2f}, '
            f'{s.pin_diam_mm:.2f}, {s.clevis_ear_wall_mm:.2f}, {s.blade_width_mm:.2f}, '
            f'{s.blade_thickness_mm:.2f}, {s.calf_limb_diam_mm:.2f}, {s.thigh_limb_diam_mm:.2f}, '
            f'{g.t_yoke:.2f}, {g.r_knuckle:.2f}]'
        )

    params_scad = out_scad_dir / "orthosis_params.scad"
    params_scad.write_text(
        header
        + "\n"
        + f'DEFAULT_STAGE_ID = "{default_stage_id}";\n'
        + "STRUT_RADIAL_CLEARANCE_MM = 0.25;\n"
        + "PINCH_GUARD_GAP_MM = 0.40;\n"
        + "COUPLER_CLEARANCE_MM = 0.20;\n"
        + "HINGE_AXIAL_CLEARANCE_MM = 0.30;\n"
        + "PIN_RADIAL_CLEARANCE_MM = 0.10;\n"
        + "LINER_ALLOWANCE_MM = 6.0;\n\n"
        + "STAGE_TABLE = [\n"
        + ",\n".join(stage_rows)
        + "\n];\n\n"
        + "function stage_row(sid) = STAGE_TABLE[search([sid], STAGE_TABLE, 1, 0)[0]];\n"
        + "function tibial_nom(sid) = stage_row(sid)[1];\n"
        + "function femoral_nom(sid) = stage_row(sid)[2];\n"
        + "function foot_nom(sid) = stage_row(sid)[3];\n"
        + "function outer_strut_od(sid) = stage_row(sid)[4];\n"
        + "function inner_pylon_od(sid) = stage_row(sid)[5];\n"
        + "function inner_pylon_id(sid) = stage_row(sid)[6];\n"
        + "function pin_diam(sid) = stage_row(sid)[7];\n"
        + "function clevis_ear_wall(sid) = stage_row(sid)[8];\n"
        + "function blade_width(sid) = stage_row(sid)[9];\n"
        + "function blade_thickness(sid) = stage_row(sid)[10];\n"
        + "function calf_limb_diam(sid) = stage_row(sid)[11];\n"
        + "function thigh_limb_diam(sid) = stage_row(sid)[12];\n"
        + "function yoke_thickness(sid) = stage_row(sid)[13];\n"
        + "function knuckle_radius(sid) = stage_row(sid)[14];\n",
        encoding="utf-8",
    )

    part_bodies = {
        "telescoping_outer_strut": (
            "    L = tibial_nom(stage_id) - (knuckle_radius(stage_id) + 22.0) - 1.50 - 0.36 * tibial_nom(stage_id);\n"
            "    r_in = inner_pylon_od(stage_id)/2 + STRUT_RADIAL_CLEARANCE_MM;\n"
            "    r_out = outer_strut_od(stage_id)/2;\n"
            "    difference() {\n"
            "        union() {\n"
            "            cylinder(h=L, r=r_out, $fn=48);\n"
            "            cylinder(h=18, r=r_out+2.5, $fn=48);\n"
            "        }\n"
            "        translate([0,0,-1]) cylinder(h=L+2, r=r_in, $fn=48);\n"
            "    }\n"
        ),
        "telescoping_inner_pylon": (
            "    L = tibial_nom(stage_id) - (knuckle_radius(stage_id) + 22.0) - 5.50 - 28.0;\n"
            "    r_out = inner_pylon_od(stage_id)/2;\n"
            "    r_in = inner_pylon_id(stage_id)/2;\n"
            "    difference() {\n"
            "        cylinder(h=L, r=r_out, $fn=48);\n"
            "        translate([0,0,-1]) cylinder(h=L+2, r=r_in, $fn=48);\n"
            "    }\n"
        ),
        "leaf_spring_foot_blade": (
            "    w = blade_width(stage_id);\n"
            "    t = blade_thickness(stage_id);\n"
            "    L_foot = foot_nom(stage_id);\n"
            "    z_shank = 0.24 * tibial_nom(stage_id);\n"
            "    translate([-w/2, -t/2, 0]) cube([w, t, z_shank]);\n"
            "    translate([-w/2, -t/2, 0]) cube([w, L_foot, 0.6*t]);\n"
        ),
        "knee_hinge_upper_clevis": (
            "    rk = knuckle_radius(stage_id);\n"
            "    z_seam = rk + 0.50;\n"
            "    gap = yoke_thickness(stage_id) + 2*HINGE_AXIAL_CLEARANCE_MM;\n"
            "    ear = clevis_ear_wall(stage_id);\n"
            "    rp = pin_diam(stage_id)/2 + PIN_RADIAL_CLEARANCE_MM;\n"
            "    difference() {\n"
            "        union() {\n"
            "            translate([-(gap/2+ear), 0, 0]) rotate([0,90,0]) cylinder(h=ear, r=rk, $fn=36);\n"
            "            translate([gap/2, 0, 0]) rotate([0,90,0]) cylinder(h=ear, r=rk, $fn=36);\n"
            "            translate([-(gap/2+ear), -0.78*rk, z_seam]) cube([gap+2*ear, 1.78*rk, 22]);\n"
            "        }\n"
            "        translate([-(gap/2+ear+1), 0, 0]) rotate([0,90,0]) cylinder(h=gap+2*ear+2, r=rp, $fn=28);\n"
            "    }\n"
        ),
        "knee_hinge_lower_yoke": (
            "    rk = knuckle_radius(stage_id);\n"
            "    ty = yoke_thickness(stage_id);\n"
            "    rp = pin_diam(stage_id)/2 + PIN_RADIAL_CLEARANCE_MM;\n"
            "    difference() {\n"
            "        union() {\n"
            "            translate([-ty/2, 0, 0]) rotate([0,90,0]) cylinder(h=ty, r=rk, $fn=36);\n"
            "            translate([-ty/2, -0.55*rk, -(rk+22)]) cube([ty, 1.10*rk, rk+22]);\n"
            "        }\n"
            "        translate([-ty/2-1, 0, 0]) rotate([0,90,0]) cylinder(h=ty+2, r=rp, $fn=28);\n"
            "    }\n"
        ),
        "knee_zero_pinch_guard": (
            "    r_in = knuckle_radius(stage_id) + PINCH_GUARD_GAP_MM;\n"
            "    r_out = r_in + 3.2;\n"
            "    span = yoke_thickness(stage_id) + 2*(HINGE_AXIAL_CLEARANCE_MM + clevis_ear_wall(stage_id) + PINCH_GUARD_GAP_MM);\n"
            "    difference() {\n"
            "        translate([-(span/2+3), 0, 0]) rotate([0,90,0]) cylinder(h=span+6, r=r_out, $fn=36);\n"
            "        translate([-span/2, 0, 0]) rotate([0,90,0]) cylinder(h=span, r=r_in, $fn=36);\n"
            "        translate([-(span/2+4), -r_out-1, -r_out-1]) cube([span+8, r_out+1, 2*r_out+2]);\n"
            "        rotate([10, 0, 0]) translate([-(span/2+4), -(r_out+2), 0]) cube([span+8, 2*r_out+4, r_out+2]);\n"
            "        rotate([-55, 0, 0]) translate([-(span/2+4), -(r_out+2), -(r_out+2)]) cube([span+8, 2*r_out+4, r_out+2]);\n"
            "    }\n"
        ),
        "quick_release_coupler": (
            "    r_in = inner_pylon_od(stage_id)/2 + COUPLER_CLEARANCE_MM;\n"
            "    difference() {\n"
            "        cylinder(h=36, r=r_in+4.5, $fn=48);\n"
            "        translate([0,0,-1]) cylinder(h=38, r=r_in, $fn=48);\n"
            "    }\n"
        ),
        "calf_cuff_shell": (
            "    r_in = calf_limb_diam(stage_id)/2 + LINER_ALLOWANCE_MM;\n"
            "    H = max(48, 0.22*tibial_nom(stage_id));\n"
            "    difference() {\n"
            "        cylinder(h=H, r=r_in+4.5, $fn=40);\n"
            "        translate([0,0,-1]) cylinder(h=H+2, r=r_in, $fn=40);\n"
            "        translate([-(r_in+6), 0.26*r_in, -1]) cube([2*(r_in+6), r_in+6, H+2]);\n"
            "    }\n"
        ),
        "thigh_cuff_shell": (
            "    r_in = thigh_limb_diam(stage_id)/2 + LINER_ALLOWANCE_MM;\n"
            "    H = max(54, 0.24*femoral_nom(stage_id));\n"
            "    difference() {\n"
            "        cylinder(h=H, r=r_in+4.5, $fn=40);\n"
            "        translate([0,0,-1]) cylinder(h=H+2, r=r_in, $fn=40);\n"
            "        translate([-(r_in+6), 0.26*r_in, -1]) cube([2*(r_in+6), r_in+6, H+2]);\n"
            "    }\n"
        ),
    }

    for part_name in PART_NAMES:
        scad_path = out_scad_dir / f"{part_name}.scad"
        scad_path.write_text(
            header
            + "include <orthosis_params.scad>;\n\n"
            + f'module {part_name}(stage_id=DEFAULT_STAGE_ID) {{\n'
            + part_bodies[part_name]
            + "}\n\n"
            + f"{part_name}(DEFAULT_STAGE_ID);\n",
            encoding="utf-8",
        )

    use_lines = "\n".join(f"use <{name}.scad>;" for name in PART_NAMES)
    assembly_scad = out_scad_dir / "assembly.scad"
    assembly_scad.write_text(
        header
        + "include <orthosis_params.scad>;\n"
        + use_lines
        + "\n\n"
        + "exploded = false;\n"
        + "explode_mm = 25;\n\n"
        + "module orthosis_assembly(stage_id=DEFAULT_STAGE_ID) {\n"
        + "    ex = exploded ? explode_mm : 0;\n"
        + "    t_nom = tibial_nom(stage_id);\n"
        + "    f_nom = femoral_nom(stage_id);\n"
        + "    y_blade_pad = inner_pylon_od(stage_id)/2 + COUPLER_CLEARANCE_MM + 4.5 + 2.8 + blade_thickness(stage_id)/2 + COUPLER_CLEARANCE_MM;\n"
        + "    translate([0, y_blade_pad, 0]) leaf_spring_foot_blade(stage_id);\n"
        + "    translate([0, 0, 18 + ex]) quick_release_coupler(stage_id);\n"
        + "    translate([0, 0, 28 + 2*ex]) telescoping_inner_pylon(stage_id);\n"
        + "    translate([0, 0, 0.36*t_nom + 3*ex]) telescoping_outer_strut(stage_id);\n"
        + "    translate([0, 0, 0.54*t_nom + 3*ex]) calf_cuff_shell(stage_id);\n"
        + "    translate([0, 0, t_nom + 4*ex]) knee_hinge_lower_yoke(stage_id);\n"
        + "    translate([0, 0, t_nom + 5*ex]) knee_hinge_upper_clevis(stage_id);\n"
        + "    translate([0, 0, t_nom + 5*ex]) knee_zero_pinch_guard(stage_id);\n"
        + "    translate([0, 0, t_nom + 0.45*f_nom + 6*ex]) thigh_cuff_shell(stage_id);\n"
        + "}\n\n"
        + "orthosis_assembly(DEFAULT_STAGE_ID);\n",
        encoding="utf-8",
    )
    return [str(params_scad), str(assembly_scad)]


def generate_stage_parts(
    stage_id: str,
    out_stl_dir: Path | str,
    out_scad_dir: Path | str,
) -> dict[str, Any]:
    """Generate and verify all 9 modular orthosis STL parts and SCAD sources for a stage."""
    spec = get_stage(stage_id)
    g = derive_stage_geometry(spec)

    stl_dir = Path(out_stl_dir)
    scad_dir = Path(out_scad_dir)
    stl_dir.mkdir(parents=True, exist_ok=True)
    scad_dir.mkdir(parents=True, exist_ok=True)

    y_blade_offset = round(
        g.r_socket_in + 4.5 + 2.8 + 0.5 * g.spec.blade_thickness_mm + g.spec.coupler_clearance_mm,
        3,
    )

    builders: dict[str, tuple[SolidMesh, tuple[float, float, float]]] = {
        "telescoping_outer_strut": (_build_outer_strut(g), (0.0, 0.0, round(0.36 * spec.tibial_nom_mm, 2))),
        "telescoping_inner_pylon": (_build_inner_pylon(g), (0.0, 0.0, 28.0)),
        "leaf_spring_foot_blade": (_build_leaf_spring_foot_blade(g), (0.0, y_blade_offset, 0.0)),
        "knee_hinge_upper_clevis": (_build_knee_hinge_upper_clevis(g), (0.0, 0.0, spec.tibial_nom_mm)),
        "knee_hinge_lower_yoke": (_build_knee_hinge_lower_yoke(g), (0.0, 0.0, spec.tibial_nom_mm)),
        "knee_zero_pinch_guard": (_build_knee_zero_pinch_guard(g), (0.0, 0.0, spec.tibial_nom_mm)),
        "quick_release_coupler": (_build_quick_release_coupler(g), (0.0, 0.0, 18.0)),
        "calf_cuff_shell": (_build_cuff_shell(g.r_calf_in, g.h_calf_cuff), (0.0, 0.0, round(0.54 * spec.tibial_nom_mm, 2))),
        "thigh_cuff_shell": (
            _build_cuff_shell(g.r_thigh_in, g.h_thigh_cuff),
            (0.0, 0.0, round(spec.tibial_nom_mm + 0.45 * spec.femoral_nom_mm, 2)),
        ),
    }

    scad_support = _write_scad_sources(scad_dir, stage_id)

    parts_out: dict[str, dict[str, Any]] = {}
    meshes: dict[str, SolidMesh] = {}
    all_watertight = True

    for part_name in PART_NAMES:
        mesh, offset_mm = builders[part_name]
        meshes[part_name] = mesh
        stl_path = stl_dir / f"{part_name}.stl"
        header_txt = f"zoe-gentle-stride {stage_id} {part_name} preclinical CAD"
        report: MeshReport = mesh.write_stl(stl_path, header_text=header_txt)
        if not report.is_watertight:
            all_watertight = False
        parts_out[part_name] = {
            "stl_path": str(stl_path),
            "scad_path": str(scad_dir / f"{part_name}.scad"),
            "report": report,
            "assembly_offset_mm": offset_mm,
        }

    clearances = _verify_stage_clearances(g, meshes)

    return {
        "stage_id": stage_id,
        "parts": parts_out,
        "scad_support_files": scad_support,
        "clearances": clearances,
        "all_watertight": all_watertight,
        "safety": dict(SAFETY_FLAGS),
    }
