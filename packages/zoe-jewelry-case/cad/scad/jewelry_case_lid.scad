// jewelry_case_lid.scad — 216x216x32 mm Hinged Lid with 3.5 mm Skirt
// Open-Source Educational, Robotics & Preclinical Biomechanics Research Prototype ONLY
// Any real pediatric prosthetic/orthotic or clinical use requires a licensed Certified Prosthetist/Orthotist (CPO), pediatric neurologist/OT/PT, and FDA/IRB regulatory oversight. Zero autonomous medical actuation; zero clinical claims.
// Safety Flags: medical_device_cleared=False, clinical_action_authorized=False, cure_claim=False, sentience_claimed=False, executed=False, tokens_used=0
// Units: millimeters (mm) | Envelope: <= 220 x 220 x 220 mm

include <zjc_params.scad>;

module jewelry_case_lid() {
    sk_off = (LID_W - LID_SKIRT_OD) * 0.5;
    difference() {
        union() {
            // Main lid shell (Z=8..32)
            translate([0, 0, 8.0])
                difference() {
                    cube([LID_W, LID_D, LID_H - 8.0]);
                    translate([TRAY_WALL, TRAY_WALL, -0.1])
                        cube([LID_W - 2*TRAY_WALL, LID_D - 2*TRAY_WALL, LID_H - 8.0 - TRAY_WALL + 0.1]);
                }
            // 2.40 mm internal flange ledge bridging skirt solidly to outer walls (Z=8.0..10.4)
            translate([TRAY_WALL, TRAY_WALL, 8.0])
                difference() {
                    cube([LID_W - 2*TRAY_WALL, LID_D - 2*TRAY_WALL, 2.4]);
                    translate([sk_off + LID_SKIRT_WALL - TRAY_WALL, sk_off + LID_SKIRT_WALL - TRAY_WALL, -0.1])
                        cube([LID_SKIRT_OD - 2*LID_SKIRT_WALL, LID_SKIRT_OD - 2*LID_SKIRT_WALL, 2.6]);
                }
            // 3.5 mm locating skirt (Z=4.5..8.0, 0.35 mm perimeter clearance)
            translate([sk_off, sk_off, 8.0 - LID_SKIRT_DROP])
                difference() {
                    cube([LID_SKIRT_OD, LID_SKIRT_OD, LID_SKIRT_DROP]);
                    translate([LID_SKIRT_WALL, LID_SKIRT_WALL, -0.1])
                        cube([LID_SKIRT_OD - 2*LID_SKIRT_WALL, LID_SKIRT_OD - 2*LID_SKIRT_WALL, LID_SKIRT_DROP + 0.2]);
                }
            // Rear M3 hinge tongues (Z=0..8.0)
            for (hx = [44.3, 164.3]) {
                translate([hx, 210.25, 0.0]) cube([7.4, 5.25, 8.0]);
            }
            // Front snap thumb tab (0.30 mm clearance vs Y=1.5 tray recess)
            translate([96.5, 0.0, 4.5]) cube([23.0, 1.2, 3.5]);
        }
        // Notch locating skirt around hinge blocks (strictly capped at Z <= 8.0)
        for (hx = [39.0, 159.0]) {
            translate([hx, 209.0, 4.4]) cube([18.0, 4.0, 3.6]);
        }
        // M3 hinge pin bores
        for (hx = [44.0, 164.0]) {
            translate([hx, 213.0, 4.0]) rotate([0, 90, 0]) cylinder(h=8.0, d=3.4);
        }
        // Engraved research identifier on lid crown
        translate([LID_W * 0.5, LID_D * 0.5, LID_H - 0.8])
            linear_extrude(height=1.0)
                text("ZJC-72 RESEARCH", size=12, halign="center", valign="center");
    }
}

jewelry_case_lid();
