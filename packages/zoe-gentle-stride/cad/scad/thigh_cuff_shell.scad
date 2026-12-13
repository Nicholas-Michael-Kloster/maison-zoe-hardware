// Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY
// Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY. Not a medical device; not cleared or approved for clinical, diagnostic, or therapeutic use. Zero clinical claims, zero cure claims, zero sentience claims, zero autonomous medical or neural stimulation actuation, and zero real hardware output.
// Any real spinal-cord injury care, pediatric orthotics/prosthetics, or gait rehabilitation MUST be performed exclusively under licensed pediatric neurologists, orthopedic surgeons, Certified Prosthetist-Orthotists (CPO), physical therapists, and FDA/IRB regulatory oversight. Zero clinical claims, zero autonomous medical/neural stimulation actuation, and never claiming regulatory clearance or bypassing clinical fitting.
// Flags: executed=False | clinical_action_authorized=False | medical_device_cleared=False | cure_claim=False | sentience_claimed=False | tokens_used=0
include <orthosis_params.scad>;

module thigh_cuff_shell(stage_id=DEFAULT_STAGE_ID) {
    r_in = thigh_limb_diam(stage_id)/2 + LINER_ALLOWANCE_MM;
    H = max(54, 0.24*femoral_nom(stage_id));
    difference() {
        cylinder(h=H, r=r_in+4.5, $fn=40);
        translate([0,0,-1]) cylinder(h=H+2, r=r_in, $fn=40);
        translate([-(r_in+6), 0.26*r_in, -1]) cube([2*(r_in+6), r_in+6, H+2]);
    }
}

thigh_cuff_shell(DEFAULT_STAGE_ID);
