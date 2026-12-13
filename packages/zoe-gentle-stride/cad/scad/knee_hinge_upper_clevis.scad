// Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY
// Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY. Not a medical device; not cleared or approved for clinical, diagnostic, or therapeutic use. Zero clinical claims, zero cure claims, zero sentience claims, zero autonomous medical or neural stimulation actuation, and zero real hardware output.
// Any real spinal-cord injury care, pediatric orthotics/prosthetics, or gait rehabilitation MUST be performed exclusively under licensed pediatric neurologists, orthopedic surgeons, Certified Prosthetist-Orthotists (CPO), physical therapists, and FDA/IRB regulatory oversight. Zero clinical claims, zero autonomous medical/neural stimulation actuation, and never claiming regulatory clearance or bypassing clinical fitting.
// Flags: executed=False | clinical_action_authorized=False | medical_device_cleared=False | cure_claim=False | sentience_claimed=False | tokens_used=0
include <orthosis_params.scad>;

module knee_hinge_upper_clevis(stage_id=DEFAULT_STAGE_ID) {
    rk = knuckle_radius(stage_id);
    z_seam = rk + 0.50;
    gap = yoke_thickness(stage_id) + 2*HINGE_AXIAL_CLEARANCE_MM;
    ear = clevis_ear_wall(stage_id);
    rp = pin_diam(stage_id)/2 + PIN_RADIAL_CLEARANCE_MM;
    difference() {
        union() {
            translate([-(gap/2+ear), 0, 0]) rotate([0,90,0]) cylinder(h=ear, r=rk, $fn=36);
            translate([gap/2, 0, 0]) rotate([0,90,0]) cylinder(h=ear, r=rk, $fn=36);
            translate([-(gap/2+ear), -0.78*rk, z_seam]) cube([gap+2*ear, 1.78*rk, 22]);
        }
        translate([-(gap/2+ear+1), 0, 0]) rotate([0,90,0]) cylinder(h=gap+2*ear+2, r=rp, $fn=28);
    }
}

knee_hinge_upper_clevis(DEFAULT_STAGE_ID);
