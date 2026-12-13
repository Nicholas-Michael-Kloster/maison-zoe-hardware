// Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY
// Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY. Not a medical device; not cleared or approved for clinical, diagnostic, or therapeutic use. Zero clinical claims, zero cure claims, zero sentience claims, zero autonomous medical or neural stimulation actuation, and zero real hardware output.
// Any real spinal-cord injury care, pediatric orthotics/prosthetics, or gait rehabilitation MUST be performed exclusively under licensed pediatric neurologists, orthopedic surgeons, Certified Prosthetist-Orthotists (CPO), physical therapists, and FDA/IRB regulatory oversight. Zero clinical claims, zero autonomous medical/neural stimulation actuation, and never claiming regulatory clearance or bypassing clinical fitting.
// Flags: executed=False | clinical_action_authorized=False | medical_device_cleared=False | cure_claim=False | sentience_claimed=False | tokens_used=0

DEFAULT_STAGE_ID = "stage2_lower_primary";
STRUT_RADIAL_CLEARANCE_MM = 0.25;
PINCH_GUARD_GAP_MM = 0.40;
COUPLER_CLEARANCE_MM = 0.20;
HINGE_AXIAL_CLEARANCE_MM = 0.30;
PIN_RADIAL_CLEARANCE_MM = 0.10;
LINER_ALLOWANCE_MM = 6.0;

STAGE_TABLE = [
    ["stage1_early_childhood", 210.00, 185.00, 150.00, 22.00, 15.50, 10.50, 5.00, 5.00, 38.00, 7.50, 50.00, 62.00, 11.00, 14.10],
    ["stage2_lower_primary", 265.00, 230.00, 185.00, 24.00, 17.50, 11.50, 6.00, 6.00, 44.00, 9.00, 60.00, 74.00, 12.00, 15.20],
    ["stage3_upper_primary", 320.00, 275.00, 215.00, 26.00, 19.50, 13.00, 6.00, 7.00, 48.00, 10.50, 70.00, 86.00, 13.00, 16.30],
    ["stage4_pre_teen", 375.00, 320.00, 245.00, 28.00, 21.50, 14.50, 8.00, 8.00, 52.00, 12.00, 80.00, 100.00, 14.00, 17.40]
];

function stage_row(sid) = STAGE_TABLE[search([sid], STAGE_TABLE, 1, 0)[0]];
function tibial_nom(sid) = stage_row(sid)[1];
function femoral_nom(sid) = stage_row(sid)[2];
function foot_nom(sid) = stage_row(sid)[3];
function outer_strut_od(sid) = stage_row(sid)[4];
function inner_pylon_od(sid) = stage_row(sid)[5];
function inner_pylon_id(sid) = stage_row(sid)[6];
function pin_diam(sid) = stage_row(sid)[7];
function clevis_ear_wall(sid) = stage_row(sid)[8];
function blade_width(sid) = stage_row(sid)[9];
function blade_thickness(sid) = stage_row(sid)[10];
function calf_limb_diam(sid) = stage_row(sid)[11];
function thigh_limb_diam(sid) = stage_row(sid)[12];
function yoke_thickness(sid) = stage_row(sid)[13];
function knuckle_radius(sid) = stage_row(sid)[14];
