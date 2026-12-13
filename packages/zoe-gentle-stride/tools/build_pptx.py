#!/usr/bin/env python3
"""Build 16:9 overview presentation docs/Zoe_Gentle_Stride_Overview.pptx.

Uses gentle_stride.safety, gentle_stride.anthropometry, and gentle_stride.cpg_sim
with python-pptx to create a 9-slide non-clinical research deck.
"""

from __future__ import annotations

from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

SITE_PKG = (
    Path.home()
    / "security-tools"
    / "lib"
    / f"python{sys.version_info.major}.{sys.version_info.minor}"
    / "site-packages"
)
if SITE_PKG.is_dir() and str(SITE_PKG) not in sys.path:
    sys.path.append(str(SITE_PKG))

from pptx import Presentation  # noqa: E402
from pptx.dml.color import RGBColor  # noqa: E402
from pptx.enum.shapes import MSO_SHAPE  # noqa: E402
from pptx.enum.text import PP_ALIGN  # noqa: E402
from pptx.util import Inches, Pt  # noqa: E402

from gentle_stride.anthropometry import (  # noqa: E402
    GROWTH_STAGES,
    compute_structural_loads,
)
from gentle_stride.cpg_sim import run_simulation  # noqa: E402
from gentle_stride.safety import (  # noqa: E402
    CLINICAL_OVERSIGHT_DISCLAIMER,
    PRECLINICAL_NOTICE,
    format_slide_footer,
)

BG_DARK = RGBColor(7, 12, 24)
PANEL_DARK = RGBColor(15, 23, 42)
PANEL_ALT = RGBColor(22, 34, 59)
GOLD = RGBColor(234, 179, 75)
CYAN = RGBColor(56, 189, 248)
EMERALD = RGBColor(52, 211, 153)
CORAL = RGBColor(244, 63, 94)
INK = RGBColor(238, 244, 255)
MUTED = RGBColor(158, 179, 209)
BORDER = RGBColor(37, 56, 92)


def _set_bg(slide) -> None:
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = BG_DARK


def _add_header_and_footer(slide, kicker: str, title: str, page_num: int, total_pages: int) -> None:
    # Top accent bar
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.0), Inches(0.0), Inches(13.333), Inches(0.08))
    bar.fill.solid()
    bar.fill.fore_color.rgb = GOLD
    bar.line.fill.background()

    # Kicker
    kbox = slide.shapes.add_textbox(Inches(0.45), Inches(0.18), Inches(10.5), Inches(0.32))
    ktf = kbox.text_frame
    ktf.word_wrap = True
    kp = ktf.paragraphs[0]
    kp.text = kicker
    kp.font.size = Pt(11)
    kp.font.bold = True
    kp.font.color.rgb = GOLD

    # Slide number
    nbox = slide.shapes.add_textbox(Inches(11.3), Inches(0.18), Inches(1.58), Inches(0.32))
    ntf = nbox.text_frame
    np_ = ntf.paragraphs[0]
    np_.alignment = PP_ALIGN.RIGHT
    np_.text = f"Slide {page_num} / {total_pages}"
    np_.font.size = Pt(11)
    np_.font.bold = True
    np_.font.color.rgb = CYAN

    # Title
    tbox = slide.shapes.add_textbox(Inches(0.45), Inches(0.50), Inches(12.43), Inches(0.55))
    ttf = tbox.text_frame
    ttf.word_wrap = True
    tp = ttf.paragraphs[0]
    tp.text = title
    tp.font.size = Pt(24)
    tp.font.bold = True
    tp.font.color.rgb = INK

    # Divider line
    div = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.45), Inches(1.08), Inches(12.43), Inches(0.03))
    div.fill.solid()
    div.fill.fore_color.rgb = BORDER
    div.line.fill.background()

    # Mandatory R5 Footer on every slide
    fbox = slide.shapes.add_textbox(Inches(0.45), Inches(6.72), Inches(12.43), Inches(0.68))
    ftf = fbox.text_frame
    ftf.word_wrap = True
    fp = ftf.paragraphs[0]
    fp.text = format_slide_footer()
    fp.font.size = Pt(9.5)
    fp.font.color.rgb = MUTED


def _add_card_text(slide, left: float, top: float, width: float, height: float, heading: str, bullets: list[str], accent=CYAN) -> None:
    # Background panel with NO text frame content (prevents shape-overlap false positives)
    rect = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
    rect.fill.solid()
    rect.fill.fore_color.rgb = PANEL_DARK
    rect.line.color.rgb = BORDER
    rect.line.width = Pt(1.2)

    hbox = slide.shapes.add_textbox(Inches(left + 0.18), Inches(top + 0.12), Inches(width - 0.36), Inches(0.36))
    htf = hbox.text_frame
    htf.word_wrap = True
    hp = htf.paragraphs[0]
    hp.text = heading
    hp.font.size = Pt(14)
    hp.font.bold = True
    hp.font.color.rgb = accent

    bbox = slide.shapes.add_textbox(Inches(left + 0.18), Inches(top + 0.52), Inches(width - 0.36), Inches(height - 0.64))
    btf = bbox.text_frame
    btf.word_wrap = True
    for i, item in enumerate(bullets):
        p = btf.paragraphs[0] if i == 0 else btf.add_paragraph()
        p.text = f"- {item}"
        p.font.size = Pt(12.5)
        p.font.color.rgb = INK
        p.space_after = Pt(5)


def _style_table(table, headers: list[str], rows: list[list[str]], font_pt: int = 10.5) -> None:
    for c_idx, h in enumerate(headers):
        cell = table.cell(0, c_idx)
        cell.fill.solid()
        cell.fill.fore_color.rgb = PANEL_ALT
        tf = cell.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = h
        p.font.size = Pt(font_pt)
        p.font.bold = True
        p.font.color.rgb = GOLD

    for r_idx, row in enumerate(rows, start=1):
        for c_idx, val in enumerate(row):
            cell = table.cell(r_idx, c_idx)
            cell.fill.solid()
            cell.fill.fore_color.rgb = PANEL_DARK if r_idx % 2 == 1 else RGBColor(18, 28, 48)
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.text = val
            p.font.size = Pt(font_pt)
            p.font.color.rgb = INK


def build_pptx(repo_root: Path) -> Path:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]
    total = 9

    # Slide 1: Title & Overview
    s1 = prs.slides.add_slide(blank)
    _set_bg(s1)
    _add_header_and_footer(
        s1,
        "ZOE-GENTLE-STRIDE | OPEN-SOURCE PRECLINICAL RESEARCH",
        "Growth-Adjustable Pediatric Assistive Legs & Computational Spinal CPG",
        1,
        total,
    )
    _add_card_text(
        s1,
        0.45,
        1.30,
        6.05,
        5.15,
        "CORE ARCHITECTURE",
        [
            "4 overlapping pediatric growth stages: Stage 1 (Early Childhood, 2-4 yrs, 12-16 kg) through Stage 4 (Pre-Teen, 10-12+ yrs, 35-45 kg).",
            "36 watertight binary .STL parts (4 stages x 9 modular CAD subassemblies) + 11 parametric .SCAD sources + 20 AutoCAD R12 .DXF sheets.",
            "Pure /usr/bin/python3 stdlib 8-ODE RK4 Matsuoka half-center spinal-cord CPG & gait-bridge simulator with Kloster A_tau(p) gating.",
            "Zero-CDN offline web showcase (index.html) and interactive 3D WebGL CAD viewer (viewer.html) with zero autoplay.",
        ],
        accent=GOLD,
    )
    _add_card_text(
        s1,
        6.83,
        1.30,
        6.05,
        5.15,
        "PRECLINICAL BOUNDARIES & OVERSIGHT",
        [
            "Strictly educational & preclinical computational/CAD modeling only; emits zero real hardware output and zero neural actuation.",
            "9-Sisters Council framing: Lead tetra (3D CAD/geometry), Support tosi (Linux/build hygiene), Verifier mono (R5 & safety gates), Coordinator zoe.",
            "Mandatory oversight roles for any real clinical care: licensed pediatric neurologists, orthopedic surgeons, Certified Prosthetist-Orthotists (CPO), physical therapists, and FDA/IRB regulatory oversight.",
            "All 6 safety flags fixed at False/0 across Python, DXF, Web, and PPTX surfaces.",
        ],
        accent=EMERALD,
    )

    # Slide 2: 4-Stage Pediatric Anthropometry Table
    s2 = prs.slides.add_slide(blank)
    _set_bg(s2)
    _add_header_and_footer(
        s2,
        "ANTHROPOMETRY | 2.0 TO 12.5 YEARS CONTINUOUS INTERPOLATION",
        "4 Canonical Pediatric Growth Stages (Stage 1 to Stage 4)",
        2,
        total,
    )
    headers2 = ["Stage", "Age (yr)", "Mass (kg)", "Tibial Nom (mm)", "Femoral Nom (mm)", "Foot Nom (mm)", "Calf/Thigh ID (mm)", "Cadence (Hz)"]
    rows2 = [
        [
            s.label,
            f"{s.age_min_yr:.1f}-{s.age_max_yr:.1f}",
            f"{s.mass_min_kg:.0f}-{s.mass_max_kg:.0f}",
            f"{s.tibial_nom_mm:.1f}",
            f"{s.femoral_nom_mm:.1f}",
            f"{s.foot_nom_mm:.1f}",
            f"{s.cuff_calf_inner_diam_mm:.1f} / {s.cuff_thigh_inner_diam_mm:.1f}",
            f"{s.nominal_cadence_hz:.2f}",
        ]
        for s in GROWTH_STAGES
    ]
    tbl2 = s2.shapes.add_table(len(rows2) + 1, len(headers2), Inches(0.45), Inches(1.35), Inches(12.43), Inches(3.3)).table
    _style_table(tbl2, headers2, rows2, font_pt=11)
    _add_card_text(
        s2,
        0.45,
        4.85,
        12.43,
        1.65,
        "CONTINUOUS GROWTH INTERPOLATION",
        [
            "gentle_stride.anthropometry.interpolate_stage(age_years) smoothly interpolates across [2.0, 12.5] years without safety-factor discontinuities.",
            "+40 mm telescoping D-profile pylon travel at 10.0 mm indexing pitch bridges Stage 1 through Stage 4 cleanly.",
        ],
        accent=CYAN,
    )

    # Slide 3: Modular CAD Subassemblies + Preview Image
    s3 = prs.slides.add_slide(blank)
    _set_bg(s3)
    _add_header_and_footer(
        s3,
        "MODULAR OPEN-HARDWARE CAD | 36 WATERTIGHT .STL MESHES",
        "9 Subassemblies: Telescoping Struts, Zero-Pinch Knee Hinge & Leaf-Spring Blade",
        3,
        total,
    )
    preview_png = repo_root / "assets" / "renders" / "orthosis_cad_preview.png"
    if preview_png.is_file():
        s3.shapes.add_picture(str(preview_png), Inches(0.45), Inches(1.28), width=Inches(7.45))
    _add_card_text(
        s3,
        8.12,
        1.28,
        4.76,
        5.22,
        "9 VERIFIED CAD PARTS PER STAGE",
        [
            "1. telescoping_outer_strut (D-profile)",
            "2. telescoping_inner_pylon (10 mm pitch)",
            "3. leaf_spring_foot_blade (carbon/PETG)",
            "4. knee_hinge_upper_clevis (0-deg stop)",
            "5. knee_hinge_lower_yoke (Shore 70A plug)",
            "6. knee_zero_pinch_guard (0.40 mm gap)",
            "7. quick_release_coupler (cross-pin)",
            "8. calf_cuff_shell (+6.0 mm liner)",
            "9. thigh_cuff_shell (+6.0 mm liner)",
        ],
        accent=GOLD,
    )

    # Slide 4: FDM Dimensional Tolerance Stack-Ups
    s4 = prs.slides.add_slide(blank)
    _set_bg(s4)
    _add_header_and_footer(
        s4,
        "TOLERANCE STACK-UP | WORST-CASE MMC / LMC ANALYSIS",
        "FDM Dimensional Tolerances & Zero-Pinch Joint Clearances",
        4,
        total,
    )
    headers4 = ["Mating Interface", "Nominal (mm)", "Bilateral Tol", "Stack (mm)", "MMC Tightest", "LMC Loosest", "Acceptance Criterion"]
    rows4 = [
        ["Telescoping D-Strut Radial", "0.25", "+/-0.10/surf", "+/-0.20", "0.05", "0.45", "Smooth slide; D-flat anti-rotation"],
        ["Zero-Pinch Knee Guard Gap", "0.40", "+/-0.15/surf", "+/-0.30", "0.10", "0.70", "> 0.00 mm motion; < 1.00 mm limit"],
        ["Quick-Release Coupler Fit", "0.20", "+/-0.08/surf", "+/-0.16", "0.04", "0.36", "Zero rattle after cross-pin lock"],
        ["Knee Clevis Axial (1-side)", "0.30", "+/-0.15 FDM", "+/-0.15", "0.15", "0.45", ">= 0.15 mm/side feeler check"],
        ["Breathable Cuff Liner", "6.00", "+12.0 mm dia", "+/-0.15", "5.85", "6.15", "6.0 mm EVA/neoprene liner clearance"],
    ]
    tbl4 = s4.shapes.add_table(len(rows4) + 1, len(headers4), Inches(0.45), Inches(1.35), Inches(12.43), Inches(3.55)).table
    _style_table(tbl4, headers4, rows4, font_pt=11)
    _add_card_text(
        s4,
        0.45,
        5.12,
        12.43,
        1.40,
        "STL & DXF VERIFICATION",
        [
            "All 36 binary STLs pass cad_kernel.verify_stl_mesh (0 open edges, 0 non-manifold edges, 0 degenerate triangles, positive signed volume).",
            "All 4 canonical + 16 per-stage AutoCAD R12 .DXF sheets embed dimension callouts with zero annotation overlap.",
        ],
        accent=EMERALD,
    )

    # Slide 5: Structural Safety Factors & Blade Energy
    s5 = prs.slides.add_slide(blank)
    _set_bg(s5)
    _add_header_and_footer(
        s5,
        "STRUCTURAL MECHANICS | 1.0W STATIC, 1.8W GAIT, 3.0W STUMBLE",
        "Safety Factors (Static >= 4.0, Dynamic >= 2.0) & Leaf-Spring Energy",
        5,
        total,
    )
    headers5 = ["Stage", "W (N)", "F_gait (N)", "F_dyn (N)", "Buckling SF (S/D)", "Pin SF (S/D)", "Blade SF (S/D)", "Min SF (S/D)", "Energy Gait/Dyn (J)"]
    rows5 = []
    for s in GROWTH_STAGES:
        ld = compute_structural_loads(s, dynamic_factor=3.0)
        rows5.append([
            s.stage_id.replace("_", " "),
            f"{ld['W_N']:.1f}",
            f"{ld['F_gait_N']:.1f}",
            f"{ld['F_dyn_N']:.1f}",
            f"{ld['buckling_sf_static']:.1f} / {ld['buckling_sf_dynamic']:.1f}",
            f"{ld['pin_shear_sf_static']:.1f} / {ld['pin_shear_sf_dynamic']:.1f}",
            f"{ld['blade_sf_static']:.2f} / {ld['blade_sf_dynamic']:.2f}",
            f"{ld['sf_static']:.2f} / {ld['sf_dynamic']:.2f}",
            f"{ld['blade_energy_gait_j']:.3f} / {ld['blade_energy_dyn_j']:.3f}",
        ])
    tbl5 = s5.shapes.add_table(len(rows5) + 1, len(headers5), Inches(0.45), Inches(1.35), Inches(12.43), Inches(3.45)).table
    _style_table(tbl5, headers5, rows5, font_pt=10)
    _add_card_text(
        s5,
        0.45,
        5.05,
        12.43,
        1.45,
        "GOVERNING MARGINS",
        [
            "Minimum governing static safety factor across all 4 pediatric stages: 9.23 (requirement >= 4.00 at 1.0W).",
            "Minimum governing dynamic stumble safety factor across all 4 stages: 3.08 (requirement >= 2.00 at 3.0W).",
        ],
        accent=GOLD,
    )

    # Slide 6: 8-ODE Spinal CPG & Stumble Recovery
    s6 = prs.slides.add_slide(blank)
    _set_bg(s6)
    _add_header_and_footer(
        s6,
        "COMPUTATIONAL NEUROMECHANICS | PURE STDLIB RK4",
        "8-ODE Matsuoka Half-Center Spinal CPG & Stumble Recovery",
        6,
        total,
    )
    sim2 = run_simulation(stage_id="stage2_lower_primary", duration_s=10.0, stumble_time_s=3.0, stumble_magnitude=0.65, tau=0.75)
    rm2 = sim2["recovery_metrics"]
    _add_card_text(
        s6,
        0.45,
        1.32,
        6.05,
        5.10,
        "COUPLED HALF-CENTER OSCILLATOR",
        [
            "Models left/right flexor-extensor pairs (u, v adaptation states) integrated via 4th-order Runge-Kutta in pure Python stdlib.",
            "Spontaneously converges from asymmetric startup state to stable anti-phase left/right alternation (stance/swing gating).",
            "Mechanical knee stop enforces min_knee_angle_deg >= 0.0 deg across all stages and extreme stumbles (zero hyperextension).",
            "Deterministic reproducibility: zero random seeds, zero network calls, zero third-party packages in src/gentle_stride/.",
        ],
        accent=CYAN,
    )
    _add_card_text(
        s6,
        6.83,
        1.32,
        6.05,
        5.10,
        "STAGE 2 STUMBLE RECOVERY TELEMETRY",
        [
            f"Stumble applied at t = 3.0 s (magnitude 0.65): peak_phase_error_rad = {rm2['peak_phase_error_rad']:.4f} rad.",
            f"Final phase error after recovery: final_phase_error_rad = {rm2['final_phase_error_rad']:.5f} rad.",
            f"Settled cleanly within {rm2['settled_within_cycles']:.2f} gait cycles (settled={rm2['settled']}).",
            f"Minimum sagittal knee angle: {rm2['min_knee_angle_deg']:.2f} deg (>= 0.0 deg mechanical stop).",
            f"Bilateral stance duty cycle: L={rm2['left_duty_cycle']:.3f}, R={rm2['right_duty_cycle']:.3f}.",
        ],
        accent=EMERALD,
    )

    # Slide 7: Kloster A_tau(p) Gating
    s7 = prs.slides.add_slide(blank)
    _set_bg(s7)
    _add_header_and_footer(
        s7,
        "STABILITY GATE | STRICT PREDICATE FILTERING",
        "Kloster A_tau(p) = |{x in X : p(x) > tau}| Advisory Gating",
        7,
        total,
    )
    kg2 = sim2["kloster_gate"]
    pred_rows = [[x, f"{kg2['p'][x]:.4f}", "PASS (> 0.75)" if kg2["p"][x] > 0.75 else "HOLD (<= 0.75)"] for x in kg2["X"]]
    tbl7 = s7.shapes.add_table(len(pred_rows) + 1, 3, Inches(0.45), Inches(1.35), Inches(7.5), Inches(4.5)).table
    _style_table(tbl7, ["Stability Predicate (x in X)", "Score p(x)", "Gate Status (tau=0.75)"], pred_rows, font_pt=11)
    _add_card_text(
        s7,
        8.20,
        1.35,
        4.68,
        4.50,
        "MONOTONIC THRESHOLDING",
        [
            f"At tau = 0.75: A_tau(p) = {kg2['A_tau']} / {kg2['total_X']} -> {kg2['advisory_state']}.",
            "Strict p(x) > tau inequality ensures tau = 1.0 yields A_tau = 0 and ADVISORY_UNSTABLE_HOLD_RESEARCH_ONLY.",
            "Outputs remain strictly advisory: zero clinical action authorized and zero actuation emitted.",
        ],
        accent=GOLD,
    )

    # Slide 8: Zero-CDN Interactive Web & 3D Viewer
    s8 = prs.slides.add_slide(blank)
    _set_bg(s8)
    _add_header_and_footer(
        s8,
        "AIR-GAPPED WEB DELIVERABLES | HTTP:// & FILE:// PARITY",
        "Zero-CDN Gait Showcase (index.html) & 3D WebGL CAD Viewer (viewer.html)",
        8,
        total,
    )
    _add_card_text(
        s8,
        0.45,
        1.32,
        6.05,
        5.10,
        "INTERACTIVE 3D WEBGL VIEWER (viewer.html)",
        [
            "Powered by assets/js/cad_bundle.js embedding all 36 binary STLs (4 stages x 9 parts), loads identically over file:// and http://.",
            "Interactive controls: growth stage selector, explode spread slider, wireframe overlay, 9 individual part toggles, drag orbit, wheel zoom, and Iso/Front/Side/Top presets.",
            "Zero autoplay: static render on load and event-driven re-render on interaction only.",
        ],
        accent=CYAN,
    )
    _add_card_text(
        s8,
        6.83,
        1.32,
        6.05,
        5.10,
        "GAIT & KLOSTER SHOWCASE (index.html)",
        [
            "Explicit Play / Pause and Trigger Stumble Perturbation buttons with stationary initial canvas (zero autoplay).",
            "Interactive pediatric stage selector, cadence slider, and Kloster tau threshold slider updating live A_tau(p) predicate bars.",
            "Responsive layout verified at 1440x900 desktop and 390x844 mobile with zero horizontal overflow and zero external CDN requests.",
        ],
        accent=EMERALD,
    )

    # Slide 9: R5 Oversight & Verification Summary
    s9 = prs.slides.add_slide(blank)
    _set_bg(s9)
    _add_header_and_footer(
        s9,
        "REGULATORY & SAFETY COMPLIANCE | NON-CLINICAL RESEARCH PROTOTYPE",
        "Clinical Oversight Requirements & Verification Summary",
        9,
        total,
    )
    _add_card_text(
        s9,
        0.45,
        1.32,
        6.05,
        5.10,
        "R5 CLINICAL OVERSIGHT REQUIREMENTS",
        [
            PRECLINICAL_NOTICE,
            CLINICAL_OVERSIGHT_DISCLAIMER,
        ],
        accent=CORAL,
    )
    _add_card_text(
        s9,
        6.83,
        1.32,
        6.05,
        5.10,
        "VERIFIED ARTIFACT CHECKLIST",
        [
            "36 / 36 watertight binary .STL meshes across Stage 1 through Stage 4.",
            "11 / 11 parametric OpenSCAD sources + 20 validated R12 .DXF sheets.",
            "PRINT_GUIDE.txt, README.txt, zero .md files, zero home-path leaks.",
            "Pure /usr/bin/python3 stdlib core + 128-test 4-tier E2E suite.",
        ],
        accent=EMERALD,
    )

    out_path = repo_root / "docs" / "Zoe_Gentle_Stride_Overview.pptx"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))
    return out_path


if __name__ == "__main__":
    out = build_pptx(REPO_ROOT)
    print(f"Wrote {out} ({out.stat().st_size} bytes)")
