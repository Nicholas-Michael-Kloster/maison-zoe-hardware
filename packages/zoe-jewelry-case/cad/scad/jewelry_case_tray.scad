// jewelry_case_tray.scad — 216x216x108 mm 5-Bay Organizer Tray
// Open-Source Educational, Robotics & Preclinical Biomechanics Research Prototype ONLY
// Any real pediatric prosthetic/orthotic or clinical use requires a licensed Certified Prosthetist/Orthotist (CPO), pediatric neurologist/OT/PT, and FDA/IRB regulatory oversight. Zero autonomous medical actuation; zero clinical claims.
// Safety Flags: medical_device_cleared=False, clinical_action_authorized=False, cure_claim=False, sentience_claimed=False, executed=False, tokens_used=0
// Units: millimeters (mm) | Envelope: <= 220 x 220 x 220 mm

include <zjc_params.scad>;

module jewelry_case_tray() {
    difference() {
        union() {
            difference() {
                cube([TRAY_W, TRAY_D, TRAY_H]);
                translate([TRAY_WALL, TRAY_WALL, TRAY_FLOOR])
                    cube([TRAY_W - 2*TRAY_WALL, TRAY_D - 2*TRAY_WALL, TRAY_H]);
            }
            // Row divider (Y=108.4..110.8) stopping at Z=100.0 below 3.5 mm lid skirt
            translate([TRAY_WALL, TRAY_WALL + BAY1_D, TRAY_FLOOR])
                cube([TRAY_W - 2*TRAY_WALL, TRAY_DIVIDER, TRAY_DIVIDER_TOP_Z - TRAY_FLOOR]);
            // Lower Bay1/Bay2 divider
            translate([TRAY_WALL + BAY1_W, TRAY_WALL, TRAY_FLOOR])
                cube([TRAY_DIVIDER, BAY1_D, TRAY_DIVIDER_TOP_Z - TRAY_FLOOR]);
            // Upper Bay3/Bay4 & Bay4/Bay5 dividers
            translate([TRAY_WALL + BAY3_W, TRAY_WALL + BAY1_D + TRAY_DIVIDER, TRAY_FLOOR])
                cube([TRAY_DIVIDER, BAY3_D, TRAY_DIVIDER_TOP_Z - TRAY_FLOOR]);
            translate([TRAY_WALL + BAY3_W + TRAY_DIVIDER + BAY4_W, TRAY_WALL + BAY1_D + TRAY_DIVIDER, TRAY_FLOOR])
                cube([TRAY_DIVIDER, BAY3_D, TRAY_DIVIDER_TOP_Z - TRAY_FLOOR]);
            // Rear M3 hinge reinforcement blocks
            for (hx = [40.0, 160.0]) {
                translate([hx, 210.0, 96.0]) cube([16.0, 6.0, 12.0]);
            }
        }
        // Hinge tongue slots & M3 pin bores
        for (hx = [44.0, 164.0]) {
            translate([hx, 209.9, 99.0]) cube([8.0, 6.2, 10.0]);
            translate([hx - 4.5, 213.0, 104.0]) rotate([0, 90, 0]) cylinder(h=17.0, d=3.4);
        }
        // Front snap recess
        translate([96.0, -0.1, TRAY_DIVIDER_TOP_Z]) cube([24.0, 1.6, 8.2]);
    }
}

jewelry_case_tray();
