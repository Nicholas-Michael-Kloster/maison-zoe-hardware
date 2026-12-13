// cognitive_brain_puck.scad — 74x74x44 mm 9-Petal Hermit-Shell Enclosure
// Open-Source Educational, Robotics & Preclinical Biomechanics Research Prototype ONLY
// Any real pediatric prosthetic/orthotic or clinical use requires a licensed Certified Prosthetist/Orthotist (CPO), pediatric neurologist/OT/PT, and FDA/IRB regulatory oversight. Zero autonomous medical actuation; zero clinical claims.
// Safety Flags: medical_device_cleared=False, clinical_action_authorized=False, cure_claim=False, sentience_claimed=False, executed=False, tokens_used=0
// Units: millimeters (mm) | Envelope: <= 220 x 220 x 220 mm

include <zjc_params.scad>;

module cognitive_brain_puck() {
    difference() {
        union() {
            zjc_male_bayonet_spigot();
            translate([0, 0, BAY_INSERT_DEPTH]) {
                cylinder(h=6.0, d1=68.0, d2=74.0);
                translate([0, 0, 6.0]) cylinder(h=12.0, d1=74.0, d2=60.0);
                translate([0, 0, 18.0]) scale([1.0, 1.0, 14.0 / 30.0]) sphere(r=30.0);
            }
        }
        // Internal 44x18 mm electronics cavity
        translate([0, 0, BAY_INSERT_DEPTH - 0.1]) cylinder(h=18.1, d=44.0);
        // Central 12 mm tactile button well (-2.0 mm)
        translate([0, 0, 42.0]) cylinder(h=3.0, d=12.0);
        // 9-petal crown recesses
        for (i = [0 : 8]) {
            rotate([0, 0, i * 40]) translate([20.0, 0, 38.0]) cylinder(h=6.0, d=8.0);
        }
    }
}

cognitive_brain_puck();
