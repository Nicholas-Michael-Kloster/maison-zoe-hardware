// zjc_params.scad — Single-Source Parametric Constants & Bayonet Primitives
// Open-Source Educational, Robotics & Preclinical Biomechanics Research Prototype ONLY
// Any real pediatric prosthetic/orthotic or clinical use requires a licensed Certified Prosthetist/Orthotist (CPO), pediatric neurologist/OT/PT, and FDA/IRB regulatory oversight. Zero autonomous medical actuation; zero clinical claims.
// Safety Flags: medical_device_cleared=False, clinical_action_authorized=False, cure_claim=False, sentience_claimed=False, executed=False, tokens_used=0
// Units: millimeters (mm) | Envelope: <= 220 x 220 x 220 mm

$fn = 96;

// Print-bed envelope
BED_MAX_X = 220.0;
BED_MAX_Y = 220.0;
BED_MAX_Z = 220.0;
FDM_LAYER_MM = 0.2;
FDM_NOZZLE_MM = 0.4;

// ZJC-BAY-72-3L Bayonet Standard
BAY_COLLAR_OD = 72.0;
BAY_POCKET_ID = 66.0;
BAY_LUG_OD = 65.2;
BAY_THROAT_ID = 58.6;
BAY_SPIGOT_OD = 58.0;
BAY_BORE_ID = 48.0;
BAY_INSERT_DEPTH = 12.0;
BAY_LIP_THICKNESS = 3.6;
BAY_GROOVE_HEIGHT = 4.2;
BAY_LUG_THICKNESS = 3.6;
BAY_TWIST_CW_DEG = 50.0;
BAY_HARD_STOP_DEG = 72.0;
BUS6_PCD = 53.0;
BUS6_PITCH_R = 26.5;

// Reconciled 5-Bay Jewelry Case Tray & Lid
TRAY_W = 216.0;
TRAY_D = 216.0;
TRAY_H = 108.0;
LID_W = 216.0;
LID_D = 216.0;
LID_H = 32.0;
TRAY_WALL = 3.0;
TRAY_FLOOR = 3.0;
TRAY_DIVIDER = 2.4;
TRAY_DIVIDER_TOP_Z = 100.0;
LID_SKIRT_OD = 209.3;
LID_SKIRT_WALL = 2.4;
LID_SKIRT_DROP = 3.5;
BAY1_W = 165.4;
BAY1_D = 105.4;
BAY2_W = 42.2;
BAY2_D = 105.4;
BAY3_W = 75.5;
BAY3_D = 102.2;
BAY4_W = 46.0;
BAY4_D = 102.2;
BAY5_W = 83.7;
BAY5_D = 102.2;

// Torso Docking Hub & 7 Ports
HUB_BODY_W = 96.0;
HUB_BODY_D = 92.0;
HUB_BODY_H = 160.0;
HUB_CHAMFER_XY = 8.0;
HUB_BOSS_H = 4.0;
PORT_HEAD_POS = [0.0, 0.0, 82.0];
PORT_BRAIN_POS = [0.0, 50.0, 16.0];
PORT_SPINE_POS = [0.0, -50.0, 0.0];
PORT_ARM_L_POS = [-52.0, 0.0, 40.0];
PORT_ARM_R_POS = [52.0, 0.0, 40.0];
PORT_LEG_L_POS = [-52.0, 0.0, -40.0];
PORT_LEG_R_POS = [52.0, 0.0, -40.0];

// Shared ZJC-BAY-72-3L Parametric Modules
module zjc_lug_sector(r_in, r_out, h, a_start, a_span) {
    a_mid = a_start + a_span * 0.5;
    a_end = a_start + a_span;
    r_ext = r_out + 4.0;
    intersection() {
        difference() {
            cylinder(h=h, r=r_out);
            translate([0, 0, -0.1]) cylinder(h=h + 0.2, r=r_in);
        }
        translate([0, 0, -0.1])
            linear_extrude(height=h + 0.2)
                polygon([
                    [0, 0],
                    [r_ext * cos(a_start), r_ext * sin(a_start)],
                    [r_ext * cos(a_mid), r_ext * sin(a_mid)],
                    [r_ext * cos(a_end), r_ext * sin(a_end)]
                ]);
    }
}

module zjc_bus6_pad_pockets() {
    pad_angs = [100, 160, 220, 280, 340, 40];
    pad_spans = [16, 10, 12, 12, 12, 8];
    for (i = [0 : 5]) {
        ang = pad_angs[i];
        span = pad_spans[i];
        translate([0, 0, -0.05])
            zjc_lug_sector(BUS6_PITCH_R - 1.4, BUS6_PITCH_R + 1.4, 0.85, ang - span * 0.5, span);
    }
}

module zjc_male_bayonet_spigot() {
    difference() {
        union() {
            cylinder(h=BAY_INSERT_DEPTH, d=BAY_SPIGOT_OD);
            translate([0, 0, 4.4]) {
                zjc_lug_sector(BAY_SPIGOT_OD * 0.5 - 0.5, BAY_LUG_OD * 0.5, BAY_LUG_THICKNESS, -20, 40);
                zjc_lug_sector(BAY_SPIGOT_OD * 0.5 - 0.5, BAY_LUG_OD * 0.5, BAY_LUG_THICKNESS, 105, 30);
                zjc_lug_sector(BAY_SPIGOT_OD * 0.5 - 0.5, BAY_LUG_OD * 0.5, BAY_LUG_THICKNESS, 225, 30);
            }
        }
        translate([0, 0, -0.1]) cylinder(h=BAY_INSERT_DEPTH + 0.2, d=BAY_BORE_ID);
        translate([0, 0, 4.35]) {
            zjc_lug_sector(32.0, BAY_LUG_OD * 0.5 + 0.5, BAY_LUG_THICKNESS + 0.1, -2.5, 5.0);
            zjc_lug_sector(32.0, BAY_LUG_OD * 0.5 + 0.5, BAY_LUG_THICKNESS + 0.1, 117.5, 5.0);
            zjc_lug_sector(32.0, BAY_LUG_OD * 0.5 + 0.5, BAY_LUG_THICKNESS + 0.1, 237.5, 5.0);
        }
        zjc_bus6_pad_pockets();
    }
}

module zjc_female_bayonet_cavity(depth_total=12.3) {
    difference() {
        union() {
            translate([0, 0, -0.1]) cylinder(h=depth_total + 0.2, d=BAY_BORE_ID);
            translate([0, 0, depth_total - 12.3]) {
                cylinder(h=12.4, d=BAY_THROAT_ID);
                translate([0, 0, 12.3 - 3.5]) {
                    zjc_lug_sector(BAY_THROAT_ID * 0.5 - 0.2, BAY_POCKET_ID * 0.5, 3.7, -23, 46);
                    zjc_lug_sector(BAY_THROAT_ID * 0.5 - 0.2, BAY_POCKET_ID * 0.5, 3.7, 102, 36);
                    zjc_lug_sector(BAY_THROAT_ID * 0.5 - 0.2, BAY_POCKET_ID * 0.5, 3.7, 222, 36);
                }
                translate([0, 0, 12.3 - 7.82])
                    cylinder(h=BAY_GROOVE_HEIGHT, d=BAY_POCKET_ID);
            }
        }
        // CW hard stop walls (28.5, 148.5, 263.5 deg, 7 deg span) & CW detents (310, 70, 190 deg)
        translate([0, 0, depth_total - 7.85]) {
            zjc_lug_sector(BAY_THROAT_ID * 0.5, BAY_POCKET_ID * 0.5 + 0.2, BAY_GROOVE_HEIGHT + 0.06, 25.0, 7.0);
            zjc_lug_sector(BAY_THROAT_ID * 0.5, BAY_POCKET_ID * 0.5 + 0.2, BAY_GROOVE_HEIGHT + 0.06, 145.0, 7.0);
            zjc_lug_sector(BAY_THROAT_ID * 0.5, BAY_POCKET_ID * 0.5 + 0.2, BAY_GROOVE_HEIGHT + 0.06, 260.0, 7.0);
            zjc_lug_sector(32.5, BAY_POCKET_ID * 0.5 + 0.2, BAY_GROOVE_HEIGHT + 0.06, 309.0, 2.0);
            zjc_lug_sector(32.5, BAY_POCKET_ID * 0.5 + 0.2, BAY_GROOVE_HEIGHT + 0.06, 69.0, 2.0);
            zjc_lug_sector(32.5, BAY_POCKET_ID * 0.5 + 0.2, BAY_GROOVE_HEIGHT + 0.06, 189.0, 2.0);
        }
    }
}

module zjc_female_bayonet_socket(depth_total=12.3) {
    difference() {
        cylinder(h=depth_total, d=BAY_COLLAR_OD);
        zjc_female_bayonet_cavity(depth_total=depth_total);
    }
}
