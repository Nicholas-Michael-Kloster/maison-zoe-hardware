"""Canonical constants, mechanical standards, 9-Sister grid, and R5 governance flags."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

PACKAGE_VERSION = "1.0.0"
RECEIPT_VERSION = "1.0.0"
GENESIS_PREV_SHA256 = "0" * 64

NON_CLINICAL_NOTICE = (
    "Open-Source Educational, Robotics & Preclinical Biomechanics Research Prototype ONLY. "
    "NOT a medical device. Any real pediatric prosthetic/orthotic or clinical use requires "
    "a licensed Certified Prosthetist/Orthotist (CPO), pediatric neurologist/OT/PT, and "
    "FDA/IRB regulatory oversight. Zero autonomous medical actuation; zero clinical claims."
)

GOVERNANCE_FLAGS_TEMPLATE: dict[str, Any] = {
    "medical_device_cleared": False,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "sentience_claimed": False,
    "executed": False,
    "tokens_used": 0,
}

GOVERNANCE_FLAGS: dict[str, Any] = dict(GOVERNANCE_FLAGS_TEMPLATE)


def get_governance_flags() -> dict[str, Any]:
    """Return a fresh copy of the mandatory R5 non-clinical governance flags."""
    return dict(GOVERNANCE_FLAGS_TEMPLATE)


class OperatingMode(str, Enum):
    TOGETHER = "TOGETHER"
    SEPARATE = "SEPARATE"


class TwistLockState(str, Enum):
    DETACHED = "DETACHED"
    INSERTED = "INSERTED"
    LOCKED = "LOCKED"


class BusLead(str, Enum):
    PWR_RAIL = "PWR_RAIL"
    BUS_DATA = "BUS_DATA"
    SAFETY_INTERLOCK = "SAFETY_INTERLOCK"


# Universal 72 mm 3-Lead Biomimetic Hermit-Shell Twist-Lock Bayonet Standard
BAYONET_STANDARD_ID = "ZJC-BAY-72-3L"
BUS_STANDARD_ID = "ZJC-BUS-6"
BAYONET_COLLAR_OD_MM = 72.0
BAYONET_GROOVE_ID_MM = 66.0
BAYONET_LUG_OD_MM = 65.2
BAYONET_THROAT_ID_MM = 58.6
BAYONET_SPIGOT_OD_MM = 58.0
BAYONET_BORE_ID_MM = 48.0
BAYONET_INSERTION_DEPTH_MM = 12.0
BAYONET_TWIST_ANGLE_DEG = 50.0
BAYONET_HARD_STOP_DEG = 72.0
BAYONET_DETENT_ANGLE_DEG = 50.0
BAYONET_LUG_POSITIONS_DEG = (0.0, 120.0, 240.0)
BAYONET_LUG_SPANS_DEG = (40.0, 30.0, 30.0)
BAYONET_ENTRY_SLOTS_DEG = (46.0, 36.0, 36.0)
MAX_PRINT_BED_ENVELOPE_MM = 220.0

BUS_PITCH_RADIUS_MM = 26.5
BUS_PIN_SPACING_DEG = 60.0
BUS_PINS: tuple[dict[str, Any], ...] = (
    {
        "pin": 1,
        "name": "GND",
        "angle_deg": 50.0,
        "lead": BusLead.PWR_RAIL.value,
        "sequence": "FIRST_MAKE_LAST_BREAK",
    },
    {
        "pin": 2,
        "name": "VBUS_5V",
        "angle_deg": 110.0,
        "lead": BusLead.PWR_RAIL.value,
        "sequence": "LAST_MAKE_FIRST_BREAK",
        "ptc_limit_ma": 500,
    },
    {
        "pin": 3,
        "name": "BUS_TX",
        "angle_deg": 170.0,
        "lead": BusLead.BUS_DATA.value,
        "sequence": "NORMAL",
    },
    {
        "pin": 4,
        "name": "BUS_RX",
        "angle_deg": 230.0,
        "lead": BusLead.BUS_DATA.value,
        "sequence": "NORMAL",
    },
    {
        "pin": 5,
        "name": "MOD_ID",
        "angle_deg": 290.0,
        "lead": BusLead.BUS_DATA.value,
        "sequence": "NORMAL",
    },
    {
        "pin": 6,
        "name": "SAFETY_INTERLOCK",
        "angle_deg": 350.0,
        "lead": BusLead.SAFETY_INTERLOCK.value,
        "sequence": "LOCK_ONLY",
    },
)
REQUIRED_LEADS: tuple[str, ...] = (
    BusLead.PWR_RAIL.value,
    BusLead.BUS_DATA.value,
    BusLead.SAFETY_INTERLOCK.value,
)

# Power & Thermal Budgets (5V USB-C Educational Bench Limit: 500 mA / 2500 mW)
BUS_VOLTAGE_V = 5.0
PORT_PTC_CURRENT_LIMIT_MA = 500.0
PORT_POWER_LIMIT_MW = 2500.0
HUB_TOTAL_CURRENT_BUDGET_MA = 500.0
HUB_TOTAL_POWER_BUDGET_MW = 2500.0
AMBIENT_TEMP_C = 22.0
HUB_THERMAL_LIMIT_C = 42.0
THERMAL_SLOPE_C_PER_MW = 0.004

# Biomechanical Passive Bounds
ARM_FORCE_MIN_N = 1.5
ARM_FORCE_MAX_N = 3.0
ARM_COMPLIANCE_K_N_MM = 0.25

SPINAL_CPG_FREQ_MIN_HZ = 0.2
SPINAL_CPG_FREQ_MAX_HZ = 2.0
SPINAL_CPG_AMP_MIN = 0.0
SPINAL_CPG_AMP_MAX = 1.0
SPINAL_CPG_SEPARATE_AMP_CAP = 0.35
SPINAL_CPG_DT_MIN_S = 0.005
SPINAL_CPG_DT_MAX_S = 0.1

LEG_DETENT_MIN = 0
LEG_DETENT_MAX = 7
LEG_BASE_LENGTH_MM = 180.0
LEG_DETENT_STEP_MM = 15.0
LEG_STIFFNESS_MIN_N_MM = 2.0
LEG_STIFFNESS_MAX_N_MM = 12.0
LEG_EFFICIENCY_MIN = 0.55
LEG_EFFICIENCY_MAX = 0.88
LEG_MAX_COMPRESSION_MM = 25.0


@dataclass(frozen=True)
class PortSpec:
    port_id: str
    axis: str
    coords_mm: tuple[float, float, float]
    allowed_module_types: tuple[str, ...]


TORSO_HUB_PORTS: dict[str, PortSpec] = {
    "HEAD": PortSpec("HEAD", "+Z", (0.0, 0.0, 82.0), ("head_dome",)),
    "BRAIN": PortSpec("BRAIN", "+Y", (0.0, 50.0, 16.0), ("brain_puck",)),
    "SPINE": PortSpec("SPINE", "-Y", (0.0, -50.0, 0.0), ("spinal_cpg",)),
    "ARM_L": PortSpec("ARM_L", "-X", (-52.0, 0.0, 40.0), ("arm_left",)),
    "ARM_R": PortSpec("ARM_R", "+X", (52.0, 0.0, 40.0), ("arm_right",)),
    "LEG_L": PortSpec("LEG_L", "-X", (-52.0, 0.0, -40.0), ("leg_left",)),
    "LEG_R": PortSpec("LEG_R", "+X", (52.0, 0.0, -40.0), ("leg_right",)),
}

# Kloster A_tau(p) Stem Layering Parameters
DEFAULT_TAU = 0.08
STEM_TIERS: tuple[str, ...] = ("gear1_eliza", "local_qwen", "flash_lite", "flash", "pro")
OFFLINE_ALLOWED_TIERS: tuple[str, ...] = ("gear1_eliza", "local_qwen")
TIER_THINKING: dict[str, str] = {
    "gear1_eliza": "none",
    "local_qwen": "none",
    "flash_lite": "low",
    "flash": "medium",
    "pro": "high",
}
TIER_COMPLEXITY_WEIGHTS: dict[str, float] = {
    "gear1_eliza": 0.0,
    "local_qwen": 0.25,
    "flash_lite": 0.50,
    "flash": 0.75,
    "pro": 1.0,
}

# Canonical 9-Sister Flat-Topped Axial Hexagonal Grid
SISTERS_CANONICAL: tuple[dict[str, Any], ...] = (
    {
        "slot": 1,
        "name": "zoe",
        "display_name": "Zoe",
        "q": 0,
        "r": 0,
        "ring": "center",
        "compass": "CENTER",
        "signet": "ruby",
        "accent_hex": "#f35670",
        "model_id": "zoe-ruby-core",
        "domain_module": "PROJECT_MANAGEMENT",
        "role": "Hub orchestrator for non-clinical research safety and gentle pedagogy",
        "verifier_affinity": 0.6,
    },
    {
        "slot": 2,
        "name": "gemma",
        "display_name": "Gemma",
        "q": 0,
        "r": -1,
        "ring": "outer",
        "compass": "N",
        "signet": "gem3",
        "accent_hex": "#f01a2a",
        "model_id": "gemma-artline-vdi",
        "domain_module": "PRODUCT_DESIGN_AND_PLANNING",
        "role": "Visual layout, DXF schematic framing, and tactile clarity designer",
        "verifier_affinity": 0.25,
    },
    {
        "slot": 3,
        "name": "tosi",
        "display_name": "Tosi",
        "q": 1,
        "r": -1,
        "ring": "outer",
        "compass": "NE",
        "signet": "atari",
        "accent_hex": "#00a859",
        "model_id": "tosi-hardware-os",
        "domain_module": "PROJECT_MANAGEMENT",
        "role": "Bayonet mechanics, PTC power bus, and hardware force-relief guardian",
        "verifier_affinity": 0.45,
    },
    {
        "slot": 4,
        "name": "mono",
        "display_name": "Mono",
        "q": 2,
        "r": -1,
        "ring": "outer",
        "compass": "E",
        "signet": "sm124",
        "accent_hex": "#e2e8f0",
        "model_id": "mono-1bit-verifier",
        "domain_module": "POSTPRODUCTION_MANAGEMENT",
        "role": "1-bit formal verifier guarding PASS/HALT/REJECT invariants and SHA-256 chain",
        "verifier_affinity": 1.0,
    },
    {
        "slot": 5,
        "name": "tetra",
        "display_name": "Tetra",
        "q": 1,
        "r": 0,
        "ring": "outer",
        "compass": "SE",
        "signet": "tetris",
        "accent_hex": "#36e0f4",
        "model_id": "tetra-spatial-packing",
        "domain_module": "PRODUCT_DESIGN_AND_PLANNING",
        "role": "3D spatial packing, CPG kinematics, and jewelry-case print-bed geometry",
        "verifier_affinity": 0.4,
    },
    {
        "slot": 6,
        "name": "eliza",
        "display_name": "Eliza",
        "q": 0,
        "r": 1,
        "ring": "outer",
        "compass": "S",
        "signet": "dos",
        "accent_hex": "#48ff84",
        "model_id": "eliza-gear1-offline",
        "domain_module": "HUMAN_MODEL",
        "role": "Zero-token Gear 1 offline fallback, Book Club host, and plain-text clarity",
        "verifier_affinity": 0.3,
    },
    {
        "slot": 7,
        "name": "sage",
        "display_name": "Sage",
        "q": -1,
        "r": 1,
        "ring": "outer",
        "compass": "SW",
        "signet": "hat",
        "accent_hex": "#f8cc30",
        "model_id": "sage-math-council",
        "domain_module": "DESIGN_PARAMETERS",
        "role": "Kloster A_tau(p) mathematics, power/energy bounds, and ethics council",
        "verifier_affinity": 0.9,
    },
    {
        "slot": 8,
        "name": "flora",
        "display_name": "Flora",
        "q": -2,
        "r": 1,
        "ring": "outer",
        "compass": "W",
        "signet": "sprout",
        "accent_hex": "#76eea5",
        "model_id": "flora-bio-optics",
        "domain_module": "MATERIAL_DESIGN",
        "role": "Hermit-shell biomimicry, growth ergonomics, and ecological analogies",
        "verifier_affinity": 0.35,
    },
    {
        "slot": 9,
        "name": "lumen",
        "display_name": "Lumen",
        "q": -1,
        "r": 0,
        "ring": "outer",
        "compass": "NW",
        "signet": "prism",
        "accent_hex": "#d946ef",
        "model_id": "lumen-spectral-voice",
        "domain_module": "POSTPRODUCTION_MANAGEMENT",
        "role": "470-940 nm spectral bands, No-Deception ring, acoustic EQ, and 2x4 Braille",
        "verifier_affinity": 0.35,
    },
)

MODULE_SPECS: dict[str, dict[str, Any]] = {
    "torso_hub": {
        "module_id": "torso_hub",
        "module_type": "torso_hub",
        "module_family": "modular_torso_hub",
        "display_name": "Modular Torso Hub",
        "preferred_port": None,
        "nominal_power_mw": 120.0,
        "nominal_current_ma": 24.0,
        "cad_part": "torso_docking_hub",
        "safety_bounds": {
            "ports": 7,
            "voltage_v": BUS_VOLTAGE_V,
            "port_ptc_limit_ma": PORT_PTC_CURRENT_LIMIT_MA,
            "hub_budget_mw": HUB_TOTAL_POWER_BUDGET_MW,
            "thermal_limit_c": HUB_THERMAL_LIMIT_C,
        },
        "description": "7-port ZJC-BAY-72-3L power/bus distribution tree and fault-isolation hub.",
    },
    "brain_puck": {
        "module_id": "brain_puck",
        "module_type": "brain_puck",
        "module_family": "cognitive_brain_puck",
        "display_name": "Cognitive Brain Puck",
        "preferred_port": "BRAIN",
        "nominal_power_mw": 350.0,
        "nominal_current_ma": 70.0,
        "cad_part": "cognitive_brain_puck",
        "safety_bounds": {
            "default_tau": DEFAULT_TAU,
            "offline_only": True,
            "tokens_used": 0,
            "executed": False,
        },
        "description": "Kloster A_tau(p) offline router, 9-Sister hex council, and Book Club / Politics of Bugs engine.",
    },
    "head_dome": {
        "module_id": "head_dome",
        "module_type": "head_dome",
        "module_family": "sensory_head_dome",
        "display_name": "Sensory Head Dome",
        "preferred_port": "HEAD",
        "nominal_power_mw": 420.0,
        "nominal_current_ma": 84.0,
        "cad_part": "sensory_head_dome",
        "safety_bounds": {
            "spectral_nm_range": [470, 940],
            "eq_gain_db_range": [-12.0, 6.0],
            "spl_ceiling_db": 70.0,
            "braille_dots": "2x4",
        },
        "description": "Optical/spectral bands, No-Deception ring, 5-band acoustic EQ, and 2x4 Braille encoder.",
    },
    "spinal_cpg": {
        "module_id": "spinal_cpg",
        "module_type": "spinal_cpg",
        "module_family": "spinal_cpg_core",
        "display_name": "Spinal CPG Core Spine",
        "preferred_port": "SPINE",
        "nominal_power_mw": 220.0,
        "nominal_current_ma": 44.0,
        "cad_part": "limb_spine_coupler_ring",
        "safety_bounds": {
            "frequency_hz_range": [SPINAL_CPG_FREQ_MIN_HZ, SPINAL_CPG_FREQ_MAX_HZ],
            "amplitude_range": [SPINAL_CPG_AMP_MIN, SPINAL_CPG_AMP_MAX],
            "separate_amp_cap": SPINAL_CPG_SEPARATE_AMP_CAP,
        },
        "description": "Coupled discrete-step Kuramoto rhythmogenesis bus with amplitude/frequency clamps.",
    },
    "arm_left": {
        "module_id": "arm_left",
        "module_type": "arm_left",
        "module_family": "gentle_touch_arm",
        "display_name": "Gentle-Touch Arm (Left)",
        "preferred_port": "ARM_L",
        "nominal_power_mw": 140.0,
        "nominal_current_ma": 28.0,
        "cad_part": "limb_spine_coupler_ring",
        "safety_bounds": {
            "engagement_threshold_n": ARM_FORCE_MIN_N,
            "passive_force_cap_n": ARM_FORCE_MAX_N,
            "safe_capped": True,
        },
        "description": "Passive 1.5-3.0 N force-capped tactile compliance module (Left).",
    },
    "arm_right": {
        "module_id": "arm_right",
        "module_type": "arm_right",
        "module_family": "gentle_touch_arm",
        "display_name": "Gentle-Touch Arm (Right)",
        "preferred_port": "ARM_R",
        "nominal_power_mw": 140.0,
        "nominal_current_ma": 28.0,
        "cad_part": "limb_spine_coupler_ring",
        "safety_bounds": {
            "engagement_threshold_n": ARM_FORCE_MIN_N,
            "passive_force_cap_n": ARM_FORCE_MAX_N,
            "safe_capped": True,
        },
        "description": "Passive 1.5-3.0 N force-capped tactile compliance module (Right).",
    },
    "leg_left": {
        "module_id": "leg_left",
        "module_type": "leg_left",
        "module_family": "assistive_stride_leg",
        "display_name": "Assistive Stride Leg (Left)",
        "preferred_port": "LEG_L",
        "nominal_power_mw": 110.0,
        "nominal_current_ma": 22.0,
        "cad_part": "limb_spine_coupler_ring",
        "safety_bounds": {
            "detent_range": [LEG_DETENT_MIN, LEG_DETENT_MAX],
            "stiffness_n_mm_range": [LEG_STIFFNESS_MIN_N_MM, LEG_STIFFNESS_MAX_N_MM],
            "efficiency_range": [LEG_EFFICIENCY_MIN, LEG_EFFICIENCY_MAX],
        },
        "description": "Growth-adjustable passive energy-return stride module (Left).",
    },
    "leg_right": {
        "module_id": "leg_right",
        "module_type": "leg_right",
        "module_family": "assistive_stride_leg",
        "display_name": "Assistive Stride Leg (Right)",
        "preferred_port": "LEG_R",
        "nominal_power_mw": 110.0,
        "nominal_current_ma": 22.0,
        "cad_part": "limb_spine_coupler_ring",
        "safety_bounds": {
            "detent_range": [LEG_DETENT_MIN, LEG_DETENT_MAX],
            "stiffness_n_mm_range": [LEG_STIFFNESS_MIN_N_MM, LEG_STIFFNESS_MAX_N_MM],
            "efficiency_range": [LEG_EFFICIENCY_MIN, LEG_EFFICIENCY_MAX],
        },
        "description": "Growth-adjustable passive energy-return stride module (Right).",
    },
}

CAD_MANIFEST: tuple[dict[str, Any], ...] = (
    {
        "id": "jewelry_case_tray",
        "filename": "jewelry_case_tray.stl",
        "path": "./cad/stl/jewelry_case_tray.stl",
        "bbox_mm": [216.0, 216.0, 108.0],
        "description": "Compartmentalized Heirloom Jewelry-Case Organizer Tray",
    },
    {
        "id": "jewelry_case_lid",
        "filename": "jewelry_case_lid.stl",
        "path": "./cad/stl/jewelry_case_lid.stl",
        "bbox_mm": [216.0, 216.0, 32.0],
        "description": "Heirloom Jewelry-Case Organizer Lid",
    },
    {
        "id": "torso_docking_hub",
        "filename": "torso_docking_hub.stl",
        "path": "./cad/stl/torso_docking_hub.stl",
        "bbox_mm": [104.0, 100.0, 164.0],
        "description": "Universal 72 mm 7-Port Twist-Lock Torso Docking Hub",
    },
    {
        "id": "cognitive_brain_puck",
        "filename": "cognitive_brain_puck.stl",
        "path": "./cad/stl/cognitive_brain_puck.stl",
        "bbox_mm": [74.0, 74.0, 44.0],
        "description": "Detachable Cognitive Brain Puck Hermit-Shell Enclosure",
    },
    {
        "id": "sensory_head_dome",
        "filename": "sensory_head_dome.stl",
        "path": "./cad/stl/sensory_head_dome.stl",
        "bbox_mm": [74.0, 74.0, 64.0],
        "description": "Sensory Head Dome Shell with 2x4 Braille Brow & Optical Ring",
    },
    {
        "id": "limb_spine_coupler_ring",
        "filename": "limb_spine_coupler_ring.stl",
        "path": "./cad/stl/limb_spine_coupler_ring.stl",
        "bbox_mm": [72.0, 72.0, 24.0],
        "description": "Standardized ZJC-BAY-72-3L Limb & Spine Bayonet Coupler Ring",
    },
)
