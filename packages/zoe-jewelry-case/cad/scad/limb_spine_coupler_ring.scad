// limb_spine_coupler_ring.scad — 72x72x24 mm Universal Distal Coupler
// Open-Source Educational, Robotics & Preclinical Biomechanics Research Prototype ONLY
// Any real pediatric prosthetic/orthotic or clinical use requires a licensed Certified Prosthetist/Orthotist (CPO), pediatric neurologist/OT/PT, and FDA/IRB regulatory oversight. Zero autonomous medical actuation; zero clinical claims.
// Safety Flags: medical_device_cleared=False, clinical_action_authorized=False, cure_claim=False, sentience_claimed=False, executed=False, tokens_used=0
// Units: millimeters (mm) | Envelope: <= 220 x 220 x 220 mm

include <zjc_params.scad>;

module limb_spine_coupler_ring() {
    difference() {
        union() {
            zjc_male_bayonet_spigot();
            translate([0, 0, BAY_INSERT_DEPTH]) cylinder(h=12.0, d=BAY_COLLAR_OD);
        }
        // Central 22 mm wire pass-through bore
        translate([0, 0, BAY_INSERT_DEPTH - 0.1]) cylinder(h=12.2, d=22.0);
        // 4x M3 bolt bores (PCD 38.0 mm)
        for (ang = [45, 135, 225, 315]) {
            rotate([0, 0, ang]) translate([19.0, 0, BAY_INSERT_DEPTH - 0.1]) cylinder(h=12.2, d=3.4);
        }
        // 2x 3.0 mm dowel alignment bores
        for (ang = [0, 180]) {
            rotate([0, 0, ang]) translate([19.0, 0, BAY_INSERT_DEPTH - 0.1]) cylinder(h=12.2, d=3.0);
        }
    }
}

limb_spine_coupler_ring();
