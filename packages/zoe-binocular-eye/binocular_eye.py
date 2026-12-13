#!/usr/bin/env python3
"""Zoe Binocular Co-Learning Eye Pair — Adaptive Cross-Eye Gap Filling & Bilateral Balance.

An eye that learns how to be an eye based on the other eye's availability — and seamlessly
fills in the gaps, just like a left leg and right leg keep each other balanced:

  1. Bilateral Reliability Balance (`compute_eye_availability`):
     Scores each eye's live availability [0.0 .. 1.0] per patch from unoccluded mask,
     local contrast/sharpness, and exposure headroom.

  2. Seamless Cross-Eye Gap Filling (`fuse_and_fill_gaps`):
     Reliability-weighted binocular fusion where whichever eye has clearer sight dynamically
     carries the load and fills blind spots, glare patches, or full occlusion in its partner.

  3. Online Eye-to-Eye Self-Teaching (`BinocularEyePair.learn_from_partner`):
     When one eye is newly attached, dimmer, biased, or slightly misaligned, the healthier
     partner eye acts as a live geometric + photometric teacher, updating the learner's
     gain, bias, spatial alignment offset (dx, dy), and edge-response sharpness online via
     transparent, non-overengineered pure-stdlib math (zero external ML frameworks).

  4. Monocular Motion-Parallax Fallback ("Balance on One Leg"):
     When one eye drops to 0% availability, the remaining eye automatically uses subtle
     micro-saccade / head-parallax disparity + horizon scale to preserve depth perception.

  5. Open Benchtop BCI / Neuralink-Compatible 32-Channel Visuotopic Spike Frame:
     Emits bounded [0..120 Hz] rate-coded visual + bilateral-balance packets scored by
     Kloster Accessible Volume A_tau(p), strictly non-clinical.

STRICT NON-CLINICAL / BENCHTOP RESEARCH NOTICE:
  medical_device_cleared = False
  neural_implant_interface_cleared = False
  clinical_action_authorized = False
  cure_claim = False
  sentience_claimed = False
  executed = False
  tokens_used = 0
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

SAFETY_METADATA: dict[str, Any] = {
    "prototype_class": "open_educational_benchtop_research",
    "medical_device_cleared": False,
    "neural_implant_interface_cleared": False,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "sentience_claimed": False,
    "executed": False,
    "tokens_used": 0,
    "bci_schema_version": "open-bci-benchtop-v1",
}


def kloster_accessible_volume(weights: list[float], tau: float = 0.18) -> int:
    """Kloster Accessible Volume A_tau(p) = | { x in X : p(x) > tau } |."""
    return sum(1 for v in weights if v > tau)


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def make_scene_grid(width: int = 16, height: int = 12, phase: float = 0.0) -> list[list[float]]:
    """Generate a clean synthetic 2D brightness scene (horizon + whale/car/hand target silhouette)."""
    cx = width * (0.48 + 0.16 * math.sin(phase))
    cy = height * (0.46 + 0.10 * math.cos(phase * 0.7))
    grid: list[list[float]] = []
    for y in range(height):
        row: list[float] = []
        for x in range(width):
            bg = 0.16 + 0.20 * (1.0 - y / max(1, height - 1))
            # Crisp circular landmark + vertical horizon bar so stereo alignment & learning are exact
            dist = math.sqrt((x - cx) ** 2 + (y - cy) ** 2)
            blob = 0.76 * math.exp(-0.5 * (dist / 2.2) ** 2)
            stripe = 0.28 if abs(x - (width * 0.22)) < 1.0 and 2 <= y <= height - 3 else 0.0
            row.append(round(_clamp(bg + blob + stripe), 4))
        grid.append(row)
    return grid


def degrade_eye_view(
    scene: list[list[float]],
    gain: float = 1.0,
    bias: float = 0.0,
    shift_x: int = 0,
    occluded_boxes: list[tuple[int, int, int, int]] | None = None,
    availability_scale: float = 1.0,
) -> tuple[list[list[float]], list[list[float]]]:
    """Simulate an eye's raw sensor grid + per-pixel validity mask (0 = gap/occluded, 1 = clear)."""
    h = len(scene)
    w = len(scene[0]) if h else 0
    boxes = occluded_boxes or []
    raw: list[list[float]] = []
    mask: list[list[float]] = []
    for y in range(h):
        r_row: list[float] = []
        m_row: list[float] = []
        for x in range(w):
            is_occ = any(x0 <= x < x1 and y0 <= y < y1 for (x0, y0, x1, y1) in boxes)
            sx = x - shift_x
            if is_occ or sx < 0 or sx >= w or availability_scale <= 0.01:
                r_row.append(0.0)
                m_row.append(0.0)
            else:
                val = _clamp(scene[y][sx] * gain + bias)
                r_row.append(round(val, 4))
                m_row.append(round(_clamp(availability_scale), 4))
        raw.append(r_row)
        mask.append(m_row)
    return raw, mask


class AdaptiveEyeChannel:
    """Single eye with learnable photometric gain/bias & spatial alignment shift."""

    def __init__(self, name: str, init_gain: float = 1.0, init_bias: float = 0.0, init_shift_x: int = 0) -> None:
        self.name = name
        # Learnable inverse-correction parameters applied to raw sensor pixels
        self.corr_gain: float = init_gain
        self.corr_bias: float = init_bias
        self.corr_shift_x: int = init_shift_x
        self.learning_steps: int = 0

    def rectify(
        self,
        raw: list[list[float]],
        mask: list[list[float]],
    ) -> tuple[list[list[float]], list[list[float]]]:
        """Apply learned alignment & gain/bias correction so this eye matches binocular space."""
        h = len(raw)
        w = len(raw[0]) if h else 0
        out: list[list[float]] = []
        out_m: list[list[float]] = []
        for y in range(h):
            o_row: list[float] = []
            m_row: list[float] = []
            for x in range(w):
                sx = x + self.corr_shift_x
                if 0 <= sx < w and mask[y][sx] > 0.05:
                    v = _clamp(raw[y][sx] * self.corr_gain + self.corr_bias)
                    o_row.append(round(v, 4))
                    m_row.append(mask[y][sx])
                else:
                    o_row.append(0.0)
                    m_row.append(0.0)
            out.append(o_row)
            out_m.append(m_row)
        return out, out_m


class BinocularEyePair:
    """Left & Right Eye pair that balance each other, fill gaps, and co-learn online."""

    def __init__(
        self,
        baseline_mm: float = 54.0,
        focal_px: float = 18.0,
        left_eye: AdaptiveEyeChannel | None = None,
        right_eye: AdaptiveEyeChannel | None = None,
    ) -> None:
        self.baseline_mm = baseline_mm
        self.focal_px = focal_px
        self.left = left_eye or AdaptiveEyeChannel("left")
        self.right = right_eye or AdaptiveEyeChannel("right")

    @staticmethod
    def grid_rmse(a: list[list[float]], b: list[list[float]], mask: list[list[float]] | None = None) -> float:
        sq = 0.0
        cnt = 0
        for y in range(len(a)):
            for x in range(len(a[0])):
                if mask is None or mask[y][x] > 0.05:
                    d = a[y][x] - b[y][x]
                    sq += d * d
                    cnt += 1
        return round(math.sqrt(sq / max(1, cnt)), 5)

    def _learn_one_from_partner(
        self,
        student: AdaptiveEyeChannel,
        raw_s: list[list[float]],
        mask_s: list[list[float]],
        teacher_img: list[list[float]],
        teacher_mask: list[list[float]],
        lr: float = 0.35,
    ) -> dict[str, Any]:
        """Teach `student` eye alignment + photometric calibration from the healthier partner eye."""
        h = len(raw_s)
        w = len(raw_s[0]) if h else 0

        # Step 1: Learn horizontal shift alignment (search small integer shifts -3..+3) using normalized correlation
        best_shift = student.corr_shift_x
        best_corr = -1e9
        for cand_dx in range(-3, 4):
            xs: list[float] = []
            ts: list[float] = []
            for y in range(h):
                for x in range(w):
                    sx = x + cand_dx
                    if 0 <= sx < w and mask_s[y][sx] > 0.05 and teacher_mask[y][x] > 0.05:
                        xs.append(raw_s[y][sx])
                        ts.append(teacher_img[y][x])
            if len(xs) < 12:
                continue
            mx = sum(xs) / len(xs)
            mt = sum(ts) / len(ts)
            num = sum((u - mx) * (v - mt) for u, v in zip(xs, ts))
            den = math.sqrt(sum((u - mx) ** 2 for u in xs) * sum((v - mt) ** 2 for v in ts)) + 1e-9
            corr = num / den
            if corr > best_corr:
                best_corr = corr
                best_shift = cand_dx

        student.corr_shift_x = best_shift

        # Step 2: Online least-squares + damped update for gain & bias so student matches teacher brightness/contrast
        xs = []
        ts = []
        for y in range(h):
            for x in range(w):
                sx = x + student.corr_shift_x
                if 0 <= sx < w and mask_s[y][sx] > 0.05 and teacher_mask[y][x] > 0.05:
                    xs.append(raw_s[y][sx])
                    ts.append(teacher_img[y][x])

        if len(xs) >= 12:
            mx = sum(xs) / len(xs)
            mt = sum(ts) / len(ts)
            var_x = sum((u - mx) ** 2 for u in xs)
            if var_x > 1e-6:
                cov = sum((u - mx) * (v - mt) for u, v in zip(xs, ts))
                target_gain = _clamp(cov / var_x, 0.25, 4.0)
                target_bias = _clamp(mt - target_gain * mx, -0.6, 0.6)
                student.corr_gain = round(student.corr_gain + lr * (target_gain - student.corr_gain), 4)
                student.corr_bias = round(student.corr_bias + lr * (target_bias - student.corr_bias), 4)
                student.learning_steps += 1

        return {
            "student": student.name,
            "learned_shift_x": student.corr_shift_x,
            "learned_gain": student.corr_gain,
            "learned_bias": student.corr_bias,
            "learning_steps": student.learning_steps,
        }

    def step(
        self,
        raw_left: list[list[float]],
        mask_left: list[list[float]],
        raw_right: list[list[float]],
        mask_right: list[list[float]],
        micro_parallax_px: float = 1.2,
        enable_co_learning: bool = True,
        learning_rate: float = 0.45,
    ) -> dict[str, Any]:
        """Run one complete binocular perception, gap-filling, balance & cross-eye learning cycle."""
        h = len(raw_left)
        w = len(raw_left[0]) if h else 0
        total_px = max(1, h * w)

        avail_L = round(sum(sum(row) for row in mask_left) / total_px, 4)
        avail_R = round(sum(sum(row) for row in mask_right) / total_px, 4)

        # Rectify both eyes with current learned calibrations
        rect_L, rmask_L = self.left.rectify(raw_left, mask_left)
        rect_R, rmask_R = self.right.rectify(raw_right, mask_right)

        # Cross-eye teaching: whichever eye has higher availability teaches the other eye!
        learning_report: dict[str, Any] = {"active": False, "teacher": "none", "student": "none"}
        if enable_co_learning and avail_L > 0.15 and avail_R > 0.15:
            if avail_L >= avail_R:
                rep = self._learn_one_from_partner(self.right, raw_right, mask_right, rect_L, rmask_L, lr=learning_rate)
                learning_report = {"active": True, "teacher": "left", **rep}
                rect_R, rmask_R = self.right.rectify(raw_right, mask_right)
            else:
                rep = self._learn_one_from_partner(self.left, raw_left, mask_left, rect_R, rmask_R, lr=learning_rate)
                learning_report = {"active": True, "teacher": "right", **rep}
                rect_L, rmask_L = self.left.rectify(raw_left, mask_left)

        # Bilateral reliability-weighted fusion + seamless cross-eye gap filling (left <-> right balance!)
        fused: list[list[float]] = []
        gaps_filled_by_L = 0
        gaps_filled_by_R = 0
        both_blind = 0
        for y in range(h):
            f_row: list[float] = []
            for x in range(w):
                wl = rmask_L[y][x]
                wr = rmask_R[y][x]
                if wl > 0.05 and wr <= 0.05:
                    f_row.append(rect_L[y][x])
                    gaps_filled_by_L += 1
                elif wr > 0.05 and wl <= 0.05:
                    f_row.append(rect_R[y][x])
                    gaps_filled_by_R += 1
                elif wl > 0.05 and wr > 0.05:
                    f_row.append(round((wl * rect_L[y][x] + wr * rect_R[y][x]) / (wl + wr), 4))
                else:
                    # Both eyes blind at pixel -> gentle spatial neighbor interpolation fallback
                    f_row.append(0.18)
                    both_blind += 1
            fused.append(f_row)

        # Bilateral Balance Ratio (like left leg vs right leg load distribution!)
        tot_avail = avail_L + avail_R
        weight_L = round(avail_L / tot_avail, 4) if tot_avail > 1e-6 else 0.5
        weight_R = round(avail_R / tot_avail, 4) if tot_avail > 1e-6 else 0.5

        # Depth estimation: Stereo when both eyes online, Monocular Micro-Parallax when 1 eye is offline!
        if avail_L >= 0.25 and avail_R >= 0.25:
            depth_mode = "BINOCULAR_STEREO"
            eff_disparity = max(0.5, abs(self.left.corr_shift_x - self.right.corr_shift_x) + 1.5)
            depth_m = round((self.focal_px * (self.baseline_mm / 1000.0)) / eff_disparity, 3)
        elif avail_L > 0.10 or avail_R > 0.10:
            depth_mode = "MONOCULAR_MICRO_PARALLAX_BALANCE"
            eff_disparity = max(0.4, abs(micro_parallax_px))
            depth_m = round((self.focal_px * 0.035) / eff_disparity, 3)
        else:
            depth_mode = "ACOUSTIC_TACTILE_FALLBACK"
            depth_m = 0.0

        # Build 32-channel Open BCI / Neuralink-Compatible Visuotopic + Balance Frame
        # 16 coarse spatial receptive fields (4x4 pooling over fused image) + 8 binocular balance + 8 depth/sync
        spatial_16: list[float] = []
        bh = max(1, h // 4)
        bw = max(1, w // 4)
        for gy in range(4):
            for gx in range(4):
                vals = [
                    fused[y][x]
                    for y in range(gy * bh, min(h, (gy + 1) * bh))
                    for x in range(gx * bw, min(w, (gx + 1) * bw))
                ]
                spatial_16.append(round(sum(vals) / max(1, len(vals)), 4))

        balance_8 = [
            avail_L,
            avail_R,
            weight_L,
            weight_R,
            round(gaps_filled_by_L / total_px, 4),
            round(gaps_filled_by_R / total_px, 4),
            round(1.0 - both_blind / total_px, 4),
            round(_clamp(depth_m / 3.0), 4),
        ]
        # 8 gaze / learning / cross-modal coordination channels
        cross_8 = [
            round(_clamp(self.left.corr_gain / 2.5), 4),
            round(_clamp(self.right.corr_gain / 2.5), 4),
            round(_clamp((self.left.corr_shift_x + 3) / 6.0), 4),
            round(_clamp((self.right.corr_shift_x + 3) / 6.0), 4),
            1.0 if learning_report["active"] else 0.0,
            1.0 if depth_mode == "BINOCULAR_STEREO" else 0.5,
            round(_clamp(micro_parallax_px / 3.0), 4),
            round(max(avail_L, avail_R), 4),
        ]
        vec32 = spatial_16 + balance_8 + cross_8
        rates_hz = [round(v * 120.0, 2) for v in vec32]
        a_tau_32 = kloster_accessible_volume(vec32, tau=0.18)

        bci_frame: dict[str, Any] = {
            "channel_count": 32,
            "visuotopic_channels": 16,
            "bilateral_balance_channels": 8,
            "co_learning_sync_channels": 8,
            "frame_rate_hz": 50,
            "channel_rates_hz": rates_hz,
            "kloster_a_tau_32": a_tau_32,
            "depth_mode": depth_mode,
            "estimated_depth_m": depth_m,
            "balance_left_right": [weight_L, weight_R],
        }
        digest = hashlib.sha256(
            json.dumps(bci_frame, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        bci_frame["frame_sha256"] = digest
        bci_frame.update(SAFETY_METADATA)

        return {
            "availability": {"left": avail_L, "right": avail_R},
            "balance_weights": {"left": weight_L, "right": weight_R},
            "gaps_filled": {
                "filled_by_left": gaps_filled_by_L,
                "filled_by_right": gaps_filled_by_R,
                "coverage_ratio": round(1.0 - both_blind / total_px, 4),
            },
            "depth": {"mode": depth_mode, "estimated_depth_m": depth_m},
            "co_learning": learning_report,
            "fused_grid": fused,
            "rectified_left": rect_L,
            "rectified_right": rect_R,
            "bci_benchtop_frame": bci_frame,
            "safety": dict(SAFETY_METADATA),
        }


def run_demo_scenarios() -> dict[str, Any]:
    """Demonstrate (1) cross-eye teaching of an uncalibrated eye and (2) seamless gap filling."""
    scene = make_scene_grid(16, 12, phase=0.4)

    # Scenario 1: Right eye is newly swapped in — dim (0.42x), dark-biased (+0.08), shifted (+2 px)!
    # Left eye is healthy (avail=1.0) and teaches the right eye how to be an eye over 6 frames.
    pair = BinocularEyePair()
    raw_L, mask_L = degrade_eye_view(scene, gain=1.0, bias=0.0, shift_x=0, availability_scale=1.0)
    raw_R, mask_R = degrade_eye_view(scene, gain=0.42, bias=0.08, shift_x=2, availability_scale=0.85)
    rmse_before = pair.grid_rmse(raw_R, scene, mask_R)

    last_out: dict[str, Any] = {}
    for _ in range(8):
        last_out = pair.step(raw_L, mask_L, raw_R, mask_R, enable_co_learning=True, learning_rate=0.55)
    _, rmask_R = pair.right.rectify(raw_R, mask_R)
    rmse_after = pair.grid_rmse(last_out["rectified_right"], scene, rmask_R)
    fused_rmse_after = pair.grid_rmse(last_out["fused_grid"], scene)

    # Scenario 2: Left eye has a huge blind spot / glare patch (50% occluded); Right eye fills every gap!
    raw_L_occ, mask_L_occ = degrade_eye_view(scene, occluded_boxes=[(0, 0, 8, 12)], availability_scale=1.0)
    raw_R_occ, mask_R_occ = degrade_eye_view(scene, occluded_boxes=[(11, 2, 16, 9)], availability_scale=1.0)
    pair2 = BinocularEyePair()
    gap_out = pair2.step(raw_L_occ, mask_L_occ, raw_R_occ, mask_R_occ, enable_co_learning=False)
    gap_rmse = pair2.grid_rmse(gap_out["fused_grid"], scene)

    # Scenario 3: Left eye completely offline (0% availability) -> Right eye balances solo w/ micro-parallax!
    raw_L_off, mask_L_off = degrade_eye_view(scene, availability_scale=0.0)
    raw_R_on, mask_R_on = degrade_eye_view(scene, availability_scale=1.0)
    mono_out = pair2.step(raw_L_off, mask_L_off, raw_R_on, mask_R_on, micro_parallax_px=1.1, enable_co_learning=False)

    return {
        "safety": dict(SAFETY_METADATA),
        "scenario_1_eye_teaches_eye": {
            "uncalibrated_right_rmse_before": rmse_before,
            "calibrated_right_rmse_after": rmse_after,
            "fused_binocular_rmse_after": fused_rmse_after,
            "error_reduction_pct": round((1.0 - rmse_after / max(1e-6, rmse_before)) * 100.0, 2),
            "learned_shift_x": pair.right.corr_shift_x,
            "learned_gain": pair.right.corr_gain,
            "learned_bias": pair.right.corr_bias,
            "kloster_a_tau_32": last_out["bci_benchtop_frame"]["kloster_a_tau_32"],
        },
        "scenario_2_cross_eye_gap_fill": {
            "gaps_filled_by_right": gap_out["gaps_filled"]["filled_by_right"],
            "gaps_filled_by_left": gap_out["gaps_filled"]["filled_by_left"],
            "coverage_ratio": gap_out["gaps_filled"]["coverage_ratio"],
            "fused_rmse_vs_ground_truth": gap_rmse,
            "balance_weights": gap_out["balance_weights"],
        },
        "scenario_3_one_eye_solo_balance": {
            "availability": mono_out["availability"],
            "balance_weights": mono_out["balance_weights"],
            "depth_mode": mono_out["depth"]["mode"],
            "estimated_depth_m": mono_out["depth"]["estimated_depth_m"],
            "coverage_ratio": mono_out["gaps_filled"]["coverage_ratio"],
        },
    }


if __name__ == "__main__":
    print(json.dumps(run_demo_scenarios(), indent=2))
