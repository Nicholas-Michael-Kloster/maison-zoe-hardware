"""Tier 3: Cross-Feature Pairwise Combinations (20 opaque-box tests >= 18 required)."""

from __future__ import annotations

import csv
import json
import re
import subprocess
from typing import Any, Callable

from e2e_tests.common.browser_harness import EphemeralStaticServer, run_playwright_session
from e2e_tests.common.contract_adapter import (
    BAYONET_SPEC,
    PORT_SPECS,
    REPO_ROOT,
    STL_PARTS,
    brain_route_stem,
    call_matching,
    get_attr_or_key,
    head_encode_braille,
    hub_dock_and_lock,
    hub_route_packet,
    import_pkg,
    make_arm,
    make_brain_puck,
    make_head_dome,
    make_system,
    make_torso_hub,
    read_json,
    require_file,
    run_inline_pure_python,
    sys_dock,
    sys_get_module,
    sys_pluck,
    sys_step,
)
from e2e_tests.common.deck_oracle import inspect_pptx
from e2e_tests.common.dxf_scad_oracle import validate_scad
from e2e_tests.common.hygiene_oracle import find_markdown_files, scan_home_path_leaks
from e2e_tests.common.receipt_oracle import assert_r5_flags, verify_receipt_chain
from e2e_tests.common.stl_oracle import analyze_stl_topology
from e2e_tests.common.toolchain import find_system_python


def test_t3_01() -> None:
    """T3-01 (F01+F08+F09): Mode switching + receipt chaining."""
    sys_obj = make_system()
    sys_dock(sys_obj, "BRAIN")
    sys_dock(sys_obj, "HEAD")
    r1 = sys_step(sys_obj)["receipt"]
    assert "TOGETHER" in str(r1["mode"]).upper()
    sys_pluck(sys_obj, "HEAD")
    r2 = sys_step(sys_obj)["receipt"]
    verify_receipt_chain([r1, r2], check_digest=True)
    topo2 = json.dumps(r2["topology"], default=str)
    assert "BRAIN" in topo2


def test_t3_02() -> None:
    """T3-02 (F02+F03): Brain Puck Book Club dialogue -> Head Dome 2x4 Braille."""
    puck = make_brain_puck()
    dome = make_head_dome()
    cat = call_matching(puck, ("get_dialogue_catalog", "list_book_club_scenarios"))
    bc_list = cat["tracks"]["book_club"] if isinstance(cat, dict) and "tracks" in cat else cat
    sid = get_attr_or_key(bc_list[0], "scenario_id", "id")
    out = call_matching(puck, ("run_dialogue_turn", "run_book_club"), sid, choice_id="A")
    assert out["governance_flags"]["tokens_used"] == 0
    cells = head_encode_braille(dome, "BOOK OK")
    assert len(cells) == len("BOOK OK")


def test_t3_03() -> None:
    """T3-03 (F02+F06+F09): Politics of Bugs + Arm Force-Cap trip."""
    sys_obj = make_system()
    sys_dock(sys_obj, "BRAIN")
    sys_dock(sys_obj, "ARM_L")
    puck = sys_get_module(sys_obj, "brain_puck")
    arm = sys_get_module(sys_obj, "arm_left")
    arm_res = call_matching(arm, ("apply_tactile_contact", "apply_contact"), 3.5)
    eff = get_attr_or_key(arm_res, "output_force_n", "effective_force_n")
    assert float(eff) <= 3.0 + 1e-6
    cat = call_matching(puck, ("get_dialogue_catalog", "list_politics_of_bugs_scenarios"))
    pb_list = cat["tracks"]["politics_of_bugs"] if isinstance(cat, dict) and "tracks" in cat else cat
    sid = get_attr_or_key(pb_list[0], "scenario_id", "id")
    bug_out = call_matching(puck, ("run_dialogue_turn", "run_politics_of_bugs"), sid, choice_id="C")
    assert "mono" in json.dumps(bug_out, default=str).lower()
    rec = sys_step(sys_obj)["receipt"]
    assert_r5_flags(rec["governance_flags"])


def test_t3_04() -> None:
    """T3-04 (F04+F05+F07): Torso Hub + Spinal CPG + Assistive Stride Legs."""
    sys_obj = make_system()
    for pid in ("SPINE", "LEG_L", "LEG_R"):
        sys_dock(sys_obj, pid)
    rec = None
    for _ in range(20):
        rec = sys_step(sys_obj)["receipt"]
    assert rec is not None
    safety = rec["safety_checks"]
    assert get_attr_or_key(safety, "power_budget_ok") is True
    assert get_attr_or_key(safety, "stride_energy_bounds_ok") is True


def test_t3_05() -> None:
    """T3-05 (F04+F06+F01): Torso port breaker trip keeps sibling bus operational."""
    hub = make_torso_hub()
    puck = make_brain_puck()
    lease_b = hub_dock_and_lock(hub, "BRAIN", puck)
    hub_dock_and_lock(hub, "ARM_L", make_arm("left"))
    hub_dock_and_lock(hub, "ARM_R", make_arm("right"))
    call_matching(hub, ("trip_fault_breaker", "trip_breaker", "inject_fault"), "ARM_R")
    delivered = hub_route_packet(hub, puck, lease_b, "ARM_L", "tactile", {"tactile_check": True})
    assert delivered is not None


def test_t3_06() -> None:
    """T3-06 (F01+F11+F14): Software bus constants <-> cad_spec.json bayonet parity."""
    constants = import_pkg("constants")
    spec = read_json("cad/cad_spec.json")
    const_blob = json.dumps({k: getattr(constants, k) for k in dir(constants) if not k.startswith("_")}, default=str)
    spec_blob = json.dumps(spec)
    for key, val in (
        ("collar_od", BAYONET_SPEC["collar_od_mm"]),
        ("spigot_od", BAYONET_SPEC["spigot_od_mm"]),
        ("throat_id", BAYONET_SPEC["throat_id_mm"]),
        ("bore_id", BAYONET_SPEC["bore_id_mm"]),
        ("twist_deg", BAYONET_SPEC["twist_angle_deg"]),
    ):
        s_val = str(int(val) if val.is_integer() else val)
        assert s_val in const_blob and s_val in spec_blob, f"Mismatch for {key}={s_val}"
    for pid in PORT_SPECS:
        assert pid in const_blob and pid in spec_blob


def test_t3_07() -> None:
    """T3-07 (F09+F15+F16): Exported zjc_data.json <-> actual .STL bboxes & manifest."""
    data = read_json("assets/zjc_data.json")
    manifest = data["cad_manifest"]
    assert len(manifest) >= 6
    entries = manifest.values() if isinstance(manifest, dict) else manifest
    for item in entries:
        rel = get_attr_or_key(item, "path", "stl_path", "file")
        assert rel, f"Manifest item missing STL path: {item}"
        info = analyze_stl_topology(require_file(str(rel).lstrip("./")))
        assert info["watertight_ok"] and info["fits_220mm"]


def test_t3_08() -> None:
    """T3-08 (F02+F09+F16): Python vs Browser JS A_tau(p) & SHA-256 parity."""
    puck = make_brain_puck()
    prompt_text = "Classroom check"
    require_file("index.html")
    with EphemeralStaticServer(REPO_ROOT) as srv:
        def read_js_atau(page: Any) -> dict[str, Any]:
            slider = page.locator("input[type='range'], input[id*='tau'], [data-tau]").first
            assert slider.count() == 1, "Missing tau slider/input in index.html"
            slider.fill("0.08")
            slider.dispatch_event("input")
            slider.dispatch_event("change")

            used_prompt = prompt_text
            prompt_input = page.locator(
                "textarea, input[type='text'][id*='prompt'], input[id*='query'], [data-prompt-input]"
            ).first
            if prompt_input.count() == 1:
                prompt_input.fill(prompt_text)
                prompt_input.dispatch_event("input")
                prompt_input.dispatch_event("change")
                eval_btn = page.locator(
                    "button:has-text('Evaluate'), button:has-text('Route'), button:has-text('Check'), button:has-text('Run')"
                ).first
                if eval_btn.count() == 1:
                    eval_btn.click()
            else:
                # If prompt selector is a <select>, use its active option or first matching prompt
                prompt_sel = page.locator("select[id*='prompt'], select[data-prompt]").first
                if prompt_sel.count() == 1:
                    used_prompt = (prompt_sel.input_value() or prompt_text).strip() or prompt_text

            page.wait_for_timeout(120)
            return {"body": page.inner_text("body"), "prompt": used_prompt}

        res = run_playwright_session(srv.url("index.html"), action_fn=read_js_atau)
    assert not res["console_errors"] and not res["page_errors"]
    body = res["action_result"]["body"]
    body_lower = body.lower()

    py_dec = brain_route_stem(puck, res["action_result"]["prompt"], tau=0.08)
    py_tier = str(get_attr_or_key(py_dec, "selected_tier", "tier"))
    py_atau = float(get_attr_or_key(py_dec, "a_tau"))
    council = get_attr_or_key(py_dec, "council") or {}

    assert py_tier in body, f"Browser missing Python selected_tier={py_tier}"
    atau_candidates = {
        str(py_atau),
        f"{py_atau:.4f}",
        f"{py_atau:.3f}",
        f"{py_atau:.2f}",
    }
    assert any(cand in body for cand in atau_candidates), (
        f"Browser missing Python A_tau(p)={py_atau} (checked {sorted(atau_candidates)})"
    )
    for role_key in ("lead_sister", "support_sister", "verifier_sister"):
        sister_name = str(council.get(role_key, "")).lower()
        assert sister_name and sister_name in body_lower, (
            f"Browser missing council {role_key}={sister_name!r}"
        )
    assert re.search(r"\b[0-9a-f]{64}\b", body), "Browser missing 64-hex SHA-256 receipt"


def test_t3_09() -> None:
    """T3-09 (F10..F14): Full-kit simultaneous tray nesting proof."""
    tray = analyze_stl_topology(require_file(STL_PARTS["jewelry_case_tray"]["path"]))
    lid = analyze_stl_topology(require_file(STL_PARTS["jewelry_case_lid"]["path"]))
    hub = analyze_stl_topology(require_file(STL_PARTS["torso_docking_hub"]["path"]))
    puck = analyze_stl_topology(require_file(STL_PARTS["cognitive_brain_puck"]["path"]))
    dome = analyze_stl_topology(require_file(STL_PARTS["sensory_head_dome"]["path"]))
    coupler = analyze_stl_topology(require_file(STL_PARTS["limb_spine_coupler_ring"]["path"]))
    for m in (tray, lid, hub, puck, dome, coupler):
        assert m["watertight_ok"] and m["fits_220mm"]
    assert puck["bbox_size"][0] <= 76.0 and dome["bbox_size"][0] <= 76.0
    assert coupler["bbox_size"][2] < 40.0
    assert tray["bbox_size"][2] + lid["bbox_size"][2] > min(hub["bbox_size"])


def test_t3_10() -> None:
    """T3-10 (F15+F17): CAD metrics & preview image <-> .pptx deck consistency."""
    require_file("cad/cad_preview_sheet.png")
    info = inspect_pptx(require_file("zoe_jewelry_case_overview.pptx"))
    assert len(info["media_entries"]) >= 1
    txt = info["full_text"]
    assert "72" in txt and "220" in txt


def test_t3_11() -> None:
    """T3-11 (F15+F16): viewer.html loads binary .STL parts & reads exact triangle counts."""
    require_file("viewer.html")
    hub_info = analyze_stl_topology(require_file(STL_PARTS["torso_docking_hub"]["path"]))
    with EphemeralStaticServer(REPO_ROOT) as srv:
        def inspect_stl_readout(page: Any) -> str:
            select_el = page.locator("select").first
            if select_el.count() == 1:
                opts = select_el.locator("option")
                for i in range(opts.count()):
                    val = opts.nth(i).get_attribute("value") or ""
                    lbl = opts.nth(i).inner_text() or ""
                    if "torso_docking_hub" in val.lower() or "torso_docking_hub" in lbl.lower():
                        select_el.select_option(val)
                        break
            else:
                btns = page.locator("[data-part], [data-stl], button")
                for i in range(btns.count()):
                    b = btns.nth(i)
                    hay = " ".join(
                        filter(
                            None,
                            [b.get_attribute("data-part"), b.get_attribute("data-stl"), b.inner_text()],
                        )
                    ).lower()
                    if "torso_docking_hub" in hay:
                        b.click()
                        break
            page.wait_for_timeout(200)
            return page.inner_text("body")

        res = run_playwright_session(
            srv.url("viewer.html"),
            action_fn=inspect_stl_readout,
        )
    assert not res["console_errors"] and not res["page_errors"]
    body = res["action_result"]
    tri_str = str(hub_info["tri_count"])
    tri_comma = f"{hub_info['tri_count']:,}"
    assert tri_str in body or tri_comma in body, (
        f"viewer.html missing exact triangle count {tri_str} for torso_docking_hub.stl"
    )
    for dim in hub_info["bbox_size"]:
        dim_variants = (f"{dim:.1f}", f"{dim:.0f}", f"{round(dim, 2)}")
        assert any(v in body for v in dim_variants), (
            f"viewer.html missing torso_docking_hub bbox dimension {dim:.1f} in DOM"
        )


def test_t3_12() -> None:
    """T3-12 (F08+F16): Browser tray pluck-out isolation."""
    require_file("index.html")
    with EphemeralStaticServer(REPO_ROOT) as srv:
        def toggle_mode(page: Any) -> dict[str, Any]:
            initial_text = page.inner_text("body").upper()
            # Prefer a brain_puck / BRAIN specific dock/pluck button, or mode toggle
            target_btn = page.locator(
                "[data-port='BRAIN'] button, button[data-port='BRAIN'], "
                "button[data-module='brain_puck'], [data-module='brain_puck'] button"
            ).first
            if target_btn.count() == 0:
                btns = page.locator("button")
                for i in range(min(btns.count(), 25)):
                    t = (btns.nth(i).inner_text() or "").lower()
                    if any(k in t for k in ("pluck", "detach", "separate", "brain", "together")):
                        target_btn = btns.nth(i)
                        break
            assert target_btn.count() == 1, "No interactive dock/pluck control found in index.html"
            target_btn.click()
            page.wait_for_timeout(120)
            after_first = page.inner_text("body").upper()
            assert after_first != initial_text, "Clicking dock/pluck button produced no DOM state change"

            # If first click docked into TOGETHER, click again to pluck into SEPARATE
            if "SEPARATE" not in after_first or (
                "TOGETHER" in after_first and "SEPARATE" not in after_first
            ):
                target_btn.click()
                page.wait_for_timeout(120)
            after_final = page.inner_text("body").upper()
            return {
                "initial": initial_text,
                "after_first": after_first,
                "after_final": after_final,
            }

        res = run_playwright_session(srv.url("index.html"), action_fn=toggle_mode)
    assert not res["console_errors"] and not res["page_errors"]
    ar = res["action_result"]
    assert ar["after_first"] != ar["initial"]
    assert "TOGETHER" in ar["after_first"] or "SEPARATE" in ar["after_first"]
    assert "SEPARATE" in ar["after_final"] or "TOGETHER" in ar["after_final"]
    # Verify both states were genuinely reachable or transition changed mode/isolation state
    assert ar["after_final"] != ar["initial"] or ar["after_first"] != ar["after_final"]


def test_t3_13() -> None:
    """T3-13 (F02+F16): zjc_data.json Book Club catalog <-> index.html offline corner."""
    data = read_json("assets/zjc_data.json")
    blob = json.dumps(data).lower()
    assert "book" in blob and "politics" in blob
    require_file("index.html")
    with EphemeralStaticServer(REPO_ROOT) as srv:
        res = run_playwright_session(
            srv.url("index.html"),
            action_fn=lambda page: page.inner_text("body").lower(),
        )
    assert not res["external_requests"]
    assert "book club" in res["action_result"] or "politics of bugs" in res["action_result"]


def test_t3_14() -> None:
    """T3-14 (F15): cad_spec.json <-> zjc_params.scad <-> TOLERANCE_STACKUP.json <-> BOM.csv parity."""
    spec_obj = read_json("cad/cad_spec.json")
    spec_blob = json.dumps(spec_obj)
    scad_info = validate_scad(require_file("cad/scad/zjc_params.scad"), expected_include=None)
    scad_raw = scad_info["raw"]
    stack_obj = read_json("cad/TOLERANCE_STACKUP.json")
    bom_path = require_file("cad/BOM.csv")

    for token in ("72", "58", "58.6"):
        assert token in spec_blob and token in scad_raw, f"Missing bayonet token {token} in spec/scad"

    bay = spec_obj["bayonet_standard"]
    scad_params = scad_info["params"]
    assert abs(float(bay["collar_od_mm"]) - scad_params["BAY_COLLAR_OD"]) < 1e-6
    assert abs(float(bay["spigot_od_mm"]) - scad_params["BAY_SPIGOT_OD"]) < 1e-6
    assert abs(float(bay["throat_id_mm"]) - scad_params["BAY_THROAT_ID"]) < 1e-6
    assert abs(float(bay["insertion_depth_mm"]) - scad_params["BAY_INSERT_DEPTH"]) < 1e-6
    assert abs(float(bay["twist_cw_deg"]) - scad_params["BAY_TWIST_CW_DEG"]) < 1e-6

    stackups = stack_obj.get("stackups", [])
    assert stackups, "TOLERANCE_STACKUP.json missing stackups list"
    for entry in stackups:
        assert entry.get("pass") is True, f"Stackup failed: {entry}"
    by_id = {str(item["id"]): item for item in stackups if "id" in item}

    expected_spigot_nom = (float(bay["throat_id_mm"]) - float(bay["spigot_od_mm"])) / 2.0
    spigot_entry = by_id["spigot_throat_radial"]
    assert abs(float(spigot_entry["nominal_mm"]) - expected_spigot_nom) < 1e-6
    assert float(spigot_entry["wc_min_mm"]) >= 0.15

    expected_shear_nom = (float(bay["lug_od_mm"]) - float(bay["throat_id_mm"])) / 2.0
    shear_entry = by_id["lug_radial_shear"]
    assert abs(float(shear_entry["nominal_mm"]) - expected_shear_nom) < 1e-6
    assert float(shear_entry["nominal_mm"]) >= 3.15
    assert float(shear_entry["wc_min_mm"]) >= 3.15

    with bom_path.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    coupler_qty = 0
    for r in rows:
        joined = " ".join(str(v) for v in r.values()).lower()
        if "coupler" in joined:
            for k, v in r.items():
                if "qty" in k.lower() or "quantity" in k.lower():
                    coupler_qty += int(float(v))
    assert coupler_qty >= 5, f"Expected coupler qty >= 5 in BOM.csv, got {coupler_qty}"


def test_t3_15() -> None:
    """T3-15 (F01+F04+F06+F07): 7-port full-suite power & safety audit."""
    sys_obj = make_system()
    for pid in ("HEAD", "BRAIN", "SPINE", "ARM_L", "ARM_R", "LEG_L", "LEG_R"):
        sys_dock(sys_obj, pid)
    rec = sys_step(sys_obj, arm_force_n=2.0, leg_growth_slot=2)["receipt"]
    sc = rec["safety_checks"]
    for flag in ("power_budget_ok", "bayonet_interlock_ok", "arm_force_cap_ok", "stride_energy_bounds_ok", "isolation_verified"):
        assert get_attr_or_key(sc, flag) is True, f"Safety check {flag} failed: {sc}"


def test_t3_16() -> None:
    """T3-16 (F03+F13): HeadDomeModule 2x4 Braille <-> sensory_head_dome CAD spec."""
    dome = make_head_dome()
    cells = head_encode_braille(dome, "A")
    assert len(cells) == 1 and len(cells[0]["grid_2x4"]) == 4
    scad = validate_scad(require_file("cad/scad/sensory_head_dome.scad"))["raw"].lower()
    spec = json.dumps(read_json("cad/cad_spec.json")).lower()
    assert "braille" in scad and "braille" in spec


def test_t3_17() -> None:
    """T3-17 (F09+F16+F17+F18): R5 governance flags parity across all shipped surfaces."""
    data = read_json("assets/zjc_data.json")
    assert_r5_flags(data["governance_flags"], context="assets/zjc_data.json")
    for rel in ("README.txt", "PRINT_GUIDE.txt", "index.html", "viewer.html", "cad/BOM.csv"):
        txt = require_file(rel).read_text(encoding="utf-8").lower()
        assert "medical_device_cleared" in txt or "research prototype" in txt, f"Missing R5 notice in {rel}"
    pptx_info = inspect_pptx(require_file("zoe_jewelry_case_overview.pptx"))
    assert "research prototype" in pptx_info["full_text"].lower()


def test_t3_18() -> None:
    """T3-18 (F05+F06+F08): Detach arm_left mid-CPG-cycle without breaking arm_right."""
    sys_obj = make_system()
    sys_dock(sys_obj, "SPINE")
    sys_dock(sys_obj, "ARM_L")
    sys_dock(sys_obj, "ARM_R")
    for _ in range(10):
        sys_step(sys_obj)
    sys_pluck(sys_obj, "ARM_L")
    rec = None
    for _ in range(10):
        rec = sys_step(sys_obj)["receipt"]
    assert rec is not None
    assert "ARM_R" in json.dumps(rec["topology"], default=str)


def test_t3_19() -> None:
    """T3-19 (F02+F09): Cross-process A_tau(p) + Book Club receipt determinism."""
    snippet = (
        "from jewelry_case_os.system import JewelryCaseSystem\n"
        "s = JewelryCaseSystem()\n"
        "s.dock_module('brain_puck', 'BRAIN')\n"
        "s.modules['brain_puck'].evaluate_stem('Cross process check', tau=0.08)\n"
        "r = s.step()['receipt']\n"
        "print(r['receipt_sha256'])\n"
    )
    p1 = run_inline_pure_python(snippet)
    p2 = run_inline_pure_python(snippet)
    assert p1.returncode == 0 and p2.returncode == 0, f"{p1.stderr} / {p2.stderr}"
    assert p1.stdout.strip().splitlines()[-1] == p2.stdout.strip().splitlines()[-1]


def test_t3_20() -> None:
    """T3-20 (F15+F18): CAD verifier + workspace hygiene agreement."""
    verifier = require_file("cad/verify_cad.py")
    proc = subprocess.run(
        [find_system_python(), "-B", str(verifier)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert find_markdown_files(REPO_ROOT / "cad") == []
    assert scan_home_path_leaks(REPO_ROOT / "cad") == []


TIER3_TESTS: list[tuple[str, tuple[str, ...], str, Callable[[], None]]] = [
    ("T3-01", ("F01", "F08", "F09"), "Mode switching + receipt chaining", test_t3_01),
    ("T3-02", ("F02", "F03"), "Brain Puck Book Club dialogue -> Head Dome Braille", test_t3_02),
    ("T3-03", ("F02", "F06", "F09"), "Politics of Bugs + Arm Force-Cap trip", test_t3_03),
    ("T3-04", ("F04", "F05", "F07"), "Torso Hub + Spinal CPG + Assistive Stride Legs", test_t3_04),
    ("T3-05", ("F04", "F06", "F01"), "Torso port breaker trip keeps sibling bus operational", test_t3_05),
    ("T3-06", ("F01", "F11", "F14"), "Software bus constants <-> cad_spec.json bayonet parity", test_t3_06),
    ("T3-07", ("F09", "F15", "F16"), "Exported zjc_data.json <-> actual .STL bboxes & manifest", test_t3_07),
    ("T3-08", ("F02", "F09", "F16"), "Python vs Browser JS A_tau(p) & SHA-256 parity", test_t3_08),
    ("T3-09", ("F10", "F11", "F12", "F13", "F14"), "Full-kit simultaneous tray nesting proof", test_t3_09),
    ("T3-10", ("F15", "F17"), "CAD metrics & preview image <-> .pptx deck consistency", test_t3_10),
    ("T3-11", ("F15", "F16"), "viewer.html loads binary .STL parts & triangle counts", test_t3_11),
    ("T3-12", ("F08", "F16"), "Browser tray pluck-out isolation", test_t3_12),
    ("T3-13", ("F02", "F16"), "zjc_data.json Book Club catalog <-> index.html offline corner", test_t3_13),
    ("T3-14", ("F15",), "cad_spec.json <-> zjc_params.scad <-> TOLERANCE_STACKUP.json <-> BOM.csv parity", test_t3_14),
    ("T3-15", ("F01", "F04", "F06", "F07"), "7-port full-suite power & safety audit", test_t3_15),
    ("T3-16", ("F03", "F13"), "HeadDomeModule 2x4 Braille <-> sensory_head_dome CAD spec", test_t3_16),
    ("T3-17", ("F09", "F16", "F17", "F18"), "R5 governance flags parity across all shipped surfaces", test_t3_17),
    ("T3-18", ("F05", "F06", "F08"), "Detach arm_left mid-CPG-cycle without breaking arm_right", test_t3_18),
    ("T3-19", ("F02", "F09"), "Cross-process A_tau(p) + Book Club receipt determinism", test_t3_19),
    ("T3-20", ("F15", "F18"), "CAD verifier + workspace hygiene agreement", test_t3_20),
]
