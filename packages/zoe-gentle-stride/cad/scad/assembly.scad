// Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY
// Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY. Not a medical device; not cleared or approved for clinical, diagnostic, or therapeutic use. Zero clinical claims, zero cure claims, zero sentience claims, zero autonomous medical or neural stimulation actuation, and zero real hardware output.
// Any real spinal-cord injury care, pediatric orthotics/prosthetics, or gait rehabilitation MUST be performed exclusively under licensed pediatric neurologists, orthopedic surgeons, Certified Prosthetist-Orthotists (CPO), physical therapists, and FDA/IRB regulatory oversight. Zero clinical claims, zero autonomous medical/neural stimulation actuation, and never claiming regulatory clearance or bypassing clinical fitting.
// Flags: executed=False | clinical_action_authorized=False | medical_device_cleared=False | cure_claim=False | sentience_claimed=False | tokens_used=0
include <orthosis_params.scad>;
use <telescoping_outer_strut.scad>;
use <telescoping_inner_pylon.scad>;
use <leaf_spring_foot_blade.scad>;
use <knee_hinge_upper_clevis.scad>;
use <knee_hinge_lower_yoke.scad>;
use <knee_zero_pinch_guard.scad>;
use <quick_release_coupler.scad>;
use <calf_cuff_shell.scad>;
use <thigh_cuff_shell.scad>;

exploded = false;
explode_mm = 25;

module orthosis_assembly(stage_id=DEFAULT_STAGE_ID) {
    ex = exploded ? explode_mm : 0;
    t_nom = tibial_nom(stage_id);
    f_nom = femoral_nom(stage_id);
    y_blade_pad = inner_pylon_od(stage_id)/2 + COUPLER_CLEARANCE_MM + 4.5 + 2.8 + blade_thickness(stage_id)/2 + COUPLER_CLEARANCE_MM;
    translate([0, y_blade_pad, 0]) leaf_spring_foot_blade(stage_id);
    translate([0, 0, 18 + ex]) quick_release_coupler(stage_id);
    translate([0, 0, 28 + 2*ex]) telescoping_inner_pylon(stage_id);
    translate([0, 0, 0.36*t_nom + 3*ex]) telescoping_outer_strut(stage_id);
    translate([0, 0, 0.54*t_nom + 3*ex]) calf_cuff_shell(stage_id);
    translate([0, 0, t_nom + 4*ex]) knee_hinge_lower_yoke(stage_id);
    translate([0, 0, t_nom + 5*ex]) knee_hinge_upper_clevis(stage_id);
    translate([0, 0, t_nom + 5*ex]) knee_zero_pinch_guard(stage_id);
    translate([0, 0, t_nom + 0.45*f_nom + 6*ex]) thigh_cuff_shell(stage_id);
}

orthosis_assembly(DEFAULT_STAGE_ID);
