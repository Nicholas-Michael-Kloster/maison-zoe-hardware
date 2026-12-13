// Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY
// Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY. Not a medical device; not cleared or approved for clinical, diagnostic, or therapeutic use. Zero clinical claims, zero cure claims, zero sentience claims, zero autonomous medical or neural stimulation actuation, and zero real hardware output.
// Any real spinal-cord injury care, pediatric orthotics/prosthetics, or gait rehabilitation MUST be performed exclusively under licensed pediatric neurologists, orthopedic surgeons, Certified Prosthetist-Orthotists (CPO), physical therapists, and FDA/IRB regulatory oversight. Zero clinical claims, zero autonomous medical/neural stimulation actuation, and never claiming regulatory clearance or bypassing clinical fitting.
// Flags: executed=False | clinical_action_authorized=False | medical_device_cleared=False | cure_claim=False | sentience_claimed=False | tokens_used=0
include <orthosis_params.scad>;

module leaf_spring_foot_blade(stage_id=DEFAULT_STAGE_ID) {
    w = blade_width(stage_id);
    t = blade_thickness(stage_id);
    L_foot = foot_nom(stage_id);
    z_shank = 0.24 * tibial_nom(stage_id);
    translate([-w/2, -t/2, 0]) cube([w, t, z_shank]);
    translate([-w/2, -t/2, 0]) cube([w, L_foot, 0.6*t]);
}

leaf_spring_foot_blade(DEFAULT_STAGE_ID);
