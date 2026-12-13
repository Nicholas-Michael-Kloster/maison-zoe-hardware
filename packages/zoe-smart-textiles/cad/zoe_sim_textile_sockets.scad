// Zoe 3-Tier SIM-Style Snap-In Biomechanical Textile Sockets
// Standard (25x15 mm) | Micro (15x12 mm) | Nano (12.3x8.3 mm)
// Open-Source Educational Prototype (medical_device_cleared = false)

module sim_socket(l, w, t, ch, flange=3.0) {
  hl = l/2; hw = w/2;
  fl = hl + flange; fw = hw + flange; fc = ch + 1.0;
  union() {
    linear_extrude(height = 1.0)
      polygon(points=[[-fl,-fw],[fl,-fw],[fl,fw-fc],[fl-fc,fw],[-fl,fw]]);
    translate([0, 0, 0.9])
      linear_extrude(height = t + 0.1)
        polygon(points=[[-hl,-hw],[hl,-hw],[hl,hw-ch],[hl-ch,hw],[-hl,hw]]);
  }
}

translate([-36, 0, 0]) sim_socket(25.0, 15.0, 2.4, 3.0);  // Standard
translate([  0, 0, 0]) sim_socket(15.0, 12.0, 2.0, 2.5);  // Micro
translate([ 28, 0, 0]) sim_socket(12.3,  8.3, 1.5, 1.8);  // Nano
