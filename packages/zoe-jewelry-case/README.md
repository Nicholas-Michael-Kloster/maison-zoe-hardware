# zoe-jewelry-case

![](https://komarev.com/ghpvc/?username=Ablation-Tool&color=grey)

```text
ZOE HEIRLOOM JEWELRY CASE (zoe-jewelry-case)
=============================================
OPEN-SOURCE EDUCATIONAL, ROBOTICS & PRECLINICAL BIOMECHANICS RESEARCH PROTOTYPE ONLY
NOT a medical device. Any real pediatric prosthetic/orthotic or clinical use requires
a licensed Certified Prosthetist/Orthotist (CPO), pediatric neurologist/OT/PT, and
FDA/IRB regulatory oversight. Zero autonomous medical actuation; zero clinical claims.
Safety Flags: medical_device_cleared=False, clinical_action_authorized=False,
              cure_claim=False, sentience_claimed=False, executed=False, tokens_used=0

1. OVERVIEW
-----------
zoe-jewelry-case is a modular 6-piece body + brain architecture built around the
universal ZJC-BAY-72-3L 72 mm 3-lead twist-lock bayonet standard and ZJC-BUS-6
electrical pogo-pin bus (5V DC, 500 mA PTC polyfuse limit). Every module snaps into
Together Mode on the 7-port Torso Docking Hub or detaches cleanly into Separate Mode
with zero cross-bleed isolation receipts and deterministic SHA-256 hash chaining.

2. PYTHON RUNTIME (jewelry_case_os)
-----------------------------------
Pure /usr/bin/python3 stdlib package under jewelry_case_os/:
  - constants.py   : ZJC-BAY-72-3L dimensions, ZJC-BUS-6 pins, 9-Sister grid, R5 flags
  - isolation.py   : ModuleSandbox private state isolation & LeaseToken guards
  - bus.py         : 7-port TorsoHubController, 50 deg twist-lock, 500 mA PTC breakers
  - brain_puck.py  : Kloster A_tau(p) offline stem router, 9-Sister hex routes,
                     Book Club & Politics of Bugs governance engine
  - modules.py     : HeadDomeModule (2x4 Braille, 470-940 nm No-Deception ring, 5-band EQ),
                     SpinalCPGModule, GentleTouchArmModule (1.5-3.0 N cap),
                     AssistiveStrideLegModule, TorsoHubModule
  - receipts.py    : Deterministic SHA-256 receipt ledger & hash chain verification
  - system.py      : JewelryCaseSystem orchestrator & export_web_bundle()

3. WATERTIGHT 3D CAD & PRINTABLE KIT (cad/)
-------------------------------------------
All 6 binary .STL meshes fit a 220 x 220 x 220 mm print bed and pack simultaneously
into the 5-bay heirloom tray (with 5x coupler rings):
  - cad/stl/jewelry_case_tray.stl      (216 x 216 x 108 mm, Qty 1)
  - cad/stl/jewelry_case_lid.stl       (216 x 216 x 32 mm, Qty 1)
  - cad/stl/torso_docking_hub.stl      (104 x 100 x 164 mm, Qty 1)
  - cad/stl/cognitive_brain_puck.stl   (74 x 74 x 44 mm, Qty 1)
  - cad/stl/sensory_head_dome.stl      (74 x 74 x 64 mm, Qty 1)
  - cad/stl/limb_spine_coupler_ring.stl (72 x 72 x 24 mm, Qty 5)
  - cad/scad/ : 7 parametric OpenSCAD files sharing zjc_params.scad
  - cad/dxf/  : 2 pure-stdlib AC1009 AutoCAD DXF sheets
  - cad/BOM.csv, cad/BOM.txt, cad/TOLERANCE_STACKUP.json, cad/TOLERANCE_STACKUP.txt,
    cad/cad_preview_sheet.png, PRINT_GUIDE.txt

4. OFFLINE WEB PAGES & PRESENTATION
-----------------------------------
  - index.html                   : Zero-CDN Together/Separate tray, A_tau(p) & SHA-256 panel,
                                   offline Book Club & Politics of Bugs corner
  - viewer.html                  : Zero-CDN interactive WebGL1 3D binary STL viewer
  - assets/zjc_data.json         : Deterministic JSON export from export_web_bundle()
  - zoe_jewelry_case_overview.pptx : 9-slide 16:9 overview deck

5. QUICK COMMANDS
-----------------
  Run CLI demo    : /usr/bin/python3 -B -m jewelry_case_os
  Verify CAD      : /usr/bin/python3 -B cad/verify_cad.py
  Run unit tests  : PYTHONDONTWRITEBYTECODE=1 python3 -m pytest tests -p no:cacheprovider -v
  Run E2E suite   : PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider -v
```
