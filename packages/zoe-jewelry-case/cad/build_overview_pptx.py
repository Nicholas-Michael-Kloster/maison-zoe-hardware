#!/usr/bin/env python3
"""Build 16:9 overview presentation zoe_jewelry_case_overview.pptx."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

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

from jewelry_case_os.constants import (  # noqa: E402
    BAYONET_COLLAR_OD_MM,
    BAYONET_HARD_STOP_DEG,
    BAYONET_SPIGOT_OD_MM,
    BAYONET_THROAT_ID_MM,
    BAYONET_TWIST_ANGLE_DEG,
    NON_CLINICAL_NOTICE,
)

BG_DARK = RGBColor(7, 12, 24)
PANEL_DARK = RGBColor(15, 23, 42)
PANEL_ALT = RGBColor(22, 34, 59)
GOLD = RGBColor(234, 179, 75)
CYAN = RGBColor(56, 189, 248)
EMERALD = RGBColor(52, 211, 153)
VIOLET = RGBColor(192, 132, 252)
INK = RGBColor(238, 244, 255)
MUTED = RGBColor(158, 179, 209)
BORDER = RGBColor(37, 56, 92)

FOOTER_TEXT = (
    "Open-Source Educational, Robotics & Preclinical Biomechanics Research Prototype ONLY | "
    "Requires CPO, pediatric neurologist/OT/PT & FDA/IRB oversight. | "
    "medical_device_cleared=False, clinical_action_authorized=False, cure_claim=False, "
    "sentience_claimed=False, executed=False, tokens_used=0"
)


def _set_bg(slide) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = BG_DARK


def _add_chrome(slide, kicker: str, title: str, idx: int, total: int) -> None:
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.08))
    bar.fill.solid()
    bar.fill.fore_color.rgb = GOLD
    bar.line.fill.background()

    kb = slide.shapes.add_textbox(Inches(0.45), Inches(0.18), Inches(10.5), Inches(0.32))
    kp = kb.text_frame.paragraphs[0]
    kp.text = kicker
    kp.font.size = Pt(11)
    kp.font.bold = True
    kp.font.color.rgb = GOLD

    nb = slide.shapes.add_textbox(Inches(11.3), Inches(0.18), Inches(1.58), Inches(0.32))
    np_ = nb.text_frame.paragraphs[0]
    np_.alignment = PP_ALIGN.RIGHT
    np_.text = f"Slide {idx} / {total}"
    np_.font.size = Pt(11)
    np_.font.bold = True
    np_.font.color.rgb = CYAN

    tb = slide.shapes.add_textbox(Inches(0.45), Inches(0.50), Inches(12.43), Inches(0.55))
    tf = tb.text_frame
    tf.word_wrap = True
    tp = tf.paragraphs[0]
    tp.text = title
    tp.font.size = Pt(24)
    tp.font.bold = True
    tp.font.color.rgb = INK

    div = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.45), Inches(1.08), Inches(12.43), Inches(0.03))
    div.fill.solid()
    div.fill.fore_color.rgb = BORDER
    div.line.fill.background()

    fb = slide.shapes.add_textbox(Inches(0.45), Inches(6.74), Inches(12.43), Inches(0.66))
    ftf = fb.text_frame
    ftf.word_wrap = True
    fp = ftf.paragraphs[0]
    fp.text = FOOTER_TEXT
    fp.font.size = Pt(9.5)
    fp.font.color.rgb = MUTED


def _add_card(slide, left: float, top: float, width: float, height: float, heading: str, bullets: list[str], accent=GOLD) -> None:
    rect = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
    rect.fill.solid()
    rect.fill.fore_color.rgb = PANEL_DARK
    rect.line.color.rgb = BORDER
    rect.line.width = Pt(1.2)

    hb = slide.shapes.add_textbox(Inches(left + 0.18), Inches(top + 0.12), Inches(width - 0.36), Inches(0.36))
    htf = hb.text_frame
    htf.word_wrap = True
    hp = htf.paragraphs[0]
    hp.text = heading
    hp.font.size = Pt(14)
    hp.font.bold = True
    hp.font.color.rgb = accent

    bb = slide.shapes.add_textbox(Inches(left + 0.18), Inches(top + 0.52), Inches(width - 0.36), Inches(height - 0.64))
    btf = bb.text_frame
    btf.word_wrap = True
    for i, b in enumerate(bullets):
        p = btf.paragraphs[0] if i == 0 else btf.add_paragraph()
        p.text = f"- {b}"
        p.font.size = Pt(12.5)
        p.font.color.rgb = INK
        p.space_after = Pt(5)


def _style_table(table, headers: list[str], rows: list[list[str]], font_pt: int = 10.5) -> None:
    for c_idx, h in enumerate(headers):
        cell = table.cell(0, c_idx)
        cell.fill.solid()
        cell.fill.fore_color.rgb = PANEL_ALT
        p = cell.text_frame.paragraphs[0]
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
    spec = json.loads((repo_root / "cad" / "cad_spec.json").read_text(encoding="utf-8"))
    stack = json.loads((repo_root / "cad" / "TOLERANCE_STACKUP.json").read_text(encoding="utf-8"))
    with (repo_root / "cad" / "BOM.csv").open("r", encoding="utf-8") as fh:
        bom_rows = list(csv.DictReader(fh))

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]
    total = 9

    # Slide 1: Overview
    s1 = prs.slides.add_slide(blank)
    _set_bg(s1)
    _add_chrome(s1, "ZOE HEIRLOOM JEWELRY CASE | MODULAR 6-PIECE SYSTEM", "Snap All Pieces Into Together Mode - Or Pluck Apart Into Separate Mode", 1, total)
    _add_card(
        s1, 0.45, 1.30, 6.05, 5.15, "SYSTEM ARCHITECTURE",
        [
            "Universal ZJC-BAY-72-3L 72 mm 3-lead twist-lock bayonet bus connecting 7 Torso Hub ports (HEAD, BRAIN, SPINE, ARM_L, ARM_R, LEG_L, LEG_R).",
            "Together Mode: synchronized multi-module operation with 5V DC / 500 mA PTC breaker isolation.",
            "Separate Mode: zero cross-bleed standalone execution in private ModuleSandbox compartments.",
            "6 watertight binary .STL parts fitting a 220 x 220 x 220 mm print bed and nesting simultaneously in the 5-bay heirloom tray.",
        ],
        accent=GOLD,
    )
    _add_card(
        s1, 6.83, 1.30, 6.05, 5.15, "GOVERNANCE, RECEIPTS & BOOK CLUB",
        [
            "9-Sister Honeycomb Brain Puck with deterministic Kloster A_tau(p) offline routing (tokens_used=0).",
            "Deterministic SHA-256 hash-chained receipts verifying Together vs. Separate isolation.",
            "Offline Book Club & Politics of Bugs governance salon with mono 1-bit PASS/HALT/REJECT verdicts.",
            "Strict non-clinical educational & preclinical prototype framing with CPO/neurologist/OT/PT/FDA/IRB oversight notices.",
        ],
        accent=EMERALD,
    )

    # Slide 2: Universal 72 mm Bayonet & ZJC-BUS-6
    s2 = prs.slides.add_slide(blank)
    _set_bg(s2)
    _add_chrome(s2, "MECHANICAL & ELECTRICAL BUS STANDARD", "ZJC-BAY-72-3L 72 mm Twist-Lock Bayonet & ZJC-BUS-6 Pinout", 2, total)
    _add_card(
        s2, 0.45, 1.30, 6.05, 5.15, "72 MM HERMIT-SHELL BAYONET",
        [
            f"Collar OD: {BAYONET_COLLAR_OD_MM:.1f} mm | Spigot OD: {BAYONET_SPIGOT_OD_MM:.1f} mm | Throat ID: {BAYONET_THROAT_ID_MM:.1f} mm.",
            f"Insertion depth: 12.0 mm | Twist lock: {BAYONET_TWIST_ANGLE_DEG:.1f} deg CW | Hard stop: {BAYONET_HARD_STOP_DEG:.1f} deg.",
            "Asymmetric 3-lug poka-yoke keying (40 deg / 30 deg / 30 deg at 0/120/240 deg) prevents mis-registration.",
            "Central 48.0 mm bore plenum routes power & bus leads safely inside the torso hub.",
        ],
        accent=CYAN,
    )
    _add_card(
        s2, 6.83, 1.30, 6.05, 5.15, "6-PIN ZJC-BUS-6 & 3-LEAD MAPPING",
        [
            "3-lead logical architecture: PWR_RAIL (5V/GND), BUS_DATA (TX/RX/MOD_ID), SAFETY_INTERLOCK.",
            "26.5 mm pitch radius (53.0 mm PCD) with 60 deg pin spacing; GND first-make/last-break, VBUS_5V last-make.",
            "500 mA PTC polyfuse protection per port (2500 mW total hub budget, 42 C thermal ceiling).",
            "Single-port breaker trip isolates faulted limb while keeping Brain, Head, and healthy ports online.",
        ],
        accent=GOLD,
    )

    # Slide 3: Together vs Separate Isolation & Receipts
    s3 = prs.slides.add_slide(blank)
    _set_bg(s3)
    _add_chrome(s3, "STATE ISOLATION & CRYPTOGRAPHIC RECEIPTS", "Together Mode <-> Separate Mode Zero-Cross-Bleed Verification", 3, total)
    _add_card(
        s3, 0.45, 1.30, 6.05, 5.15, "BIDIRECTIONAL DETACHMENT",
        [
            "Every module owns an isolated ModuleSandbox and epoch-scoped LeaseToken.",
            "Plucking any module invalidates its lease token immediately; stale token replay is rejected.",
            "Re-docking a fresh module into the same port sees zero residue from prior occupants.",
            "In Separate Mode, Brain Puck, Head Dome, Spinal CPG, Gentle-Touch Arms, and Stride Legs operate standalone.",
        ],
        accent=VIOLET,
    )
    _add_card(
        s3, 6.83, 1.30, 6.05, 5.15, "DETERMINISTIC SHA-256 RECEIPTS",
        [
            "Pure /usr/bin/python3 stdlib ReceiptLedger generates canonical JSON SHA-256 hashes.",
            "Timestamps excluded from hash payload so independent runs produce byte-identical 64-hex digests.",
            "Sequential steps form a tamper-evident prev_receipt_sha256 -> receipt_sha256 hash chain.",
            "Every receipt embeds all 6 R5 governance flags (False/0) and isolation_verified=True.",
        ],
        accent=EMERALD,
    )

    # Slide 4: 9-Sister Brain Puck, Kloster A_tau(p) & Book Club
    s4 = prs.slides.add_slide(blank)
    _set_bg(s4)
    _add_chrome(s4, "COGNITIVE BRAIN PUCK & GOVERNANCE", "9-Sister Honeycomb, Kloster A_tau(p) & Book Club / Politics of Bugs", 4, total)
    _add_card(
        s4, 0.45, 1.30, 6.05, 5.15, "KLOSTER A_TAU(P) OFFLINE ROUTER",
        [
            "Flat-topped axial 9-Sister Honeycomb grid centered on zoe (0,0) with deterministic BFS shortest paths.",
            "Default tau = 0.08 computes complexity intensity, 5-tier softmax, and A_tau(p) = sum w(t) * p_norm(t).",
            "Unconditional offline gate forces gear1_eliza / local_qwen with tokens_used=0 and executed=False.",
            "Sensory Head Dome pairs 2x4 Braille cell encoding with 470-940 nm No-Deception optical ring and 5-band EQ.",
        ],
        accent=CYAN,
    )
    _add_card(
        s4, 6.83, 1.30, 6.05, 5.15, "BOOK CLUB & POLITICS OF BUGS",
        [
            "Offline Book Club scenarios ('The Borrowed Shell & Modular Growth', 'Why Softness Needs Hardware Limits').",
            "Politics of Bugs ethical governance rounds featuring mono 1-bit PASS / HALT / REJECT verdicts.",
            "Zero cloud calls, zero external APIs, deterministic multi-sister council dialogue playback.",
            "Synchronized across Python runtime, assets/zjc_data.json, and index.html salon.",
        ],
        accent=GOLD,
    )

    # Slide 5: 6-Part CAD Suite + Embedded Preview Sheet
    s5 = prs.slides.add_slide(blank)
    _set_bg(s5)
    _add_chrome(s5, "WATERTIGHT BINARY .STL & 220 MM BED PACKING", "6 Printable CAD Subassemblies & 5-Bay Heirloom Tray Preview", 5, total)
    preview_img = repo_root / "cad" / "cad_preview_sheet.png"
    if preview_img.is_file():
        s5.shapes.add_picture(str(preview_img), Inches(0.45), Inches(1.26), width=Inches(7.35))
    _add_card(
        s5, 8.02, 1.26, 4.86, 5.20, "6 WATERTIGHT STL PARTS (<= 220 MM)",
        [
            "jewelry_case_tray.stl (216x216x108 mm)",
            "jewelry_case_lid.stl (216x216x32 mm)",
            "torso_docking_hub.stl (104x100x164 mm)",
            "cognitive_brain_puck.stl (74x74x44 mm)",
            "sensory_head_dome.stl (74x74x64 mm)",
            "limb_spine_coupler_ring.stl (72x72x24 mm, Qty 5)",
            "Simultaneous 8-part tray nesting + 2x AC1009 DXF + 7x OpenSCAD files.",
        ],
        accent=GOLD,
    )

    # Slide 6: Tolerance Stack-Up Table
    s6 = prs.slides.add_slide(blank)
    _set_bg(s6)
    _add_chrome(s6, "FDM DIMENSIONAL TOLERANCE STACK-UP", "Worst-Case (WC) Clearances & Shear Margins Across 220 mm Bed", 6, total)
    headers6 = ["Stackup ID", "Description", "Nominal (mm)", "WC Min (mm)", "WC Max (mm)", "Status"]
    rows6 = [
        [
            str(item.get("id", "")),
            str(item.get("name", item.get("description", "")))[:46],
            f"{float(item.get('nominal_mm', 0.0)):.2f}",
            f"{float(item.get('wc_min_mm', 0.0)):.2f}",
            f"{float(item.get('wc_max_mm', 0.0)):.2f}",
            "PASS" if item.get("pass") else "FAIL",
        ]
        for item in stack.get("stackups", [])[:7]
    ]
    tbl6 = s6.shapes.add_table(len(rows6) + 1, len(headers6), Inches(0.45), Inches(1.32), Inches(12.43), Inches(4.85)).table
    _style_table(tbl6, headers6, rows6, font_pt=10.5)

    # Slide 7: Complete BOM Table
    s7 = prs.slides.add_slide(blank)
    _set_bg(s7)
    _add_chrome(s7, "BILL OF MATERIALS (BOM)", "Printed Parts, 5x Bayonet Couplers, M3 Fasteners & Pogo Pins", 7, total)
    headers7 = ["Item / Part", "Qty", "Category", "Material / Spec", "Notes"]
    rows7 = []
    for r in bom_rows[:9]:
        vals = list(r.values())
        rows7.append([str(vals[i])[:40] if i < len(vals) else "" for i in range(5)])
    tbl7 = s7.shapes.add_table(len(rows7) + 1, len(headers7), Inches(0.45), Inches(1.32), Inches(12.43), Inches(5.1)).table
    _style_table(tbl7, headers7, rows7, font_pt=10)

    # Slide 8: Zero-CDN Interactive Web Showcase & 3D Viewer
    s8 = prs.slides.add_slide(blank)
    _set_bg(s8)
    _add_chrome(s8, "AIR-GAPPED WEB DELIVERABLES", "Zero-CDN index.html Salon & viewer.html 3D STL Inspector", 8, total)
    _add_card(
        s8, 0.45, 1.30, 6.05, 5.15, "INDEX.HTML INTERACTIVE SALON",
        [
            "Interactive Together <-> Separate docking/plucking across all 7 Torso Hub ports.",
            "Live Kloster A_tau(p) threshold slider matching Python brain_puck routing.",
            "Synchronous SHA-256 receipt updates and offline Book Club / Politics of Bugs salon.",
            "Zero external CDNs, zero autoplay, works over http:// and file://.",
        ],
        accent=GOLD,
    )
    _add_card(
        s8, 6.83, 1.30, 6.05, 5.15, "VIEWER.HTML 3D WEBGL INSPECTOR",
        [
            "Renders all 6 binary .STL files in WebGL1 with DataView triangle/bbox parsing.",
            "Displays live triangle counts, bounding-box dimensions (<= 220 mm), and volume.",
            "Interactive pointer drag orbit, wheel zoom, and Iso/Front/Side/Top presets.",
            "Responsive layout verified at 375x812 mobile and 1440x900 desktop.",
        ],
        accent=CYAN,
    )

    # Slide 9: R5 Non-Clinical Safety & Oversight
    s9 = prs.slides.add_slide(blank)
    _set_bg(s9)
    _add_chrome(s9, "R5 REGULATORY FRAMING & RELEASE GATE", "Non-Clinical Research Boundaries, CPO/FDA/IRB Oversight & Hygiene", 9, total)
    _add_card(
        s9, 0.45, 1.30, 6.05, 5.15, "MANDATORY CLINICAL OVERSIGHT",
        [
            NON_CLINICAL_NOTICE,
            "5V DC <= 500 mA USB-C educational benchtop limit ONLY; zero autonomous medical actuation.",
            "Passive tactile compliance capped within [1.5, 3.0] N; CPG amplitudes clamped in Separate Mode.",
        ],
        accent=EMERALD,
    )
    _add_card(
        s9, 6.83, 1.30, 6.05, 5.15, "RELEASE HYGIENE SUMMARY",
        [
            "Zero .md files inside zoe-jewelry-case; plain-text README.txt & PRINT_GUIDE.txt.",
            "Pure /usr/bin/python3 stdlib core in jewelry_case_os/ verified by AST audit.",
            "Zero home-path leaks, zero files >= 50 MB, single-line git commit hygiene.",
            f"All {len(spec.get('parts', []))} CAD parts verified watertight via cad/verify_cad.py.",
        ],
        accent=GOLD,
    )

    out_path = repo_root / "zoe_jewelry_case_overview.pptx"
    prs.save(str(out_path))
    return out_path


if __name__ == "__main__":
    out = build_pptx(REPO_ROOT)
    print(f"Wrote {out} ({out.stat().st_size} bytes)")
