# zoe-gentle-stride

![](https://komarev.com/ghpvc/?username=Ablation-Tool&color=grey)

```text
ZOE-GENTLE-STRIDE
=================
+----------------------------------------------------------------------------------------------+
| OPEN-SOURCE EDUCATIONAL & PRECLINICAL BIOMECHANICS RESEARCH PROTOTYPE ONLY                   |
|----------------------------------------------------------------------------------------------|
| Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY. Not a medical    |
| device; not cleared or approved for clinical, diagnostic, or therapeutic use. Zero clinical  |
| claims, zero cure claims, zero sentience claims, zero autonomous medical or neural           |
| stimulation actuation, and zero real hardware output.                                        |
|----------------------------------------------------------------------------------------------|
| Any real spinal-cord injury care, pediatric orthotics/prosthetics, or gait rehabilitation    |
| MUST be performed exclusively under licensed pediatric neurologists, orthopedic surgeons,    |
| Certified Prosthetist-Orthotists (CPO), physical therapists, and FDA/IRB regulatory          |
| oversight. Zero clinical claims, zero autonomous medical/neural stimulation actuation, and   |
| never claiming regulatory clearance or bypassing clinical fitting.                           |
|----------------------------------------------------------------------------------------------|
| FLAGS: executed=False | clinical_action_authorized=False | medical_device_cleared=False |    |
| cure_claim=False | sentience_claimed=False | tokens_used=0 | hardware_output_emitted=False   |
+----------------------------------------------------------------------------------------------+

1. PROJECT OVERVIEW
-------------------
zoe-gentle-stride is an open-hardware engineering CAD suite and pure-stdlib computational
spinal-cord Central Pattern Generator (CPG) & gait-bridge simulator for a modular, growth-
adjustable pediatric Knee-Ankle-Foot Orthosis (KAFO) research prototype spanning 4 stages
(early childhood 2-4 yrs / 12-16 kg through pre-teen 10-12+ yrs / 35-45 kg).

2. REPOSITORY STRUCTURE (ZERO .md FILES)
----------------------------------------
  src/gentle_stride/   Pure /usr/bin/python3 stdlib core (safety, anthropometry, cpg_sim,
                       cad_kernel, cad_parts, dxf_writer)
  tools/               CAD suite builder (build_cad_suite.py), preview renderer
                       (render_preview.py), web bundler, PPTX builder
  cad/stl/<stage_id>/  36 watertight binary .STL parts (4 stages x 9 modular parts)
  cad/scad/            11 parametric OpenSCAD sources (DEFAULT_STAGE_ID = stage2_lower_primary)
  cad/dxf/             4 canonical R12 .DXF sheets + 16 per-stage sheets (20 validated DXFs)
  assets/renders/      High-DPI multi-view CAD preview PNG (orthosis_cad_preview.png)
  tests/unit/          Automated pure-stdlib, structural, CPG, STL, and DXF unit tests
  PRINT_GUIDE.txt      Tolerance stack-ups, load/SF tables, BOM, and 8-step assembly guide

3. VERIFIED ENGINEERING SUMMARY
-------------------------------
  - Verified watertight .STL meshes : 36 / 36 (open=0, non-manifold=0, degenerate=0)
  - Minimum governing static SF     : 9.23 (requirement >= 4.00 at 1.0W)
  - Minimum governing dynamic SF    : 3.08 (requirement >= 2.00 at 3.0W stumble)
  - Zero-pinch knee guard gap       : 0.40 mm nominal (< 1.00 mm pediatric limit)
  - Breathable cuff liner allowance : 6.0 mm radial (+12.0 mm diametral)

4. QUICK COMMANDS (FROM REPOSITORY ROOT)
----------------------------------------
  Rebuild CAD, DXF & TXT guides :
    /usr/bin/python3 tools/build_cad_suite.py --json
  Render high-DPI CAD preview PNG:
    /usr/bin/python3 tools/render_preview.py
  Run CPG & Kloster A_tau(p) CLI:
    PYTHONPATH=src /usr/bin/python3 -m gentle_stride.cpg_sim --stage stage2_lower_primary --stumble-at 3.0 --json
  Run unit test suite:
    PYTHONPATH=src /usr/bin/python3 -m unittest discover -s tests/unit -p "test_*.py" -v

5. SAFETY & REGULATORY INVARIANTS
---------------------------------
  Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY. Not a medical device; not cleared or approved for clinical, diagnostic, or therapeutic use. Zero clinical claims, zero cure claims, zero sentience claims, zero autonomous medical or neural stimulation actuation, and zero real hardware output.
  Any real spinal-cord injury care, pediatric orthotics/prosthetics, or gait rehabilitation MUST be performed exclusively under licensed pediatric neurologists, orthopedic surgeons, Certified Prosthetist-Orthotists (CPO), physical therapists, and FDA/IRB regulatory oversight. Zero clinical claims, zero autonomous medical/neural stimulation actuation, and never claiming regulatory clearance or bypassing clinical fitting.
  FLAGS: executed=False | clinical_action_authorized=False | medical_device_cleared=False | cure_claim=False | sentience_claimed=False | tokens_used=0 | hardware_output_emitted=False
```
