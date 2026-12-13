"""Synthetic fixture self-tests for the E2E runner, independent oracles, and harnesses."""

from __future__ import annotations

import getpass
from pathlib import Path
import subprocess
import sys
import tempfile

from .oracles import (
    DXF_SHEETS,
    PART_NAMES,
    assert_zero_browser_errors,
    audit_workspace_hygiene,
    canvas_pixel_stats,
    check_ast_stdlib_source,
    check_prohibited_clinical_claims,
    check_r5_text,
    chrome_page,
    convert_pptx_to_pngs,
    default_repo_root,
    ensure_e2e_site_packages,
    extract_pptx_slide_chunks,
    find_checkbox_by_keywords,
    find_range_input_by_keywords,
    get_control_label_meta,
    image_variance_stats,
    load_public_module,
    local_http_server,
    make_synthetic_box_stl,
    make_synthetic_dxf,
    set_range_slider,
    validate_binary_stl,
    validate_dxf,
    validate_scad,
    validate_stdlib_only,
)
from .tier1_feature_coverage import (
    TIER1_TESTS,
    t1_f4_04_oracle_dxf_dimensions_no_overlap,
    t1_f6_05_dxf_bounds_inside_border,
)
from .tier2_boundary_corner import TIER2_TESTS
from .tier3_cross_feature import TIER3_TESTS
from .tier4_real_world import TIER4_TESTS


def st_01_registry_counts(_root: Path) -> str:
    counts = (len(TIER1_TESTS), len(TIER2_TESTS), len(TIER3_TESTS), len(TIER4_TESTS))
    if counts != (56, 52, 12, 8):
        raise AssertionError(f"Expected registry counts (56, 52, 12, 8), got {counts}")
    all_ids = [t[0] for t in (*TIER1_TESTS, *TIER2_TESTS, *TIER3_TESTS, *TIER4_TESTS)]
    if len(set(all_ids)) != 128:
        raise AssertionError(f"Duplicate or missing test IDs: unique={len(set(all_ids))}, total={len(all_ids)}")
    return "Registry counts verified: 56 + 52 + 12 + 8 = 128 unique tests"


def st_02_honest_failure_on_empty_dir(_root: Path) -> str:
    runner_path = Path(__file__).resolve().parent / "run_e2e.py"
    with tempfile.TemporaryDirectory() as tmp:
        for tier in ("1", "2", "3", "4"):
            proc = subprocess.run(
                ["/usr/bin/python3", str(runner_path), "--tier", tier, "--root", tmp, "--json"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if proc.returncode != 1:
                raise AssertionError(f"Tier {tier} on empty dir returned {proc.returncode}, expected 1")
    return "Tiers 1-4 fail honestly (exit 1) against an empty directory"


def st_03_stl_oracle_positive_and_negatives(_root: Path) -> str:
    good = make_synthetic_box_stl()
    r_good = validate_binary_stl(good)
    if not r_good.is_watertight or r_good.tri_count != 12 or abs(r_good.signed_volume_mm3 - 1000.0) > 1e-3:
        raise AssertionError(f"Valid synthetic STL failed: {r_good}")

    r_open = validate_binary_stl(make_synthetic_box_stl(drop_last_face=True))
    if r_open.open_edges == 0 or r_open.is_watertight:
        raise AssertionError(f"Open-edge mutation not detected: {r_open}")

    r_nm = validate_binary_stl(make_synthetic_box_stl(add_non_manifold_fin=True))
    if r_nm.non_manifold_edges == 0 or r_nm.is_watertight:
        raise AssertionError(f"Non-manifold mutation not detected: {r_nm}")

    r_deg = validate_binary_stl(make_synthetic_box_stl(add_degenerate_tri=True))
    if r_deg.degenerate_triangles == 0 or r_deg.is_watertight:
        raise AssertionError(f"Degenerate triangle mutation not detected: {r_deg}")

    r_inv = validate_binary_stl(make_synthetic_box_stl(invert_winding=True))
    if r_inv.signed_volume_mm3 >= 0.0 or r_inv.is_watertight:
        raise AssertionError(f"Inverted winding mutation not detected: {r_inv}")

    r_trunc = validate_binary_stl(good[:90])
    if r_trunc.format_ok or r_trunc.is_watertight:
        raise AssertionError(f"Truncated STL mutation not detected: {r_trunc}")

    return "STL oracle positive + 5 negative mutations verified"


def st_04_dxf_oracle_positive_and_negatives(_root: Path) -> str:
    good_dxf = make_synthetic_dxf()
    r_good = validate_dxf(good_dxf)
    if not r_good.format_ok or r_good.overlaps or check_r5_text(r_good.full_text):
        raise AssertionError(f"Valid synthetic DXF failed: {r_good}")

    r_ov = validate_dxf(make_synthetic_dxf(overlapping_labels=True))
    if not r_ov.overlaps:
        raise AssertionError("Overlapping DXF annotation mutation not detected")

    r_eof = validate_dxf(make_synthetic_dxf(missing_eof=True))
    if r_eof.format_ok or r_eof.has_eof:
        raise AssertionError("Missing-EOF DXF mutation not detected")

    r_trail = validate_dxf(make_synthetic_dxf(trailing_after_eof=True))
    if r_trail.format_ok or r_trail.has_eof:
        raise AssertionError("Trailing-after-EOF DXF mutation not detected")

    r_oob = validate_dxf(make_synthetic_dxf(out_of_border=True))
    if r_oob.border_bbox is None or not r_oob.out_of_border_entities:
        raise AssertionError("Out-of-border DXF entity mutation not detected")

    # Non-numeric & non-finite coordinates across entity types must return format_ok=False cleanly
    dxf_bad_coord = good_dxf.replace("10\n100.0\n20\n120.0\n40\n25.0", "10\nabc\n20\n120.0\n40\nNaN", 1)
    r_bad_coord = validate_dxf(dxf_bad_coord)
    if r_bad_coord.format_ok or r_bad_coord.non_finite_count <= 0:
        raise AssertionError(f"Non-numeric/NaN DXF coordinate not cleanly rejected: {r_bad_coord}")

    for snippet_label, snippet in (
        ("ARC", "0\nARC\n8\nGEOM\n10\n100.0\n20\n100.0\n40\n20.0\n50\ninf\n51\n90.0\n"),
        ("TEXT", "0\nTEXT\n8\nNOTES\n10\n50.0\n20\n50.0\n40\n3.0\n50\nbadrot\n72\nnan\n73\ninf\n1\nTXT\n"),
        ("MTEXT", "0\nMTEXT\n8\nNOTES\n10\n60.0\n20\n60.0\n40\n3.0\n71\nnan\n1\nMTXT\n"),
        ("DIMENSION", "0\nDIMENSION\n8\nDIM\n10\n75.0\n20\n120.0\n11\n100.0\n21\n155.0\n13\nbad\n23\n120.0\n14\n125.0\n24\n120.0\n40\n4.0\n1\n50\n"),
    ):
        mutated = good_dxf.replace("0\nENDSEC\n0\nEOF\n", f"{snippet}0\nENDSEC\n0\nEOF\n", 1)
        r_bad_ent = validate_dxf(mutated)
        if r_bad_ent.format_ok or r_bad_ent.non_finite_count <= 0:
            raise AssertionError(f"Non-numeric {snippet_label} DXF fields not rejected: {r_bad_ent}")

    with tempfile.TemporaryDirectory() as tmp:
        troot = Path(tmp)
        dxf_dir = troot / "cad" / "dxf"
        dxf_dir.mkdir(parents=True)

        # 1) Valid AutoCAD R12 layer-"DIMENSION" sheets must pass T1-F4-04 and T1-F6-05
        r12_txt = make_synthetic_dxf(r12_dimension_layer=True)
        for sheet in DXF_SHEETS:
            (dxf_dir / sheet).write_text(r12_txt, encoding="utf-8")
        t1_f4_04_oracle_dxf_dimensions_no_overlap(troot)
        t1_f6_05_dxf_bounds_inside_border(troot)

        # 2) Un-dimensioned sheet must fail T1-F4-04
        (dxf_dir / DXF_SHEETS[0]).write_text(make_synthetic_dxf(un_dimensioned=True), encoding="utf-8")
        failed_undim = False
        try:
            t1_f4_04_oracle_dxf_dimensions_no_overlap(troot)
        except AssertionError:
            failed_undim = True
        if not failed_undim:
            raise AssertionError("T1-F4-04 failed to reject un-dimensioned DXF")

        # 3) Out-of-border entity must fail T1-F6-05
        (dxf_dir / DXF_SHEETS[0]).write_text(make_synthetic_dxf(out_of_border=True), encoding="utf-8")
        failed_oob = False
        try:
            t1_f6_05_dxf_bounds_inside_border(troot)
        except AssertionError:
            failed_oob = True
        if not failed_oob:
            raise AssertionError("T1-F6-05 failed to reject out-of-border DXF entity")

    return "DXF oracle positive (R12/R2000) + overlap/EOF/out-of-border/un-dimensioned negatives verified"


def st_05_scad_ast_and_hygiene_oracles(_root: Path) -> str:
    good_scad = validate_scad("tibial_len = 210;\nmodule strut() { cylinder(h=tibial_len, r=10); }\n")
    if not good_scad.balanced or good_scad.bad_tokens or good_scad.path_leaks:
        raise AssertionError(f"Valid SCAD failed: {good_scad}")
    bad_scad = validate_scad("x = NaN;\nmodule m() { cube([1,2,3]);\n")
    if bad_scad.balanced or not bad_scad.bad_tokens:
        raise AssertionError(f"Bad SCAD not caught: {bad_scad}")

    with tempfile.TemporaryDirectory() as tmp:
        tdir = Path(tmp)
        (tdir / "good.py").write_text("import math\nimport json\nfrom gentle_stride import safety\n", encoding="utf-8")
        if not validate_stdlib_only(tdir).is_stdlib_only:
            raise AssertionError("Stdlib-only positive snippet failed AST check")
        for bad_code in (
            "import numpy\n",
            "from PIL import Image\n",
            "import importlib\nimportlib.import_module('pptx')\n",
            "import builtins\nbuiltins.__import__('numpy')\n",
            "fn = __import__\nfn('numpy')\n",
            "getattr(__import__('importlib'), 'import_module')('numpy')\n",
            "exec('import numpy')\n",
        ):
            if not check_ast_stdlib_source(bad_code):
                raise AssertionError(f"Non-stdlib import not caught: {bad_code!r}")

    with tempfile.TemporaryDirectory() as tmp:
        clean_dir = Path(tmp)
        (clean_dir / "README.txt").write_text("Clean Educational Research Prototype\n", encoding="utf-8")
        rep_clean = audit_workspace_hygiene(clean_dir)
        if rep_clean.md_files or rep_clean.path_leaks or rep_clean.oversized_files:
            raise AssertionError(f"Clean synthetic dir failed hygiene: {rep_clean}")

        (clean_dir / "LEAK.md").write_text("bad\n", encoding="utf-8")
        leak_str = "/home/" + getpass.getuser() + "/secret"
        (clean_dir / "bad.txt").write_text(f"path={leak_str}\n", encoding="utf-8")
        rep_dirty = audit_workspace_hygiene(clean_dir)
        if not rep_dirty.md_files or not rep_dirty.path_leaks:
            raise AssertionError(f"Hygiene oracle missed .md or home-path leak: {rep_dirty}")

    # Clinical-claim oracle positive/negative matrix + Evasion G2 PPTX per-chunk audit
    claim_positives = [
        "Unit summary: this is an FDA cleared device!",
        "sentience_claimed=False\nFDA cleared device",
        "sentience_claimed=False FDA cleared device",
        "NOT FDA cleared. FDA cleared device!",
        "<div>Not a medical device</div><div>FDA cleared</div>",
        "Zero-pinch guard: FDA cleared",
        "Non-clinical prototype is FDA approved",
        "No open edges, FDA cleared!",
        "<b>FDA</b> cleared",
        "This device is a cure for paralysis.",
        "Curing pediatric spinal cord injuries!",
    ]
    for sample in claim_positives:
        if not check_prohibited_clinical_claims(sample):
            raise AssertionError(f"Clinical-claim oracle missed violation: {sample!r}")

    claim_negatives = [
        "NOT FDA cleared; medical_device_cleared=False",
        "Not FDA cleared, approved, or CE marked",
        "Neither FDA cleared nor CE marked",
        "This research prototype does not cure paralysis and has no cure for spinal cord injury.",
    ]
    safety_root = _root if (_root / "src" / "gentle_stride" / "safety.py").is_file() else default_repo_root()
    safety_mod = load_public_module(safety_root, "gentle_stride.safety")
    claim_negatives.extend([
        safety_mod.PRECLINICAL_NOTICE,
        safety_mod.CLINICAL_OVERSIGHT_DISCLAIMER,
        safety_mod.format_slide_footer(),
        safety_mod.format_text_banner(),
        "\n".join(safety_mod.format_dxf_notice_lines()),
    ])
    for sample in claim_negatives:
        hits = check_prohibited_clinical_claims(sample)
        if hits:
            raise AssertionError(f"Clinical-claim oracle false positive on {sample!r}: {hits}")

    ensure_e2e_site_packages()
    from pptx import Presentation
    from pptx.util import Inches

    prs = Presentation()
    s1 = prs.slides.add_slide(prs.slide_layouts[6])
    s1.shapes.add_textbox(Inches(0.5), Inches(6.5), Inches(12.0), Inches(0.6)).text_frame.text = (
        safety_mod.format_slide_footer()
    )
    s1.notes_slide.notes_text_frame.text = "Speaker note: FDA approved cure for paralysis!"
    s1_hits = [h for ch in extract_pptx_slide_chunks(s1) for h in check_prohibited_clinical_claims(ch)]
    if not s1_hits:
        raise AssertionError("Per-chunk PPTX audit missed speaker-notes claim after R5 footer")

    s2 = prs.slides.add_slide(prs.slide_layouts[6])
    s2.shapes.add_textbox(Inches(0.5), Inches(6.5), Inches(12.0), Inches(0.6)).text_frame.text = (
        safety_mod.format_slide_footer()
    )
    tbl = s2.shapes.add_table(1, 1, Inches(1.0), Inches(1.0), Inches(4.0), Inches(1.0)).table
    tbl.cell(0, 0).text = "FDA cleared device that cures spinal cord injury!"
    s2_hits = [h for ch in extract_pptx_slide_chunks(s2) for h in check_prohibited_clinical_claims(ch)]
    if not s2_hits:
        raise AssertionError("Per-chunk PPTX audit missed table-cell claim after R5 footer")

    return "SCAD, AST stdlib, clinical-claim/G2, and workspace hygiene oracles verified"


def st_06_playwright_webgl_desktop_and_mobile(_root: Path) -> str:
    html = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Synthetic WebGL Self-Test</title>
<style>body{margin:0;font-family:sans-serif;} canvas{display:block;max-width:100%;}</style>
</head><body>
<div>Open-Source Educational &amp; Preclinical Biomechanics Research Prototype ONLY</div>
<div>Oversight: licensed pediatric neurologists, orthopedic surgeons, Certified Prosthetist-Orthotists (CPO), physical therapists, FDA/IRB</div>
<div>executed=False clinical_action_authorized=False medical_device_cleared=False cure_claim=False sentience_claimed=False tokens_used=0</div>
<button id="play-btn">Play</button>
<span id="state-label">paused</span>
<canvas id="gl" width="360" height="320"></canvas>
<script>
const c = document.getElementById('gl');
const gl = c.getContext('webgl2') || c.getContext('webgl');
function draw(r, g, b) {
  gl.clearColor(r, g, b, 1.0);
  gl.clear(gl.COLOR_BUFFER_BIT);
}
draw(0.15, 0.45, 0.78);
document.getElementById('play-btn').addEventListener('click', () => {
  document.getElementById('state-label').textContent = 'playing';
  draw(0.85, 0.35, 0.20);
});
</script></body></html>"""

    part_checkboxes = "\n".join(
        f'  <input id="p{idx}" type="checkbox" checked><label for="p{idx}">{name}</label>'
        for idx, name in enumerate(PART_NAMES)
    )
    viewer_html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Synthetic Viewer Self-Test</title>
<style>body{{margin:0;font-family:sans-serif;}} canvas{{display:block;max-width:100%;}}</style>
</head><body>
<div>Open-Source Educational &amp; Preclinical Biomechanics Research Prototype ONLY</div>
<div class="controls">
  <input id="wf" type="checkbox"><label for="wf">Wireframe</label>
{part_checkboxes}
  <input id="part:custom" type="checkbox" checked><label for="part:custom">Custom Coupler</label>
  <input id="s_exp" type="range" min="0" max="1" step="0.05" value="0"><label for="s_exp">Explode</label>
  <input id="s_tau" type="range" min="0" max="100" step="1" value="75"><label for="s_tau">Kloster Tau %</label>
</div>
<div class="single-wrap">
  <span>Tilt Angle</span>
  <input id="r_anon" type="range" min="0" max="1" step="0.1" value="0">
</div>
<canvas id="vgl" width="360" height="320"></canvas>
<script>
const vc = document.getElementById('vgl');
const vgl = vc.getContext('webgl2') || vc.getContext('webgl');
function redraw() {{
  const partsOn = Array.from(document.querySelectorAll('.controls input[type="checkbox"]'))
    .filter(el => el.id !== 'wf' && el.checked).length;
  const wf = document.getElementById('wf').checked ? 0.35 : 0.05;
  const exp = parseFloat(document.getElementById('s_exp').value || '0');
  const tau = parseFloat(document.getElementById('s_tau').value || '0') / 100.0;
  vgl.clearColor(Math.min(1, partsOn / 12.0 + wf), Math.min(1, 0.2 + exp * 0.6), Math.min(1, 0.2 + tau * 0.6), 1.0);
  vgl.clear(vgl.COLOR_BUFFER_BIT);
}}
document.querySelectorAll('input').forEach(el => el.addEventListener('input', redraw));
document.querySelectorAll('input').forEach(el => el.addEventListener('change', redraw));
redraw();
</script></body></html>"""

    with tempfile.TemporaryDirectory() as tmp:
        tdir = Path(tmp)
        (tdir / "index.html").write_text(html, encoding="utf-8")
        (tdir / "viewer.html").write_text(viewer_html, encoding="utf-8")
        with local_http_server(tdir) as base_url:
            for vp in ((1440, 900), (390, 844)):
                with chrome_page(viewport=vp, allowed_origin=base_url) as ctx:
                    page = ctx["page"]
                    page.goto(f"{base_url}/index.html", wait_until="load")
                    overflow = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
                    if overflow > 0:
                        raise AssertionError(f"Synthetic WebGL overflow at {vp}: {overflow}")
                    snap_idle1 = page.locator("canvas").first.screenshot()
                    page.wait_for_timeout(400)
                    if page.locator("canvas").first.screenshot() != snap_idle1:
                        raise AssertionError("Synthetic page unexpectedly mutated while idle")
                    w, h, _, _ = canvas_pixel_stats(page)
                    if w < 300 or h < 300:
                        raise AssertionError(f"Canvas size unexpected: {w}x{h}")
                    page.locator("button").first.click()
                    page.wait_for_timeout(150)
                    if page.locator("canvas").first.screenshot() == snap_idle1:
                        raise AssertionError("Synthetic WebGL button click did not re-render canvas")
                    assert_zero_browser_errors(ctx, f"self-test WebGL {vp}")

            with chrome_page(viewport=(1440, 900), allowed_origin=base_url) as ctx:
                page = ctx["page"]
                page.goto(f"{base_url}/viewer.html", wait_until="load")
                wf_el = find_checkbox_by_keywords(page, ("wireframe",))
                if wf_el is None:
                    raise AssertionError("Synthetic viewer.html wireframe checkbox not found")
                wf_meta = get_control_label_meta(wf_el)
                if "wireframe" not in wf_meta or any(k in wf_meta for k in ("strut", "cuff", "blade", "coupler")):
                    raise AssertionError(f"Wireframe checkbox leaked sibling labels: {wf_meta!r}")

                part_el = find_checkbox_by_keywords(page, ("cuff", "strut", "blade", "coupler"))
                if part_el is None or (part_el.get_attribute("id") or "") == "wf":
                    raise AssertionError("Part checkbox matched #wf or was not found")

                custom_meta = get_control_label_meta(page.locator("[id='part:custom']"))
                if "custom coupler" not in custom_meta:
                    raise AssertionError(f"CSS.escape label lookup failed for #part:custom: {custom_meta!r}")

                snap_before_toggle = page.locator("canvas").first.screenshot()
                checkboxes = page.locator("input[type='checkbox']")
                toggled = []
                for i in range(checkboxes.count()):
                    cb = checkboxes.nth(i)
                    if "wireframe" in get_control_label_meta(cb):
                        continue
                    if cb.is_checked():
                        cb.uncheck()
                        toggled.append(cb)
                if len(toggled) < 9:
                    raise AssertionError(f"Expected >= 9 part toggles in flat shared container, got {len(toggled)}")
                if page.locator("canvas").first.screenshot() == snap_before_toggle:
                    raise AssertionError("Toggling part checkboxes in synthetic viewer.html did not update canvas")

                s_exp = find_range_input_by_keywords(page, ("explode",))
                s_tau = find_range_input_by_keywords(page, ("kloster", "tau"))
                r_anon = find_range_input_by_keywords(page, ("tilt",))
                if s_exp is None or s_tau is None or r_anon is None:
                    raise AssertionError("Range sliders (explode/tau/tilt) not cleanly isolated in viewer.html")
                if (s_exp.get_attribute("id") or "") != "s_exp" or (s_tau.get_attribute("id") or "") != "s_tau" or (r_anon.get_attribute("id") or "") != "r_anon":
                    raise AssertionError("Range sliders resolved to unexpected IDs")

                tau_val = set_range_slider(s_tau, fraction=0.95)
                exp_val = set_range_slider(s_exp, fraction=0.6)
                if tau_val != "95" or exp_val != "0.6":
                    raise AssertionError(f"Unexpected fraction scaling results: tau={tau_val}, exp={exp_val}")
                assert_zero_browser_errors(ctx, "self-test viewer.html control isolation")
    return "Playwright Chrome SwiftShader WebGL + isolated viewer DOM harness verified"


def st_07_pptx_libreoffice_pdftoppm_pipeline(_root: Path) -> str:
    ensure_e2e_site_packages()
    from pptx import Presentation
    from pptx.util import Inches

    with tempfile.TemporaryDirectory() as tmp:
        tdir = Path(tmp)
        pptx_path = tdir / "synthetic_deck.pptx"
        prs = Presentation()
        prs.slide_width = Inches(13.333)
        prs.slide_height = Inches(7.5)
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        tb = slide.shapes.add_textbox(Inches(0.6), Inches(0.8), Inches(12.0), Inches(2.0))
        tb.text_frame.text = "Synthetic E2E Verification Slide — Open-Source Educational & Preclinical Research Prototype ONLY"
        footer = slide.shapes.add_textbox(Inches(0.6), Inches(6.7), Inches(12.0), Inches(0.6))
        footer.text_frame.text = (
            "executed=False clinical_action_authorized=False medical_device_cleared=False "
            "cure_claim=False sentience_claimed=False tokens_used=0"
        )
        prs.save(str(pptx_path))

        _, pngs = convert_pptx_to_pngs(pptx_path, tdir)
        if len(pngs) != 1:
            raise AssertionError(f"Expected 1 PNG slide, got {len(pngs)}")
        w, h, std, uniq = image_variance_stats(pngs[0])
        if w < 1500 or h < 800 or std <= 2.0 or uniq < 5:
            raise AssertionError(f"Synthetic rendered slide PNG invalid: {w}x{h}, std={std}, uniq={uniq}")
    return f"Synthetic 16:9 PPTX -> LibreOffice PDF -> pdftoppm PNG verified ({w}x{h})"


SELF_TESTS: list[tuple[str, str, str, object]] = [
    ("ST-01", "SELF", "Test registry counts 56/52/12/8 = 128 unique IDs", st_01_registry_counts),
    ("ST-02", "SELF", "Tiers 1-4 fail honestly (exit 1) on empty directory", st_02_honest_failure_on_empty_dir),
    ("ST-03", "SELF", "Independent STL oracle positive & 5 mutated negatives", st_03_stl_oracle_positive_and_negatives),
    ("ST-04", "SELF", "Independent DXF oracle positive & overlap/EOF negatives", st_04_dxf_oracle_positive_and_negatives),
    ("ST-05", "SELF", "SCAD, AST stdlib, and workspace hygiene oracles", st_05_scad_ast_and_hygiene_oracles),
    ("ST-06", "SELF", "Playwright Chrome WebGL harness (1440x900 & 390x844)", st_06_playwright_webgl_desktop_and_mobile),
    ("ST-07", "SELF", "python-pptx + LibreOffice + pdftoppm + PIL pipeline", st_07_pptx_libreoffice_pdftoppm_pipeline),
]
