// Zoe Easily-Formed Twin-Aperture Binocular Eye Pod (54 mm IPD Baseline)
// Open-Source Educational & Benchtop Prototype (medical_device_cleared = false)
// Units: millimeters

$fn = 48;
ipd = 54.0;

module lens_hood(x_pos) {
  translate([x_pos, 0, 11.6])
    difference() {
      cylinder(h = 22.4, r = 19.5);
      translate([0, 0, -0.5]) cylinder(h = 23.4, r = 11.5);
    }
}

module zoe_binocular_pod() {
  union() {
    translate([-54, -22, 0]) cube([108, 44, 12]);
    lens_hood(-ipd / 2);
    lens_hood(ipd / 2);
  }
}

zoe_binocular_pod();
