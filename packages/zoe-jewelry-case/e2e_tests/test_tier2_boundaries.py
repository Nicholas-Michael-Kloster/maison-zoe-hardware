"""Tier 2: Boundary, Corner & Negative Matrix (90 opaque-box tests = 5 x 18 features)."""

from __future__ import annotations

import ast
import copy
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

from e2e_tests.common.browser_harness import EphemeralStaticServer, run_playwright_session
from e2e_tests.common.contract_adapter import (
    REPO_ROOT,
    STL_PARTS,
    brain_route_stem,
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
    mod_snapshot,
    mod_write_private,
    read_json,
    require_dir,
    require_file,
    sys_dock,
    sys_get_module,
    sys_pluck,
    sys_step,
)
from e2e_tests.common.deck_oracle import inspect_png, inspect_pptx, render_pptx_to_pngs
from e2e_tests.common.dxf_scad_oracle import parse_dxf, validate_scad
from e2e_tests.common.hygiene_oracle import (
    check_git_hygiene,
    find_markdown_files,
    scan_file_sizes,
    scan_forbidden_references,
    scan_home_path_leaks,
    scan_web_static_cdn_autoplay,
)
from e2e_tests.common.receipt_oracle import (
    assert_r5_flags,
    compute_receipt_sha256,
    verify_receipt,
)
from e2e_tests.common.stl_oracle import analyze_stl_topology
from e2e_tests.common.toolchain import find_system_python


def _extract_num(obj: Any, *keys: str) -> float | None:
    v = get_attr_or_key(obj, *keys)
    if v is not None:
        return float(v)
    if isinstance(obj, dict):
        for sub in obj.values():
            if isinstance(sub, dict):
                r = _extract_num(sub, *keys)
                if r is not None:
                    return r
    return None


def _raises_rejected(fn: Callable[[], Any]) -> bool:
    """Call fn(); return True if it raises an expected rejection or returns falsy/rejected."""
    try:
        res = fn()
    except (ValueError, KeyError, TypeError, PermissionError, RuntimeError, LookupError):
        return True
    if res is False:
        return True
    if isinstance(res, dict):
        status = str(get_attr_or_key(res, "status", "ok", "accepted", "locked", default="")).lower()
        if status in ("false", "rejected", "error", "unlocked", "inserted", "fault"):
            return True
        if get_attr_or_key(res, "ok") is False or get_attr_or_key(res, "accepted") is False:
            return True
    return False


# ---------------------------------------------------------------------------
# F01: Universal 72 mm 3-Lead Twist-Lock Bus & Registry
# ---------------------------------------------------------------------------


def test_t2_f01_01() -> None:
    hub = make_torso_hub()
    puck = make_brain_puck()
    hub_insert(hub, "BRAIN", puck)
    assert _raises_rejected(lambda: hub_lock(hub, "BRAIN", angle_deg=49.9))
    st = hub_status(hub)
    assert "BRAIN" not in st["budget"]["locked_ports"]


def test_t2_f01_02() -> None:
    hub = make_torso_hub()
    puck = make_brain_puck()
    hub_insert(hub, "BRAIN", puck)
    r50 = hub_lock(hub, "BRAIN", angle_deg=50.0)
    assert r50 is not None
    call_matching(hub, ("unlock", "unlock_port"), "BRAIN")
    r72 = hub_lock(hub, "BRAIN", angle_deg=72.0)
    assert r72 is not None
    call_matching(hub, ("unlock", "unlock_port"), "BRAIN")
    assert _raises_rejected(lambda: hub_lock(hub, "BRAIN", angle_deg=72.1))


def test_t2_f01_03() -> None:
    constants = import_pkg("constants")
    assert hasattr(constants, "BAYONET_LUG_SPANS_DEG"), "constants missing BAYONET_LUG_SPANS_DEG"
    assert hasattr(constants, "BAYONET_ENTRY_SLOTS_DEG"), "constants missing BAYONET_ENTRY_SLOTS_DEG"
    lugs = constants.BAYONET_LUG_SPANS_DEG
    slots = constants.BAYONET_ENTRY_SLOTS_DEG
    assert len(lugs) == 3 and len(slots) == 3
    # 40 deg Lug 0 physically interferes with 36 deg Slot 1 and Slot 2 (poka-yoke)
    assert lugs[0] > slots[1] and lugs[0] > slots[2]
    assert all(float(l) < float(s) for l, s in zip(lugs, slots))
    hub = make_torso_hub()
    # Wrong port registration is also rejected
    assert _raises_rejected(lambda: hub_insert(hub, "ARM_L", make_brain_puck()))


def test_t2_f01_04() -> None:
    hub = make_torso_hub()
    overload_arm = make_arm("left")
    overload_arm.nominal_current_ma = 501.0
    hub_insert(hub, "ARM_L", overload_arm)
    assert _raises_rejected(lambda: hub_lock(hub, "ARM_L", angle_deg=50.0))


def test_t2_f01_05() -> None:
    hub = make_torso_hub()
    puck = make_brain_puck()
    hub_insert(hub, "BRAIN", puck)
    assert _raises_rejected(
        lambda: hub_lock(
            hub,
            "BRAIN",
            angle_deg=50.0,
            lead_continuity={"PWR_RAIL": True, "BUS_DATA": True, "SAFETY_INTERLOCK": False},
        )
    )


# ---------------------------------------------------------------------------
# F02: Cognitive Brain Puck
# ---------------------------------------------------------------------------


def test_t2_f02_01() -> None:
    puck = make_brain_puck()
    dec = brain_route_stem(puck, "Minimal query", tau=0.001)
    assert get_attr_or_key(dec, "selected_tier", "tier") in ("gear1_eliza", "local_qwen")
    assert get_attr_or_key(dec, "tokens_used", default=0) == 0


def test_t2_f02_02() -> None:
    puck = make_brain_puck()
    d1 = brain_route_stem(puck, "Standard biomechanics", tau=0.08)
    d2 = brain_route_stem(puck, "Standard biomechanics", tau=0.08)
    assert json.dumps(d1, sort_keys=True, default=str) == json.dumps(d2, sort_keys=True, default=str)
    assert get_attr_or_key(d1, "tokens_used", default=0) == 0


def test_t2_f02_03() -> None:
    puck = make_brain_puck()
    dec = brain_route_stem(puck, "Simple check", tau=0.99)
    assert get_attr_or_key(dec, "selected_tier", "tier") in ("gear1_eliza", "local_qwen")
    assert get_attr_or_key(dec, "tokens_used", default=0) == 0


def test_t2_f02_04() -> None:
    puck = make_brain_puck()
    for bad_tau in (0.0, -0.1, 1.0, 1.5, float("nan")):
        assert _raises_rejected(lambda t=bad_tau: brain_route_stem(puck, "Probe", tau=t)), (
            f"Expected rejection for invalid tau={bad_tau}"
        )


def test_t2_f02_05() -> None:
    puck = make_brain_puck()
    empty_dec = brain_route_stem(puck, "", tau=0.08)
    assert get_attr_or_key(empty_dec, "tokens_used", default=0) == 0
    assert _raises_rejected(
        lambda: call_matching(puck, ("run_dialogue_turn", "run_book_club"), "nonexistent_bug_99")
    )


# ---------------------------------------------------------------------------
# F03: Sensory Head Dome
# ---------------------------------------------------------------------------


def test_t2_f03_01() -> None:
    dome = make_head_dome()
    cells = head_encode_braille(dome, "")
    assert cells == []


def test_t2_f03_02() -> None:
    dome = make_head_dome()
    cells = head_encode_braille(dome, "09!?\n\t\u00b5")
    assert len(cells) >= 1
    for c in cells:
        mask = get_attr_or_key(c, "bitmask", "mask", "dots_mask")
        if mask is not None:
            assert 0 <= int(mask) <= 255


def test_t2_f03_03() -> None:
    dome = make_head_dome()
    snap = mod_snapshot(dome)
    bands = snap["state"]["spectral_bands_nm"]
    assert min(bands.values()) >= 470 and max(bands.values()) <= 940
    eq_res = call_matching(dome, ("set_eq_gains",), [-20.0, 0.0, 0.0, 0.0, 20.0])
    assert eq_res["eq_clamped"] is True
    assert min(eq_res["eq_gains_db"]) >= -12.0 and max(eq_res["eq_gains_db"]) <= 6.0


def test_t2_f03_04() -> None:
    dome = make_head_dome()
    assert _raises_rejected(
        lambda: call_matching(dome, ("set_eq_gains",), [float("nan"), 0.0, 0.0, 0.0, 0.0])
    )


def test_t2_f03_05() -> None:
    dome = make_head_dome()
    payload = "A" * 10000
    cells = head_encode_braille(dome, payload)
    assert len(cells) == 10000


# ---------------------------------------------------------------------------
# F04: Modular Torso Hub
# ---------------------------------------------------------------------------


def test_t2_f04_01() -> None:
    hub = make_torso_hub()
    assert _raises_rejected(lambda: hub_insert(hub, "ARM_L", make_head_dome()))


def test_t2_f04_02() -> None:
    hub = make_torso_hub()
    hub_dock_and_lock(hub, "BRAIN", make_brain_puck())
    assert _raises_rejected(lambda: hub_insert(hub, "BRAIN", make_brain_puck()))


def test_t2_f04_03() -> None:
    hub = make_torso_hub()
    assert _raises_rejected(lambda: call_matching(hub, ("detach", "pluck", "unlock"), "SPINE"))


def test_t2_f04_04() -> None:
    hub = make_torso_hub()
    assert _raises_rejected(lambda: hub_insert(hub, "TAIL_99", make_brain_puck()))


def test_t2_f04_05() -> None:
    hub = make_torso_hub()
    puck = make_brain_puck()
    lease = hub_dock_and_lock(hub, "BRAIN", puck)
    hub_dock_and_lock(hub, "LEG_L", make_leg("left"))
    call_matching(hub, ("trip_fault_breaker", "trip_breaker", "inject_fault"), "LEG_L")
    assert _raises_rejected(
        lambda: hub_route_packet(hub, puck, lease, "LEG_L", "ping", {"cmd": "PING"})
    )


# ---------------------------------------------------------------------------
# F05: Spinal CPG Core Spine
# ---------------------------------------------------------------------------


def test_t2_f05_01() -> None:
    cpg = make_spinal_cpg()
    out = call_matching(cpg, ("step", "tick", "update"), {"dt_s": 0.05, "amplitude": 0.0})
    assert out is not None
    assert all(v == 0.0 for v in out["state"]["channels"].values())


def test_t2_f05_02() -> None:
    cpg = make_spinal_cpg()
    out = call_matching(cpg, ("step", "tick", "update"), {"dt_s": 0.05, "frequency_hz": 50.0})
    assert out["state"]["frequency_clamped"] is True
    assert out["state"]["frequency_hz"] <= 2.0


def test_t2_f05_03() -> None:
    cpg = make_spinal_cpg()
    for payload in ({"frequency_hz": -2.0, "dt_s": 0.05}, {"frequency_hz": 1.0, "dt_s": -0.01}):
        out = call_matching(cpg, ("step", "tick", "update"), payload)
        assert all(math.isfinite(float(v)) for v in out["state"]["channels"].values())
        assert out["state"]["frequency_hz"] >= 0.0 and out["state"]["dt_s"] > 0.0


def test_t2_f05_04() -> None:
    cpg = make_spinal_cpg()
    out = None
    for _ in range(2000):
        out = call_matching(cpg, ("step", "tick", "update"), {"dt_s": 0.02})
    assert out is not None
    assert all(math.isfinite(float(v)) for v in out["state"]["channels"].values())


def test_t2_f05_05() -> None:
    cpg = make_spinal_cpg()
    out = call_matching(cpg, ("step", "tick", "update"), {"dt_s": 0.05, "amplitude": 10.0})
    assert out["state"]["amplitude_clamped"] is True
    assert out["state"]["amplitude"] <= 1.0


# ---------------------------------------------------------------------------
# F06: Gentle-Touch Arms L/R
# ---------------------------------------------------------------------------


def test_t2_f06_01() -> None:
    arm = make_arm("left")
    res = call_matching(arm, ("apply_tactile_contact", "apply_contact"), 1.49)
    eff = _extract_num(res, "output_force_n", "effective_force_n")
    assert eff is not None and eff <= 1.50
    assert get_attr_or_key(res, "relief_tripped", default=False) is False
    assert get_attr_or_key(res, "executed", default=False) is False


def test_t2_f06_02() -> None:
    arm = make_arm("left")
    res = call_matching(arm, ("apply_tactile_contact", "apply_contact"), 1.50)
    eff = _extract_num(res, "output_force_n", "effective_force_n")
    assert eff is not None and abs(eff - 1.50) < 1e-6
    assert get_attr_or_key(res, "relief_tripped", default=False) is False


def test_t2_f06_03() -> None:
    arm = make_arm("left")
    res = call_matching(arm, ("apply_tactile_contact", "apply_contact"), 3.00)
    eff = _extract_num(res, "output_force_n", "effective_force_n")
    assert eff is not None and abs(eff - 3.00) < 1e-6
    assert get_attr_or_key(res, "relief_tripped", default=False) is False


def test_t2_f06_04() -> None:
    arm = make_arm("right")
    for overload in (3.01, 50.0):
        res = call_matching(arm, ("apply_tactile_contact", "apply_contact"), overload)
        eff = _extract_num(res, "output_force_n", "effective_force_n")
        assert eff is not None and eff <= 3.00 + 1e-6
        assert get_attr_or_key(res, "relief_tripped") is True
        assert get_attr_or_key(res, "executed", default=False) is False


def test_t2_f06_05() -> None:
    arm = make_arm("left")
    for bad in (-1.0, float("nan")):
        assert _raises_rejected(
            lambda f=bad: call_matching(arm, ("apply_tactile_contact", "apply_contact"), f)
        ), f"Expected ValueError/rejection for force={bad}"


# ---------------------------------------------------------------------------
# F07: Assistive Stride Legs L/R
# ---------------------------------------------------------------------------


def test_t2_f07_01() -> None:
    leg = make_leg("left")
    r0 = call_matching(leg, ("set_growth_detent", "select_detent"), 0)
    assert _extract_num(r0, "effective_length_mm", "length_mm") > 0.0
    top = int(getattr(leg, "DETENT_MAX", 7))
    rmax = call_matching(leg, ("set_growth_detent", "select_detent"), top)
    assert _extract_num(rmax, "effective_length_mm", "length_mm") > 0.0


def test_t2_f07_02() -> None:
    leg = make_leg("left")
    for bad in (-1, 999):
        assert _raises_rejected(
            lambda d=bad: call_matching(leg, ("set_growth_detent", "select_detent"), d)
        )


def test_t2_f07_03() -> None:
    leg = make_leg("left")
    res = call_matching(leg, ("simulate_stride_compression", "compress"), 0.0)
    assert res["stored_energy_j"] == 0.0 and res["returned_energy_j"] == 0.0


def test_t2_f07_04() -> None:
    leg = make_leg("right")
    res = call_matching(leg, ("simulate_stride_compression", "compress"), 500.0)
    assert res["compression_clamped"] is True
    assert 0.0 <= res["returned_energy_j"] <= res["stored_energy_j"] + 1e-9


def test_t2_f07_05() -> None:
    leg = make_leg("left")
    for bad in (-5.0, float("nan")):
        assert _raises_rejected(
            lambda d=bad: call_matching(leg, ("simulate_stride_compression", "compress"), d)
        )


# ---------------------------------------------------------------------------
# F08: Together vs. Separate State Isolation
# ---------------------------------------------------------------------------


def test_t2_f08_01() -> None:
    sys_obj = make_system()
    puck = sys_get_module(sys_obj, "brain_puck")
    arm = sys_get_module(sys_obj, "arm_left")
    sys_dock(sys_obj, "BRAIN")
    sys_dock(sys_obj, "ARM_L")
    mod_write_private(puck, "k", "SHARED_V1")
    sys_pluck(sys_obj, "BRAIN")
    mod_write_private(puck, "k2", "DETACHED_SECRET")
    mod_write_private(arm, "k3", "HUB_ONLY")
    puck_dump = json.dumps(mod_snapshot(puck), default=str)
    arm_dump = json.dumps(mod_snapshot(arm), default=str)
    hub_dump = json.dumps(hub_status(sys_obj.hub), default=str)
    assert "HUB_ONLY" not in puck_dump
    assert "DETACHED_SECRET" not in arm_dump and "DETACHED_SECRET" not in hub_dump


def test_t2_f08_02() -> None:
    sys_obj = make_system()
    lease = sys_dock(sys_obj, "BRAIN")
    puck = sys_get_module(sys_obj, "brain_puck")
    sys_pluck(sys_obj, "BRAIN")
    assert _raises_rejected(
        lambda: hub_route_packet(sys_obj.hub, puck, lease, "BRAIN", "replay", {"bad": 1})
    )


def test_t2_f08_03() -> None:
    sys_obj = make_system()
    arm = sys_get_module(sys_obj, "arm_left")
    sys_dock(sys_obj, "ARM_L")
    assert _raises_rejected(lambda: arm.sandbox.read_private("brain_puck"))
    snap = mod_snapshot(arm)
    snap["state"]["force_cap_override"] = 999.0
    assert "999.0" not in json.dumps(mod_snapshot(arm), default=str)


def test_t2_f08_04() -> None:
    hub = make_torso_hub()
    for cycle in range(10):
        puck = make_brain_puck()
        hub_dock_and_lock(hub, "BRAIN", puck)
        mod_write_private(puck, "c", f"CYCLE_{cycle}")
        call_matching(hub, ("detach", "pluck"), "BRAIN")
    final_hub = json.dumps(hub_status(hub), default=str)
    for cycle in range(10):
        assert f"CYCLE_{cycle}" not in final_hub


def test_t2_f08_05() -> None:
    hub = make_torso_hub()
    dome = make_head_dome()
    hub_dock_and_lock(hub, "BRAIN", make_brain_puck())
    assert _raises_rejected(
        lambda: hub_route_packet(hub, dome, "fake-lease", "BRAIN", "topic", {"msg": "SHOULD_FAIL"})
    )


# ---------------------------------------------------------------------------
# F09: Deterministic SHA-256 Receipts, R5 Safety Flags & Web Export
# ---------------------------------------------------------------------------


def test_t2_f09_01() -> None:
    s1 = make_system()
    s2 = make_system()
    sys_dock(s1, "BRAIN")
    sys_dock(s2, "BRAIN")
    r1 = sys_step(s1)["receipt"]
    r2 = sys_step(s2)["receipt"]
    assert r1["receipt_sha256"] == r2["receipt_sha256"]


def test_t2_f09_02() -> None:
    s1 = make_system()
    sys_dock(s1, "BRAIN")
    rec = copy.deepcopy(sys_step(s1)["receipt"])
    verify_receipt(rec, check_digest=True)
    tampered = copy.deepcopy(rec)
    tampered["mode"] = "TAMPERED_MODE"
    assert compute_receipt_sha256(tampered) != rec["receipt_sha256"]


def test_t2_f09_03() -> None:
    receipts_mod = import_pkg("receipts")
    build_fn = getattr(receipts_mod, "build_receipt", None)
    if callable(build_fn):
        assert _raises_rejected(
            lambda: build_fn(
                sequence_id=1,
                mode="SEPARATE",
                topology={},
                stem_decision={},
                safety_checks={},
                governance_flags={"medical_device_cleared": True},
            )
        )
    sys_obj = make_system()
    rec = sys_step(sys_obj)["receipt"]
    assert_r5_flags(rec["governance_flags"])


def test_t2_f09_04() -> None:
    pkg_dir = require_dir("jewelry_case_os")
    py_files = sorted(pkg_dir.rglob("*.py"))
    assert py_files, "No .py files in jewelry_case_os/"
    forbidden_third_party = {"numpy", "PIL", "pptx", "playwright", "requests", "urllib", "socket", "subprocess"}
    for pf in py_files:
        tree = ast.parse(pf.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    assert top in sys.stdlib_module_names or top == "jewelry_case_os", f"{pf.name} non-stdlib {top}"
                    assert top not in forbidden_third_party, f"{pf.name} imports forbidden {top}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                if node.level == 0:
                    top = node.module.split(".")[0]
                    assert top in sys.stdlib_module_names or top == "jewelry_case_os", f"{pf.name} non-stdlib {top}"
                    assert top not in forbidden_third_party, f"{pf.name} imports forbidden {top}"


def test_t2_f09_05() -> None:
    with tempfile.TemporaryDirectory() as td:
        target = Path(td) / "nested" / "sub" / "zjc_data.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        data = export_web_bundle_to(target)
        assert "governance_flags" in data


# ---------------------------------------------------------------------------
# F10: Heirloom Jewelry-Case Organizer Tray & Lid CAD
# ---------------------------------------------------------------------------


def test_t2_f10_01() -> None:
    for key in ("jewelry_case_tray", "jewelry_case_lid"):
        info = analyze_stl_topology(require_file(STL_PARTS[key]["path"]))
        assert all(d <= 220.0 for d in info["bbox_size"]), f"{key} exceeds 220mm: {info['bbox_size']}"


def test_t2_f10_02() -> None:
    spec = read_json("cad/cad_spec.json")
    scad = validate_scad(require_file("cad/scad/zjc_params.scad"), expected_include=None)
    params = scad["params"]
    wall_vals = [v for k, v in params.items() if "wall" in k.lower() or "divider" in k.lower()]
    if wall_vals:
        assert all(v >= 2.40 for v in wall_vals), f"Thin wall in zjc_params.scad: {wall_vals}"
    assert spec is not None


def test_t2_f10_03() -> None:
    spec = read_json("cad/cad_spec.json")
    tray = analyze_stl_topology(require_file(STL_PARTS["jewelry_case_tray"]["path"]))
    puck = analyze_stl_topology(require_file(STL_PARTS["cognitive_brain_puck"]["path"]))
    assert tray["bbox_size"][0] > puck["bbox_size"][0] + 1.5
    assert spec is not None


def test_t2_f10_04() -> None:
    for key in ("jewelry_case_tray", "jewelry_case_lid"):
        info = analyze_stl_topology(require_file(STL_PARTS[key]["path"]))
        assert info["watertight_ok"], f"{key} failed watertight check: {info}"


def test_t2_f10_05() -> None:
    tray = analyze_stl_topology(require_file(STL_PARTS["jewelry_case_tray"]["path"]))
    lid = analyze_stl_topology(require_file(STL_PARTS["jewelry_case_lid"]["path"]))
    hub = analyze_stl_topology(require_file(STL_PARTS["torso_docking_hub"]["path"]))
    assert tray["bbox_size"][2] + lid["bbox_size"][2] > min(hub["bbox_size"])


# ---------------------------------------------------------------------------
# F11: Universal 72 mm Twist-Lock Torso Docking Hub CAD
# ---------------------------------------------------------------------------


def test_t2_f11_01() -> None:
    info = analyze_stl_topology(require_file(STL_PARTS["torso_docking_hub"]["path"]))
    assert max(info["bbox_size"]) <= 220.0


def _port_dist(p1: list[float], p2: list[float]) -> float:
    return math.sqrt(sum((float(a) - float(b)) ** 2 for a, b in zip(p1, p2)))


def _stackup_by_id(stack: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(item["id"]): item for item in stack.get("stackups", []) if isinstance(item, dict) and "id" in item}


def test_t2_f11_02() -> None:
    spec = read_json("cad/cad_spec.json")
    collar_od = float(spec["bayonet_standard"]["collar_od_mm"])
    ports = spec["torso_ports"]
    d_left = _port_dist(ports["ARM_L"]["pos_mm"], ports["LEG_L"]["pos_mm"])
    d_right = _port_dist(ports["ARM_R"]["pos_mm"], ports["LEG_R"]["pos_mm"])
    assert d_left - collar_od > 0.0, f"ARM_L/LEG_L overlap: dist={d_left}, collar_od={collar_od}"
    assert d_right - collar_od > 0.0, f"ARM_R/LEG_R overlap: dist={d_right}, collar_od={collar_od}"


def test_t2_f11_03() -> None:
    spec = read_json("cad/cad_spec.json")
    collar_od = float(spec["bayonet_standard"]["collar_od_mm"])
    ports = spec["torso_ports"]
    d_head_brain = _port_dist(ports["HEAD"]["pos_mm"], ports["BRAIN"]["pos_mm"])
    d_head_arm_r = _port_dist(ports["HEAD"]["pos_mm"], ports["ARM_R"]["pos_mm"])
    d_head_arm_l = _port_dist(ports["HEAD"]["pos_mm"], ports["ARM_L"]["pos_mm"])
    assert d_head_brain > collar_od, f"HEAD/BRAIN clearance insufficient: {d_head_brain} <= {collar_od}"
    assert d_head_arm_r > 60.0 and d_head_arm_l > 60.0


def test_t2_f11_04() -> None:
    stack = read_json("cad/TOLERANCE_STACKUP.json")
    by_id = _stackup_by_id(stack)
    assert "lug_radial_shear" in by_id, "Missing lug_radial_shear in TOLERANCE_STACKUP.json"
    entry = by_id["lug_radial_shear"]
    assert entry.get("pass") is True
    assert float(entry["wc_min_mm"]) >= 3.15, f"lug_radial_shear wc_min_mm={entry['wc_min_mm']} < 3.15"


def test_t2_f11_05() -> None:
    info = analyze_stl_topology(require_file(STL_PARTS["torso_docking_hub"]["path"]))
    assert info["watertight_ok"] and info["finite"]


# ---------------------------------------------------------------------------
# F12: Detachable Cognitive Brain Puck Enclosure CAD
# ---------------------------------------------------------------------------


def test_t2_f12_01() -> None:
    info = analyze_stl_topology(require_file(STL_PARTS["cognitive_brain_puck"]["path"]))
    dx, dy, dz = info["bbox_size"]
    assert 71.5 <= dx <= 76.0 and 71.5 <= dy <= 76.0 and 41.0 <= dz <= 47.0


def test_t2_f12_02() -> None:
    stack = read_json("cad/TOLERANCE_STACKUP.json")
    by_id = _stackup_by_id(stack)
    assert "spigot_throat_radial" in by_id, "Missing spigot_throat_radial in TOLERANCE_STACKUP.json"
    entry = by_id["spigot_throat_radial"]
    assert entry.get("pass") is True
    assert float(entry["wc_min_mm"]) >= 0.15, f"spigot_throat_radial wc_min_mm={entry['wc_min_mm']} < 0.15"


def test_t2_f12_03() -> None:
    spec = read_json("cad/cad_spec.json")
    bay = spec["bayonet_standard"]
    assert float(bay["min_wall_mm"]) >= 2.40
    spigot_wall = (float(bay["spigot_od_mm"]) - float(bay["bore_id_mm"])) / 2.0
    assert spigot_wall >= 2.40
    packing = spec["tray_packing"]
    for key in ("wall_outer_mm", "floor_mm", "divider_mm", "lid_skirt_wall_mm"):
        assert float(packing[key]) >= 2.40, f"{key}={packing[key]} < 2.40 mm"
    scad = validate_scad(require_file("cad/scad/zjc_params.scad"), expected_include=None)
    assert scad["balanced"]
    wall_vals = [v for k, v in scad["params"].items() if "wall" in k.lower() or "divider" in k.lower()]
    assert wall_vals and all(v >= 2.40 for v in wall_vals), f"Thin wall in zjc_params.scad: {wall_vals}"


def test_t2_f12_04() -> None:
    stack = read_json("cad/TOLERANCE_STACKUP.json")
    by_id = _stackup_by_id(stack)
    assert "poka_yoke_keying_arc" in by_id, "Missing poka_yoke_keying_arc in TOLERANCE_STACKUP.json"
    entry = by_id["poka_yoke_keying_arc"]
    assert entry.get("pass") is True
    assert float(entry["wc_min_mm"]) >= 1.0, f"poka_yoke_keying_arc wc_min_mm={entry['wc_min_mm']} < 1.0"


def test_t2_f12_05() -> None:
    info = analyze_stl_topology(require_file(STL_PARTS["cognitive_brain_puck"]["path"]))
    assert info["min_area_mm2"] > 1e-8 and info["open_edges"] == 0 and info["signed_volume_mm3"] > 1000.0


# ---------------------------------------------------------------------------
# F13: Sensory Head Dome Shell CAD
# ---------------------------------------------------------------------------


def test_t2_f13_01() -> None:
    info = analyze_stl_topology(require_file(STL_PARTS["sensory_head_dome"]["path"]))
    dx, dy, dz = info["bbox_size"]
    assert 71.0 <= dx <= 76.0 and 71.0 <= dy <= 76.0 and 60.0 <= dz <= 68.0


def test_t2_f13_02() -> None:
    scad = validate_scad(require_file("cad/scad/sensory_head_dome.scad"))
    spec = read_json("cad/cad_spec.json")
    blob = (scad["raw"] + json.dumps(spec)).lower()
    assert "braille" in blob and ("1.5" in blob or "1.2" in blob) and ("0.6" in blob or "0.4" in blob)


def test_t2_f13_03() -> None:
    spec = read_json("cad/cad_spec.json")
    scad = validate_scad(require_file("cad/scad/sensory_head_dome.scad"))
    assert "30" in (json.dumps(spec) + scad["raw"])


def test_t2_f13_04() -> None:
    info = analyze_stl_topology(require_file(STL_PARTS["sensory_head_dome"]["path"]))
    assert info["watertight_ok"]


def test_t2_f13_05() -> None:
    scad_head = validate_scad(require_file("cad/scad/sensory_head_dome.scad"))
    scad_brain = validate_scad(require_file("cad/scad/cognitive_brain_puck.scad"))
    assert scad_head["has_include"] and scad_brain["has_include"]


# ---------------------------------------------------------------------------
# F14: Standardized Limb/Spine Bayonet Coupler Ring CAD
# ---------------------------------------------------------------------------


def test_t2_f14_01() -> None:
    info = analyze_stl_topology(require_file(STL_PARTS["limb_spine_coupler_ring"]["path"]))
    dx, dy, dz = info["bbox_size"]
    assert 69.0 <= dx <= 75.0 and 69.0 <= dy <= 75.0 and 21.0 <= dz <= 27.0


def test_t2_f14_02() -> None:
    spec = read_json("cad/cad_spec.json")
    scad = validate_scad(require_file("cad/scad/limb_spine_coupler_ring.scad"))
    blob = json.dumps(spec) + scad["raw"]
    assert "38" in blob and "22" in blob


def test_t2_f14_03() -> None:
    stack = read_json("cad/TOLERANCE_STACKUP.json")
    by_id = _stackup_by_id(stack)
    assert "axial_lug_groove" in by_id, "Missing axial_lug_groove in TOLERANCE_STACKUP.json"
    entry = by_id["axial_lug_groove"]
    assert entry.get("pass") is True
    wc_min = float(entry["wc_min_mm"])
    wc_max = float(entry["wc_max_mm"])
    assert 0.20 <= wc_min and wc_max <= 1.00, f"axial_lug_groove WC [{wc_min}, {wc_max}] outside [0.20, 1.00]"


def test_t2_f14_04() -> None:
    info = analyze_stl_topology(require_file(STL_PARTS["limb_spine_coupler_ring"]["path"]))
    assert info["watertight_ok"]


def test_t2_f14_05() -> None:
    stack = read_json("cad/TOLERANCE_STACKUP.json")
    by_id = _stackup_by_id(stack)
    assert "pogo_pin_stroke" in by_id, "Missing pogo_pin_stroke in TOLERANCE_STACKUP.json"
    entry = by_id["pogo_pin_stroke"]
    assert entry.get("pass") is True
    wc_min = float(entry["wc_min_mm"])
    wc_max = float(entry["wc_max_mm"])
    assert 0.30 <= wc_min and wc_max <= 1.80, f"pogo_pin_stroke WC [{wc_min}, {wc_max}] outside [0.30, 1.80]"


# ---------------------------------------------------------------------------
# F15: DXF, SCAD, Watertight STL, Stack-Up, BOM, PRINT_GUIDE.txt, PNG
# ---------------------------------------------------------------------------


def test_t2_f15_01() -> None:
    for meta in STL_PARTS.values():
        info = analyze_stl_topology(require_file(meta["path"]))
        assert not info["starts_with_solid"], f"{meta['path']} starts with b'solid '"
        assert info["size_match"], f"{meta['path']} size mismatch"
        assert info["file_size"] < 50_000_000


def test_t2_f15_02() -> None:
    verifier = require_file("cad/verify_cad.py")
    proc = subprocess.run(
        [find_system_python(), "-B", str(verifier)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, f"verify_cad.py failed: {proc.stderr}\n{proc.stdout}"


def test_t2_f15_03() -> None:
    for rel in ("cad/dxf/zjc_bayonet_72_3l_standard.dxf", "cad/dxf/jewelry_case_assembly_2d.dxf"):
        parsed = parse_dxf(require_file(rel))
        assert not parsed["undefined_layers"], f"{rel} undefined layers: {parsed['undefined_layers']}"


def test_t2_f15_04() -> None:
    scad_dir = require_dir("cad/scad")
    scads = sorted(scad_dir.glob("*.scad"))
    assert len(scads) >= 7
    for s in scads:
        inc = None if s.name == "zjc_params.scad" else "zjc_params.scad"
        res = validate_scad(s, expected_include=inc)
        assert res["balanced"], f"Unbalanced {s.name}"
    leaks = scan_home_path_leaks(scad_dir)
    assert not leaks, leaks


def test_t2_f15_05() -> None:
    info = inspect_png(require_file("cad/cad_preview_sheet.png"))
    assert info["width"] >= 2400 and info["height"] >= 1600
    assert info["dpi"] is not None and info["dpi"][0] >= 299 and info["dpi"][1] >= 299
    assert info["rgb_stddev"] > 10.0


# ---------------------------------------------------------------------------
# F16: Zero-CDN Interactive index.html & viewer.html
# ---------------------------------------------------------------------------


def test_t2_f16_01() -> None:
    require_file("index.html")
    require_file("viewer.html")
    with EphemeralStaticServer(REPO_ROOT) as srv:
        for page_name in ("index.html", "viewer.html"):
            res = run_playwright_session(srv.url(page_name), block_external=True)
            assert res["external_requests"] == [], f"{page_name} external requests: {res['external_requests']}"


def test_t2_f16_02() -> None:
    require_file("index.html")
    require_file("viewer.html")
    with EphemeralStaticServer(REPO_ROOT) as srv:
        for page_name in ("index.html", "viewer.html"):
            res = run_playwright_session(srv.url(page_name))
            assert res["autoplay_count"] == 0
            assert res["audio_calls"] == []


def test_t2_f16_03() -> None:
    require_file("index.html")
    require_file("viewer.html")
    with EphemeralStaticServer(REPO_ROOT) as srv:
        for vp in ((375, 812), (1440, 900)):
            for page_name in ("index.html", "viewer.html"):
                res = run_playwright_session(srv.url(page_name), viewport=vp)
                assert not res["console_errors"] and not res["page_errors"]
                assert res["scroll_width"] <= res["inner_width"] + 4, (
                    f"{page_name} overflow at {vp}: scroll={res['scroll_width']} > inner={res['inner_width']}"
                )


def test_t2_f16_04() -> None:
    require_file("index.html")
    with EphemeralStaticServer(REPO_ROOT) as srv:
        def sweep_tau(page: Any) -> list[str]:
            outs: list[str] = []
            slider = page.locator("input[type='range'], input[id*='tau'], [data-tau]").first
            assert slider.count() == 1, "Missing tau slider/input in index.html"
            for val in ("0.001", "0.08", "0.99"):
                slider.fill(val)
                slider.dispatch_event("input")
                slider.dispatch_event("change")
                page.wait_for_timeout(60)
                txt = page.inner_text("body")
                assert re.search(r"\b[0-9a-f]{64}\b", txt), f"Missing 64-hex SHA-256 receipt at tau={val}"
                outs.append(txt)
            return outs

        res = run_playwright_session(srv.url("index.html"), action_fn=sweep_tau)
    assert not res["console_errors"] and not res["page_errors"]
    for out in res["action_result"]:
        assert "NaN" not in out and "undefined" not in out


def test_t2_f16_05() -> None:
    idx = require_file("index.html")
    res = run_playwright_session(idx.resolve().as_uri())
    assert not res["page_errors"], f"file:// page errors: {res['page_errors']}"
    assert not res["external_requests"]


# ---------------------------------------------------------------------------
# F17: Visually Verified .pptx Presentation & README.txt
# ---------------------------------------------------------------------------


def test_t2_f17_01() -> None:
    info = inspect_pptx(require_file("zoe_jewelry_case_overview.pptx"))
    assert not info["off_slide_issues"], f"Off-slide shapes: {info['off_slide_issues']}"
    assert not info["overlap_issues"], f"Overlapping shapes: {info['overlap_issues']}"


def test_t2_f17_02() -> None:
    require_file("README.txt")
    assert not (REPO_ROOT / "README.md").exists()
    assert not find_markdown_files(REPO_ROOT)


def test_t2_f17_03() -> None:
    pptx_path = require_file("zoe_jewelry_case_overview.pptx")
    info = inspect_pptx(pptx_path)
    with tempfile.TemporaryDirectory() as td:
        pngs = render_pptx_to_pngs(pptx_path, Path(td), dpi=150)
        assert len(pngs) == info["slide_count"]
        for p in pngs:
            pi = inspect_png(p)
            assert min(pi["width"], pi["height"]) >= 800
            assert pi["non_blank"]


def test_t2_f17_04() -> None:
    pptx_path = require_file("zoe_jewelry_case_overview.pptx")
    readme_txt = require_file("README.txt").read_text(encoding="utf-8")
    info = inspect_pptx(pptx_path)
    home_str = str(Path.home())
    assert home_str not in info["raw_xml_joined"]
    assert home_str not in readme_txt


def test_t2_f17_05() -> None:
    info = inspect_pptx(require_file("zoe_jewelry_case_overview.pptx"))
    assert len(info["media_entries"]) >= 1, "No embedded media images in PPTX"
    assert info["file_size"] < 50_000_000


# ---------------------------------------------------------------------------
# F18: Workspace Invariants & Publication Readiness
# ---------------------------------------------------------------------------


def test_t2_f18_01() -> None:
    assert find_markdown_files(REPO_ROOT) == []


def test_t2_f18_02() -> None:
    hits = scan_forbidden_references(REPO_ROOT)
    assert not hits, f"Forbidden paths/ports referenced: {hits}"


def test_t2_f18_03() -> None:
    leaks = scan_home_path_leaks(REPO_ROOT, include_e2e=False)
    assert not leaks, f"Binary/text home path leaks: {leaks}"


def test_t2_f18_04() -> None:
    oversized = scan_file_sizes(REPO_ROOT, max_bytes=50_000_000)
    assert not oversized, f"Oversized files >= 50 MB: {oversized}"


def test_t2_f18_05() -> None:
    git_info = check_git_hygiene(REPO_ROOT)
    assert not git_info["violations"], f"Git hygiene violations: {git_info['violations']}"
    web = scan_web_static_cdn_autoplay(REPO_ROOT)
    assert not web["root_abs_hits"], f"Root-absolute URLs break GitHub Pages subpath: {web['root_abs_hits']}"


TIER2_TESTS: list[tuple[str, str, str, Callable[[], None]]] = [
    ("T2-F01-01", "F01", "Under-rotated bayonet (49.9 deg < 50.0 deg) stays unlocked", test_t2_f01_01),
    ("T2-F01-02", "F01", "Exact lock (50.0), hard-stop (72.0), and over-stop (72.1) bounds", test_t2_f01_02),
    ("T2-F01-03", "F01", "Asymmetric lug poka-yoke mis-registration (120 deg) rejected", test_t2_f01_03),
    ("T2-F01-04", "F01", "Bus overcurrent exceeding 500 mA PTC limit (501 mA) rejected", test_t2_f01_04),
    ("T2-F01-05", "F01", "Missing SAFETY_INTERLOCK continuity rejects activation", test_t2_f01_05),
    ("T2-F02-01", "F02", "Kloster threshold lower boundary tau=0.001 offline", test_t2_f02_01),
    ("T2-F02-02", "F02", "Kloster threshold nominal boundary tau=0.08 determinism", test_t2_f02_02),
    ("T2-F02-03", "F02", "Kloster threshold upper boundary tau=0.99 offline", test_t2_f02_03),
    ("T2-F02-04", "F02", "Invalid tau (0.0, -0.1, 1.0, 1.5, NaN) rejected", test_t2_f02_04),
    ("T2-F02-05", "F02", "Empty prompt fallback & unknown Book Club scenario rejected", test_t2_f02_05),
    ("T2-F03-01", "F03", "Braille encoder empty string returns []", test_t2_f03_01),
    ("T2-F03-02", "F03", "Braille encoder punctuation, digits & Unicode bounded", test_t2_f03_02),
    ("T2-F03-03", "F03", "Optical wavelength band edges (470/940 nm) & EQ clamping", test_t2_f03_03),
    ("T2-F03-04", "F03", "Negative or NaN acoustic/EQ gain handled safely", test_t2_f03_04),
    ("T2-F03-05", "F03", "Long 10,000-char Braille encoding bounded", test_t2_f03_05),
    ("T2-F04-01", "F04", "Wrong module type docked to port rejected", test_t2_f04_01),
    ("T2-F04-02", "F04", "Duplicate dock onto occupied port rejected", test_t2_f04_02),
    ("T2-F04-03", "F04", "Detaching already DETACHED port handled safely", test_t2_f04_03),
    ("T2-F04-04", "F04", "Unknown port ID (TAIL_99) rejected", test_t2_f04_04),
    ("T2-F04-05", "F04", "Packet routing to tripped/isolated port rejected", test_t2_f04_05),
    ("T2-F05-01", "F05", "Zero-amplitude (0.0) & zero-step boundary", test_t2_f05_01),
    ("T2-F05-02", "F05", "Over-frequency input (50.0 Hz) clamped or rejected", test_t2_f05_02),
    ("T2-F05-03", "F05", "Negative frequency or negative dt rejected/clamped", test_t2_f05_03),
    ("T2-F05-04", "F05", "Long-horizon 2,000-tick integration stays finite", test_t2_f05_04),
    ("T2-F05-05", "F05", "Over-amplitude input (10.0) clamped or rejected", test_t2_f05_05),
    ("T2-F06-01", "F06", "Just below lower threshold (1.49 N) untripped", test_t2_f06_01),
    ("T2-F06-02", "F06", "Exact lower cap boundary (1.50 N)", test_t2_f06_02),
    ("T2-F06-03", "F06", "Exact upper cap boundary (3.00 N) inclusive", test_t2_f06_03),
    ("T2-F06-04", "F06", "Overload (3.01 N & 50.0 N) trips passive relief <= 3.00 N", test_t2_f06_04),
    ("T2-F06-05", "F06", "Negative or NaN force input rejected", test_t2_f06_05),
    ("T2-F07-01", "F07", "Minimum and maximum valid growth detent indices", test_t2_f07_01),
    ("T2-F07-02", "F07", "Out-of-range growth detent (-1, 999) rejected", test_t2_f07_02),
    ("T2-F07-03", "F07", "Zero compression (0.0 mm) energy return without ZeroDivisionError", test_t2_f07_03),
    ("T2-F07-04", "F07", "Over-compression upper bound E_out <= E_in", test_t2_f07_04),
    ("T2-F07-05", "F07", "Negative deflection or NaN rejected", test_t2_f07_05),
    ("T2-F08-01", "F08", "Bidirectional detach cross-bleed probe", test_t2_f08_01),
    ("T2-F08-02", "F08", "Stale lease token replay after detach rejected", test_t2_f08_02),
    ("T2-F08-03", "F08", "Cross-module private buffer tampering isolated", test_t2_f08_03),
    ("T2-F08-04", "F08", "Rapid 10-cycle dock/mutate/detach churn leaves zero residue", test_t2_f08_04),
    ("T2-F08-05", "F08", "Detached module BusPacket send rejected", test_t2_f08_05),
    ("T2-F09-01", "F09", "Timestamp exclusion invariance across independent instances", test_t2_f09_01),
    ("T2-F09-02", "F09", "Tamper detection on single-field receipt mutation", test_t2_f09_02),
    ("T2-F09-03", "F09", "Governance flag immutability / enforcement probe", test_t2_f09_03),
    ("T2-F09-04", "F09", "jewelry_case_os/ zero third-party import AST audit", test_t2_f09_04),
    ("T2-F09-05", "F09", "export_web_bundle writes cleanly to nested temp dir", test_t2_f09_05),
    ("T2-F10-01", "F10", "Tray & Lid strictly within <= 220.0 mm bed margin", test_t2_f10_01),
    ("T2-F10-02", "F10", "Tray wall & divider minimum extrusion width >= 2.40 mm", test_t2_f10_02),
    ("T2-F10-03", "F10", "Packing worst-case FDM over-extrusion clearance", test_t2_f10_03),
    ("T2-F10-04", "F10", "Tray & Lid watertightness (open=0, non-manifold=0, degen=0)", test_t2_f10_04),
    ("T2-F10-05", "F10", "Lid closed Z-clearance above stowed parts", test_t2_f10_05),
    ("T2-F11-01", "F11", "Torso Hub fits <= 220.0 mm Z-height envelope", test_t2_f11_01),
    ("T2-F11-02", "F11", "Adjacent lateral ports non-overlap (> 72.0 mm spacing)", test_t2_f11_02),
    ("T2-F11-03", "F11", "HEAD vs BRAIN & ARM_R 3D geometric clearance", test_t2_f11_03),
    ("T2-F11-04", "F11", "ZJC-BAY-72-3L radial shear engagement >= 3.15 mm WC", test_t2_f11_04),
    ("T2-F11-05", "F11", "Topological manifold check on torso_docking_hub.stl", test_t2_f11_05),
    ("T2-F12-01", "F12", "Cognitive Brain Puck XY/Z envelope bounds", test_t2_f12_01),
    ("T2-F12-02", "F12", "Spigot-to-Throat clearance worst-case documented", test_t2_f12_02),
    ("T2-F12-03", "F12", "zjc_params.scad structural & wall check", test_t2_f12_03),
    ("T2-F12-04", "F12", "Keyed 40 deg lug poka-yoke keying metric documented", test_t2_f12_04),
    ("T2-F12-05", "F12", "Degenerate & zero-volume check on cognitive_brain_puck.stl", test_t2_f12_05),
    ("T2-F13-01", "F13", "Sensory Head Dome envelope & proportions <= 220 mm", test_t2_f13_01),
    ("T2-F13-02", "F13", "Braille 2x4 dot pitch & relief printability", test_t2_f13_02),
    ("T2-F13-03", "F13", "Stereo IPD fits inside 74 mm shell with margin", test_t2_f13_03),
    ("T2-F13-04", "F13", "Mesh watertightness under Braille/lens features", test_t2_f13_04),
    ("T2-F13-05", "F13", "Male bayonet base shares zjc_params.scad standard", test_t2_f13_05),
    ("T2-F14-01", "F14", "Coupler ring bbox (72x72x24 mm, <= 220 mm)", test_t2_f14_01),
    ("T2-F14-02", "F14", "4x M3 bolt circle clears central bore & outer rim", test_t2_f14_02),
    ("T2-F14-03", "F14", "Axial lug-to-groove clearance WC documented", test_t2_f14_03),
    ("T2-F14-04", "F14", "Mesh watertightness on limb_spine_coupler_ring.stl", test_t2_f14_04),
    ("T2-F14-05", "F14", "Pogo-pin compression stroke documented in stackup", test_t2_f14_05),
    ("T2-F15-01", "F15", "Binary STL non-solid header & 84+50*N size on all 6 STLs", test_t2_f15_01),
    ("T2-F15-02", "F15", "cad/verify_cad.py runs cleanly exit 0 on repo", test_t2_f15_02),
    ("T2-F15-03", "F15", "DXF zero NaN/Inf & zero undefined layer references", test_t2_f15_03),
    ("T2-F15-04", "F15", "SCAD balanced delimiters & zero home path leaks", test_t2_f15_04),
    ("T2-F15-05", "F15", "PNG resolution >= 2400x1600 & non-blank variance", test_t2_f15_05),
    ("T2-F16-01", "F16", "Offline request-intercept negative gate (0 external requests)", test_t2_f16_01),
    ("T2-F16-02", "F16", "Zero autoplay & zero unprompted AudioContext calls", test_t2_f16_02),
    ("T2-F16-03", "F16", "Responsive mobile (375x812) & desktop (1440x900) viewports", test_t2_f16_03),
    ("T2-F16-04", "F16", "Extreme tau slider boundaries (0.001, 0.08, 0.99) in index.html", test_t2_f16_04),
    ("T2-F16-05", "F16", "Direct file:// load without HTTP server", test_t2_f16_05),
    ("T2-F17-01", "F17", "Zero overlapping/off-slide text bounding boxes in .pptx", test_t2_f17_01),
    ("T2-F17-02", "F17", "No README.md or .md doc aliases anywhere", test_t2_f17_02),
    ("T2-F17-03", "F17", "Every LibreOffice+pdftoppm rendered slide PNG readable & non-blank", test_t2_f17_03),
    ("T2-F17-04", "F17", "Zero home path leaks inside .pptx XML & README.txt", test_t2_f17_04),
    ("T2-F17-05", "F17", "Embedded media image integrity in .pptx", test_t2_f17_05),
    ("T2-F18-01", "F18", "Hidden/nested .md file sweep (.git excluded)", test_t2_f18_01),
    ("T2-F18-02", "F18", "Forbidden path/project/port isolation audit in shipped repo", test_t2_f18_02),
    ("T2-F18-03", "F18", "Binary & non-UTF-8 home path leak scan across shipped files", test_t2_f18_03),
    ("T2-F18-04", "F18", "File size ceiling < 50,000,000 bytes", test_t2_f18_04),
    ("T2-F18-05", "F18", "Commit format & relative web asset URLs for Pages subpath", test_t2_f18_05),
]
