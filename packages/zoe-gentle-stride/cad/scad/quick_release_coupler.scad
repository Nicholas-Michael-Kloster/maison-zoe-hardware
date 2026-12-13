// Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY
// Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY. Not a medical device; not cleared or approved for clinical, diagnostic, or therapeutic use. Zero clinical claims, zero cure claims, zero sentience claims, zero autonomous medical or neural stimulation actuation, and zero real hardware output.
// Any real spinal-cord injury care, pediatric orthotics/prosthetics, or gait rehabilitation MUST be performed exclusively under licensed pediatric neurologists, orthopedic surgeons, Certified Prosthetist-Orthotists (CPO), physical therapists, and FDA/IRB regulatory oversight. Zero clinical claims, zero autonomous medical/neural stimulation actuation, and never claiming regulatory clearance or bypassing clinical fitting.
// Flags: executed=False | clinical_action_authorized=False | medical_device_cleared=False | cure_claim=False | sentience_claimed=False | tokens_used=0
include <orthosis_params.scad>;

module quick_release_coupler(stage_id=DEFAULT_STAGE_ID) {
    r_in = inner_pylon_od(stage_id)/2 + COUPLER_CLEARANCE_MM;
    difference() {
        cylinder(h=36, r=r_in+4.5, $fn=48);
        translate([0,0,-1]) cylinder(h=38, r=r_in, $fn=48);
    }
}

quick_release_coupler(DEFAULT_STAGE_ID);
