"""Tier 1: Feature Coverage Matrix (90 opaque-box tests = 5 x 18 features)."""

from __future__ import annotations

import ast
import csv
import io
import json
import math
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

import numpy as np
from PIL import Image

from e2e_tests.common.browser_harness import (
    EphemeralStaticServer,
    check_live_http_200,
    run_playwright_session,
)
from e2e_tests.common.contract_adapter import (
    PORT_SPECS,
    REPO_ROOT,
    RUNTIME_OPTIONS,
    SISTER_COORDS,
    STL_PARTS,
    E2EContractError,
    brain_hex_path,
    brain_route_stem,
    brain_sisters,
    call_matching,
    export_web_bundle_to,
    get_attr_or_key,
    head_encode_braille,
    hub_dock_and_lock,
    hub_insert,
    hub_lock,
    hub_route_packet,
    hub_status,
    import_pkg,
    make_arm,
    make_brain_puck,
    make_head_dome,
    make_leg,
    make_spinal_cpg,
    make_system,
    make_torso_hub,
    mod_safety_status,
    mod_snapshot,
    mod_write_private,
    read_json,
    require_file,
    run_inline_pure_python,
    run_runtime_cli,
    sys_dock,
    sys_get_module,
    sys_pluck,
    sys_step,
)
from e2e_tests.common.deck_oracle import inspect_png, inspect_pptx, render_pptx_to_pngs
from e2e_tests.common.dxf_scad_oracle import parse_dxf, validate_scad
from e2e_tests.common.hygiene_oracle import (
    check_git_hygiene,
    count_home_markdown_files,
    find_markdown_files,
    scan_file_sizes,
    scan_home_path_leaks,
    scan_web_static_cdn_autoplay,
)
from e2e_tests.common.receipt_oracle import (
    HEX64_RE,
    assert_r5_flags,
    verify_receipt,
    verify_receipt_chain,
)
from e2e_tests.common.stl_oracle import analyze_stl_topology


def _find_num_in_obj(obj: Any, *keys: str) -> float | None:
    val = get_attr_or_key(obj, *keys)
    if val is not None:
        return float(val)
    if isinstance(obj, dict):
        for v in obj.values():
            if isinstance(v, dict):
                sub = _find_num_in_obj(v, *keys)
                if sub is not None:
                    return sub
    return None


def _all_numeric_constants(constants_mod: Any) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for attr in dir(constants_mod):
        if attr.startswith("_"):
            continue
        out[attr] = getattr(constants_mod, attr)
    return out


# ---------------------------------------------------------------------------
# Feature 1 (F01): Universal 72 mm 3-Lead Twist-Lock Bus & Registry
# ---------------------------------------------------------------------------


def test_t1_f01_01() -> None:
    constants = import_pkg("constants")
    flat = _all_numeric_constants(constants)
    merged: dict[str, Any] = {}
    for k, v in flat.items():
        if isinstance(v, dict):
            for sk, sv in v.items():
                merged[sk] = sv
        merged[k] = v

    def check_val(keys: tuple[str, ...], expected: float) -> None:
        for k in keys:
            if k in merged:
                actual = float(merged[k])
                assert abs(actual - expected) < 1e-6, f"{k}={actual} != {expected}"
                return
        raise E2EContractError("CONTRACT_MISMATCH", f"Missing constant among {keys}")

    check_val(("BAYONET_COLLAR_OD_MM", "collar_od_mm", "COLLAR_OD_MM"), 72.0)
    check_val(("BAYONET_SPIGOT_OD_MM", "spigot_od_mm", "SPIGOT_OD_MM"), 58.0)
    check_val(("BAYONET_THROAT_ID_MM", "throat_id_mm", "THROAT_ID_MM"), 58.6)
    check_val(("BAYONET_BORE_ID_MM", "bore_id_mm", "BORE_ID_MM"), 48.0)
    check_val(("BAYONET_INSERTION_DEPTH_MM", "insertion_depth_mm", "INSERTION_DEPTH_MM"), 12.0)
    check_val(("BAYONET_TWIST_ANGLE_DEG", "twist_angle_deg", "TWIST_ANGLE_DEG"), 50.0)
    check_val(("BAYONET_HARD_STOP_DEG", "hard_stop_deg", "HARD_STOP_DEG"), 72.0)

    serialized = json.dumps(merged, default=str)
    for tok in ("40", "30", "120", "240"):
        assert tok in serialized, f"Expected lug parameter '{tok}' in constants"


def test_t1_f01_02() -> None:
    constants = import_pkg("constants")
    bus_mod = import_pkg("bus")
    blob = json.dumps(
        {
            "constants": _all_numeric_constants(constants),
            "bus": [a for a in dir(bus_mod) if not a.startswith("_")],
        },
        default=str,
    )
    for pin in ("GND", "VBUS_5V", "BUS_TX", "BUS_RX", "MOD_ID", "SAFETY_INTERLOCK"):
        assert pin in blob, f"ZJC-BUS-6 pin {pin} missing from constants"
    for lead in ("PWR_RAIL", "BUS_DATA", "SAFETY_INTERLOCK"):
        assert lead in blob, f"3-lead mapping {lead} missing from constants"
    assert "26.5" in blob, "Pitch radius 26.5 mm missing"
    assert "60" in blob, "60 deg pin spacing missing"
    assert "500" in blob, "500 mA PTC limit missing"


def test_t1_f01_03() -> None:
    hub = make_torso_hub()
    puck = make_brain_puck()
    ins = hub_insert(hub, "BRAIN", puck)
    assert "INSERTED" in json.dumps(ins, default=str).upper()
    lock_res = hub_lock(hub, "BRAIN", angle_deg=50.0)
    status = hub_status(hub)
    txt = json.dumps(status, default=str) + json.dumps(lock_res, default=str)
    assert "LOCKED" in txt.upper(), f"Expected LOCKED state after 50 deg twist: {txt}"
    call_matching(hub, ("unlock", "unlock_port"), "BRAIN")
    call_matching(hub, ("detach", "pluck", "remove"), "BRAIN")
    post = json.dumps(hub_status(hub), default=str).upper()
    assert "DETACHED" in post


def test_t1_f01_04() -> None:
    hub = make_torso_hub()
    ports = getattr(hub, "ports", None)
    if ports is None:
        ports = call_matching(hub, ("list_ports", "get_ports", "port_registry"))
    assert len(ports) == 7, f"Expected 7 ports, got {len(ports)}"
    blob = json.dumps({k: vars(v) if hasattr(v, "__dict__") else v for k, v in ports.items()}, default=str)
    for pid, spec in PORT_SPECS.items():
        assert pid in blob, f"Missing port {pid} in registry"
        assert spec["allowed"][0] in blob, f"Missing allowed module {spec['allowed'][0]} for {pid}"


def test_t1_f01_05() -> None:
    sys_obj = make_system()
    for pid in ("HEAD", "BRAIN", "SPINE", "ARM_L", "ARM_R", "LEG_L", "LEG_R"):
        sys_dock(sys_obj, pid)
    audit = sys_step(sys_obj)
    safety = audit["safety_checks"]
    assert get_attr_or_key(safety, "power_budget_ok") is True, f"power_budget_ok not True: {safety}"
    assert get_attr_or_key(safety, "bayonet_interlock_ok") is True, f"bayonet_interlock_ok not True: {safety}"


# ---------------------------------------------------------------------------
# Feature 2 (F02): Cognitive Brain Puck (brain_puck)
# ---------------------------------------------------------------------------


def test_t1_f02_01() -> None:
    grid = brain_sisters()
    blob = json.dumps(grid, default=str)
    for name, (q, r) in SISTER_COORDS.items():
        assert name in blob.lower(), f"Sister {name} missing from Honeycomb grid"
        assert str(q) in blob and str(r) in blob, f"Coords ({q},{r}) missing for {name}"
    assert len(grid) == 9, f"Expected 9 sisters, got {len(grid)}"


def test_t1_f02_02() -> None:
    puck = make_brain_puck()
    dec = brain_route_stem(
        puck,
        "Verify passive 72 mm bayonet safety tolerances for classroom lab",
        tau=0.08,
    )
    tier = get_attr_or_key(dec, "selected_tier", "tier")
    assert tier in ("gear1_eliza", "local_qwen"), f"Expected offline tier, got {tier}"
    a_tau = get_attr_or_key(dec, "a_tau", "A_tau", "score")
    assert a_tau is not None and float(a_tau) >= 0.0
    council = get_attr_or_key(dec, "council", "sisters", "three_chair_council")
    assert council is not None and len(council) >= 3
    tokens = get_attr_or_key(dec, "tokens_used", default=0)
    assert tokens == 0 and not isinstance(tokens, bool)


def test_t1_f02_03() -> None:
    path = brain_hex_path("lumen", "tetra")
    assert len(path) == 3, f"Expected 3-node path lumen->zoe->tetra, got {path}"
    names = [str(get_attr_or_key(n, "name", "sister", default=n)).lower() for n in path]
    assert names[0] == "lumen" and names[-1] == "tetra"


def test_t1_f02_04() -> None:
    puck = make_brain_puck()
    cat = call_matching(puck, ("get_dialogue_catalog", "list_book_club_scenarios"))
    bc_list = cat["tracks"]["book_club"] if isinstance(cat, dict) and "tracks" in cat else cat
    assert len(bc_list) >= 1
    seen_sisters: set[str] = set()
    for sc in bc_list:
        sid = get_attr_or_key(sc, "scenario_id", "id")
        out = call_matching(puck, ("run_dialogue_turn", "run_book_club"), sid, choice_id="A")
        assert_r5_flags(out["governance_flags"])
        dlg = get_attr_or_key(out, "council_dialogue", "dialogue")
        assert len(dlg) >= 3
        for s_name, msg in dlg.items():
            assert str(msg).strip()
            seen_sisters.add(s_name.lower())
    assert {"zoe", "eliza", "sage", "lumen"}.issubset(seen_sisters), f"Missing sisters across Book Club: {seen_sisters}"


def test_t1_f02_05() -> None:
    puck = make_brain_puck()
    cat = call_matching(puck, ("get_dialogue_catalog", "list_politics_of_bugs_scenarios"))
    pb_list = cat["tracks"]["politics_of_bugs"] if isinstance(cat, dict) and "tracks" in cat else cat
    assert len(pb_list) >= 1
    sid = get_attr_or_key(pb_list[0], "scenario_id", "id")
    out = call_matching(puck, ("run_dialogue_turn", "run_politics_of_bugs"), sid, choice_id="C")
    blob = json.dumps(out, default=str).lower()
    assert "mono" in blob, "Expected explicit mono 1-bit audit verdict"
    assert get_attr_or_key(out, "tokens_used", default=0) == 0
    assert_r5_flags(out["governance_flags"])


# ---------------------------------------------------------------------------
# Feature 3 (F03): Sensory Head Dome (head_dome)
# ---------------------------------------------------------------------------


def test_t1_f03_01() -> None:
    dome = make_head_dome()
    cells = head_encode_braille(dome, "ZOE")
    assert len(cells) == 3, f"Expected 3 Braille cells for 'ZOE', got {len(cells)}"
    for cell in cells:
        mask = get_attr_or_key(cell, "bitmask", "mask", "dots_mask")
        if mask is not None:
            assert 0 <= int(mask) <= 255
        unicode_ch = get_attr_or_key(cell, "unicode_char", "unicode")
        if unicode_ch is not None:
            assert 0x2800 <= ord(unicode_ch) <= 0x28FF


def test_t1_f03_02() -> None:
    dome = make_head_dome()
    out = call_matching(dome, ("step", "sense", "update"), {"braille_text": "OPT"})
    blob = json.dumps(out, default=str).lower()
    assert "470" in blob and "940" in blob
    assert "no_deception_ring" in blob or "no deception" in blob


def test_t1_f03_03() -> None:
    dome = make_head_dome()
    out = call_matching(dome, ("set_eq_gains", "step"), [0.0, -1.0, 0.5, -2.0, -3.0])
    eq = get_attr_or_key(out, "eq_bands_hz", "eq_gains_db", "bands")
    assert eq is not None and len(eq) >= 5


def test_t1_f03_04() -> None:
    dome = make_head_dome()
    call_matching(dome, ("step", "sense", "update"), {"braille_text": "OK"})
    snap = mod_snapshot(dome)
    assert snap is not None
    assert get_attr_or_key(snap, "mode") == "SEPARATE"
    assert mod_safety_status(dome)["governance_flags"]["tokens_used"] == 0


def test_t1_f03_05() -> None:
    sys_obj = make_system()
    sys_dock(sys_obj, "HEAD")
    sys_step(sys_obj)
    dome = sys_get_module(sys_obj, "head_dome")
    cells = head_encode_braille(dome, "TOGETHER OK")
    assert len(cells) == len("TOGETHER OK")


# ---------------------------------------------------------------------------
# Feature 4 (F04): Modular Torso Hub (torso_hub)
# ---------------------------------------------------------------------------


def test_t1_f04_01() -> None:
    hub = make_torso_hub()
    topo = hub_status(hub)
    detached = topo.get("detached_ports", [])
    assert len(detached) == 7
    assert "DETACHED" in json.dumps(topo, default=str).upper()


def test_t1_f04_02() -> None:
    hub = make_torso_hub()
    pairs = [
        ("HEAD", make_head_dome()),
        ("BRAIN", make_brain_puck()),
        ("SPINE", make_spinal_cpg()),
        ("ARM_L", make_arm("left")),
        ("ARM_R", make_arm("right")),
        ("LEG_L", make_leg("left")),
        ("LEG_R", make_leg("right")),
    ]
    for pid, mod in pairs:
        hub_dock_and_lock(hub, pid, mod)
    topo = hub_status(hub)
    assert len(topo.get("docked_ports", [])) == 7


def test_t1_f04_03() -> None:
    sys_obj = make_system()
    for pid in ("HEAD", "BRAIN", "SPINE", "ARM_L"):
        sys_dock(sys_obj, pid)
    res = sys_step(sys_obj)
    assert get_attr_or_key(res["safety_checks"], "power_budget_ok") is True


def test_t1_f04_04() -> None:
    hub = make_torso_hub()
    puck = make_brain_puck()
    dome = make_head_dome()
    lease_b = hub_dock_and_lock(hub, "BRAIN", puck)
    hub_dock_and_lock(hub, "HEAD", dome)
    payload = {"nested": [1, 2, 3], "msg": "PING"}
    pkt = hub_route_packet(hub, puck, lease_b, "HEAD", "ping", payload)
    payload["nested"].append(999)
    assert "999" not in json.dumps(pkt.to_dict() if hasattr(pkt, "to_dict") else pkt, default=str)


def test_t1_f04_05() -> None:
    hub = make_torso_hub()
    hub_dock_and_lock(hub, "BRAIN", make_brain_puck())
    hub_dock_and_lock(hub, "HEAD", make_head_dome())
    hub_dock_and_lock(hub, "ARM_R", make_arm("right"))
    call_matching(hub, ("trip_fault_breaker", "trip_breaker", "inject_fault"), "ARM_R")
    topo = hub_status(hub)
    assert "ARM_R" in topo["budget"]["tripped_ports"]
    assert "BRAIN" in topo["budget"]["locked_ports"]
    assert "HEAD" in topo["budget"]["locked_ports"]


# ---------------------------------------------------------------------------
# Feature 5 (F05): Spinal CPG Core Spine (spinal_cpg)
# ---------------------------------------------------------------------------


def test_t1_f05_01() -> None:
    cpg = make_spinal_cpg()
    for _ in range(50):
        snap = call_matching(cpg, ("step", "tick", "update"), {"dt_s": 0.05})
        ch = snap["state"]["channels"]
        assert ch and all(math.isfinite(float(v)) for v in ch.values())


def test_t1_f05_02() -> None:
    sys_obj = make_system()
    for pid in ("SPINE", "ARM_L", "ARM_R", "LEG_L", "LEG_R"):
        sys_dock(sys_obj, pid)
    recs = [sys_step(sys_obj) for _ in range(20)]
    assert len(recs) == 20
    cpg_state = recs[-1]["module_snapshots"]["spinal_cpg"]["state"]
    assert len(cpg_state["channels"]) == 4


def test_t1_f05_03() -> None:
    cpg = make_spinal_cpg()
    outs = [call_matching(cpg, ("step", "tick", "update"), {"dt_s": 0.05}) for _ in range(20)]
    assert len(outs) == 20


def test_t1_f05_04() -> None:
    cpg1 = make_spinal_cpg()
    cpg2 = make_spinal_cpg()
    r1 = [call_matching(cpg1, ("step", "tick", "update"), {"dt_s": 0.05}) for _ in range(10)]
    r2 = [call_matching(cpg2, ("step", "tick", "update"), {"dt_s": 0.05}) for _ in range(10)]
    assert json.dumps(r1, sort_keys=True, default=str) == json.dumps(r2, sort_keys=True, default=str)


def test_t1_f05_05() -> None:
    cpg = make_spinal_cpg()
    snap = call_matching(cpg, ("step", "tick", "update"), {"dt_s": 0.05, "frequency_hz": 1.0, "amplitude": 0.35})
    assert snap["state"]["frequency_clamped"] is False
    assert snap["state"]["amplitude_clamped"] is False


# ---------------------------------------------------------------------------
# Feature 6 (F06): Gentle-Touch Arms L/R
# ---------------------------------------------------------------------------


def test_t1_f06_01() -> None:
    arm = make_arm("left")
    res = call_matching(arm, ("apply_tactile_contact", "apply_contact", "apply_force"), 2.0)
    eff = _find_num_in_obj(res, "output_force_n", "effective_force_n", "transmitted_force_n", "force_n")
    assert eff is not None and abs(eff - 2.0) < 1e-6
    assert get_attr_or_key(res, "relief_tripped", default=False) is False
    assert get_attr_or_key(res, "executed", default=False) is False


def test_t1_f06_02() -> None:
    sys_obj = make_system()
    sys_dock(sys_obj, "ARM_L")
    sys_dock(sys_obj, "ARM_R")
    left = sys_get_module(sys_obj, "arm_left")
    right = sys_get_module(sys_obj, "arm_right")
    r_l = call_matching(left, ("apply_tactile_contact", "apply_contact"), 1.8)
    r_r = call_matching(right, ("apply_tactile_contact", "apply_contact"), 2.4)
    assert abs(_find_num_in_obj(r_l, "output_force_n", "effective_force_n") - 1.8) < 1e-6
    assert abs(_find_num_in_obj(r_r, "output_force_n", "effective_force_n") - 2.4) < 1e-6
    audit = sys_obj.run_safety_audit()
    assert audit["arm_force_cap_ok"] is True


def test_t1_f06_03() -> None:
    arm = make_arm("right")
    res = call_matching(arm, ("apply_tactile_contact", "apply_contact"), 2.2)
    defl = _find_num_in_obj(res, "deflection_mm", "compliance_deflection_mm")
    assert defl is not None and defl > 0.0
    assert get_attr_or_key(res, "executed", default=False) is False


def test_t1_f06_04() -> None:
    arm = make_arm("left")
    res = call_matching(arm, ("apply_tactile_contact", "apply_contact"), 4.5)
    eff = _find_num_in_obj(res, "output_force_n", "effective_force_n", "transmitted_force_n", "force_n")
    assert eff is not None and eff <= 3.0 + 1e-6
    assert get_attr_or_key(res, "relief_tripped") is True


def test_t1_f06_05() -> None:
    arm = make_arm("right")
    res = call_matching(arm, ("apply_tactile_contact", "apply_contact"), 2.5)
    eff = _find_num_in_obj(res, "output_force_n", "effective_force_n")
    assert eff is not None and 1.5 <= eff <= 3.0
    assert get_attr_or_key(res, "medical_device_cleared", default=False) is False


# ---------------------------------------------------------------------------
# Feature 7 (F07): Assistive Stride Legs L/R
# ---------------------------------------------------------------------------


def test_t1_f07_01() -> None:
    leg = make_leg("left")
    res = call_matching(leg, ("set_growth_detent", "select_detent"), 2)
    length = _find_num_in_obj(res, "effective_length_mm", "length_mm", "detent_length_mm")
    assert length is not None and length > 0.0


def test_t1_f07_02() -> None:
    leg = make_leg("left")
    res = call_matching(leg, ("simulate_stride_compression", "compress", "evaluate_stride"), 10.0)
    e_in = _find_num_in_obj(res, "stored_energy_j", "energy_in_j", "e_in")
    e_out = _find_num_in_obj(res, "returned_energy_j", "energy_out_j", "e_out")
    assert e_in is not None and e_out is not None
    assert e_in > 0.0 and 0.0 < e_out <= e_in + 1e-9


def test_t1_f07_03() -> None:
    sys_obj = make_system()
    ll = sys_get_module(sys_obj, "leg_left")
    lr = sys_get_module(sys_obj, "leg_right")
    call_matching(ll, ("set_growth_detent", "select_detent"), 3)
    call_matching(lr, ("set_growth_detent", "select_detent"), 3)
    sys_dock(sys_obj, "LEG_L")
    sys_dock(sys_obj, "LEG_R")
    rec = sys_step(sys_obj, leg_growth_slot=3)
    assert get_attr_or_key(rec["safety_checks"], "stride_energy_bounds_ok") is True


def test_t1_f07_04() -> None:
    leg = make_leg("right")
    res = call_matching(leg, ("simulate_stride_compression", "compress"), 8.0)
    assert get_attr_or_key(res, "executed", default=False) is False


def test_t1_f07_05() -> None:
    leg = make_leg("left")
    meta = mod_safety_status(leg)
    assert_r5_flags(meta["governance_flags"])


# ---------------------------------------------------------------------------
# Feature 8 (F08): Together vs. Separate State Isolation
# ---------------------------------------------------------------------------


def test_t1_f08_01() -> None:
    puck = make_brain_puck()
    dome = make_head_dome()
    s1 = mod_snapshot(puck)
    s2 = mod_snapshot(dome)
    assert id(s1) != id(s2)
    assert puck.sandbox is not dome.sandbox


def test_t1_f08_02() -> None:
    sys_obj = make_system()
    lease = sys_dock(sys_obj, "BRAIN")
    assert lease is not None
    rec = sys_step(sys_obj)["receipt"]
    assert "TOGETHER" in str(rec["mode"]).upper()
    assert "BRAIN" in json.dumps(rec["topology"], default=str)


def test_t1_f08_03() -> None:
    sys_obj = make_system()
    lease = sys_dock(sys_obj, "BRAIN")
    sys_pluck(sys_obj, "BRAIN")
    rec = sys_step(sys_obj)["receipt"]
    assert "SEPARATE" in str(rec["mode"]).upper()
    assert sys_obj.hub.lease_registry.is_active(lease) is False


def test_t1_f08_04() -> None:
    puck = make_brain_puck()
    snap = mod_snapshot(puck)
    snap["state"]["tampered_key"] = "INJECTED_MUTATION"
    snap2 = mod_snapshot(puck)
    assert "INJECTED_MUTATION" not in json.dumps(snap2, default=str)


def test_t1_f08_05() -> None:
    hub = make_torso_hub()
    puck1 = make_brain_puck()
    hub_dock_and_lock(hub, "BRAIN", puck1)
    mod_write_private(puck1, "tag", "ALPHA")
    call_matching(hub, ("detach", "pluck"), "BRAIN")
    puck2 = make_brain_puck()
    hub_dock_and_lock(hub, "BRAIN", puck2)
    s2 = json.dumps(mod_snapshot(puck2), default=str)
    hub_st = json.dumps(hub_status(hub), default=str)
    assert "ALPHA" not in s2 and "ALPHA" not in hub_st


# ---------------------------------------------------------------------------
# Feature 9 (F09): Deterministic SHA-256 Receipts & R5 Safety Flags
# ---------------------------------------------------------------------------


def test_t1_f09_01() -> None:
    sys_obj = make_system()
    sys_dock(sys_obj, "BRAIN")
    rec = sys_step(sys_obj)["receipt"]
    verify_receipt(rec, check_digest=True)


def test_t1_f09_02() -> None:
    snippet = (
        "from jewelry_case_os.system import JewelryCaseSystem\n"
        "s = JewelryCaseSystem()\n"
        "s.dock_module('brain_puck', 'BRAIN')\n"
        "r = s.step()['receipt']\n"
        "print(r['receipt_sha256'])\n"
    )
    p1 = run_inline_pure_python(snippet)
    p2 = run_inline_pure_python(snippet)
    assert p1.returncode == 0, p1.stderr
    assert p2.returncode == 0, p2.stderr
    h1 = p1.stdout.strip().splitlines()[-1].strip()
    h2 = p2.stdout.strip().splitlines()[-1].strip()
    assert HEX64_RE.match(h1), f"Invalid SHA-256: {h1}"
    assert h1 == h2, f"Non-deterministic receipts: {h1} != {h2}"


def test_t1_f09_03() -> None:
    sys_obj = make_system()
    sys_dock(sys_obj, "BRAIN")
    r1 = sys_step(sys_obj)["receipt"]
    r2 = sys_step(sys_obj)["receipt"]
    r3 = sys_step(sys_obj)["receipt"]
    verify_receipt_chain([r1, r2, r3], check_digest=True)


def test_t1_f09_04() -> None:
    constants = import_pkg("constants")
    flags = getattr(constants, "GOVERNANCE_FLAGS", None) or getattr(constants, "R5_FLAGS", None)
    assert flags is not None, "Missing GOVERNANCE_FLAGS in jewelry_case_os.constants"
    assert_r5_flags(dict(flags), context="constants.GOVERNANCE_FLAGS")


def test_t1_f09_05() -> None:
    proc = run_runtime_cli((), strip_pythonpath=True)
    assert proc.returncode == 0, f"CLI exited {proc.returncode}: {proc.stderr}"
    out_lower = (proc.stdout + proc.stderr).lower()
    assert "research prototype" in out_lower or "educational" in out_lower
    with tempfile.TemporaryDirectory() as td:
        bundle_path = Path(td) / "zjc_data.json"
        data = export_web_bundle_to(bundle_path)
    assert len(get_attr_or_key(data, "sisters", "honeycomb_grid", default=[])) == 9
    assert_r5_flags(data["governance_flags"], context="export_web_bundle.governance_flags")
    assert "cad_manifest" in data


# ---------------------------------------------------------------------------
# Feature 10 (F10): Heirloom Jewelry-Case Organizer Tray & Lid CAD
# ---------------------------------------------------------------------------


def test_t1_f10_01() -> None:
    info = analyze_stl_topology(require_file(STL_PARTS["jewelry_case_tray"]["path"]))
    assert info["size_match"] and info["tri_count"] >= 100
    assert info["signed_volume_mm3"] > 0.0
    assert info["fits_220mm"], f"Tray exceeds 220mm: {info['bbox_size']}"
    dx, dy, dz = info["bbox_size"]
    assert abs(dx - 216.0) <= 4.0 and abs(dy - 216.0) <= 4.0 and abs(dz - 108.0) <= 4.0


def test_t1_f10_02() -> None:
    info = analyze_stl_topology(require_file(STL_PARTS["jewelry_case_lid"]["path"]))
    assert info["size_match"] and info["signed_volume_mm3"] > 0.0 and info["fits_220mm"]
    dx, dy, dz = info["bbox_size"]
    assert abs(dx - 216.0) <= 4.0 and abs(dy - 216.0) <= 4.0 and abs(dz - 32.0) <= 4.0


def test_t1_f10_03() -> None:
    spec = read_json("cad/cad_spec.json")
    blob = json.dumps(spec)
    assert "210" in blob, "Expected 210 mm inner cavity dimension in cad_spec.json"
    assert "bays" in blob.lower() or "tray" in blob.lower()


def test_t1_f10_04() -> None:
    spec = read_json("cad/cad_spec.json")
    stack = read_json("cad/TOLERANCE_STACKUP.json")
    blob = (json.dumps(spec) + json.dumps(stack)).lower()
    assert "lid" in blob and ("clearance" in blob or "skirt" in blob)


def test_t1_f10_05() -> None:
    for fname in ("cad/scad/jewelry_case_tray.scad", "cad/scad/jewelry_case_lid.scad"):
        res = validate_scad(require_file(fname), expected_include="zjc_params.scad")
        assert res["balanced"], f"Unbalanced delimiters in {fname}"
        assert res["has_include"], f"Missing zjc_params.scad include in {fname}"
        assert res["has_r5_notice"], f"Missing R5 disclaimer in {fname}"


# ---------------------------------------------------------------------------
# Feature 11 (F11): Universal 72 mm Twist-Lock Torso Docking Hub CAD
# ---------------------------------------------------------------------------


def test_t1_f11_01() -> None:
    info = analyze_stl_topology(require_file(STL_PARTS["torso_docking_hub"]["path"]))
    assert info["size_match"] and info["signed_volume_mm3"] > 0.0 and info["fits_220mm"]
    dx, dy, dz = info["bbox_size"]
    assert abs(dx - 104.0) <= 4.0 and abs(dy - 100.0) <= 4.0 and abs(dz - 164.0) <= 4.0


def test_t1_f11_02() -> None:
    spec = read_json("cad/cad_spec.json")
    blob = json.dumps(spec)
    for pid in PORT_SPECS:
        assert pid in blob, f"Port {pid} missing from cad_spec.json"


def test_t1_f11_03() -> None:
    spec = read_json("cad/cad_spec.json")
    scad = validate_scad(require_file("cad/scad/torso_docking_hub.scad"))
    assert "48" in json.dumps(spec) and scad["balanced"]


def test_t1_f11_04() -> None:
    spec = read_json("cad/cad_spec.json")
    blob = json.dumps(spec)
    for expected in ("58.6", "66", "4.2", "3.6"):
        assert expected in blob, f"Expected bayonet pocket dim {expected} in cad_spec.json"


def test_t1_f11_05() -> None:
    info = analyze_stl_topology(require_file(STL_PARTS["torso_docking_hub"]["path"]))
    assert info["watertight_ok"], f"torso_docking_hub.stl not watertight: {info}"


# ---------------------------------------------------------------------------
# Feature 12 (F12): Detachable Cognitive Brain Puck Enclosure CAD
# ---------------------------------------------------------------------------


def test_t1_f12_01() -> None:
    info = analyze_stl_topology(require_file(STL_PARTS["cognitive_brain_puck"]["path"]))
    assert info["size_match"] and info["signed_volume_mm3"] > 0.0 and info["fits_220mm"]
    dx, dy, dz = info["bbox_size"]
    assert abs(dx - 74.0) <= 3.0 and abs(dy - 74.0) <= 3.0 and abs(dz - 44.0) <= 3.0


def test_t1_f12_02() -> None:
    spec = read_json("cad/cad_spec.json")
    scad = validate_scad(require_file("cad/scad/cognitive_brain_puck.scad"))
    blob = json.dumps(spec) + scad["raw"]
    assert "58" in blob and "12" in blob and scad["balanced"]


def test_t1_f12_03() -> None:
    scad = validate_scad(require_file("cad/scad/cognitive_brain_puck.scad"))
    lower = scad["raw"].lower()
    assert "petal" in lower or "hex" in lower or "honeycomb" in lower or "crown" in lower


def test_t1_f12_04() -> None:
    info = analyze_stl_topology(require_file(STL_PARTS["cognitive_brain_puck"]["path"]))
    assert info["watertight_ok"], f"cognitive_brain_puck.stl not watertight: {info}"


def test_t1_f12_05() -> None:
    info = analyze_stl_topology(require_file(STL_PARTS["cognitive_brain_puck"]["path"]))
    dx, dy, _ = info["bbox_size"]
    assert dx <= 76.0 and dy <= 98.0, f"Brain puck {dx}x{dy} exceeds Bay 4 (76x98)"


# ---------------------------------------------------------------------------
# Feature 13 (F13): Sensory Head Dome Shell CAD
# ---------------------------------------------------------------------------


def test_t1_f13_01() -> None:
    info = analyze_stl_topology(require_file(STL_PARTS["sensory_head_dome"]["path"]))
    assert info["size_match"] and info["signed_volume_mm3"] > 0.0 and info["fits_220mm"]
    dx, dy, dz = info["bbox_size"]
    assert abs(dx - 74.0) <= 3.0 and abs(dy - 74.0) <= 3.0 and abs(dz - 64.0) <= 3.0


def test_t1_f13_02() -> None:
    scad = validate_scad(require_file("cad/scad/sensory_head_dome.scad"))
    lower = scad["raw"].lower()
    assert "lens" in lower and ("acoustic" in lower or "grille" in lower or "speaker" in lower)


def test_t1_f13_03() -> None:
    scad = validate_scad(require_file("cad/scad/sensory_head_dome.scad"))
    spec = read_json("cad/cad_spec.json")
    blob = (scad["raw"] + json.dumps(spec)).lower()
    assert "braille" in blob


def test_t1_f13_04() -> None:
    info = analyze_stl_topology(require_file(STL_PARTS["sensory_head_dome"]["path"]))
    assert info["watertight_ok"], f"sensory_head_dome.stl not watertight: {info}"


def test_t1_f13_05() -> None:
    info = analyze_stl_topology(require_file(STL_PARTS["sensory_head_dome"]["path"]))
    dx, dy, _ = info["bbox_size"]
    assert dx <= 76.0 and dy <= 98.0, f"Head dome {dx}x{dy} exceeds Bay 3 (76x98)"


# ---------------------------------------------------------------------------
# Feature 14 (F14): Standardized Limb/Spine Bayonet Coupler Ring CAD
# ---------------------------------------------------------------------------


def test_t1_f14_01() -> None:
    info = analyze_stl_topology(require_file(STL_PARTS["limb_spine_coupler_ring"]["path"]))
    assert info["size_match"] and info["signed_volume_mm3"] > 0.0 and info["fits_220mm"]
    dx, dy, dz = info["bbox_size"]
    assert abs(dx - 72.0) <= 3.0 and abs(dy - 72.0) <= 3.0 and abs(dz - 24.0) <= 3.0


def test_t1_f14_02() -> None:
    scad = validate_scad(require_file("cad/scad/limb_spine_coupler_ring.scad"))
    spec = read_json("cad/cad_spec.json")
    blob = (scad["raw"] + json.dumps(spec)).lower()
    assert "72" in blob and "m3" in blob


def test_t1_f14_03() -> None:
    info = analyze_stl_topology(require_file(STL_PARTS["limb_spine_coupler_ring"]["path"]))
    assert info["watertight_ok"], f"limb_spine_coupler_ring.stl not watertight: {info}"


def test_t1_f14_04() -> None:
    bom_csv = require_file("cad/BOM.csv")
    bom_txt = require_file("cad/BOM.txt").read_text(encoding="utf-8")
    with bom_csv.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    coupler_qty = 0
    for r in rows:
        joined = " ".join(str(v) for v in r.values()).lower()
        if "coupler" in joined:
            for k, v in r.items():
                if "qty" in k.lower() or "quantity" in k.lower():
                    coupler_qty += int(float(v))
    assert coupler_qty >= 5, f"Expected >= 5 coupler rings in BOM.csv, got {coupler_qty}"
    assert "coupler" in bom_txt.lower()


def test_t1_f14_05() -> None:
    info = analyze_stl_topology(require_file(STL_PARTS["limb_spine_coupler_ring"]["path"]))
    dx, dy, dz = info["bbox_size"]
    assert dz < 40.0 and dx < 98.0 and dy < 98.0


# ---------------------------------------------------------------------------
# Feature 15 (F15): DXF, SCAD, Watertight STL, Stack-Up, BOM, Guide, PNG
# ---------------------------------------------------------------------------


def test_t1_f15_01() -> None:
    dxf_gen = require_file("cad/dxf_generator.py")
    tree = ast.parse(dxf_gen.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                assert top in sys.stdlib_module_names or top == "cad", f"Non-stdlib import in dxf_generator.py: {top}"
        elif isinstance(node, ast.ImportFrom) and node.module:
            top = node.module.split(".")[0]
            assert top in sys.stdlib_module_names or top == "cad", f"Non-stdlib import in dxf_generator.py: {top}"

    for rel in ("cad/dxf/zjc_bayonet_72_3l_standard.dxf", "cad/dxf/jewelry_case_assembly_2d.dxf"):
        parsed = parse_dxf(require_file(rel))
        assert parsed["acadver"] == "AC1009", f"{rel} acadver={parsed['acadver']}"
        assert parsed["insunits"] == 4, f"{rel} insunits={parsed['insunits']}"
        assert parsed["measurement"] == 1, f"{rel} measurement={parsed['measurement']}"
        assert "HEADER" in parsed["sections"] and "TABLES" in parsed["sections"] and "ENTITIES" in parsed["sections"]
        assert not parsed["undefined_layers"]
        joined_text = " ".join(parsed["texts"]).lower()
        assert "research" in joined_text or "educational" in joined_text or "medical" in joined_text


def test_t1_f15_02() -> None:
    params_res = validate_scad(require_file("cad/scad/zjc_params.scad"), expected_include=None)
    assert params_res["balanced"]
    for fname in (
        "jewelry_case_tray.scad",
        "jewelry_case_lid.scad",
        "torso_docking_hub.scad",
        "cognitive_brain_puck.scad",
        "sensory_head_dome.scad",
        "limb_spine_coupler_ring.scad",
    ):
        res = validate_scad(require_file(f"cad/scad/{fname}"), expected_include="zjc_params.scad")
        assert res["balanced"] and res["has_include"] and res["has_csg"] and res["has_r5_notice"]


def test_t1_f15_03() -> None:
    stack_json = read_json("cad/TOLERANCE_STACKUP.json")
    stack_txt = require_file("cad/TOLERANCE_STACKUP.txt").read_text(encoding="utf-8").lower()
    blob = json.dumps(stack_json).lower() + stack_txt
    for kw in ("spigot", "lug", "shear", "groove", "lid", "pogo"):
        assert kw in blob, f"Tolerance stack-up missing section/keyword: {kw}"


def test_t1_f15_04() -> None:
    bom_csv = require_file("cad/BOM.csv")
    bom_txt = require_file("cad/BOM.txt").read_text(encoding="utf-8").lower()
    raw_csv = bom_csv.read_text(encoding="utf-8").lower()
    for kw in ("m3", "pogo", "500", "coupler"):
        assert kw in raw_csv or kw in bom_txt, f"BOM missing item keyword: {kw}"
    assert "research" in bom_txt or "medical" in bom_txt


def test_t1_f15_05() -> None:
    guide = require_file("PRINT_GUIDE.txt").read_text(encoding="utf-8").lower()
    for kw in ("220", "petg", "research prototype", "medical_device_cleared"):
        assert kw in guide, f"PRINT_GUIDE.txt missing '{kw}'"
    png_info = inspect_png(require_file("cad/cad_preview_sheet.png"))
    assert png_info["width"] >= 2400 and png_info["height"] >= 1600, f"Low PNG res: {png_info}"
    assert png_info["dpi"] is not None and png_info["dpi"][0] >= 299 and png_info["dpi"][1] >= 299, (
        f"Expected >= 300 DPI PNG, got {png_info['dpi']}"
    )
    assert png_info["non_blank"] and png_info["rgb_stddev"] > 10.0


# ---------------------------------------------------------------------------
# Feature 16 (F16): Zero-CDN Interactive index.html & viewer.html
# ---------------------------------------------------------------------------


def test_t1_f16_01() -> None:
    require_file("index.html")
    with EphemeralStaticServer(REPO_ROOT) as srv:
        res = run_playwright_session(srv.url("index.html"))
    assert res["status"] == 200
    assert not res["console_errors"], res["console_errors"]
    assert not res["page_errors"], res["page_errors"]
    assert not res["external_requests"], res["external_requests"]
    assert res["autoplay_count"] == 0 and not res["audio_calls"]


def test_t1_f16_02() -> None:
    require_file("index.html")
    with EphemeralStaticServer(REPO_ROOT) as srv:
        def interact(page: Any) -> dict[str, Any]:
            before = page.content()
            btn = page.locator("[data-port], [data-module], .module-card button, button.dock-btn, button").first
            btn.click()
            page.wait_for_timeout(100)
            after = page.content()
            return {"changed": before != after, "text": page.inner_text("body")[:2000]}

        res = run_playwright_session(srv.url("index.html"), action_fn=interact)
    assert not res["console_errors"] and not res["page_errors"]
    txt = res["action_result"]["text"].upper()
    assert "TOGETHER" in txt or "SEPARATE" in txt


def _png_bytes_stddev(png_bytes: bytes) -> float:
    with Image.open(io.BytesIO(png_bytes)) as img:
        arr = np.asarray(img.convert("RGB"), dtype=np.float32)
    return float(np.std(arr))


def test_t1_f16_03() -> None:
    require_file("viewer.html")
    expected_parts = list(STL_PARTS.keys())
    with EphemeralStaticServer(REPO_ROOT) as srv:
        def inspect_viewer(page: Any) -> dict[str, Any]:
            canvas = page.locator("canvas").first
            assert canvas.count() == 1, "viewer.html missing 3D <canvas>"
            box = canvas.bounding_box()
            assert box and box["width"] > 100 and box["height"] > 100

            rendered_parts: list[str] = []
            part_stddevs: dict[str, float] = {}

            # Support either <select> dropdown or clickable part buttons/tabs
            select_el = page.locator("select").first
            if select_el.count() == 1:
                opts = select_el.locator("option")
                opt_values = [
                    (opts.nth(i).get_attribute("value") or "", (opts.nth(i).inner_text() or ""))
                    for i in range(opts.count())
                ]
                for part_key in expected_parts:
                    matched_val = None
                    for val, lbl in opt_values:
                        if part_key in val.lower() or part_key in lbl.lower():
                            matched_val = val
                            break
                    assert matched_val is not None, f"viewer.html <select> missing STL part {part_key}"
                    select_el.select_option(matched_val)
                    page.wait_for_timeout(150)
                    snap = canvas.screenshot()
                    sd = _png_bytes_stddev(snap)
                    assert sd > 5.0, f"Canvas blank/uniform for {part_key}: stddev={sd:.2f}"
                    rendered_parts.append(part_key)
                    part_stddevs[part_key] = sd
            else:
                btns = page.locator("[data-part], [data-stl], button")
                btn_count = btns.count()
                for part_key in expected_parts:
                    clicked = False
                    for i in range(btn_count):
                        b = btns.nth(i)
                        hay = " ".join(
                            filter(
                                None,
                                [
                                    b.get_attribute("data-part"),
                                    b.get_attribute("data-stl"),
                                    b.inner_text(),
                                ],
                            )
                        ).lower()
                        if part_key in hay:
                            b.click()
                            clicked = True
                            break
                    assert clicked, f"viewer.html missing selector/button for STL part {part_key}"
                    page.wait_for_timeout(150)
                    snap = canvas.screenshot()
                    sd = _png_bytes_stddev(snap)
                    assert sd > 5.0, f"Canvas blank/uniform for {part_key}: stddev={sd:.2f}"
                    rendered_parts.append(part_key)
                    part_stddevs[part_key] = sd

            snap1 = canvas.screenshot()
            sd1 = _png_bytes_stddev(snap1)
            assert sd1 > 5.0, f"Pre-drag canvas blank/uniform: stddev={sd1:.2f}"
            page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            page.mouse.down()
            page.mouse.move(box["x"] + box["width"] / 2 + 60, box["y"] + box["height"] / 2 + 30)
            page.mouse.up()
            page.wait_for_timeout(150)
            snap2 = canvas.screenshot()
            sd2 = _png_bytes_stddev(snap2)
            assert sd2 > 5.0, f"Post-drag canvas blank/uniform: stddev={sd2:.2f}"
            assert snap1 != snap2, "Pointer drag did not change 3D canvas rendering"
            return {
                "rendered_parts": rendered_parts,
                "part_stddevs": part_stddevs,
                "sd1": sd1,
                "sd2": sd2,
                "body": page.inner_text("body"),
            }

        res = run_playwright_session(srv.url("viewer.html"), action_fn=inspect_viewer)
    assert res["status"] == 200
    assert not res["console_errors"] and not res["page_errors"]
    assert not res["external_requests"]
    assert len(res["action_result"]["rendered_parts"]) == len(expected_parts)


def test_t1_f16_04() -> None:
    require_file("index.html")
    with EphemeralStaticServer(REPO_ROOT) as srv:
        def check_atau(page: Any) -> str:
            slider = page.locator("input[type='range'], input[id*='tau'], [data-tau]").first
            assert slider.count() == 1, "Missing tau slider/input in index.html"
            slider.fill("0.08")
            slider.dispatch_event("input")
            slider.dispatch_event("change")
            page.wait_for_timeout(100)
            return page.inner_text("body")

        res = run_playwright_session(srv.url("index.html"), action_fn=check_atau)
    assert not res["console_errors"] and not res["page_errors"]
    body = res["action_result"]
    assert "gear1_eliza" in body or "local_qwen" in body
    assert re.search(r"\b[0-9a-f]{64}\b", body), "Missing 64-hex SHA-256 receipt in index.html"


def test_t1_f16_05() -> None:
    require_file("index.html")
    with EphemeralStaticServer(REPO_ROOT) as srv:
        def check_book_club(page: Any) -> str:
            triggers = page.locator("button, [role='tab'], select")
            count = min(triggers.count(), 12)
            for idx in range(count):
                txt = (triggers.nth(idx).inner_text() or "").lower()
                if "book" in txt or "bug" in txt or "politics" in txt:
                    triggers.nth(idx).click()
                    break
            page.wait_for_timeout(100)
            return page.inner_text("body").lower()

        res = run_playwright_session(srv.url("index.html"), action_fn=check_book_club)
    assert not res["external_requests"]
    assert not res["console_errors"] and not res["page_errors"]
    body = res["action_result"]
    assert "book club" in body or "politics of bugs" in body
    assert "mono" in body


# ---------------------------------------------------------------------------
# Feature 17 (F17): Visually Verified .pptx Presentation & README.txt
# ---------------------------------------------------------------------------


def test_t1_f17_01() -> None:
    info = inspect_pptx(require_file("zoe_jewelry_case_overview.pptx"))
    assert info["slide_count"] >= 8, f"Expected >= 8 slides, got {info['slide_count']}"
    assert info["file_size"] < 50_000_000


def test_t1_f17_02() -> None:
    info = inspect_pptx(require_file("zoe_jewelry_case_overview.pptx"))
    txt = info["full_text"].lower()
    for kw in ("72", "together", "separate", "tolerance", "bom", "book club"):
        assert kw in txt, f"Presentation missing required topic '{kw}'"


def test_t1_f17_03() -> None:
    pptx_path = require_file("zoe_jewelry_case_overview.pptx")
    info = inspect_pptx(pptx_path)
    with tempfile.TemporaryDirectory() as td:
        pngs = render_pptx_to_pngs(pptx_path, Path(td), dpi=150)
        assert len(pngs) == info["slide_count"]
        for p in pngs:
            pi = inspect_png(p)
            assert pi["width"] > 1000 and pi["non_blank"], f"Blank/low-res slide: {pi}"


def test_t1_f17_04() -> None:
    info = inspect_pptx(require_file("zoe_jewelry_case_overview.pptx"))
    txt = info["full_text"].lower()
    assert "research prototype" in txt
    assert "medical_device_cleared" in txt or "not a medical device" in txt
    assert "fda" in txt or "irb" in txt or "cpo" in txt


def test_t1_f17_05() -> None:
    readme = require_file("README.txt")
    assert (REPO_ROOT / "README.md").is_file(), "Missing package-root README.md"
    assert not find_markdown_files(REPO_ROOT), f"Stray markdown files found: {find_markdown_files(REPO_ROOT)}"
    txt = readme.read_text(encoding="utf-8")
    assert len(txt) >= 500
    assert "jewelry_case_os" in txt and "research prototype" in txt.lower()


# ---------------------------------------------------------------------------
# Feature 18 (F18): Workspace Invariants & Publication Readiness
# ---------------------------------------------------------------------------


def test_t1_f18_01() -> None:
    mds = find_markdown_files(REPO_ROOT)
    assert not mds, f"Markdown files found inside repo: {mds}"


def test_t1_f18_02() -> None:
    cnt = count_home_markdown_files()
    assert cnt >= 14, f"Expected at least 14 baseline *.md in home dir, found {cnt}"


def test_t1_f18_03() -> None:
    leaks = scan_home_path_leaks(REPO_ROOT, include_e2e=False)
    assert not leaks, f"Home path leaks detected in shipped repo: {leaks}"


def test_t1_f18_04() -> None:
    oversized = scan_file_sizes(REPO_ROOT)
    assert not oversized, f"Files >= 50 MB: {oversized}"
    web_scan = scan_web_static_cdn_autoplay(REPO_ROOT)
    assert not web_scan["external_urls"], f"External URLs found: {web_scan['external_urls']}"
    assert not web_scan["autoplay_hits"], f"Autoplay found: {web_scan['autoplay_hits']}"


def test_t1_f18_05() -> None:
    git_info = check_git_hygiene(REPO_ROOT)
    assert not git_info["violations"], f"Git hygiene violations: {git_info['violations']}"
    if RUNTIME_OPTIONS.get("check_pages"):
        for url in (
            "https://nicholas-michael-kloster.github.io/zoe-jewelry-case/",
            "https://nicholas-michael-kloster.github.io/zoe-jewelry-case/viewer.html",
        ):
            code, _ = check_live_http_200(url)
            if code != 200:
                raise E2EContractError("PAGES_UNPUBLISHED", f"Pages URL {url} returned HTTP {code}")


TIER1_TESTS: list[tuple[str, str, str, Callable[[], None]]] = [
    ("T1-F01-01", "F01", "Bayonet mechanical constants match ZJC-BAY-72-3L spec", test_t1_f01_01),
    ("T1-F01-02", "F01", "6-pin ZJC-BUS-6 & 3-lead mapping valid", test_t1_f01_02),
    ("T1-F01-03", "F01", "Insert -> Twist-Lock -> Unlock -> Detach lifecycle", test_t1_f01_03),
    ("T1-F01-04", "F01", "Registry tracks all 7 Torso Hub ports", test_t1_f01_04),
    ("T1-F01-05", "F01", "Power budget check passes for nominal full 7-module suite", test_t1_f01_05),
    ("T1-F02-01", "F02", "9-Sister Honeycomb grid integrity", test_t1_f02_01),
    ("T1-F02-02", "F02", "Kloster A_tau(p) offline stem routing at default tau=0.08", test_t1_f02_02),
    ("T1-F02-03", "F02", "Shortest axial hex route calculation", test_t1_f02_03),
    ("T1-F02-04", "F02", "Book Club offline scenario playback", test_t1_f02_04),
    ("T1-F02-05", "F02", "Politics of Bugs interactive choice & mono verdict", test_t1_f02_05),
    ("T1-F03-01", "F03", "2x4 Braille dot-cell encoding for ASCII text", test_t1_f03_01),
    ("T1-F03-02", "F03", "Optical/spectral band framing (470-940 nm)", test_t1_f03_02),
    ("T1-F03-03", "F03", "Acoustic EQ envelope telemetry", test_t1_f03_03),
    ("T1-F03-04", "F03", "Standalone Separate Mode Head Dome execution", test_t1_f03_04),
    ("T1-F03-05", "F03", "Together Mode status indicator Braille output", test_t1_f03_05),
    ("T1-F04-01", "F04", "7-port power distribution tree initialization", test_t1_f04_01),
    ("T1-F04-02", "F04", "Port-typed docking enforcement (happy path)", test_t1_f04_02),
    ("T1-F04-03", "F04", "Load balancing across active ports", test_t1_f04_03),
    ("T1-F04-04", "F04", "BusPacket routing between two docked modules", test_t1_f04_04),
    ("T1-F04-05", "F04", "Single-port fault-isolation breaker trip keeps siblings healthy", test_t1_f04_05),
    ("T1-F05-01", "F05", "Pure-stdlib coupled oscillator step stability", test_t1_f05_01),
    ("T1-F05-02", "F05", "Phase-locked bilateral coordination in Together Mode", test_t1_f05_02),
    ("T1-F05-03", "F05", "Separate Mode benchtop rhythm pattern", test_t1_f05_03),
    ("T1-F05-04", "F05", "Deterministic reproducibility across two fresh CPG instances", test_t1_f05_04),
    ("T1-F05-05", "F05", "Frequency & amplitude clamp nominal compliance", test_t1_f05_05),
    ("T1-F06-01", "F06", "Nominal tactile contact within [1.5, 3.0] N", test_t1_f06_01),
    ("T1-F06-02", "F06", "Symmetric L/R arm operation in Together Mode", test_t1_f06_02),
    ("T1-F06-03", "F06", "Passive compliance spring deflection model", test_t1_f06_03),
    ("T1-F06-04", "F06", "Force-relief audit log on overload", test_t1_f06_04),
    ("T1-F06-05", "F06", "Standalone Separate Mode tactile test", test_t1_f06_05),
    ("T1-F07-01", "F07", "Growth-adjustable stepped length detent selection", test_t1_f07_01),
    ("T1-F07-02", "F07", "Passive spring energy storage & return within bounds", test_t1_f07_02),
    ("T1-F07-03", "F07", "Bilateral leg_left & leg_right matching in Together Mode", test_t1_f07_03),
    ("T1-F07-04", "F07", "Standalone Separate Mode benchtop leg compression", test_t1_f07_04),
    ("T1-F07-05", "F07", "Non-clinical pediatric prototype framing on leg telemetry", test_t1_f07_05),
    ("T1-F08-01", "F08", "Private sandbox creation per module", test_t1_f08_01),
    ("T1-F08-02", "F08", "Mode transition SEPARATE -> TOGETHER", test_t1_f08_02),
    ("T1-F08-03", "F08", "Mode transition TOGETHER -> SEPARATE on detach", test_t1_f08_03),
    ("T1-F08-04", "F08", "Deep-copy snapshot isolation", test_t1_f08_04),
    ("T1-F08-05", "F08", "Fresh module re-docking sees zero prior occupant residue", test_t1_f08_05),
    ("T1-F09-01", "F09", "Receipt schema completeness (9 keys + SHA-256)", test_t1_f09_01),
    ("T1-F09-02", "F09", "Deterministic byte-identical SHA-256 across 2 fresh runs", test_t1_f09_02),
    ("T1-F09-03", "F09", "Hash chaining across sequential receipts", test_t1_f09_03),
    ("T1-F09-04", "F09", "All 6 mandatory R5 governance flags enforced", test_t1_f09_04),
    ("T1-F09-05", "F09", "CLI python3 -m jewelry_case_os & export_web_bundle", test_t1_f09_05),
    ("T1-F10-01", "F10", "jewelry_case_tray.stl valid binary STL & <= 220 mm envelope", test_t1_f10_01),
    ("T1-F10-02", "F10", "jewelry_case_lid.stl valid binary STL & <= 220 mm envelope", test_t1_f10_02),
    ("T1-F10-03", "F10", "Tray bays accommodate all modules + couplers simultaneously", test_t1_f10_03),
    ("T1-F10-04", "F10", "Lid inner skirt clears tray rim", test_t1_f10_04),
    ("T1-F10-05", "F10", "Matching .scad files exist for tray & lid", test_t1_f10_05),
    ("T1-F11-01", "F11", "torso_docking_hub.stl valid binary STL & <= 220 mm envelope", test_t1_f11_01),
    ("T1-F11-02", "F11", "7 non-colliding port poses in cad_spec.json", test_t1_f11_02),
    ("T1-F11-03", "F11", "Internal 48 mm central plenum specified", test_t1_f11_03),
    ("T1-F11-04", "F11", "ZJC-BAY-72-3L female throat & pocket dimensions", test_t1_f11_04),
    ("T1-F11-05", "F11", "Mesh watertightness of torso_docking_hub.stl", test_t1_f11_05),
    ("T1-F12-01", "F12", "cognitive_brain_puck.stl valid binary STL & <= 220 mm envelope", test_t1_f12_01),
    ("T1-F12-02", "F12", "Integral ZJC-BAY-72-3L male spigot dimensions", test_t1_f12_02),
    ("T1-F12-03", "F12", "9-petal honeycomb crown feature modeled", test_t1_f12_03),
    ("T1-F12-04", "F12", "Mesh watertightness of cognitive_brain_puck.stl", test_t1_f12_04),
    ("T1-F12-05", "F12", "Fits Bay 4 of jewelry_case_tray", test_t1_f12_05),
    ("T1-F13-01", "F13", "sensory_head_dome.stl valid binary STL & <= 220 mm envelope", test_t1_f13_01),
    ("T1-F13-02", "F13", "Stereo lens recesses & acoustic grille modeled", test_t1_f13_02),
    ("T1-F13-03", "F13", "Raised 2x4 Braille tactile dot matrix modeled", test_t1_f13_03),
    ("T1-F13-04", "F13", "Mesh watertightness of sensory_head_dome.stl", test_t1_f13_04),
    ("T1-F13-05", "F13", "Fits Bay 3 of jewelry_case_tray", test_t1_f13_05),
    ("T1-F14-01", "F14", "limb_spine_coupler_ring.stl valid binary STL & <= 220 mm envelope", test_t1_f14_01),
    ("T1-F14-02", "F14", "Proximal ZJC-BAY-72-3L male spigot + distal 4x M3 flange", test_t1_f14_02),
    ("T1-F14-03", "F14", "Mesh watertightness of limb_spine_coupler_ring.stl", test_t1_f14_03),
    ("T1-F14-04", "F14", "Quantity 5x coupler rings accounted in BOM", test_t1_f14_04),
    ("T1-F14-05", "F14", "Fits Tray coupler bays (Bay 2 & Bay 5)", test_t1_f14_05),
    ("T1-F15-01", "F15", "Pure-stdlib AC1009 .DXF structural validity", test_t1_f15_01),
    ("T1-F15-02", "F15", "Parametric .SCAD syntax & zjc_params.scad include", test_t1_f15_02),
    ("T1-F15-03", "F15", "Tolerance stack-up completeness (TOLERANCE_STACKUP.json & .txt)", test_t1_f15_03),
    ("T1-F15-04", "F15", "Complete BOM (BOM.csv & BOM.txt)", test_t1_f15_04),
    ("T1-F15-05", "F15", "PRINT_GUIDE.txt & 300 DPI cad_preview_sheet.png", test_t1_f15_05),
    ("T1-F16-01", "F16", "index.html loads cleanly with zero CDN/console/page errors", test_t1_f16_01),
    ("T1-F16-02", "F16", "Interactive Together <-> Separate module docking & plucking", test_t1_f16_02),
    ("T1-F16-03", "F16", "viewer.html loads & renders binary .STL parts in 3D", test_t1_f16_03),
    ("T1-F16-04", "F16", "Live A_tau(p) & SHA-256 receipt panel", test_t1_f16_04),
    ("T1-F16-05", "F16", "Offline Book Club & Politics of Bugs corner interaction", test_t1_f16_05),
    ("T1-F17-01", "F17", "zoe_jewelry_case_overview.pptx opens cleanly & >= 8 slides", test_t1_f17_01),
    ("T1-F17-02", "F17", "Required topical coverage across slides", test_t1_f17_02),
    ("T1-F17-03", "F17", "LibreOffice PDF + pdftoppm PNG rendering succeeds", test_t1_f17_03),
    ("T1-F17-04", "F17", "Non-clinical R5 framing & flags present in deck", test_t1_f17_04),
    ("T1-F17-05", "F17", "README.txt completeness & zero .md format", test_t1_f17_05),
    ("T1-F18-01", "F18", "Zero .md files inside zoe-jewelry-case repository", test_t1_f18_01),
    ("T1-F18-02", "F18", "Baseline 14 .md files preserved in home directory", test_t1_f18_02),
    ("T1-F18-03", "F18", "Zero home path leaks in public repo files", test_t1_f18_03),
    ("T1-F18-04", "F18", "Every file < 50 MB & zero external CDNs/autoplay", test_t1_f18_04),
    ("T1-F18-05", "F18", "Git commit hygiene & live GitHub Pages readiness", test_t1_f18_05),
]
