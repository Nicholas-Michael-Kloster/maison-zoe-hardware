"""Parametric OpenSCAD (.SCAD) source generator for zoe-jewelry-case M2.

Emits cad/scad/zjc_params.scad plus all 6 part .scad modules directly from
cad/cad_spec.json, mirroring the exact reconciled 5-bay Tray/Lid geometry,
ZJC-BAY-72-3L bayonet dimensions, ZJC-BUS-6 pinout, and 7-port Torso Hub.

Framing: Open-Source Educational, Robotics & Preclinical Biomechanics Research Prototype ONLY.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _r5_header(spec: dict[str, Any], title: str) -> str:
    r5 = spec["r5_safety"]
    fl = r5["safety_flags"]
    return "\n".join(
        [
            f"// {title}",
            f"// {r5['framing']}",
            f"// {r5['clinical_oversight_notice']}",
            (
                "// Safety Flags: "
                f"medical_device_cleared={fl['medical_device_cleared']}, "
                f"clinical_action_authorized={fl['clinical_action_authorized']}, "
                f"cure_claim={fl['cure_claim']}, "
                f"sentience_claimed={fl['sentience_claimed']}, "
                f"executed={fl['executed']}, "
                f"tokens_used={fl['tokens_used']}"
            ),
            "// Units: millimeters (mm) | Envelope: <= 220 x 220 x 220 mm",
            "",
        ]
    )


def generate_params_scad(spec: dict[str, Any]) -> str:
    bay = spec["bayonet_standard"]
    bus = bay["bus_6"]
    tp = spec["tray_packing"]
    hub = spec["torso_hub"]
    ports = spec["torso_ports"]
    bed = spec["bed_envelope_mm"]

    b1 = tp["bays"][0]
    b2 = tp["bays"][1]
    b3 = tp["bays"][2]
    b4 = tp["bays"][3]
    b5 = tp["bays"][4]

    lines = [
        _r5_header(spec, "zjc_params.scad — Single-Source Parametric Constants & Bayonet Primitives"),
        "$fn = 96;",
        "",
        "// Print-bed envelope",
        f"BED_MAX_X = {bed[0]};",
        f"BED_MAX_Y = {bed[1]};",
        f"BED_MAX_Z = {bed[2]};",
        f"FDM_LAYER_MM = {spec['fdm_layer_mm']};",
        f"FDM_NOZZLE_MM = {spec['fdm_nozzle_mm']};",
        "",
        "// ZJC-BAY-72-3L Bayonet Standard",
        f"BAY_COLLAR_OD = {bay['collar_od_mm']};",
        f"BAY_POCKET_ID = {bay['pocket_id_mm']};",
        f"BAY_LUG_OD = {bay['lug_od_mm']};",
        f"BAY_THROAT_ID = {bay['throat_id_mm']};",
        f"BAY_SPIGOT_OD = {bay['spigot_od_mm']};",
        f"BAY_BORE_ID = {bay['bore_id_mm']};",
        f"BAY_INSERT_DEPTH = {bay['insertion_depth_mm']};",
        f"BAY_LIP_THICKNESS = {bay['lip_thickness_mm']};",
        f"BAY_GROOVE_HEIGHT = {bay['groove_height_mm']};",
        f"BAY_LUG_THICKNESS = {bay['lug_thickness_mm']};",
        f"BAY_TWIST_CW_DEG = {bay['twist_cw_deg']};",
        f"BAY_HARD_STOP_DEG = {bay['hard_stop_deg']};",
        f"BUS6_PCD = {bus['pcd_mm']};",
        f"BUS6_PITCH_R = {bus['pitch_radius_mm']};",
        "",
        "// Reconciled 5-Bay Jewelry Case Tray & Lid",
        f"TRAY_W = {tp['tray_outer_mm'][0]};",
        f"TRAY_D = {tp['tray_outer_mm'][1]};",
        f"TRAY_H = {tp['tray_outer_mm'][2]};",
        f"LID_W = {tp['lid_outer_mm'][0]};",
        f"LID_D = {tp['lid_outer_mm'][1]};",
        f"LID_H = {tp['lid_outer_mm'][2]};",
        f"TRAY_WALL = {tp['wall_outer_mm']};",
        f"TRAY_FLOOR = {tp['floor_mm']};",
        f"TRAY_DIVIDER = {tp['divider_mm']};",
        f"TRAY_DIVIDER_TOP_Z = {tp['divider_top_z_mm']};",
        f"LID_SKIRT_OD = {tp['lid_skirt_od_mm']};",
        f"LID_SKIRT_WALL = {tp['lid_skirt_wall_mm']};",
        f"LID_SKIRT_DROP = {tp['lid_skirt_drop_mm']};",
        f"BAY1_W = {b1['inner_mm'][0]};",
        f"BAY1_D = {b1['inner_mm'][1]};",
        f"BAY2_W = {b2['inner_mm'][0]};",
        f"BAY2_D = {b2['inner_mm'][1]};",
        f"BAY3_W = {b3['inner_mm'][0]};",
        f"BAY3_D = {b3['inner_mm'][1]};",
        f"BAY4_W = {b4['inner_mm'][0]};",
        f"BAY4_D = {b4['inner_mm'][1]};",
        f"BAY5_W = {b5['inner_mm'][0]};",
        f"BAY5_D = {b5['inner_mm'][1]};",
        "",
        "// Torso Docking Hub & 7 Ports",
        f"HUB_BODY_W = {hub['body_mm'][0]};",
        f"HUB_BODY_D = {hub['body_mm'][1]};",
        f"HUB_BODY_H = {hub['body_mm'][2]};",
        f"HUB_CHAMFER_XY = {hub['corner_chamfer_xy_mm']};",
        f"HUB_BOSS_H = {hub['boss_height_mm']};",
        f"PORT_HEAD_POS = {ports['HEAD']['pos_mm']};",
        f"PORT_BRAIN_POS = {ports['BRAIN']['pos_mm']};",
        f"PORT_SPINE_POS = {ports['SPINE']['pos_mm']};",
        f"PORT_ARM_L_POS = {ports['ARM_L']['pos_mm']};",
        f"PORT_ARM_R_POS = {ports['ARM_R']['pos_mm']};",
        f"PORT_LEG_L_POS = {ports['LEG_L']['pos_mm']};",
        f"PORT_LEG_R_POS = {ports['LEG_R']['pos_mm']};",
        "",
        "// Shared ZJC-BAY-72-3L Parametric Modules",
        "module zjc_lug_sector(r_in, r_out, h, a_start, a_span) {",
        "    a_mid = a_start + a_span * 0.5;",
        "    a_end = a_start + a_span;",
        "    r_ext = r_out + 4.0;",
        "    intersection() {",
        "        difference() {",
        "            cylinder(h=h, r=r_out);",
        "            translate([0, 0, -0.1]) cylinder(h=h + 0.2, r=r_in);",
        "        }",
        "        translate([0, 0, -0.1])",
        "            linear_extrude(height=h + 0.2)",
        "                polygon([",
        "                    [0, 0],",
        "                    [r_ext * cos(a_start), r_ext * sin(a_start)],",
        "                    [r_ext * cos(a_mid), r_ext * sin(a_mid)],",
        "                    [r_ext * cos(a_end), r_ext * sin(a_end)]",
        "                ]);",
        "    }",
        "}",
        "",
        "module zjc_bus6_pad_pockets() {",
        "    pad_angs = [100, 160, 220, 280, 340, 40];",
        "    pad_spans = [16, 10, 12, 12, 12, 8];",
        "    for (i = [0 : 5]) {",
        "        ang = pad_angs[i];",
        "        span = pad_spans[i];",
        "        translate([0, 0, -0.05])",
        "            zjc_lug_sector(BUS6_PITCH_R - 1.4, BUS6_PITCH_R + 1.4, 0.85, ang - span * 0.5, span);",
        "    }",
        "}",
        "",
        "module zjc_male_bayonet_spigot() {",
        "    difference() {",
        "        union() {",
        "            cylinder(h=BAY_INSERT_DEPTH, d=BAY_SPIGOT_OD);",
        "            translate([0, 0, 4.4]) {",
        "                zjc_lug_sector(BAY_SPIGOT_OD * 0.5 - 0.5, BAY_LUG_OD * 0.5, BAY_LUG_THICKNESS, -20, 40);",
        "                zjc_lug_sector(BAY_SPIGOT_OD * 0.5 - 0.5, BAY_LUG_OD * 0.5, BAY_LUG_THICKNESS, 105, 30);",
        "                zjc_lug_sector(BAY_SPIGOT_OD * 0.5 - 0.5, BAY_LUG_OD * 0.5, BAY_LUG_THICKNESS, 225, 30);",
        "            }",
        "        }",
        "        translate([0, 0, -0.1]) cylinder(h=BAY_INSERT_DEPTH + 0.2, d=BAY_BORE_ID);",
        "        translate([0, 0, 4.35]) {",
        "            zjc_lug_sector(32.0, BAY_LUG_OD * 0.5 + 0.5, BAY_LUG_THICKNESS + 0.1, -2.5, 5.0);",
        "            zjc_lug_sector(32.0, BAY_LUG_OD * 0.5 + 0.5, BAY_LUG_THICKNESS + 0.1, 117.5, 5.0);",
        "            zjc_lug_sector(32.0, BAY_LUG_OD * 0.5 + 0.5, BAY_LUG_THICKNESS + 0.1, 237.5, 5.0);",
        "        }",
        "        zjc_bus6_pad_pockets();",
        "    }",
        "}",
        "",
        "module zjc_female_bayonet_cavity(depth_total=12.3) {",
        "    difference() {",
        "        union() {",
        "            translate([0, 0, -0.1]) cylinder(h=depth_total + 0.2, d=BAY_BORE_ID);",
        "            translate([0, 0, depth_total - 12.3]) {",
        "                cylinder(h=12.4, d=BAY_THROAT_ID);",
        "                translate([0, 0, 12.3 - 3.5]) {",
        "                    zjc_lug_sector(BAY_THROAT_ID * 0.5 - 0.2, BAY_POCKET_ID * 0.5, 3.7, -23, 46);",
        "                    zjc_lug_sector(BAY_THROAT_ID * 0.5 - 0.2, BAY_POCKET_ID * 0.5, 3.7, 102, 36);",
        "                    zjc_lug_sector(BAY_THROAT_ID * 0.5 - 0.2, BAY_POCKET_ID * 0.5, 3.7, 222, 36);",
        "                }",
        "                translate([0, 0, 12.3 - 7.82])",
        "                    cylinder(h=BAY_GROOVE_HEIGHT, d=BAY_POCKET_ID);",
        "            }",
        "        }",
        "        // CW hard stop walls (28.5, 148.5, 263.5 deg, 7 deg span) & CW detents (310, 70, 190 deg)",
        "        translate([0, 0, depth_total - 7.85]) {",
        "            zjc_lug_sector(BAY_THROAT_ID * 0.5, BAY_POCKET_ID * 0.5 + 0.2, BAY_GROOVE_HEIGHT + 0.06, 25.0, 7.0);",
        "            zjc_lug_sector(BAY_THROAT_ID * 0.5, BAY_POCKET_ID * 0.5 + 0.2, BAY_GROOVE_HEIGHT + 0.06, 145.0, 7.0);",
        "            zjc_lug_sector(BAY_THROAT_ID * 0.5, BAY_POCKET_ID * 0.5 + 0.2, BAY_GROOVE_HEIGHT + 0.06, 260.0, 7.0);",
        "            zjc_lug_sector(32.5, BAY_POCKET_ID * 0.5 + 0.2, BAY_GROOVE_HEIGHT + 0.06, 309.0, 2.0);",
        "            zjc_lug_sector(32.5, BAY_POCKET_ID * 0.5 + 0.2, BAY_GROOVE_HEIGHT + 0.06, 69.0, 2.0);",
        "            zjc_lug_sector(32.5, BAY_POCKET_ID * 0.5 + 0.2, BAY_GROOVE_HEIGHT + 0.06, 189.0, 2.0);",
        "        }",
        "    }",
        "}",
        "",
        "module zjc_female_bayonet_socket(depth_total=12.3) {",
        "    difference() {",
        "        cylinder(h=depth_total, d=BAY_COLLAR_OD);",
        "        zjc_female_bayonet_cavity(depth_total=depth_total);",
        "    }",
        "}",
        "",
    ]
    return "\n".join(lines)


def generate_part_scads(spec: dict[str, Any]) -> dict[str, str]:
    files: dict[str, str] = {}

    files["jewelry_case_tray.scad"] = "\n".join(
        [
            _r5_header(spec, "jewelry_case_tray.scad — 216x216x108 mm 5-Bay Organizer Tray"),
            "include <zjc_params.scad>;",
            "",
            "module jewelry_case_tray() {",
            "    difference() {",
            "        union() {",
            "            difference() {",
            "                cube([TRAY_W, TRAY_D, TRAY_H]);",
            "                translate([TRAY_WALL, TRAY_WALL, TRAY_FLOOR])",
            "                    cube([TRAY_W - 2*TRAY_WALL, TRAY_D - 2*TRAY_WALL, TRAY_H]);",
            "            }",
            "            // Row divider (Y=108.4..110.8) stopping at Z=100.0 below 3.5 mm lid skirt",
            "            translate([TRAY_WALL, TRAY_WALL + BAY1_D, TRAY_FLOOR])",
            "                cube([TRAY_W - 2*TRAY_WALL, TRAY_DIVIDER, TRAY_DIVIDER_TOP_Z - TRAY_FLOOR]);",
            "            // Lower Bay1/Bay2 divider",
            "            translate([TRAY_WALL + BAY1_W, TRAY_WALL, TRAY_FLOOR])",
            "                cube([TRAY_DIVIDER, BAY1_D, TRAY_DIVIDER_TOP_Z - TRAY_FLOOR]);",
            "            // Upper Bay3/Bay4 & Bay4/Bay5 dividers",
            "            translate([TRAY_WALL + BAY3_W, TRAY_WALL + BAY1_D + TRAY_DIVIDER, TRAY_FLOOR])",
            "                cube([TRAY_DIVIDER, BAY3_D, TRAY_DIVIDER_TOP_Z - TRAY_FLOOR]);",
            "            translate([TRAY_WALL + BAY3_W + TRAY_DIVIDER + BAY4_W, TRAY_WALL + BAY1_D + TRAY_DIVIDER, TRAY_FLOOR])",
            "                cube([TRAY_DIVIDER, BAY3_D, TRAY_DIVIDER_TOP_Z - TRAY_FLOOR]);",
            "            // Rear M3 hinge reinforcement blocks",
            "            for (hx = [40.0, 160.0]) {",
            "                translate([hx, 210.0, 96.0]) cube([16.0, 6.0, 12.0]);",
            "            }",
            "        }",
            "        // Hinge tongue slots & M3 pin bores",
            "        for (hx = [44.0, 164.0]) {",
            "            translate([hx, 209.9, 99.0]) cube([8.0, 6.2, 10.0]);",
            "            translate([hx - 4.5, 213.0, 104.0]) rotate([0, 90, 0]) cylinder(h=17.0, d=3.4);",
            "        }",
            "        // Front snap recess",
            "        translate([96.0, -0.1, TRAY_DIVIDER_TOP_Z]) cube([24.0, 1.6, 8.2]);",
            "    }",
            "}",
            "",
            "jewelry_case_tray();",
            "",
        ]
    )

    files["jewelry_case_lid.scad"] = "\n".join(
        [
            _r5_header(spec, "jewelry_case_lid.scad — 216x216x32 mm Hinged Lid with 3.5 mm Skirt"),
            "include <zjc_params.scad>;",
            "",
            "module jewelry_case_lid() {",
            "    sk_off = (LID_W - LID_SKIRT_OD) * 0.5;",
            "    difference() {",
            "        union() {",
            "            // Main lid shell (Z=8..32)",
            "            translate([0, 0, 8.0])",
            "                difference() {",
            "                    cube([LID_W, LID_D, LID_H - 8.0]);",
            "                    translate([TRAY_WALL, TRAY_WALL, -0.1])",
            "                        cube([LID_W - 2*TRAY_WALL, LID_D - 2*TRAY_WALL, LID_H - 8.0 - TRAY_WALL + 0.1]);",
            "                }",
            "            // 2.40 mm internal flange ledge bridging skirt solidly to outer walls (Z=8.0..10.4)",
            "            translate([TRAY_WALL, TRAY_WALL, 8.0])",
            "                difference() {",
            "                    cube([LID_W - 2*TRAY_WALL, LID_D - 2*TRAY_WALL, 2.4]);",
            "                    translate([sk_off + LID_SKIRT_WALL - TRAY_WALL, sk_off + LID_SKIRT_WALL - TRAY_WALL, -0.1])",
            "                        cube([LID_SKIRT_OD - 2*LID_SKIRT_WALL, LID_SKIRT_OD - 2*LID_SKIRT_WALL, 2.6]);",
            "                }",
            "            // 3.5 mm locating skirt (Z=4.5..8.0, 0.35 mm perimeter clearance)",
            "            translate([sk_off, sk_off, 8.0 - LID_SKIRT_DROP])",
            "                difference() {",
            "                    cube([LID_SKIRT_OD, LID_SKIRT_OD, LID_SKIRT_DROP]);",
            "                    translate([LID_SKIRT_WALL, LID_SKIRT_WALL, -0.1])",
            "                        cube([LID_SKIRT_OD - 2*LID_SKIRT_WALL, LID_SKIRT_OD - 2*LID_SKIRT_WALL, LID_SKIRT_DROP + 0.2]);",
            "                }",
            "            // Rear M3 hinge tongues (Z=0..8.0)",
            "            for (hx = [44.3, 164.3]) {",
            "                translate([hx, 210.25, 0.0]) cube([7.4, 5.25, 8.0]);",
            "            }",
            "            // Front snap thumb tab (0.30 mm clearance vs Y=1.5 tray recess)",
            "            translate([96.5, 0.0, 4.5]) cube([23.0, 1.2, 3.5]);",
            "        }",
            "        // Notch locating skirt around hinge blocks (strictly capped at Z <= 8.0)",
            "        for (hx = [39.0, 159.0]) {",
            "            translate([hx, 209.0, 4.4]) cube([18.0, 4.0, 3.6]);",
            "        }",
            "        // M3 hinge pin bores",
            "        for (hx = [44.0, 164.0]) {",
            "            translate([hx, 213.0, 4.0]) rotate([0, 90, 0]) cylinder(h=8.0, d=3.4);",
            "        }",
            "        // Engraved research identifier on lid crown",
            "        translate([LID_W * 0.5, LID_D * 0.5, LID_H - 0.8])",
            "            linear_extrude(height=1.0)",
            "                text(\"ZJC-72 RESEARCH\", size=12, halign=\"center\", valign=\"center\");",
            "    }",
            "}",
            "",
            "jewelry_case_lid();",
            "",
        ]
    )

    files["torso_docking_hub.scad"] = "\n".join(
        [
            _r5_header(spec, "torso_docking_hub.scad — 104x100x164 mm 7-Port Universal Docking Hub"),
            "include <zjc_params.scad>;",
            "",
            "module chamfered_box_xy(w, d, h, c) {",
            "    linear_extrude(height=h)",
            "        polygon([",
            "            [ w/2, -d/2 + c], [ w/2,  d/2 - c],",
            "            [ w/2 - c,  d/2], [-w/2 + c,  d/2],",
            "            [-w/2,  d/2 - c], [-w/2, -d/2 + c],",
            "            [-w/2 + c, -d/2], [ w/2 - c, -d/2]",
            "        ]);",
            "}",
            "",
            "module torso_docking_hub() {",
            "    difference() {",
            "        union() {",
            "            translate([0, 0, -82.0]) chamfered_box_xy(HUB_BODY_W, HUB_BODY_D, HUB_BODY_H, HUB_CHAMFER_XY);",
            "            // 7 explicit ZJC-BAY-72-3L female bayonet sockets (HEAD, BRAIN, SPINE, ARM_R, LEG_R, ARM_L, LEG_L)",
            "            translate([0, 0, 69.7]) zjc_female_bayonet_socket(depth_total=12.3);",
            "            translate([0, 28.0, 16.0]) rotate([-90, 0, 0]) rotate([0, 0, 180]) zjc_female_bayonet_socket(depth_total=22.0);",
            "            translate([0, -28.0, 0.0]) rotate([90, 0, 0]) zjc_female_bayonet_socket(depth_total=22.0);",
            "            translate([28.0, 0.0, 40.0]) rotate([90, 0, 90]) zjc_female_bayonet_socket(depth_total=24.0);",
            "            translate([28.0, 0.0, -40.0]) rotate([90, 0, 90]) zjc_female_bayonet_socket(depth_total=24.0);",
            "            translate([-28.0, 0.0, 40.0]) rotate([90, 0, -90]) zjc_female_bayonet_socket(depth_total=24.0);",
            "            translate([-28.0, 0.0, -40.0]) rotate([90, 0, -90]) zjc_female_bayonet_socket(depth_total=24.0);",
            "        }",
            "        // Internal 56x56x140 mm wiring & telemetry plenum (Z in [-70.3, +69.7])",
            "        translate([0, 0, -70.3]) chamfered_box_xy(56.0, 56.0, 140.0, 2.0);",
            "        // 7x ZJC-BAY-72-3L socket cavities & Ø48 mm plenum conduits",
            "        translate([0, 0, 69.7]) zjc_female_bayonet_cavity(depth_total=12.3);",
            "        translate([0, 28.0, 16.0]) rotate([-90, 0, 0]) rotate([0, 0, 180]) zjc_female_bayonet_cavity(depth_total=22.0);",
            "        translate([0, -28.0, 0.0]) rotate([90, 0, 0]) zjc_female_bayonet_cavity(depth_total=22.0);",
            "        translate([28.0, 0.0, 40.0]) rotate([90, 0, 90]) zjc_female_bayonet_cavity(depth_total=24.0);",
            "        translate([28.0, 0.0, -40.0]) rotate([90, 0, 90]) zjc_female_bayonet_cavity(depth_total=24.0);",
            "        translate([-28.0, 0.0, 40.0]) rotate([90, 0, -90]) zjc_female_bayonet_cavity(depth_total=24.0);",
            "        translate([-28.0, 0.0, -40.0]) rotate([90, 0, -90]) zjc_female_bayonet_cavity(depth_total=24.0);",
            "    }",
            "}",
            "",
            "torso_docking_hub();",
            "",
        ]
    )

    files["cognitive_brain_puck.scad"] = "\n".join(
        [
            _r5_header(spec, "cognitive_brain_puck.scad — 74x74x44 mm 9-Petal Hermit-Shell Enclosure"),
            "include <zjc_params.scad>;",
            "",
            "module cognitive_brain_puck() {",
            "    difference() {",
            "        union() {",
            "            zjc_male_bayonet_spigot();",
            "            translate([0, 0, BAY_INSERT_DEPTH]) {",
            "                cylinder(h=6.0, d1=68.0, d2=74.0);",
            "                translate([0, 0, 6.0]) cylinder(h=12.0, d1=74.0, d2=60.0);",
            "                translate([0, 0, 18.0]) scale([1.0, 1.0, 14.0 / 30.0]) sphere(r=30.0);",
            "            }",
            "        }",
            "        // Internal 44x18 mm electronics cavity",
            "        translate([0, 0, BAY_INSERT_DEPTH - 0.1]) cylinder(h=18.1, d=44.0);",
            "        // Central 12 mm tactile button well (-2.0 mm)",
            "        translate([0, 0, 42.0]) cylinder(h=3.0, d=12.0);",
            "        // 9-petal crown recesses",
            "        for (i = [0 : 8]) {",
            "            rotate([0, 0, i * 40]) translate([20.0, 0, 38.0]) cylinder(h=6.0, d=8.0);",
            "        }",
            "    }",
            "}",
            "",
            "cognitive_brain_puck();",
            "",
        ]
    )

    files["sensory_head_dome.scad"] = "\n".join(
        [
            _r5_header(spec, "sensory_head_dome.scad — 74x74x64 mm Stereo + Acoustic + 2x4 Braille Dome"),
            "include <zjc_params.scad>;",
            "",
            "module sensory_head_dome() {",
            "    difference() {",
            "        union() {",
            "            zjc_male_bayonet_spigot();",
            "            translate([0, 0, BAY_INSERT_DEPTH]) cylinder(h=26.0, d=74.0);",
            "            translate([0, 0, 38.0]) scale([1.0, 1.0, 26.0 / 37.0]) sphere(r=37.0);",
            "            // 2x4 raised Braille tactile dots (+0.6 mm uniform relief above ellipsoid)",
            "            for (bx = [-3.75, -1.25, 1.25, 3.75]) {",
            "                for (bz = [49.0, 51.5]) {",
            "                    rz_cap = 37.0 * sqrt(1.0 - pow((bz - 38.0) / 26.0, 2));",
            "                    y_surf = sqrt(rz_cap * rz_cap - bx * bx);",
            "                    translate([bx, y_surf - 0.6, bz]) rotate([-90, 0, 0]) cylinder(h=1.2, d=1.5);",
            "                }",
            "            }",
            "        }",
            "        // Internal 56 mm cavity",
            "        translate([0, 0, BAY_INSERT_DEPTH - 0.1]) cylinder(h=43.1, d=56.0);",
            "        // Dual 14 mm stereo lens pockets (30 mm IPD)",
            "        for (lx = [-15.0, 15.0]) {",
            "            translate([lx, 32.0, 36.0]) rotate([-90, 0, 0]) cylinder(h=6.0, d=14.0);",
            "        }",
            "        // 6x vertical acoustic grille slots",
            "        for (gx = [-10.0, -6.0, -2.0, 2.0, 6.0, 10.0]) {",
            "            translate([gx - 0.7, 35.5, 18.0]) cube([1.4, 2.0, 9.0]);",
            "        }",
            "    }",
            "}",
            "",
            "sensory_head_dome();",
            "",
        ]
    )

    files["limb_spine_coupler_ring.scad"] = "\n".join(
        [
            _r5_header(spec, "limb_spine_coupler_ring.scad — 72x72x24 mm Universal Distal Coupler"),
            "include <zjc_params.scad>;",
            "",
            "module limb_spine_coupler_ring() {",
            "    difference() {",
            "        union() {",
            "            zjc_male_bayonet_spigot();",
            "            translate([0, 0, BAY_INSERT_DEPTH]) cylinder(h=12.0, d=BAY_COLLAR_OD);",
            "        }",
            "        // Central 22 mm wire pass-through bore",
            "        translate([0, 0, BAY_INSERT_DEPTH - 0.1]) cylinder(h=12.2, d=22.0);",
            "        // 4x M3 bolt bores (PCD 38.0 mm)",
            "        for (ang = [45, 135, 225, 315]) {",
            "            rotate([0, 0, ang]) translate([19.0, 0, BAY_INSERT_DEPTH - 0.1]) cylinder(h=12.2, d=3.4);",
            "        }",
            "        // 2x 3.0 mm dowel alignment bores",
            "        for (ang = [0, 180]) {",
            "            rotate([0, 0, ang]) translate([19.0, 0, BAY_INSERT_DEPTH - 0.1]) cylinder(h=12.2, d=3.0);",
            "        }",
            "    }",
            "}",
            "",
            "limb_spine_coupler_ring();",
            "",
        ]
    )

    return files


def generate_all_scads(spec_or_path: dict[str, Any] | Path | str, out_dir: Path | str) -> list[str]:
    if isinstance(spec_or_path, (str, Path)):
        spec = json.loads(Path(spec_or_path).read_text(encoding="utf-8"))
    else:
        spec = spec_or_path

    scad_dir = Path(out_dir)
    scad_dir.mkdir(parents=True, exist_ok=True)

    written: list[str] = []
    params_path = scad_dir / "zjc_params.scad"
    params_path.write_text(generate_params_scad(spec), encoding="utf-8")
    written.append(params_path.name)

    for fname, content in generate_part_scads(spec).items():
        p = scad_dir / fname
        p.write_text(content, encoding="utf-8")
        written.append(fname)
    return written


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    print("Generated SCADs:", generate_all_scads(root / "cad" / "cad_spec.json", root / "cad" / "scad"))
