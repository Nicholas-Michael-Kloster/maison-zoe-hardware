"""Pure-stdlib computational spinal-cord CPG and bipedal gait-bridge simulator.

Implements an 8-ODE RK4 Matsuoka half-center coupled oscillator (left/right
flexor-extensor phase oscillators), sagittal stance/swing gait kinematics,
anti-hyperextension knee stop enforcement, stumble-perturbation recovery
analysis, and Kloster A_tau(p) = |{x in X : p(x) > tau}| advisory gating.

Strictly educational and preclinical computational modeling ONLY. Emits zero
real hardware output and performs zero medical or neural actuation.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

from .anthropometry import compute_structural_loads, get_stage, interpolate_stage
from .safety import build_safety_metadata, format_text_banner


def _clamp(val: float, lo: float, hi: float) -> float:
    return lo if val < lo else (hi if val > hi else val)


def _cpg_rhs(
    state: list[float],
    tau_u: float,
    tau_v: float,
    beta: float,
    w_ipsi: float,
    w_contra: float,
    c: float,
    ist_lf: float,
    ist_le: float,
) -> list[float]:
    u_lf, v_lf, u_le, v_le, u_rf, v_rf, u_re, v_re = state

    y_lf = u_lf if u_lf > 0.0 else 0.0
    y_le = u_le if u_le > 0.0 else 0.0
    y_rf = u_rf if u_rf > 0.0 else 0.0
    y_re = u_re if u_re > 0.0 else 0.0

    du_lf = (-u_lf - beta * v_lf - w_ipsi * y_le - w_contra * y_rf + c + ist_lf) / tau_u
    dv_lf = (-v_lf + y_lf) / tau_v

    du_le = (-u_le - beta * v_le - w_ipsi * y_lf - w_contra * y_re + c + ist_le) / tau_u
    dv_le = (-v_le + y_le) / tau_v

    du_rf = (-u_rf - beta * v_rf - w_ipsi * y_re - w_contra * y_lf + c) / tau_u
    dv_rf = (-v_rf + y_rf) / tau_v

    du_re = (-u_re - beta * v_re - w_ipsi * y_rf - w_contra * y_le + c) / tau_u
    dv_re = (-v_re + y_re) / tau_v

    return [du_lf, dv_lf, du_le, dv_le, du_rf, dv_rf, du_re, dv_re]


def _rk4_step(
    state: list[float],
    dt: float,
    tau_u: float,
    tau_v: float,
    beta: float,
    w_ipsi: float,
    w_contra: float,
    c: float,
    ist_lf: float,
    ist_le: float,
) -> list[float]:
    k1 = _cpg_rhs(state, tau_u, tau_v, beta, w_ipsi, w_contra, c, ist_lf, ist_le)
    s2 = [state[i] + 0.5 * dt * k1[i] for i in range(8)]
    k2 = _cpg_rhs(s2, tau_u, tau_v, beta, w_ipsi, w_contra, c, ist_lf, ist_le)
    s3 = [state[i] + 0.5 * dt * k2[i] for i in range(8)]
    k3 = _cpg_rhs(s3, tau_u, tau_v, beta, w_ipsi, w_contra, c, ist_lf, ist_le)
    s4 = [state[i] + dt * k3[i] for i in range(8)]
    k4 = _cpg_rhs(s4, tau_u, tau_v, beta, w_ipsi, w_contra, c, ist_lf, ist_le)
    return [
        state[i] + (dt / 6.0) * (k1[i] + 2.0 * k2[i] + 2.0 * k3[i] + k4[i])
        for i in range(8)
    ]


def _joint_kinematics(s: float, stumble_impulse: float) -> tuple[float, float, float, bool]:
    hip_deg = 7.5 + 17.5 * math.cos(2.0 * math.pi * s)
    raw_knee = (
        2.5
        + 14.0 * math.exp(-(((s - 0.13) / 0.09) ** 2))
        + 57.0 * math.exp(-(((s - 0.74) / 0.13) ** 2))
        - stumble_impulse
    )
    knee_stop_engaged = raw_knee <= 0.5
    knee_deg = 0.0 if raw_knee < 0.0 else raw_knee
    ankle_deg = (
        -6.0 * math.exp(-(((s - 0.05) / 0.06) ** 2))
        + 12.0 * math.exp(-(((s - 0.45) / 0.12) ** 2))
        - 14.0 * math.exp(-(((s - 0.62) / 0.07) ** 2))
    )
    return hip_deg, knee_deg, ankle_deg, knee_stop_engaged


def _periodic_duty(stance_flags: list[bool], onset_indices: list[int], fallback_start: int) -> float:
    if len(onset_indices) >= 2:
        start_idx = onset_indices[0]
        end_idx = onset_indices[-1]
        window = stance_flags[start_idx:end_idx]
    else:
        window = stance_flags[fallback_start:]
    if not window:
        return 0.0
    return sum(1 for flag in window if flag) / len(window)


def run_simulation(
    stage_id: str = "stage2_lower_primary",
    duration_s: float = 8.0,
    dt: float = 0.005,
    cadence_hz: float | None = None,
    stumble_time_s: float | None = None,
    stumble_magnitude: float = 0.65,
    tau: float = 0.75,
    age_years: float | None = None,
    dynamic_factor: float = 3.0,
) -> dict[str, Any]:
    """Run deterministic RK4 spinal-CPG + gait-bridge + Kloster A_tau(p) simulation."""
    for name, val in (
        ("duration_s", duration_s),
        ("dt", dt),
        ("stumble_magnitude", stumble_magnitude),
        ("tau", tau),
        ("dynamic_factor", dynamic_factor),
    ):
        if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val):
            raise ValueError(f"{name} must be a finite number")

    if dt <= 0.0 or dt > 0.02:
        raise ValueError("dt must be within (0.0, 0.02] seconds")
    if duration_s <= 0.0:
        raise ValueError("duration_s must be > 0")
    if stumble_magnitude < 0.0:
        raise ValueError("stumble_magnitude must be >= 0")
    if tau < 0.0 or tau > 1.0:
        raise ValueError("tau must be within [0.0, 1.0]")
    if stumble_time_s is not None:
        if (
            isinstance(stumble_time_s, bool)
            or not isinstance(stumble_time_s, (int, float))
            or not math.isfinite(stumble_time_s)
            or stumble_time_s < 0.0
        ):
            raise ValueError("stumble_time_s must be None or a finite value >= 0.0")
    if cadence_hz is not None:
        if isinstance(cadence_hz, bool) or not isinstance(cadence_hz, (int, float)) or not math.isfinite(cadence_hz):
            raise ValueError("cadence_hz must be a finite number")

    stage_spec = interpolate_stage(age_years) if age_years is not None else get_stage(stage_id)
    effective_cadence = stage_spec.nominal_cadence_hz if cadence_hz is None else float(cadence_hz)
    if not math.isfinite(effective_cadence) or effective_cadence <= 0.0 or effective_cadence > 3.0:
        raise ValueError("cadence_hz must be finite and within (0.0, 3.0] Hz")

    structural = compute_structural_loads(stage_spec, dynamic_factor=dynamic_factor)

    # Matsuoka 8-ODE coupled half-center parameters
    scale = 1.0 / effective_cadence
    tau_u = 0.095 * scale
    tau_v = 0.22 * scale
    beta = 2.5
    w_ipsi = 2.2
    w_contra = 0.55
    c = 1.0

    # Asymmetric startup state (proves spontaneous anti-phase convergence)
    state = [0.55, 0.18, -0.15, 0.02, -0.10, 0.05, 0.40, 0.12]
    n_steps = max(1, int(round(duration_s / dt)))
    sample_stride = max(1, round(0.02 / dt))

    stumble_applied = stumble_time_s is not None and stumble_time_s < duration_s
    perturb_end_s = (stumble_time_s + 0.15) if stumble_applied and stumble_time_s is not None else 0.0

    times: list[float] = []
    phase_errors: list[float] = []
    l_stance_hist: list[bool] = []
    r_stance_hist: list[bool] = []
    l_onsets: list[int] = []
    r_onsets: list[int] = []
    time_series: list[dict[str, Any]] = []

    steady_start_s = min(2.0, 0.25 * duration_s)
    steady_start_idx = min(n_steps - 1, int(steady_start_s / dt))

    min_knee_angle_deg = float("inf")
    peak_phase_error_rad = 0.0
    peak_post_stumble_err = 0.0
    knee_stop_engaged_count = 0

    prev_l_stance = False
    prev_r_stance = False

    for step in range(n_steps + 1):
        t = step * dt
        if stumble_applied and stumble_time_s is not None and stumble_time_s <= t <= stumble_time_s + 0.15:
            ist_lf = -2.0 * stumble_magnitude
            ist_le = 1.8 * stumble_magnitude
        else:
            ist_lf = 0.0
            ist_le = 0.0

        deriv = _cpg_rhs(state, tau_u, tau_v, beta, w_ipsi, w_contra, c, ist_lf, ist_le)
        u_lf, _, u_le, _, u_rf, _, u_re, _ = state

        xl = u_lf - u_le
        yl = -(deriv[0] - deriv[2]) * tau_u
        phi_l = math.atan2(yl, xl)

        xr = u_rf - u_re
        yr = -(deriv[4] - deriv[6]) * tau_u
        phi_r = math.atan2(yr, xr)

        raw_diff = (phi_l - phi_r - math.pi + math.pi) % (2.0 * math.pi) - math.pi
        phase_err = abs(raw_diff)

        l_stance = (u_le - u_lf) > -0.18
        r_stance = (u_re - u_rf) > -0.18

        s_l = (phi_l % (2.0 * math.pi)) / (2.0 * math.pi)
        s_r = (phi_r % (2.0 * math.pi)) / (2.0 * math.pi)

        stumble_knee_imp = (
            6.0 * stumble_magnitude
            if (stumble_applied and stumble_time_s is not None and stumble_time_s <= t <= stumble_time_s + 0.25)
            else 0.0
        )
        l_hip, l_knee, l_ankle, l_stop = _joint_kinematics(s_l, stumble_knee_imp)
        r_hip, r_knee, r_ankle, r_stop = _joint_kinematics(s_r, 0.0)

        min_knee_angle_deg = min(min_knee_angle_deg, l_knee, r_knee)
        if l_stop or r_stop:
            knee_stop_engaged_count += 1

        if t >= steady_start_s:
            peak_phase_error_rad = max(peak_phase_error_rad, phase_err)
        if stumble_applied and stumble_time_s is not None and t >= stumble_time_s:
            peak_post_stumble_err = max(peak_post_stumble_err, phase_err)

        if t >= steady_start_s:
            if not prev_l_stance and l_stance:
                l_onsets.append(step)
            if not prev_r_stance and r_stance:
                r_onsets.append(step)
        prev_l_stance = l_stance
        prev_r_stance = r_stance

        times.append(t)
        phase_errors.append(phase_err)
        l_stance_hist.append(l_stance)
        r_stance_hist.append(r_stance)

        blade_energy_j = structural["blade_energy_gait_j"] * (
            0.5 * (int(l_stance) + int(r_stance))
            + 0.15 * max(0.0, math.sin(2.0 * math.pi * s_l))
        )

        if step % sample_stride == 0 or step == n_steps:
            time_series.append(
                {
                    "t": round(t, 4),
                    "l_flex": round(u_lf, 5),
                    "l_ext": round(u_le, 5),
                    "r_flex": round(u_rf, 5),
                    "r_ext": round(u_re, 5),
                    "l_hip_deg": round(l_hip, 3),
                    "l_knee_deg": round(l_knee, 3),
                    "l_ankle_deg": round(l_ankle, 3),
                    "r_hip_deg": round(r_hip, 3),
                    "r_knee_deg": round(r_knee, 3),
                    "r_ankle_deg": round(r_ankle, 3),
                    "l_stance": l_stance,
                    "r_stance": r_stance,
                    "phase_error_rad": round(phase_err, 5),
                    "blade_energy_j": round(blade_energy_j, 5),
                    "knee_stop_engaged": bool(l_stop or r_stop),
                }
            )

        if step < n_steps:
            state = _rk4_step(state, dt, tau_u, tau_v, beta, w_ipsi, w_contra, c, ist_lf, ist_le)

    final_phase_error_rad = phase_errors[-1]
    l_duty = _periodic_duty(l_stance_hist, l_onsets, steady_start_idx)
    r_duty = _periodic_duty(r_stance_hist, r_onsets, steady_start_idx)

    # Settle time after perturbation ends
    settled = True
    settled_within_cycles = 0.0
    if stumble_applied:
        post_indices = [i for i, t_val in enumerate(times) if t_val >= perturb_end_s]
        if post_indices:
            last_exceed_idx: int | None = None
            for idx in post_indices:
                if phase_errors[idx] > 0.15:
                    last_exceed_idx = idx
            if last_exceed_idx is None:
                settled_within_cycles = 0.0
                settled = True
            elif last_exceed_idx + 1 < len(times):
                settle_t = times[last_exceed_idx + 1]
                settled_within_cycles = max(0.0, (settle_t - perturb_end_s) * effective_cadence)
                settled = True
            else:
                settled_within_cycles = max(0.0, (duration_s - perturb_end_s) * effective_cadence)
                settled = False
        else:
            settled = False
            settled_within_cycles = round(
                max(0.0, (duration_s - (stumble_time_s or 0.0)) * effective_cadence),
                4,
            )
        peak_reported_err = peak_post_stumble_err
    else:
        peak_reported_err = peak_phase_error_rad

    # Kloster A_tau(p) = |{x in X : p(x) > tau}|
    x_predicates = [
        "phase_synchrony",
        "stumble_recovery_margin",
        "anti_hyperextension_margin",
        "structural_static_margin",
        "structural_dynamic_margin",
        "symmetry_duty_balance",
    ]
    p_scores = {
        "phase_synchrony": _clamp(1.0 - final_phase_error_rad / math.pi, 0.0, 1.0),
        "stumble_recovery_margin": (
            1.0
            if not stumble_applied
            else (
                0.0
                if not settled
                else _clamp(1.0 - max(0.0, settled_within_cycles - 1.5) / 6.0, 0.0, 1.0)
            )
        ),
        "anti_hyperextension_margin": (
            0.0
            if min_knee_angle_deg < 0.0
            else _clamp(1.0 - 0.45 / max(structural["knee_stop_sf_dynamic"], 0.45), 0.0, 1.0)
        ),
        "structural_static_margin": _clamp((structural["sf_static"] - 1.0) / 4.0, 0.0, 1.0),
        "structural_dynamic_margin": _clamp(
            1.0 - 0.45 / max(structural["sf_dynamic"], 0.45), 0.0, 1.0
        ),
        "symmetry_duty_balance": _clamp(1.0 - abs(l_duty - r_duty) * 4.0, 0.0, 1.0),
    }

    reported_p = {k: round(v, 6) for k, v in p_scores.items()}
    a_tau = sum(1 for x in x_predicates if reported_p[x] > tau)
    total_x = len(x_predicates)
    ratio = a_tau / total_x
    if a_tau == total_x:
        advisory_state = "ADVISORY_NOMINAL_RESEARCH_SIM"
    elif ratio >= 0.5:
        advisory_state = "ADVISORY_MARGINAL_REVIEW_REQUIRED"
    else:
        advisory_state = "ADVISORY_UNSTABLE_HOLD_RESEARCH_ONLY"

    return {
        "safety": build_safety_metadata(hardware_output_emitted=False),
        "stage": {
            "stage_id": stage_spec.stage_id,
            "label": stage_spec.label,
            "rep_age_yr": stage_spec.rep_age_yr,
            "design_mass_kg": stage_spec.design_mass_kg,
            "tibial_nom_mm": stage_spec.tibial_nom_mm,
            "femoral_nom_mm": stage_spec.femoral_nom_mm,
            "foot_nom_mm": stage_spec.foot_nom_mm,
            "nominal_cadence_hz": stage_spec.nominal_cadence_hz,
            "cadence_hz": effective_cadence,
            "structural_summary": structural,
        },
        "sim_params": {
            "duration_s": duration_s,
            "dt": dt,
            "cadence_hz": effective_cadence,
            "stumble_time_s": stumble_time_s,
            "stumble_magnitude": stumble_magnitude,
            "tau": tau,
        },
        "time_series": time_series,
        "recovery_metrics": {
            "stumble_applied": stumble_applied,
            "settled": settled,
            "peak_phase_error_rad": round(peak_reported_err, 5),
            "settled_within_cycles": round(settled_within_cycles, 4),
            "final_phase_error_rad": round(final_phase_error_rad, 6),
            "min_knee_angle_deg": round(min_knee_angle_deg, 4),
            "knee_stop_engaged_count": knee_stop_engaged_count,
            "left_duty_cycle": round(l_duty, 4),
            "right_duty_cycle": round(r_duty, 4),
        },
        "kloster_gate": {
            "X": x_predicates,
            "tau": tau,
            "p": reported_p,
            "A_tau": a_tau,
            "total_X": total_x,
            "ratio": round(ratio, 6),
            "advisory_state": advisory_state,
        },
    }


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Preclinical Educational Spinal-Cord CPG & Pediatric Gait-Bridge "
            "Simulator (pure Python stdlib, zero hardware actuation)"
        )
    )
    parser.add_argument("--stage", default="stage2_lower_primary", help="Growth stage ID")
    parser.add_argument("--age", type=float, default=None, help="Continuous age in years [2.0..12.5]")
    parser.add_argument("--duration", type=float, default=8.0, help="Simulation duration (s)")
    parser.add_argument("--dt", type=float, default=0.005, help="RK4 integration step (s)")
    parser.add_argument("--cadence", type=float, default=None, help="Target gait cadence (Hz)")
    parser.add_argument("--stumble-at", type=float, default=None, dest="stumble_at", help="Stumble onset (s)")
    parser.add_argument("--stumble-mag", type=float, default=0.65, dest="stumble_mag", help="Stumble magnitude")
    parser.add_argument("--tau", type=float, default=0.75, help="Kloster threshold tau in [0, 1]")
    parser.add_argument("--json", action="store_true", help="Emit full JSON simulation result")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    result = run_simulation(
        stage_id=args.stage,
        duration_s=args.duration,
        dt=args.dt,
        cadence_hz=args.cadence,
        stumble_time_s=args.stumble_at,
        stumble_magnitude=args.stumble_mag,
        tau=args.tau,
        age_years=args.age,
    )
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(format_text_banner())
        rec = result["recovery_metrics"]
        kg = result["kloster_gate"]
        st = result["stage"]["structural_summary"]
        print(
            f"Stage: {result['stage']['label']} | Cadence: {result['stage']['cadence_hz']:.2f} Hz | "
            f"SF_static={st['sf_static']:.2f} | SF_dynamic={st['sf_dynamic']:.2f}"
        )
        print(
            f"Recovery: stumble_applied={rec['stumble_applied']} | settled_cycles={rec['settled_within_cycles']:.2f} | "
            f"final_phase_err={rec['final_phase_error_rad']:.5f} rad | min_knee={rec['min_knee_angle_deg']:.2f} deg"
        )
        print(
            f"Kloster A_tau(p): {kg['A_tau']}/{kg['total_X']} (tau={kg['tau']:.2f}) -> {kg['advisory_state']}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
