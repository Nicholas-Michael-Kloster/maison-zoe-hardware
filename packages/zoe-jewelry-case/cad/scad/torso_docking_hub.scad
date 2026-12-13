// torso_docking_hub.scad — 104x100x164 mm 7-Port Universal Docking Hub
// Open-Source Educational, Robotics & Preclinical Biomechanics Research Prototype ONLY
// Any real pediatric prosthetic/orthotic or clinical use requires a licensed Certified Prosthetist/Orthotist (CPO), pediatric neurologist/OT/PT, and FDA/IRB regulatory oversight. Zero autonomous medical actuation; zero clinical claims.
// Safety Flags: medical_device_cleared=False, clinical_action_authorized=False, cure_claim=False, sentience_claimed=False, executed=False, tokens_used=0
// Units: millimeters (mm) | Envelope: <= 220 x 220 x 220 mm

include <zjc_params.scad>;

module chamfered_box_xy(w, d, h, c) {
    linear_extrude(height=h)
        polygon([
            [ w/2, -d/2 + c], [ w/2,  d/2 - c],
            [ w/2 - c,  d/2], [-w/2 + c,  d/2],
            [-w/2,  d/2 - c], [-w/2, -d/2 + c],
            [-w/2 + c, -d/2], [ w/2 - c, -d/2]
        ]);
}

module torso_docking_hub() {
    difference() {
        union() {
            translate([0, 0, -82.0]) chamfered_box_xy(HUB_BODY_W, HUB_BODY_D, HUB_BODY_H, HUB_CHAMFER_XY);
            // 7 explicit ZJC-BAY-72-3L female bayonet sockets (HEAD, BRAIN, SPINE, ARM_R, LEG_R, ARM_L, LEG_L)
            translate([0, 0, 69.7]) zjc_female_bayonet_socket(depth_total=12.3);
            translate([0, 28.0, 16.0]) rotate([-90, 0, 0]) rotate([0, 0, 180]) zjc_female_bayonet_socket(depth_total=22.0);
            translate([0, -28.0, 0.0]) rotate([90, 0, 0]) zjc_female_bayonet_socket(depth_total=22.0);
            translate([28.0, 0.0, 40.0]) rotate([90, 0, 90]) zjc_female_bayonet_socket(depth_total=24.0);
            translate([28.0, 0.0, -40.0]) rotate([90, 0, 90]) zjc_female_bayonet_socket(depth_total=24.0);
            translate([-28.0, 0.0, 40.0]) rotate([90, 0, -90]) zjc_female_bayonet_socket(depth_total=24.0);
            translate([-28.0, 0.0, -40.0]) rotate([90, 0, -90]) zjc_female_bayonet_socket(depth_total=24.0);
        }
        // Internal 56x56x140 mm wiring & telemetry plenum (Z in [-70.3, +69.7])
        translate([0, 0, -70.3]) chamfered_box_xy(56.0, 56.0, 140.0, 2.0);
        // 7x ZJC-BAY-72-3L socket cavities & Ø48 mm plenum conduits
        translate([0, 0, 69.7]) zjc_female_bayonet_cavity(depth_total=12.3);
        translate([0, 28.0, 16.0]) rotate([-90, 0, 0]) rotate([0, 0, 180]) zjc_female_bayonet_cavity(depth_total=22.0);
        translate([0, -28.0, 0.0]) rotate([90, 0, 0]) zjc_female_bayonet_cavity(depth_total=22.0);
        translate([28.0, 0.0, 40.0]) rotate([90, 0, 90]) zjc_female_bayonet_cavity(depth_total=24.0);
        translate([28.0, 0.0, -40.0]) rotate([90, 0, 90]) zjc_female_bayonet_cavity(depth_total=24.0);
        translate([-28.0, 0.0, 40.0]) rotate([90, 0, -90]) zjc_female_bayonet_cavity(depth_total=24.0);
        translate([-28.0, 0.0, -40.0]) rotate([90, 0, -90]) zjc_female_bayonet_cavity(depth_total=24.0);
    }
}

torso_docking_hub();
