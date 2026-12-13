// sensory_head_dome.scad — 74x74x64 mm Stereo + Acoustic + 2x4 Braille Dome
// Open-Source Educational, Robotics & Preclinical Biomechanics Research Prototype ONLY
// Any real pediatric prosthetic/orthotic or clinical use requires a licensed Certified Prosthetist/Orthotist (CPO), pediatric neurologist/OT/PT, and FDA/IRB regulatory oversight. Zero autonomous medical actuation; zero clinical claims.
// Safety Flags: medical_device_cleared=False, clinical_action_authorized=False, cure_claim=False, sentience_claimed=False, executed=False, tokens_used=0
// Units: millimeters (mm) | Envelope: <= 220 x 220 x 220 mm

include <zjc_params.scad>;

module sensory_head_dome() {
    difference() {
        union() {
            zjc_male_bayonet_spigot();
            translate([0, 0, BAY_INSERT_DEPTH]) cylinder(h=26.0, d=74.0);
            translate([0, 0, 38.0]) scale([1.0, 1.0, 26.0 / 37.0]) sphere(r=37.0);
            // 2x4 raised Braille tactile dots (+0.6 mm uniform relief above ellipsoid)
            for (bx = [-3.75, -1.25, 1.25, 3.75]) {
                for (bz = [49.0, 51.5]) {
                    rz_cap = 37.0 * sqrt(1.0 - pow((bz - 38.0) / 26.0, 2));
                    y_surf = sqrt(rz_cap * rz_cap - bx * bx);
                    translate([bx, y_surf - 0.6, bz]) rotate([-90, 0, 0]) cylinder(h=1.2, d=1.5);
                }
            }
        }
        // Internal 56 mm cavity
        translate([0, 0, BAY_INSERT_DEPTH - 0.1]) cylinder(h=43.1, d=56.0);
        // Dual 14 mm stereo lens pockets (30 mm IPD)
        for (lx = [-15.0, 15.0]) {
            translate([lx, 32.0, 36.0]) rotate([-90, 0, 0]) cylinder(h=6.0, d=14.0);
        }
        // 6x vertical acoustic grille slots
        for (gx = [-10.0, -6.0, -2.0, 2.0, 6.0, 10.0]) {
            translate([gx - 0.7, 35.5, 18.0]) cube([1.4, 2.0, 9.0]);
        }
    }
}

sensory_head_dome();
