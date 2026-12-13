#!/usr/bin/env python3
"""Zoe Smart Biomechanical Textiles & Standard/Micro/Nano SIM-Pad Wearable System.

Pure Python stdlib biomechanical textile-skin interface simulator and modular
snap-in contact pad architecture uniting breathable, skin-safe clothing physics
with hot-swappable SIM-form-factor sensor/compute modules:

  - Laplace Garment Interface Pressure: P = T / R (tension T [N/m] / limb radius R [m]),
    converted to kPa and mmHg with strict child-safe comfort (< 20 mmHg) and capillary
    safety (< 32 mmHg) guardrails.
  - Anisotropic Knit/Weave Mechanics: warp/weft modulus, strain %, recovery, skin-fabric
    friction coefficient (mu), tangential shear stress (tau = mu * P), and moisture-vapor
    thermal breathability index across 4 gentle kid-friendly textile substrates.
  - 3-Tier SIM-Style Snap-In Textile Socket Standard (championed for growing kids):
      * STANDARD (25.0 x 15.0 mm) : Torso / Waistband / Footwear Midsole / Brain Bus
      * MICRO    (15.0 x 12.0 mm) : Forearm Sleeve / Knee Cuff / Collar Acoustic & Eye Bridge
      * NANO     (12.3 x  8.3 mm) : Fingertip 1.5-3.0 N Gentle-Touch Pad / Socks / Gloves
    Every tier shares the exact same 6-pad chamfer-keyed gold contact bus so modules can
    never be inserted backwards and scale cleanly as a child grows.

STRICT NON-CLINICAL / EDUCATIONAL RESEARCH NOTICE:
  medical_device_cleared = False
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
    "prototype_class": "open_educational_biomechanical_textile_research",
    "medical_device_cleared": False,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "sentience_claimed": False,
    "executed": False,
    "tokens_used": 0,
}

# Universal 3-tier SIM-card-scaled snap-in wearable socket standard (mm)
SIM_TIERS: dict[str, dict[str, Any]] = {
    "standard": {
        "name": "Standard SIM Textile Socket",
        "length_mm": 25.0,
        "width_mm": 15.0,
        "thickness_mm": 2.4,
        "chamfer_mm": 3.0,
        "contact_pads": ["VCC_3V3", "GND", "BUS_CLK", "BUS_DATA", "FORCE_CAP_SENSE", "ID_KEY"],
        "max_mass_g": 4.2,
        "zones": ["torso_vest", "waistband_hub", "footwear_midsole"],
        "modules": ["Cognitive Brain Puck Bus", "Jewelry-Case Torso Relay", "Footwear Stride IMU"],
    },
    "micro": {
        "name": "Micro SIM Textile Socket",
        "length_mm": 15.0,
        "width_mm": 12.0,
        "thickness_mm": 2.0,
        "chamfer_mm": 2.5,
        "contact_pads": ["VCC_3V3", "GND", "BUS_CLK", "BUS_DATA", "FORCE_CAP_SENSE", "ID_KEY"],
        "max_mass_g": 1.9,
        "zones": ["forearm_sleeve", "knee_cuff", "collar_bridge"],
        "modules": ["Acoustic Waveguide Preamp", "Binocular Eye Sync Node", "Spinal CPG Relay"],
    },
    "nano": {
        "name": "Nano SIM Textile Socket",
        "length_mm": 12.3,
        "width_mm": 8.3,
        "thickness_mm": 1.5,
        "chamfer_mm": 1.8,
        "contact_pads": ["VCC_3V3", "GND", "BUS_CLK", "BUS_DATA", "FORCE_CAP_SENSE", "ID_KEY"],
        "max_mass_g": 0.85,
        "zones": ["fingertip_glove", "pediatric_sock", "knuckle_flex_band"],
        "modules": ["1.5-3.0 N Gentle-Touch Cat-Petting Sensor", "ASL Sign Flex Gauge", "Sock Gait Toe-Off Pad"],
    },
}

# Original engineering parameter presets for 4 gentle wearable textiles
TEXTILE_LIBRARY: dict[str, dict[str, Any]] = {
    "organic_cotton_interlock": {
        "label": "Organic Combed Cotton Interlock (Everyday Tee / Sleeve)",
        "warp_modulus_n_per_m": 420.0,
        "weft_modulus_n_per_m": 260.0,
        "skin_friction_mu": 0.28,
        "mvtr_g_m2_day": 1450.0,   # high moisture-vapor breathability
        "elastic_recovery": 0.88,
        "child_softness_score": 0.96,
    },
    "bamboo_elastane_knit": {
        "label": "Bamboo-Elastane Soft Compression Knit (Arm / Leg Sleeve)",
        "warp_modulus_n_per_m": 310.0,
        "weft_modulus_n_per_m": 185.0,
        "skin_friction_mu": 0.21,
        "mvtr_g_m2_day": 1620.0,
        "elastic_recovery": 0.97,
        "child_softness_score": 0.98,
    },
    "merino_silk_botanical": {
        "label": "Breathable Merino-Silk Embroidered Weave (Heirloom Art Garment)",
        "warp_modulus_n_per_m": 540.0,
        "weft_modulus_n_per_m": 390.0,
        "skin_friction_mu": 0.24,
        "mvtr_g_m2_day": 1540.0,
        "elastic_recovery": 0.92,
        "child_softness_score": 0.95,
    },
    "spacer_mesh_footwear": {
        "label": "3D Breathable Spacer Mesh (Pediatric Sock / Footwear Liner)",
        "warp_modulus_n_per_m": 680.0,
        "weft_modulus_n_per_m": 480.0,
        "skin_friction_mu": 0.32,
        "mvtr_g_m2_day": 1880.0,
        "elastic_recovery": 0.94,
        "child_softness_score": 0.90,
    },
}

GARMENT_ZONES: dict[str, dict[str, Any]] = {
    "fingertip_glove": {"label": "Fingertip Gentle-Touch Glove", "default_radius_mm": 9.0, "recommended_sim": "nano", "max_comfort_mmhg": 16.0},
    "forearm_sleeve": {"label": "Pediatric Forearm Sleeve", "default_radius_mm": 32.0, "recommended_sim": "micro", "max_comfort_mmhg": 18.0},
    "pediatric_sock": {"label": "Biomechanical Gait Sock", "default_radius_mm": 36.0, "recommended_sim": "nano", "max_comfort_mmhg": 18.0},
    "knee_cuff": {"label": "Assistive Stride Knee Cuff", "default_radius_mm": 48.0, "recommended_sim": "micro", "max_comfort_mmhg": 20.0},
    "torso_vest": {"label": "Heirloom Jewelry-Case Torso Vest", "default_radius_mm": 115.0, "recommended_sim": "standard", "max_comfort_mmhg": 15.0},
    "footwear_midsole": {"label": "Footwear Biomechanical Midsole", "default_radius_mm": 55.0, "recommended_sim": "standard", "max_comfort_mmhg": 22.0},
}


def kloster_accessible_volume(weights: list[float], tau: float = 0.25) -> int:
    """Kloster Accessible Volume A_tau(p) = | { x in X : p(x) > tau } |."""
    return sum(1 for v in weights if v > tau)


def simulate_garment_skin_interface(
    textile_id: str = "bamboo_elastane_knit",
    zone_id: str = "forearm_sleeve",
    limb_radius_mm: float | None = None,
    circumferential_strain_pct: float = 12.0,
    sim_tier: str | None = None,
    ambient_humidity_pct: float = 45.0,
) -> dict[str, Any]:
    """Compute garment-skin interface pressure (Laplace P=T/R), shear friction, thermal comfort & SIM fit."""
    if textile_id not in TEXTILE_LIBRARY:
        raise ValueError(f"Unknown textile_id: {textile_id}")
    if zone_id not in GARMENT_ZONES:
        raise ValueError(f"Unknown zone_id: {zone_id}")

    tex = TEXTILE_LIBRARY[textile_id]
    zone = GARMENT_ZONES[zone_id]
    tier_key = sim_tier or zone["recommended_sim"]
    if tier_key not in SIM_TIERS:
        raise ValueError(f"Unknown sim_tier: {tier_key}")
    tier = SIM_TIERS[tier_key]

    r_mm = float(limb_radius_mm) if limb_radius_mm is not None else float(zone["default_radius_mm"])
    r_m = max(0.005, r_mm / 1000.0)
    strain = max(0.0, min(0.65, circumferential_strain_pct / 100.0))

    # Mildly nonlinear knit/weave weft tension T (N/m) around limb circumference
    e_weft = float(tex["weft_modulus_n_per_m"])
    tension_n_per_m = e_weft * strain * (1.0 + 0.65 * strain)

    # Laplace Law: P [Pa] = T [N/m] / R [m]; 1 mmHg = 133.322 Pa
    pressure_pa = tension_n_per_m / r_m
    pressure_kpa = pressure_pa / 1000.0
    pressure_mmhg = pressure_pa / 133.322

    # Tangential skin-fabric shear stress (kPa) during limb motion
    mu = float(tex["skin_friction_mu"])
    shear_kpa = pressure_kpa * mu

    # Pediatric comfort & capillary perfusion safety classification
    max_comfort = float(zone["max_comfort_mmhg"])
    if pressure_mmhg <= max_comfort and shear_kpa <= 0.75:
        comfort_band = "COMFY_CHILD_SAFE"
    elif pressure_mmhg <= 30.0:
        comfort_band = "SNUG_ATHLETIC_MONITOR"
    else:
        comfort_band = "EXCESSIVE_LOOSEN_FIT"

    # Breathability / moisture-vapor comfort (0..1)
    hum_factor = max(0.25, 1.0 - max(0.0, ambient_humidity_pct - 35.0) / 110.0)
    breathability = min(1.0, (float(tex["mvtr_g_m2_day"]) / 1800.0) * hum_factor)

    # Curvature fit check for the chosen SIM socket on this limb radius (arc sagitta < 1.8 mm feels flush!)
    half_chord = tier["width_mm"] / 2.0
    if r_mm > half_chord:
        sagitta_mm = r_mm - math.sqrt(r_mm * r_mm - half_chord * half_chord)
    else:
        sagitta_mm = tier["width_mm"] * 0.35
    sim_flush_fit = sagitta_mm <= 1.8

    # 8-channel normalized biomechanical comfort vector scored by Kloster A_tau(p)
    pressure_score = max(0.0, min(1.0, 1.0 - max(0.0, pressure_mmhg - 6.0) / 28.0))
    shear_score = max(0.0, min(1.0, 1.0 - shear_kpa / 1.5))
    flush_score = max(0.0, min(1.0, 1.0 - sagitta_mm / 3.0))
    comfort_vec8 = [
        round(pressure_score, 4),
        round(shear_score, 4),
        round(breathability, 4),
        round(float(tex["elastic_recovery"]), 4),
        round(float(tex["child_softness_score"]), 4),
        round(flush_score, 4),
        round(1.0 if comfort_band == "COMFY_CHILD_SAFE" else 0.45, 4),
        round(1.0 if sim_flush_fit else 0.35, 4),
    ]
    overall_comfort_pct = round((sum(comfort_vec8) / len(comfort_vec8)) * 100.0, 1)
    a_tau = kloster_accessible_volume(comfort_vec8, tau=0.65)

    receipt_core = {
        "textile_id": textile_id,
        "zone_id": zone_id,
        "sim_tier": tier_key,
        "limb_radius_mm": round(r_mm, 2),
        "strain_pct": round(strain * 100.0, 2),
        "pressure_mmhg": round(pressure_mmhg, 2),
        "shear_kpa": round(shear_kpa, 3),
        "sagitta_mm": round(sagitta_mm, 3),
        "comfort_band": comfort_band,
        "overall_comfort_pct": overall_comfort_pct,
        "kloster_a_tau_comfort": a_tau,
    }
    sha = hashlib.sha256(json.dumps(receipt_core, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()

    return {
        "textile": {"id": textile_id, **tex},
        "zone": {"id": zone_id, **zone, "limb_radius_mm": round(r_mm, 2)},
        "sim_socket": {"tier": tier_key, **tier, "arc_sagitta_mm": round(sagitta_mm, 3), "flush_fit": sim_flush_fit},
        "mechanics": {
            "circumferential_strain_pct": round(strain * 100.0, 2),
            "fabric_tension_n_per_m": round(tension_n_per_m, 2),
            "laplace_pressure_kpa": round(pressure_kpa, 3),
            "laplace_pressure_mmhg": round(pressure_mmhg, 2),
            "skin_shear_kpa": round(shear_kpa, 3),
            "breathability_index": round(breathability, 3),
            "comfort_band": comfort_band,
            "overall_comfort_pct": overall_comfort_pct,
            "kloster_a_tau_comfort": a_tau,
            "comfort_vector_8": comfort_vec8,
        },
        "receipt_sha256": sha,
        "safety": dict(SAFETY_METADATA),
    }


def run_wearable_suite_demo() -> dict[str, Any]:
    """Evaluate all 3 SIM tiers across everyday pediatric wearable zones."""
    cases = [
        ("torso_standard", "merino_silk_botanical", "torso_vest", 115.0, 8.0, "standard"),
        ("forearm_micro", "bamboo_elastane_knit", "forearm_sleeve", 32.0, 12.0, "micro"),
        ("fingertip_nano", "organic_cotton_interlock", "fingertip_glove", 9.0, 6.0, "nano"),
        ("sock_nano", "spacer_mesh_footwear", "pediatric_sock", 36.0, 10.0, "nano"),
    ]
    out: dict[str, Any] = {"safety": dict(SAFETY_METADATA), "cases": {}}
    for key, tex, zone, rad, st, tier in cases:
        res = simulate_garment_skin_interface(tex, zone, rad, st, tier)
        out["cases"][key] = {
            "sim_tier": tier,
            "dims_mm": f"{res['sim_socket']['length_mm']}x{res['sim_socket']['width_mm']}",
            "pressure_mmhg": res["mechanics"]["laplace_pressure_mmhg"],
            "shear_kpa": res["mechanics"]["skin_shear_kpa"],
            "arc_sagitta_mm": res["sim_socket"]["arc_sagitta_mm"],
            "flush_fit": res["sim_socket"]["flush_fit"],
            "comfort_band": res["mechanics"]["comfort_band"],
            "overall_comfort_pct": res["mechanics"]["overall_comfort_pct"],
            "kloster_a_tau_comfort": res["mechanics"]["kloster_a_tau_comfort"],
        }
    return out


if __name__ == "__main__":
    print(json.dumps(run_wearable_suite_demo(), indent=2))
