// Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY
// Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY. Not a medical device; not cleared or approved for clinical, diagnostic, or therapeutic use. Zero clinical claims, zero cure claims, zero sentience claims, zero autonomous medical or neural stimulation actuation, and zero real hardware output.
// Any real spinal-cord injury care, pediatric orthotics/prosthetics, or gait rehabilitation MUST be performed exclusively under licensed pediatric neurologists, orthopedic surgeons, Certified Prosthetist-Orthotists (CPO), physical therapists, and FDA/IRB regulatory oversight. Zero clinical claims, zero autonomous medical/neural stimulation actuation, and never claiming regulatory clearance or bypassing clinical fitting.
// Flags: executed=False | clinical_action_authorized=False | medical_device_cleared=False | cure_claim=False | sentience_claimed=False | tokens_used=0
include <orthosis_params.scad>;

module knee_zero_pinch_guard(stage_id=DEFAULT_STAGE_ID) {
    r_in = knuckle_radius(stage_id) + PINCH_GUARD_GAP_MM;
    r_out = r_in + 3.2;
    span = yoke_thickness(stage_id) + 2*(HINGE_AXIAL_CLEARANCE_MM + clevis_ear_wall(stage_id) + PINCH_GUARD_GAP_MM);
    difference() {
        translate([-(span/2+3), 0, 0]) rotate([0,90,0]) cylinder(h=span+6, r=r_out, $fn=36);
        translate([-span/2, 0, 0]) rotate([0,90,0]) cylinder(h=span, r=r_in, $fn=36);
        translate([-(span/2+4), -r_out-1, -r_out-1]) cube([span+8, r_out+1, 2*r_out+2]);
        rotate([10, 0, 0]) translate([-(span/2+4), -(r_out+2), 0]) cube([span+8, 2*r_out+4, r_out+2]);
        rotate([-55, 0, 0]) translate([-(span/2+4), -(r_out+2), -(r_out+2)]) cube([span+8, 2*r_out+4, r_out+2]);
    }
}

knee_zero_pinch_guard(DEFAULT_STAGE_ID);
