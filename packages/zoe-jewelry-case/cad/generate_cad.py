"""Master M2 CAD pipeline orchestrator for zoe-jewelry-case.

Runs end-to-end from cad/cad_spec.json:
1. Build 6 watertight 2-manifold binary .STL files (cad/stl/*.stl)
2. Build 2 pure-stdlib AC1009 .DXF drawings (cad/dxf/*.dxf)
3. Build 7 parametric .SCAD sources (cad/scad/*.scad)
4. Compute & write TOLERANCE_STACKUP.{json,txt}, BOM.{csv,txt}, and PRINT_GUIDE.txt
5. Render 2400x1600 300 DPI Z-buffered STL verification sheet (cad/cad_preview_sheet.png)
6. Run full verify_cad checks and fail fast on any defect.
"""

from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from cad import dxf_generator, render_preview, scad_generator, stl_builder, verify_cad


def _r5_banner(spec: dict[str, Any]) -> list[str]:
    r5 = spec["r5_safety"]
    fl = r5["safety_flags"]
    return [
        "================================================================================",
        f"R5 SAFETY FRAMING: {r5['framing']}",
        r5["clinical_oversight_notice"],
        (
            "Safety Flags: "
            f"medical_device_cleared={fl['medical_device_cleared']}, "
            f"clinical_action_authorized={fl['clinical_action_authorized']}, "
            f"cure_claim={fl['cure_claim']}, "
            f"sentience_claimed={fl['sentience_claimed']}, "
            f"executed={fl['executed']}, "
            f"tokens_used={fl['tokens_used']}"
        ),
        "Electrical Bench Limit: 5V DC <= 500 mA PTC polyfuse only. Zero autonomous actuation.",
        "================================================================================",
    ]


def write_tolerance_stackup(spec: dict[str, Any], cad_dir: Path) -> None:
    bay = spec["bayonet_standard"]
    tp = spec["tray_packing"]
    r5 = spec["r5_safety"]

    xy_tol = 0.15
    z_tol = 0.12
    lid_xy_tol = 0.20

    def rss(tols: list[float]) -> float:
        return math.sqrt(sum(t * t for t in tols))

    # 1. Spigot-to-Throat radial clearance: (D_throat - D_spigot)/2 = (58.6 - 58.0)/2 = 0.300 mm
    nom1 = (bay["throat_id_mm"] - bay["spigot_od_mm"]) * 0.5
    wc1 = 0.5 * (xy_tol + xy_tol)
    rss1 = 0.5 * rss([xy_tol, xy_tol])

    # 2. Lug-Tip-to-Pocket radial clearance: (D_pocket - D_lug_od)/2 = (66.0 - 65.2)/2 = 0.400 mm
    nom2 = (bay["pocket_id_mm"] - bay["lug_od_mm"]) * 0.5
    wc2 = 0.5 * (xy_tol + xy_tol)
    rss2 = 0.5 * rss([xy_tol, xy_tol])

    # 3. Lug radial shear engagement: (D_lug_od - D_throat)/2 = (65.2 - 58.6)/2 = 3.300 mm
    nom3 = (bay["lug_od_mm"] - bay["throat_id_mm"]) * 0.5
    wc3 = 0.5 * (xy_tol + xy_tol)
    rss3 = 0.5 * rss([xy_tol, xy_tol])

    # 4. Axial lug-to-groove clearance: H_groove - t_lug = 4.2 - 3.6 = 0.600 mm
    nom4 = bay["groove_height_mm"] - bay["lug_thickness_mm"]
    wc4 = z_tol + z_tol
    rss4 = rss([z_tol, z_tol])

    # 5. Poka-Yoke Keying interference: (40 deg - 36 deg) arc at R_mean = 30.95 mm
    r_mean = 0.5 * (bay["throat_id_mm"] * 0.5 + bay["lug_od_mm"] * 0.5)
    nom5 = math.radians(40.0 - 36.0) * r_mean
    wc5 = 2.0 * (xy_tol + xy_tol)  # edge uncertainty both sides
    rss5 = rss([xy_tol, xy_tol, xy_tol, xy_tol])

    # 6. Lid skirt to Tray cavity rim perimeter clearance: (210.0 - 209.3)/2 = 0.350 mm/side
    nom6 = (tp["tray_cavity_rim_od_mm"] - tp["lid_skirt_od_mm"]) * 0.5
    wc6 = 0.5 * (lid_xy_tol + lid_xy_tol)
    rss6 = 0.5 * rss([lid_xy_tol, lid_xy_tol])

    # 7. Pogo-pin axial compression stroke (2.00 mm rated, 1.00 mm nominal compression)
    nom7 = 1.000
    wc7 = z_tol + z_tol + 0.14  # part Z + PCB seating + pogo tol
    rss7 = rss([z_tol, z_tol, 0.14])

    stackups = [
        {
            "id": "spigot_throat_radial",
            "name": "Spigot-to-Throat Radial Clearance",
            "formula": "(D_throat - D_spigot) / 2",
            "nominal_mm": round(nom1, 3),
            "wc_min_mm": round(nom1 - wc1, 3),
            "wc_max_mm": round(nom1 + wc1, 3),
            "rss_min_mm": round(nom1 - rss1, 3),
            "rss_max_mm": round(nom1 + rss1, 3),
            "target_criterion": ">= 0.100 mm slip fit",
            "pass": (nom1 - wc1) >= 0.10,
        },
        {
            "id": "lug_pocket_radial",
            "name": "Lug-Tip-to-Pocket Radial Clearance",
            "formula": "(D_pocket - D_lug_od) / 2",
            "nominal_mm": round(nom2, 3),
            "wc_min_mm": round(nom2 - wc2, 3),
            "wc_max_mm": round(nom2 + wc2, 3),
            "rss_min_mm": round(nom2 - rss2, 3),
            "rss_max_mm": round(nom2 + rss2, 3),
            "target_criterion": ">= 0.150 mm free twist rotation",
            "pass": (nom2 - wc2) >= 0.15,
        },
        {
            "id": "lug_radial_shear",
            "name": "Lug Radial Shear Engagement",
            "formula": "(D_lug_od - D_throat) / 2",
            "nominal_mm": round(nom3, 3),
            "wc_min_mm": round(nom3 - wc3, 3),
            "wc_max_mm": round(nom3 + wc3, 3),
            "rss_min_mm": round(nom3 - rss3, 3),
            "rss_max_mm": round(nom3 + rss3, 3),
            "target_criterion": ">= 3.000 mm (>7 FDM perimeters)",
            "pass": (nom3 - wc3) >= 3.00,
        },
        {
            "id": "axial_lug_groove",
            "name": "Axial Lug-to-Groove Clearance",
            "formula": "H_groove - t_lug",
            "nominal_mm": round(nom4, 3),
            "wc_min_mm": round(nom4 - wc4, 3),
            "wc_max_mm": round(nom4 + wc4, 3),
            "rss_min_mm": round(nom4 - rss4, 3),
            "rss_max_mm": round(nom4 + rss4, 3),
            "target_criterion": ">= 0.200 mm clearance (preloaded by 1.0 mm wave washer)",
            "pass": (nom4 - wc4) >= 0.20,
        },
        {
            "id": "poka_yoke_keying_arc",
            "name": "Poka-Yoke Asymmetric Lug Keying Interference",
            "formula": "rad(40 - 36) * 30.95",
            "nominal_mm": round(nom5, 3),
            "wc_min_mm": round(nom5 - wc5, 3),
            "wc_max_mm": round(nom5 + wc5, 3),
            "rss_min_mm": round(nom5 - rss5, 3),
            "rss_max_mm": round(nom5 + rss5, 3),
            "target_criterion": ">= 1.000 mm positive wrong-slot interference",
            "pass": (nom5 - wc5) >= 1.00,
        },
        {
            "id": "lid_tray_perimeter",
            "name": "Lid Inner Skirt to Tray Rim Perimeter Clearance",
            "formula": "(tray_cavity_rim_od - lid_skirt_od) / 2",
            "nominal_mm": round(nom6, 3),
            "wc_min_mm": round(nom6 - wc6, 3),
            "wc_max_mm": round(nom6 + wc6, 3),
            "rss_min_mm": round(nom6 - rss6, 3),
            "rss_max_mm": round(nom6 + rss6, 3),
            "target_criterion": ">= 0.100 mm per-side closure clearance",
            "pass": (nom6 - wc6) >= 0.10,
        },
        {
            "id": "pogo_pin_stroke",
            "name": "ZJC-BUS-6 Pogo Pin Axial Compression Stroke",
            "formula": "Z_stroke_nom ± tol",
            "nominal_mm": round(nom7, 3),
            "wc_min_mm": round(nom7 - wc7, 3),
            "wc_max_mm": round(nom7 + wc7, 3),
            "rss_min_mm": round(nom7 - rss7, 3),
            "rss_max_mm": round(nom7 + rss7, 3),
            "target_criterion": "within [0.400, 1.800] mm of 2.00 mm rated stroke",
            "pass": (nom7 - wc7) >= 0.40 and (nom7 + wc7) <= 1.80,
        },
    ]

    b1, b2, b3, b4, b5 = tp["bays"]
    row1_x = b1["inner_mm"][0] + tp["divider_mm"] + b2["inner_mm"][0]
    row2_x = b3["inner_mm"][0] + tp["divider_mm"] + b4["inner_mm"][0] + tp["divider_mm"] + b5["inner_mm"][0]
    col_y = b1["inner_mm"][1] + tp["divider_mm"] + b3["inner_mm"][1]
    torso_z_top = tp["floor_mm"] + b1["packed_dims_mm"][2]
    lid_skirt_z_bot = tp["tray_outer_mm"][2] - tp["lid_skirt_drop_mm"]
    cavity_x = tp["internal_cavity_mm"][0]
    cavity_y = tp["internal_cavity_mm"][1]
    min_collar_gap, min_collar_pair, n_port_pairs = verify_cad.compute_min_collar_rim_gap(spec)
    collar_limit_mm = 5.0

    tray_packing_checks = [
        {
            "id": "row1_x_sum",
            "description": (
                f"Bay 1 ({b1['inner_mm'][0]:.1f}) + {tp['divider_mm']:.1f} divider + "
                f"Bay 2 ({b2['inner_mm'][0]:.1f}) <= {cavity_x:.1f} mm cavity"
            ),
            "value_mm": round(row1_x, 2),
            "limit_mm": cavity_x,
            "pass": abs(row1_x - cavity_x) <= 0.05,
        },
        {
            "id": "row2_x_sum",
            "description": (
                f"Bay 3 ({b3['inner_mm'][0]:.1f}) + {tp['divider_mm']:.1f} + "
                f"Bay 4 ({b4['inner_mm'][0]:.1f}) + {tp['divider_mm']:.1f} + "
                f"Bay 5 ({b5['inner_mm'][0]:.1f}) <= {cavity_x:.1f} mm cavity"
            ),
            "value_mm": round(row2_x, 2),
            "limit_mm": cavity_x,
            "pass": abs(row2_x - cavity_x) <= 0.05,
        },
        {
            "id": "col_y_sum",
            "description": (
                f"Lower row ({b1['inner_mm'][1]:.1f}) + {tp['divider_mm']:.1f} divider + "
                f"Upper row ({b3['inner_mm'][1]:.1f}) <= {cavity_y:.1f} mm cavity"
            ),
            "value_mm": round(col_y, 2),
            "limit_mm": cavity_y,
            "pass": abs(col_y - cavity_y) <= 0.05,
        },
        {
            "id": "lid_skirt_over_torso_z",
            "description": (
                f"Torso top Z ({torso_z_top:.1f} mm) clears Lid {tp['lid_skirt_drop_mm']:.1f} mm "
                f"skirt bottom ({lid_skirt_z_bot:.1f} mm) by {lid_skirt_z_bot - torso_z_top:.2f} mm"
            ),
            "value_mm": round(lid_skirt_z_bot - torso_z_top, 2),
            "limit_mm": 1.0,
            "pass": (lid_skirt_z_bot - torso_z_top) >= 1.0,
        },
        {
            "id": "torso_min_collar_rim_gap",
            "description": (
                f"Minimum 3D collar rim clearance across all {n_port_pairs} "
                f"Torso Hub port pairs ({min_collar_pair})"
            ),
            "value_mm": round(min_collar_gap, 3),
            "limit_mm": collar_limit_mm,
            "pass": bool(min_collar_gap >= collar_limit_mm),
        },
    ]

    payload = {
        "standard": spec["standard"],
        "bus_standard": spec["bus_standard"],
        "process_assumptions": {
            "nozzle_mm": spec["fdm_nozzle_mm"],
            "layer_height_mm": spec["fdm_layer_mm"],
            "xy_tol_mm": xy_tol,
            "z_tol_mm": z_tol,
        },
        "electrical_bench_limit": "5V DC <= 500 mA PTC polyfuse only. Zero autonomous actuation.",
        "r5_disclaimer": r5["framing"],
        "clinical_oversight_notice": r5["clinical_oversight_notice"],
        "safety_flags": r5["safety_flags"],
        "stackups": stackups,
        "tray_packing_checks": tray_packing_checks,
    }
    (cad_dir / "TOLERANCE_STACKUP.json").write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )

    lines = _r5_banner(spec)
    lines.extend(
        [
            "",
            "ZOE JEWELRY CASE — RIGOROUS TOLERANCE STACK-UP REPORT",
            f"Standard: {spec['standard']} / {spec['bus_standard']} | Process: 0.40 mm Nozzle, 0.20 mm Layer",
            f"Assumed FDM Process Capability: XY = +/- {xy_tol:.2f} mm, Z = +/- {z_tol:.2f} mm",
            "",
            "1. BAYONET, LID & ELECTRICAL STACK-UPS (mm)",
            "-" * 80,
            f"{'Check Name':44s} {'Nom':>7s} {'WC Range':>17s} {'RSS Range':>17s} {'Status':>7s}",
            "-" * 80,
        ]
    )
    for st in stackups:
        wc_s = f"[{st['wc_min_mm']:.3f}, {st['wc_max_mm']:.3f}]"
        rss_s = f"[{st['rss_min_mm']:.3f}, {st['rss_max_mm']:.3f}]"
        lines.append(
            f"{st['name'][:43]:44s} {st['nominal_mm']:7.3f} {wc_s:>17s} {rss_s:>17s} {'PASS' if st['pass'] else 'FAIL':>7s}"
        )
    lines.extend(["", "2. RECONCILED 5-BAY TRAY PACKING & 7-PORT COLLAR CLEARANCE", "-" * 80])
    for pc in tray_packing_checks:
        lines.append(f"- [{ 'PASS' if pc['pass'] else 'FAIL' }] {pc['description']} -> {pc['value_mm']} mm")
    lines.extend(["", *_r5_banner(spec)])
    (cad_dir / "TOLERANCE_STACKUP.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_bom(spec: dict[str, Any], cad_dir: Path) -> None:
    rows = [
        ("P01", "Printed", "jewelry_case_tray", "PETG / PLA+ (195 g)", "1", "pcs", "4.30", "4.30", "216x216x108 mm 5-bay organizer tray"),
        ("P02", "Printed", "jewelry_case_lid", "PETG / PLA+ (75 g)", "1", "pcs", "1.65", "1.65", "216x216x32 mm lid with 3.5 mm locating skirt"),
        ("P03", "Printed", "torso_docking_hub", "PETG (145 g)", "1", "pcs", "3.20", "3.20", "104x100x164 mm 7-port ZJC-BAY-72-3L hub"),
        ("P04", "Printed", "cognitive_brain_puck", "PETG (38 g)", "1", "pcs", "0.85", "0.85", "74x74x44 mm 9-petal hermit-shell puck"),
        ("P05", "Printed", "sensory_head_dome", "PETG (48 g)", "1", "pcs", "1.05", "1.05", "74x74x64 mm stereo + acoustic + 2x4 Braille"),
        ("P06", "Printed", "limb_spine_coupler_ring", "PETG (18 g ea = 90 g)", "5", "pcs", "0.40", "2.00", "72x72x24 mm Spine + Arm L/R + Leg L/R"),
        ("H01", "Fastener", "M3x20 mm SHCS Hinge Pin", "SS304 DIN 912", "2", "pcs", "0.15", "0.30", "Coaxial flush rear tray/lid hinge pins"),
        ("H02", "Fastener", "M3 Nylon Locknut", "SS304 DIN 985", "2", "pcs", "0.08", "0.16", "Captive hinge pin retention"),
        ("H03", "Fastener", "M3x10 mm SHCS Flange Bolt", "SS304 DIN 912", "20", "pcs", "0.09", "1.80", "4x per limb/spine coupler flange (PCD 38 mm)"),
        ("H04", "Fastener", "M3x5x4 mm Heat-Set Insert", "Brass Knurled", "20", "pcs", "0.12", "2.40", "Distal module interface mounting"),
        ("H05", "Compliance", "Wave-Washer Anti-Rattle Shim", "TPU-95A / Silicone 60x52x1.0", "6", "pcs", "0.35", "2.10", "Preloads 0.60 mm axial lug clearance"),
        ("H06", "Latch", "N52 Alignment Magnet", "NdFeB 6x2 mm Disc", "12", "pcs", "0.18", "2.16", "Optional front lid latch assist"),
        ("E01", "Electrical", "Spring Pogo Pin (ZJC-BUS-6)", "Gold-plated 1.5 mm x 2.0 mm stroke", "42", "pcs", "0.25", "10.50", "7 ports x 6 pins on R=26.5 mm ring"),
        ("E02", "Electrical", "Bayonet Contact Pad", "Copper/Brass 5x3 mm", "30", "pcs", "0.10", "3.00", "5 modules x 6 recessed pads (GND First-Make)"),
        ("E03", "Electrical", "USB-C 5V Bench Power Breakout", "5V <= 500 mA PTC Polyfuse", "1", "pcs", "3.50", "3.50", "Strict R5 educational bench power cap"),
        ("E04", "Electrical", "Silicone Hookup Wire Harness", "26 AWG 6-Color Stranded", "3.0", "m", "0.80", "2.40", "Internal Ø48 mm plenum bus routing"),
    ]

    csv_path = cad_dir / "BOM.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["item_id", "category", "part_name", "spec_or_material", "qty", "unit", "est_unit_cost_usd", "est_subtotal_usd", "notes"])
        writer.writerows(rows)
        r5 = spec["r5_safety"]
        fl = r5["safety_flags"]
        writer.writerow(["META-R5", "Safety", "Research Framing", r5["framing"], "0", "flag", "0.00", "0.00", r5["clinical_oversight_notice"]])
        writer.writerow([
            "META-FLAGS",
            "Safety",
            "Governance Flags",
            "5V <= 500 mA PTC Limit",
            "0",
            "flag",
            "0.00",
            "0.00",
            (
                f"medical_device_cleared={fl['medical_device_cleared']}; "
                f"clinical_action_authorized={fl['clinical_action_authorized']}; "
                f"cure_claim={fl['cure_claim']}; "
                f"sentience_claimed={fl['sentience_claimed']}; "
                f"executed={fl['executed']}; "
                f"tokens_used={fl['tokens_used']}"
            ),
        ])

    total_cost = sum(float(r[7]) for r in rows)
    txt_lines = _r5_banner(spec)
    txt_lines.extend(
        [
            "",
            "ZOE JEWELRY CASE — BILL OF MATERIALS (BOM)",
            f"Printed Parts Total: 10 pcs (591 g PETG/PLA+) | Estimated Complete Kit Cost: ${total_cost:.2f} USD",
            "",
            f"{'ID':5s} {'Cat':11s} {'Part':28s} {'Qty':>4s} {'Unit':4s} {'Sub($)':>7s}  {'Specification / Notes'}",
            "-" * 96,
        ]
    )
    for r in rows:
        txt_lines.append(f"{r[0]:5s} {r[1]:11s} {r[2]:28s} {r[4]:>4s} {r[5]:4s} {r[7]:>7s}  {r[3]} — {r[8]}")
    txt_lines.extend(["", *_r5_banner(spec)])
    (cad_dir / "BOM.txt").write_text("\n".join(txt_lines) + "\n", encoding="utf-8")


def write_print_guide(spec: dict[str, Any], repo_root: Path) -> None:
    lines = _r5_banner(spec)
    lines.extend(
        [
            "",
            "ZOE JEWELRY CASE — 3D PRINTING, POST-PROCESSING & BENCH ASSEMBLY GUIDE",
            "",
            "1. PRINT-BED ENVELOPE & RECOMMENDED SLICER SETTINGS",
            "--------------------------------------------------------------------------------",
            "- Minimum Print Volume: 220 x 220 x 220 mm (largest part: 216.0 x 216.0 x 108.0 mm).",
            "- Nozzle: 0.40 mm brass or hardened steel.",
            "- Layer Height: 0.20 mm (0.16 mm optional for sensory_head_dome 2x4 Braille dots).",
            "- Material:",
            "  * PETG recommended for bayonet parts (torso_docking_hub, cognitive_brain_puck,",
            "    sensory_head_dome, limb_spine_coupler_ring) for 50 deg detent compliance.",
            "  * PETG or PLA+ acceptable for jewelry_case_tray and jewelry_case_lid.",
            "- Walls & Infill:",
            "  * Bayonet / structural parts: 4 perimeters (1.6 mm), 25% gyroid infill, 5 top/bottom.",
            "  * Tray & Lid: 3 perimeters (1.2 mm), 15% gyroid infill.",
            "",
            "2. PART-BY-PART ORIENTATION & SUPPORT MAP",
            "--------------------------------------------------------------------------------",
            "1) jewelry_case_tray.stl (216 x 216 x 108 mm, Qty 1):",
            "   - Flat on floor Z=0. Zero supports required (rear hinge bores bridge 3.4 mm).",
            "2) jewelry_case_lid.stl (216 x 216 x 32 mm, Qty 1):",
            "   - Print inverted (crown Z=32 flat on bed) OR upright with snug skirt supports.",
            "   - Recommended: flat on top crown face with minor tree supports on 3.5 mm skirt.",
            "3) torso_docking_hub.stl (104 x 100 x 164 mm, Qty 1):",
            "   - Upright on flat bottom face Z=-82 mm.",
            "   - Enable touching-buildplate tree supports ONLY inside horizontal +/-X / +/-Y port",
            "     lip overhangs; block supports inside Ø48 mm plenum and ZJC-BUS-6 pin bores.",
            "4) cognitive_brain_puck.stl (74 x 74 x 44 mm, Qty 1):",
            "   - Male spigot Z=0 down on build plate; light brim recommended, minimal lug supports.",
            "5) sensory_head_dome.stl (74 x 74 x 64 mm, Qty 1):",
            "   - Male spigot Z=0 down on build plate; +Y front face vertical so 2x4 Braille",
            "     tactile dots (+0.6 mm relief) and stereo lens steps print crisply.",
            "6) limb_spine_coupler_ring.stl (72 x 72 x 24 mm, Qty 5):",
            "   - Male spigot Z=0 down on build plate; 4x M3 & 2x dowel vertical bores clean.",
            "",
            "3. POST-PROCESSING, POKA-YOKE KEYING & DRY-FIT VERIFICATION",
            "--------------------------------------------------------------------------------",
            "- Deburr Z-seam blobs on bayonet lug flanks and female throat edges.",
            "- Verify Poka-Yoke Keying: Lug 0 (40 deg at 0 deg) MUST ONLY enter Slot 0 (46 deg).",
            "  Confirm Lug 0 physically rejects Slots 1 & 2 (36 deg).",
            "- Seat 1.0 mm TPU/silicone wave-washer at spigot shoulder, insert 12.0 mm, and",
            "  twist 50.0 deg CW until tactile detent clicks cleanly before 72.0 deg hard stop.",
            "- Verify simultaneous 8-part Tray packing (Bay 1 Torso, Bay 2 Coupler x1, Bay 3",
            "  Head, Bay 4 Brain, Bay 5 Couplers x4) and confirm Lid closes flush with 1.5 mm",
            "  clearance over Torso Hub.",
            "",
            "4. ELECTRICAL BENCH SAFETY & MULTIMETER PRE-POWER CHECK",
            "--------------------------------------------------------------------------------",
            "- Bench Power Cap: Regulated 5V DC USB-C supply with 500 mA PTC polyfuse ONLY.",
            "- Verify continuity BEFORE power-up: Pin 1 (GND, 100 deg pad) makes contact first at 42 deg CW twist,",
            "  Pin 2 (VBUS_5V, 160 deg pad) makes contact last at 45 deg CW twist (aligning with 50/110 deg pogo pins",
            "  at 50 deg CW lock) with >10 kOhm GND-to-VBUS.",
            "- Zero autonomous medical actuation; prototype is strictly non-clinical.",
            "",
            *_r5_banner(spec),
        ]
    )
    (repo_root / "PRINT_GUIDE.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    spec_path = REPO_ROOT / "cad" / "cad_spec.json"
    cad_dir = REPO_ROOT / "cad"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    stl_metrics = stl_builder.build_all_stls(spec, cad_dir / "stl")
    dxf_generator.generate_all_dxfs(spec, cad_dir / "dxf")
    scad_generator.generate_all_scads(spec, cad_dir / "scad")
    write_tolerance_stackup(spec, cad_dir)
    write_bom(spec, cad_dir)
    write_print_guide(spec, REPO_ROOT)

    pre_report = verify_cad.run_all_checks(REPO_ROOT)
    render_preview.render_preview_sheet(
        spec_path,
        pre_report["stl"]["parts"],
        cad_dir / "cad_preview_sheet.png",
        stl_dir=cad_dir / "stl",
        verification_report=pre_report,
    )

    final_report = verify_cad.run_all_checks(REPO_ROOT)
    print(json.dumps(final_report, indent=2))
    return 0 if final_report["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
