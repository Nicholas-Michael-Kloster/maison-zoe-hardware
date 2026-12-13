"""Pediatric growth anthropometry, FDM tolerance stack-ups, and structural loads.

Provides 4 overlapping pediatric growth stages (2-12+ years, 12-45 kg),
continuous age interpolation, and deterministic static/dynamic structural
safety-factor calculations synchronized 1:1 with CAD part geometry.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

G_ACCEL: float = 9.80665
GAIT_LOAD_FACTOR: float = 1.8

# Material allowables (preclinical engineering prototype reference)
# 6061-T6 aluminum telescoping tubes & knee-stop shoulder
E_STRUT_PA: float = 68.9e9
SY_STRUT_PA: float = 276.0e6
TAU_Y_STOP_PA: float = 0.577 * 276.0e6

# 304 stainless steel clevis / indexing dowel pins
TAU_Y_PIN_PA: float = 0.577 * 290.0e6

# PETG-CF FDM clevis ear bearing allowable
SY_BEARING_FDM_PA: float = 65.0e6

# Carbon/PETG composite compliant leaf-spring foot blade
E_BLADE_PA: float = 36.0e9
SFLEX_BLADE_PA: float = 480.0e6

# Canonical FDM tolerance stack-ups (mm)
STRUT_RADIAL_CLEARANCE_MM: float = 0.25
STRUT_RADIAL_TOL_MM: float = 0.10  # bilateral +/-0.10 mm on inner/outer pair -> +/-0.20 stack
PINCH_GUARD_GAP_MM: float = 0.40
PINCH_GUARD_TOL_MM: float = 0.15  # bilateral +/-0.15 mm on knuckle/guard pair -> +/-0.30 stack
COUPLER_CLEARANCE_MM: float = 0.20
COUPLER_TOL_MM: float = 0.08  # bilateral +/-0.08 mm on spigot/socket pair -> +/-0.16 stack
LINER_ALLOWANCE_MM: float = 6.0


@dataclass(frozen=True)
class GrowthStageSpec:
    """Parametric anthropometry and structural CAD geometry for a growth stage."""

    stage_id: str
    label: str
    age_min_yr: float
    age_max_yr: float
    rep_age_yr: float
    mass_min_kg: float
    mass_max_kg: float
    design_mass_kg: float
    tibial_nom_mm: float
    tibial_min_mm: float
    tibial_max_mm: float
    femoral_nom_mm: float
    femoral_min_mm: float
    femoral_max_mm: float
    foot_nom_mm: float
    foot_min_mm: float
    foot_max_mm: float
    calf_limb_diam_mm: float
    thigh_limb_diam_mm: float
    cuff_calf_inner_diam_mm: float
    cuff_thigh_inner_diam_mm: float
    nominal_cadence_hz: float
    outer_strut_od_mm: float
    inner_pylon_od_mm: float
    inner_pylon_id_mm: float
    pin_diam_mm: float
    clevis_ear_wall_mm: float
    blade_width_mm: float
    blade_thickness_mm: float
    knee_stop_arm_mm: float
    knee_stop_area_mm2: float
    strut_radial_clearance_mm: float = STRUT_RADIAL_CLEARANCE_MM
    pinch_guard_gap_mm: float = PINCH_GUARD_GAP_MM
    coupler_clearance_mm: float = COUPLER_CLEARANCE_MM
    liner_allowance_mm: float = LINER_ALLOWANCE_MM


GROWTH_STAGES: tuple[GrowthStageSpec, ...] = (
    GrowthStageSpec(
        stage_id="stage1_early_childhood",
        label="Stage 1: Early Childhood (2-4 yrs, 12-16 kg)",
        age_min_yr=2.0,
        age_max_yr=4.0,
        rep_age_yr=3.0,
        mass_min_kg=12.0,
        mass_max_kg=16.0,
        design_mass_kg=16.0,
        tibial_nom_mm=210.0,
        tibial_min_mm=185.0,
        tibial_max_mm=235.0,
        femoral_nom_mm=185.0,
        femoral_min_mm=160.0,
        femoral_max_mm=210.0,
        foot_nom_mm=150.0,
        foot_min_mm=135.0,
        foot_max_mm=165.0,
        calf_limb_diam_mm=50.0,
        thigh_limb_diam_mm=62.0,
        cuff_calf_inner_diam_mm=62.0,
        cuff_thigh_inner_diam_mm=74.0,
        nominal_cadence_hz=1.10,
        outer_strut_od_mm=22.0,
        inner_pylon_od_mm=15.5,
        inner_pylon_id_mm=10.5,
        pin_diam_mm=5.0,
        clevis_ear_wall_mm=5.0,
        blade_width_mm=38.0,
        blade_thickness_mm=7.5,
        knee_stop_arm_mm=18.0,
        knee_stop_area_mm2=48.0,
    ),
    GrowthStageSpec(
        stage_id="stage2_lower_primary",
        label="Stage 2: Lower Primary (4-7 yrs, 17-25 kg)",
        age_min_yr=4.0,
        age_max_yr=7.0,
        rep_age_yr=5.5,
        mass_min_kg=17.0,
        mass_max_kg=25.0,
        design_mass_kg=25.0,
        tibial_nom_mm=265.0,
        tibial_min_mm=230.0,
        tibial_max_mm=300.0,
        femoral_nom_mm=230.0,
        femoral_min_mm=200.0,
        femoral_max_mm=260.0,
        foot_nom_mm=185.0,
        foot_min_mm=165.0,
        foot_max_mm=205.0,
        calf_limb_diam_mm=60.0,
        thigh_limb_diam_mm=74.0,
        cuff_calf_inner_diam_mm=72.0,
        cuff_thigh_inner_diam_mm=86.0,
        nominal_cadence_hz=0.95,
        outer_strut_od_mm=24.0,
        inner_pylon_od_mm=17.5,
        inner_pylon_id_mm=11.5,
        pin_diam_mm=6.0,
        clevis_ear_wall_mm=6.0,
        blade_width_mm=44.0,
        blade_thickness_mm=9.0,
        knee_stop_arm_mm=20.0,
        knee_stop_area_mm2=64.0,
    ),
    GrowthStageSpec(
        stage_id="stage3_upper_primary",
        label="Stage 3: Upper Primary (7-10 yrs, 25-35 kg)",
        age_min_yr=7.0,
        age_max_yr=10.0,
        rep_age_yr=8.5,
        mass_min_kg=25.0,
        mass_max_kg=35.0,
        design_mass_kg=35.0,
        tibial_nom_mm=320.0,
        tibial_min_mm=285.0,
        tibial_max_mm=355.0,
        femoral_nom_mm=275.0,
        femoral_min_mm=245.0,
        femoral_max_mm=305.0,
        foot_nom_mm=215.0,
        foot_min_mm=195.0,
        foot_max_mm=235.0,
        calf_limb_diam_mm=70.0,
        thigh_limb_diam_mm=86.0,
        cuff_calf_inner_diam_mm=82.0,
        cuff_thigh_inner_diam_mm=98.0,
        nominal_cadence_hz=0.88,
        outer_strut_od_mm=26.0,
        inner_pylon_od_mm=19.5,
        inner_pylon_id_mm=13.0,
        pin_diam_mm=6.0,
        clevis_ear_wall_mm=7.0,
        blade_width_mm=48.0,
        blade_thickness_mm=10.5,
        knee_stop_arm_mm=22.0,
        knee_stop_area_mm2=80.0,
    ),
    GrowthStageSpec(
        stage_id="stage4_pre_teen",
        label="Stage 4: Pre-Teen (10-12+ yrs, 35-45 kg)",
        age_min_yr=10.0,
        age_max_yr=12.5,
        rep_age_yr=11.25,
        mass_min_kg=35.0,
        mass_max_kg=45.0,
        design_mass_kg=45.0,
        tibial_nom_mm=375.0,
        tibial_min_mm=340.0,
        tibial_max_mm=410.0,
        femoral_nom_mm=320.0,
        femoral_min_mm=290.0,
        femoral_max_mm=350.0,
        foot_nom_mm=245.0,
        foot_min_mm=225.0,
        foot_max_mm=265.0,
        calf_limb_diam_mm=80.0,
        thigh_limb_diam_mm=100.0,
        cuff_calf_inner_diam_mm=92.0,
        cuff_thigh_inner_diam_mm=112.0,
        nominal_cadence_hz=0.82,
        outer_strut_od_mm=28.0,
        inner_pylon_od_mm=21.5,
        inner_pylon_id_mm=14.5,
        pin_diam_mm=8.0,
        clevis_ear_wall_mm=8.0,
        blade_width_mm=52.0,
        blade_thickness_mm=12.0,
        knee_stop_arm_mm=24.0,
        knee_stop_area_mm2=100.0,
    ),
)

_STAGE_BY_ID: dict[str, GrowthStageSpec] = {s.stage_id: s for s in GROWTH_STAGES}


def get_stage(stage_id: str) -> GrowthStageSpec:
    """Return canonical GrowthStageSpec by stage_id, or raise ValueError."""
    if stage_id not in _STAGE_BY_ID:
        valid = ", ".join(s.stage_id for s in GROWTH_STAGES)
        raise ValueError(f"Unknown stage_id {stage_id!r}; expected one of: {valid}")
    return _STAGE_BY_ID[stage_id]


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _interp_spec(a: GrowthStageSpec, b: GrowthStageSpec, t: float, age_years: float) -> GrowthStageSpec:
    calf_limb = _lerp(a.calf_limb_diam_mm, b.calf_limb_diam_mm, t)
    thigh_limb = _lerp(a.thigh_limb_diam_mm, b.thigh_limb_diam_mm, t)
    return GrowthStageSpec(
        stage_id=f"interpolated_{age_years:.2f}y",
        label=f"Interpolated Pediatric Model ({age_years:.2f} yrs)",
        age_min_yr=_lerp(a.age_min_yr, b.age_min_yr, t),
        age_max_yr=_lerp(a.age_max_yr, b.age_max_yr, t),
        rep_age_yr=float(age_years),
        mass_min_kg=_lerp(a.mass_min_kg, b.mass_min_kg, t),
        mass_max_kg=_lerp(a.mass_max_kg, b.mass_max_kg, t),
        design_mass_kg=_lerp(a.design_mass_kg, b.design_mass_kg, t),
        tibial_nom_mm=_lerp(a.tibial_nom_mm, b.tibial_nom_mm, t),
        tibial_min_mm=_lerp(a.tibial_min_mm, b.tibial_min_mm, t),
        tibial_max_mm=_lerp(a.tibial_max_mm, b.tibial_max_mm, t),
        femoral_nom_mm=_lerp(a.femoral_nom_mm, b.femoral_nom_mm, t),
        femoral_min_mm=_lerp(a.femoral_min_mm, b.femoral_min_mm, t),
        femoral_max_mm=_lerp(a.femoral_max_mm, b.femoral_max_mm, t),
        foot_nom_mm=_lerp(a.foot_nom_mm, b.foot_nom_mm, t),
        foot_min_mm=_lerp(a.foot_min_mm, b.foot_min_mm, t),
        foot_max_mm=_lerp(a.foot_max_mm, b.foot_max_mm, t),
        calf_limb_diam_mm=calf_limb,
        thigh_limb_diam_mm=thigh_limb,
        cuff_calf_inner_diam_mm=calf_limb + 2.0 * LINER_ALLOWANCE_MM,
        cuff_thigh_inner_diam_mm=thigh_limb + 2.0 * LINER_ALLOWANCE_MM,
        nominal_cadence_hz=_lerp(a.nominal_cadence_hz, b.nominal_cadence_hz, t),
        outer_strut_od_mm=_lerp(a.outer_strut_od_mm, b.outer_strut_od_mm, t),
        inner_pylon_od_mm=_lerp(a.inner_pylon_od_mm, b.inner_pylon_od_mm, t),
        inner_pylon_id_mm=_lerp(a.inner_pylon_id_mm, b.inner_pylon_id_mm, t),
        pin_diam_mm=_lerp(a.pin_diam_mm, b.pin_diam_mm, t),
        clevis_ear_wall_mm=_lerp(a.clevis_ear_wall_mm, b.clevis_ear_wall_mm, t),
        blade_width_mm=_lerp(a.blade_width_mm, b.blade_width_mm, t),
        blade_thickness_mm=_lerp(a.blade_thickness_mm, b.blade_thickness_mm, t),
        knee_stop_arm_mm=_lerp(a.knee_stop_arm_mm, b.knee_stop_arm_mm, t),
        knee_stop_area_mm2=_lerp(a.knee_stop_area_mm2, b.knee_stop_area_mm2, t),
    )


def interpolate_stage(age_years: float) -> GrowthStageSpec:
    """Continuously interpolate pediatric anthropometry across 2.0..12.5 years."""
    if isinstance(age_years, bool) or not isinstance(age_years, (int, float)) or not math.isfinite(age_years):
        raise ValueError("age_years must be a finite number")
    if age_years < 2.0 or age_years > 12.5:
        raise ValueError("age_years must be within [2.0, 12.5] years")

    s1, s2, s3, s4 = GROWTH_STAGES
    s_min = GrowthStageSpec(
        stage_id="knot_2.0y",
        label=s1.label,
        age_min_yr=s1.age_min_yr,
        age_max_yr=s1.age_max_yr,
        rep_age_yr=2.0,
        mass_min_kg=s1.mass_min_kg,
        mass_max_kg=s1.mass_max_kg,
        design_mass_kg=s1.mass_min_kg,
        tibial_nom_mm=s1.tibial_min_mm,
        tibial_min_mm=s1.tibial_min_mm,
        tibial_max_mm=s1.tibial_max_mm,
        femoral_nom_mm=s1.femoral_min_mm,
        femoral_min_mm=s1.femoral_min_mm,
        femoral_max_mm=s1.femoral_max_mm,
        foot_nom_mm=s1.foot_min_mm,
        foot_min_mm=s1.foot_min_mm,
        foot_max_mm=s1.foot_max_mm,
        calf_limb_diam_mm=46.0,
        thigh_limb_diam_mm=58.0,
        cuff_calf_inner_diam_mm=46.0 + 2.0 * LINER_ALLOWANCE_MM,
        cuff_thigh_inner_diam_mm=58.0 + 2.0 * LINER_ALLOWANCE_MM,
        nominal_cadence_hz=1.15,
        outer_strut_od_mm=s1.outer_strut_od_mm,
        inner_pylon_od_mm=s1.inner_pylon_od_mm,
        inner_pylon_id_mm=s1.inner_pylon_id_mm,
        pin_diam_mm=s1.pin_diam_mm,
        clevis_ear_wall_mm=s1.clevis_ear_wall_mm,
        blade_width_mm=s1.blade_width_mm,
        blade_thickness_mm=s1.blade_thickness_mm,
        knee_stop_arm_mm=s1.knee_stop_arm_mm,
        knee_stop_area_mm2=s1.knee_stop_area_mm2,
    )
    s_max = GrowthStageSpec(
        stage_id="knot_12.5y",
        label=s4.label,
        age_min_yr=s4.age_min_yr,
        age_max_yr=s4.age_max_yr,
        rep_age_yr=12.5,
        mass_min_kg=s4.mass_min_kg,
        mass_max_kg=s4.mass_max_kg,
        design_mass_kg=s4.mass_max_kg,
        tibial_nom_mm=s4.tibial_max_mm,
        tibial_min_mm=s4.tibial_min_mm,
        tibial_max_mm=s4.tibial_max_mm,
        femoral_nom_mm=s4.femoral_max_mm,
        femoral_min_mm=s4.femoral_min_mm,
        femoral_max_mm=s4.femoral_max_mm,
        foot_nom_mm=s4.foot_max_mm,
        foot_min_mm=s4.foot_min_mm,
        foot_max_mm=s4.foot_max_mm,
        calf_limb_diam_mm=84.0,
        thigh_limb_diam_mm=106.0,
        cuff_calf_inner_diam_mm=84.0 + 2.0 * LINER_ALLOWANCE_MM,
        cuff_thigh_inner_diam_mm=106.0 + 2.0 * LINER_ALLOWANCE_MM,
        nominal_cadence_hz=0.80,
        outer_strut_od_mm=s4.outer_strut_od_mm,
        inner_pylon_od_mm=s4.inner_pylon_od_mm,
        inner_pylon_id_mm=s4.inner_pylon_id_mm,
        pin_diam_mm=s4.pin_diam_mm,
        clevis_ear_wall_mm=s4.clevis_ear_wall_mm,
        blade_width_mm=s4.blade_width_mm,
        blade_thickness_mm=s4.blade_thickness_mm,
        knee_stop_arm_mm=s4.knee_stop_arm_mm,
        knee_stop_area_mm2=s4.knee_stop_area_mm2,
    )

    knots = [s_min, s1, s2, s3, s4, s_max]
    for idx in range(len(knots) - 1):
        ka, kb = knots[idx], knots[idx + 1]
        if ka.rep_age_yr <= age_years <= kb.rep_age_yr:
            span = kb.rep_age_yr - ka.rep_age_yr
            t = 0.0 if span <= 0.0 else (age_years - ka.rep_age_yr) / span
            return _interp_spec(ka, kb, t, age_years)
    return _interp_spec(s4, s_max, 1.0, age_years)


def compute_structural_loads(
    stage_spec: GrowthStageSpec,
    dynamic_factor: float = 3.0,
) -> dict[str, Any]:
    """Compute static/gait/dynamic loads, safety factors, blade energy, and FDM stack-ups."""
    if (
        isinstance(dynamic_factor, bool)
        or not isinstance(dynamic_factor, (int, float))
        or not math.isfinite(dynamic_factor)
        or dynamic_factor <= 0.0
    ):
        raise ValueError("dynamic_factor must be a finite positive number")

    w_n = stage_spec.design_mass_kg * G_ACCEL
    f_gait_n = GAIT_LOAD_FACTOR * w_n
    f_dyn_n = float(dynamic_factor) * w_n

    # 1. Telescoping inner pylon Euler buckling at worst-case max tibial extension (K=1.0)
    l_strut_m = stage_spec.tibial_max_mm / 1000.0
    r_o_m = (stage_spec.inner_pylon_od_mm / 2.0) / 1000.0
    r_i_m = (stage_spec.inner_pylon_id_mm / 2.0) / 1000.0
    i_strut_m4 = (math.pi / 4.0) * (r_o_m**4 - r_i_m**4)
    a_strut_m2 = math.pi * (r_o_m**2 - r_i_m**2)
    p_cr_n = (math.pi**2 * E_STRUT_PA * i_strut_m4) / (l_strut_m**2)
    p_yield_n = SY_STRUT_PA * a_strut_m2
    p_allow_n = min(p_cr_n, p_yield_n)
    buckling_sf_static = p_allow_n / w_n
    buckling_sf_dynamic = p_allow_n / f_dyn_n

    # 2. Clevis / indexing pin double shear (304 SS)
    d_pin_m = stage_spec.pin_diam_mm / 1000.0
    a_pin_m2 = math.pi * (d_pin_m / 2.0) ** 2
    v_allow_n = 2.0 * a_pin_m2 * TAU_Y_PIN_PA
    pin_shear_sf_static = v_allow_n / w_n
    pin_shear_sf_dynamic = v_allow_n / f_dyn_n

    # 3. PETG-CF clevis ear bearing
    a_bear_m2 = 2.0 * (stage_spec.clevis_ear_wall_mm / 1000.0) * d_pin_m
    f_bear_allow_n = a_bear_m2 * SY_BEARING_FDM_PA
    bearing_sf_static = f_bear_allow_n / w_n
    bearing_sf_dynamic = f_bear_allow_n / f_dyn_n

    # 4. Compliant carbon/PETG leaf-spring foot blade cantilever
    l_b_m = (0.60 * stage_spec.foot_nom_mm) / 1000.0
    b_m = stage_spec.blade_width_mm / 1000.0
    h_m = stage_spec.blade_thickness_mm / 1000.0
    i_blade_m4 = (b_m * h_m**3) / 12.0
    z_blade_m3 = (b_m * h_m**2) / 6.0
    sigma_blade_static_pa = (w_n * l_b_m) / z_blade_m3
    sigma_blade_dyn_pa = (f_dyn_n * l_b_m) / z_blade_m3
    blade_sf_static = SFLEX_BLADE_PA / sigma_blade_static_pa
    blade_sf_dynamic = SFLEX_BLADE_PA / sigma_blade_dyn_pa

    delta_gait_m = (f_gait_n * l_b_m**3) / (3.0 * E_BLADE_PA * i_blade_m4)
    delta_dyn_m = (f_dyn_n * l_b_m**3) / (3.0 * E_BLADE_PA * i_blade_m4)
    blade_deflection_gait_mm = delta_gait_m * 1000.0
    blade_deflection_dyn_mm = delta_dyn_m * 1000.0
    blade_energy_gait_j = 0.5 * f_gait_n * delta_gait_m
    blade_energy_dyn_j = 0.5 * f_dyn_n * delta_dyn_m

    # 5. Anti-hyperextension knee-stop torque margin
    e_knee_m = (0.12 * stage_spec.tibial_nom_mm) / 1000.0
    m_knee_static_nm = w_n * e_knee_m
    m_knee_dyn_nm = f_dyn_n * e_knee_m
    stop_area_m2 = stage_spec.knee_stop_area_mm2 / 1_000_000.0
    stop_arm_m = stage_spec.knee_stop_arm_mm / 1000.0
    m_stop_cap_nm = stop_area_m2 * TAU_Y_STOP_PA * stop_arm_m
    knee_stop_sf_static = m_stop_cap_nm / m_knee_static_nm
    knee_stop_sf_dynamic = m_stop_cap_nm / m_knee_dyn_nm

    # 6. Worst-case FDM tolerance stack-ups (MMC = tightest, LMC = loosest)
    strut_mmc = stage_spec.strut_radial_clearance_mm - 2.0 * STRUT_RADIAL_TOL_MM
    strut_lmc = stage_spec.strut_radial_clearance_mm + 2.0 * STRUT_RADIAL_TOL_MM
    pinch_mmc = stage_spec.pinch_guard_gap_mm - 2.0 * PINCH_GUARD_TOL_MM
    pinch_lmc = stage_spec.pinch_guard_gap_mm + 2.0 * PINCH_GUARD_TOL_MM
    coupler_mmc = stage_spec.coupler_clearance_mm - 2.0 * COUPLER_TOL_MM
    coupler_lmc = stage_spec.coupler_clearance_mm + 2.0 * COUPLER_TOL_MM

    sf_static = min(
        buckling_sf_static,
        pin_shear_sf_static,
        bearing_sf_static,
        blade_sf_static,
        knee_stop_sf_static,
    )
    sf_dynamic = min(
        buckling_sf_dynamic,
        pin_shear_sf_dynamic,
        bearing_sf_dynamic,
        blade_sf_dynamic,
        knee_stop_sf_dynamic,
    )

    outer_strut_id_mm = stage_spec.inner_pylon_od_mm + 2.0 * stage_spec.strut_radial_clearance_mm
    outer_strut_wall_mm = (stage_spec.outer_strut_od_mm - outer_strut_id_mm) / 2.0

    return {
        "stage_id": stage_spec.stage_id,
        "design_mass_kg": stage_spec.design_mass_kg,
        "dynamic_factor": float(dynamic_factor),
        "W_N": w_n,
        "F_gait_N": f_gait_n,
        "F_dyn_N": f_dyn_n,
        "buckling_critical_N": p_cr_n,
        "buckling_sf_static": buckling_sf_static,
        "buckling_sf_dynamic": buckling_sf_dynamic,
        "pin_shear_sf_static": pin_shear_sf_static,
        "pin_shear_sf_dynamic": pin_shear_sf_dynamic,
        "bearing_sf_static": bearing_sf_static,
        "bearing_sf_dynamic": bearing_sf_dynamic,
        "blade_stress_static_MPa": sigma_blade_static_pa / 1e6,
        "blade_stress_dyn_MPa": sigma_blade_dyn_pa / 1e6,
        "blade_sf_static": blade_sf_static,
        "blade_sf_dynamic": blade_sf_dynamic,
        "blade_deflection_gait_mm": blade_deflection_gait_mm,
        "blade_deflection_dyn_mm": blade_deflection_dyn_mm,
        "blade_energy_gait_j": blade_energy_gait_j,
        "blade_energy_dyn_j": blade_energy_dyn_j,
        "knee_stop_torque_cap_Nm": m_stop_cap_nm,
        "knee_stop_torque_dyn_Nm": m_knee_dyn_nm,
        "knee_stop_sf_static": knee_stop_sf_static,
        "knee_stop_sf_dynamic": knee_stop_sf_dynamic,
        "sf_static": sf_static,
        "sf_dynamic": sf_dynamic,
        "outer_strut_id_mm": outer_strut_id_mm,
        "outer_strut_wall_mm": outer_strut_wall_mm,
        "tolerances": {
            "strut_radial_clearance_mm": stage_spec.strut_radial_clearance_mm,
            "strut_mmc_mm": round(strut_mmc, 4),
            "strut_lmc_mm": round(strut_lmc, 4),
            "pinch_guard_gap_mm": stage_spec.pinch_guard_gap_mm,
            "pinch_guard_mmc_mm": round(pinch_mmc, 4),
            "pinch_guard_lmc_mm": round(pinch_lmc, 4),
            "coupler_clearance_mm": stage_spec.coupler_clearance_mm,
            "coupler_mmc_mm": round(coupler_mmc, 4),
            "coupler_lmc_mm": round(coupler_lmc, 4),
            "liner_allowance_mm": stage_spec.liner_allowance_mm,
        },
    }
