#!/usr/bin/env python3
"""Build zero-CDN assets/js/cad_bundle.js for zoe-gentle-stride web pages.

Embeds R5 safety metadata, 4-stage anthropometric + structural load specs,
real binary STL meshes (base64), CPG + Kloster A_tau(p) simulation presets,
and BOM data so index.html and viewer.html operate identically over both
http:// and file:// with zero external network requests.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from gentle_stride.anthropometry import (  # noqa: E402
    GROWTH_STAGES,
    compute_structural_loads,
)
from gentle_stride.cad_parts import PART_NAMES, derive_stage_geometry  # noqa: E402
from gentle_stride.cpg_sim import run_simulation  # noqa: E402
from gentle_stride.safety import build_safety_metadata  # noqa: E402

PART_META: dict[str, dict[str, str]] = {
    "telescoping_outer_strut": {
        "label": "Telescoping Outer Strut (D-Profile)",
        "color_hex": "#4a7ba7",
        "material": "PETG-CF / 6061-T6 Al",
        "slicer": "4 walls, 50% gyroid",
    },
    "telescoping_inner_pylon": {
        "label": "Telescoping Inner Pylon (10 mm Pitch)",
        "color_hex": "#b6c2ce",
        "material": "PETG-CF / 6061-T6 Al",
        "slicer": "5 walls, 60% gyroid",
    },
    "leaf_spring_foot_blade": {
        "label": "Leaf-Spring Foot Blade",
        "color_hex": "#4b5563",
        "material": "PA12-CF / Carbon-PETG",
        "slicer": "6 walls, 100% linear",
    },
    "knee_hinge_upper_clevis": {
        "label": "Knee Hinge Upper Clevis (0-deg Stop)",
        "color_hex": "#d49b35",
        "material": "PETG-CF / PA12-CF",
        "slicer": "6 walls, 100% infill",
    },
    "knee_hinge_lower_yoke": {
        "label": "Knee Hinge Lower Yoke + Damper",
        "color_hex": "#e8b64e",
        "material": "PETG-CF / PA12-CF",
        "slicer": "6 walls, 100% infill",
    },
    "knee_zero_pinch_guard": {
        "label": "Zero-Pinch Knee Guard (< 1.0 mm)",
        "color_hex": "#d95f43",
        "material": "PETG-CF / Tough PETG",
        "slicer": "4 walls, 40% gyroid",
    },
    "quick_release_coupler": {
        "label": "Quick-Release Coupler",
        "color_hex": "#2b908f",
        "material": "PETG-CF / PA12-CF",
        "slicer": "6 walls, 100% infill",
    },
    "calf_cuff_shell": {
        "label": "Calf Cuff Shell (+6.0 mm Liner)",
        "color_hex": "#5b8fb9",
        "material": "PETG",
        "slicer": "4 walls, 40% gyroid",
    },
    "thigh_cuff_shell": {
        "label": "Thigh Cuff Shell (+6.0 mm Liner)",
        "color_hex": "#6c9a8b",
        "material": "PETG",
        "slicer": "4 walls, 40% gyroid",
    },
}


def _assembly_offsets(spec) -> dict[str, list[float]]:
    g = derive_stage_geometry(spec)
    y_blade = round(
        g.r_socket_in + 4.5 + 2.8 + 0.5 * spec.blade_thickness_mm + spec.coupler_clearance_mm,
        3,
    )
    return {
        "telescoping_outer_strut": [0.0, 0.0, round(0.36 * spec.tibial_nom_mm, 2)],
        "telescoping_inner_pylon": [0.0, 0.0, 28.0],
        "leaf_spring_foot_blade": [0.0, y_blade, 0.0],
        "knee_hinge_upper_clevis": [0.0, 0.0, spec.tibial_nom_mm],
        "knee_hinge_lower_yoke": [0.0, 0.0, spec.tibial_nom_mm],
        "knee_zero_pinch_guard": [0.0, 0.0, spec.tibial_nom_mm],
        "quick_release_coupler": [0.0, 0.0, 18.0],
        "calf_cuff_shell": [0.0, 0.0, round(0.54 * spec.tibial_nom_mm, 2)],
        "thigh_cuff_shell": [0.0, 0.0, round(spec.tibial_nom_mm + 0.45 * spec.femoral_nom_mm, 2)],
    }


def _exploded_deltas() -> dict[str, list[float]]:
    return {
        "leaf_spring_foot_blade": [0.0, 46.0, -26.0],
        "quick_release_coupler": [0.0, 0.0, 22.0],
        "telescoping_inner_pylon": [0.0, -34.0, 48.0],
        "telescoping_outer_strut": [0.0, 28.0, 92.0],
        "calf_cuff_shell": [0.0, -68.0, 108.0],
        "knee_hinge_lower_yoke": [0.0, -28.0, 145.0],
        "knee_hinge_upper_clevis": [0.0, 24.0, 185.0],
        "knee_zero_pinch_guard": [0.0, 68.0, 185.0],
        "thigh_cuff_shell": [0.0, -56.0, 235.0],
    }


def build_bundle(repo_root: Path) -> Path:
    stl_root = repo_root / "cad" / "stl"
    stages: dict[str, Any] = {}
    sim_presets: dict[str, Any] = {}
    deltas = _exploded_deltas()

    for spec in GROWTH_STAGES:
        loads = compute_structural_loads(spec, dynamic_factor=3.0)
        asm_off = _assembly_offsets(spec)
        exp_off = {
            pname: [
                round(asm_off[pname][0] + deltas[pname][0], 3),
                round(asm_off[pname][1] + deltas[pname][1], 3),
                round(asm_off[pname][2] + deltas[pname][2], 3),
            ]
            for pname in PART_NAMES
        }
        stl_b64: dict[str, str] = {}
        for pname in PART_NAMES:
            stl_path = stl_root / spec.stage_id / f"{pname}.stl"
            if not stl_path.is_file():
                raise FileNotFoundError(f"Missing STL: {stl_path}")
            stl_b64[pname] = base64.b64encode(stl_path.read_bytes()).decode("ascii")

        stages[spec.stage_id] = {
            "stage_id": spec.stage_id,
            "label": spec.label,
            "age_min_yr": spec.age_min_yr,
            "age_max_yr": spec.age_max_yr,
            "rep_age_yr": spec.rep_age_yr,
            "mass_min_kg": spec.mass_min_kg,
            "mass_max_kg": spec.mass_max_kg,
            "design_mass_kg": spec.design_mass_kg,
            "tibial_nom_mm": spec.tibial_nom_mm,
            "femoral_nom_mm": spec.femoral_nom_mm,
            "foot_nom_mm": spec.foot_nom_mm,
            "cuff_calf_inner_diam_mm": spec.cuff_calf_inner_diam_mm,
            "cuff_thigh_inner_diam_mm": spec.cuff_thigh_inner_diam_mm,
            "nominal_cadence_hz": spec.nominal_cadence_hz,
            "outer_strut_od_mm": spec.outer_strut_od_mm,
            "inner_pylon_od_mm": spec.inner_pylon_od_mm,
            "pin_diam_mm": spec.pin_diam_mm,
            "blade_width_mm": spec.blade_width_mm,
            "blade_thickness_mm": spec.blade_thickness_mm,
            "loads": loads,
            "assembly_offsets": asm_off,
            "exploded_offsets": exp_off,
            "stl_b64": stl_b64,
        }
        sim_presets[spec.stage_id] = run_simulation(
            stage_id=spec.stage_id,
            duration_s=8.0,
            stumble_time_s=3.0,
            stumble_magnitude=0.65,
            tau=0.75,
        )

    parts = [
        {
            "name": pname,
            "label": PART_META[pname]["label"],
            "color_hex": PART_META[pname]["color_hex"],
            "material": PART_META[pname]["material"],
            "slicer": PART_META[pname]["slicer"],
        }
        for pname in PART_NAMES
    ]

    bom = {
        "printed_parts": [
            {
                "part": f"{pname}.stl",
                "qty": 1,
                "material": PART_META[pname]["material"],
                "slicer": PART_META[pname]["slicer"],
            }
            for pname in PART_NAMES
        ],
        "common_fasteners": [
            "2x M5 x 20 mm 304 SS SHCS + Nylock Nuts + Washers",
            "2x M4 x 16 mm 304 SS SHCS + Nylock Nuts",
            "2x M3 Retaining E-clips",
            "1x Shore 70A-80A Polyurethane/TPU Flexion Damper Plug",
            "2x 6.0 mm Breathable EVA/Neoprene Liners + 4x 25 mm Straps",
        ],
    }

    bundle = {
        "schema_version": "1.0.0",
        "safety": build_safety_metadata(hardware_output_emitted=False),
        "stages": stages,
        "parts": parts,
        "sim_presets": sim_presets,
        "bom": bom,
    }

    out_path = repo_root / "assets" / "js" / "cad_bundle.js"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload_json = json.dumps(bundle, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    js_content = (
        "/* Auto-generated by tools/build_web_bundle.py - Zero-CDN Offline Bundle */\n"
        f"window.ZOE_GENTLE_STRIDE_BUNDLE = {payload_json};\n"
    )
    out_path.write_text(js_content, encoding="utf-8")
    return out_path


if __name__ == "__main__":
    out = build_bundle(REPO_ROOT)
    print(f"Wrote {out} ({out.stat().st_size} bytes)")
