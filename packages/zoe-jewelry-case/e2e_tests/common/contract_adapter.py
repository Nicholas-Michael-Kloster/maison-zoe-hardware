"""Thin opaque-box contract adapter over jewelry_case_os and repo artifacts."""

from __future__ import annotations

import importlib
import inspect
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from e2e_tests.common.toolchain import find_system_python

REPO_ROOT = Path(__file__).resolve().parents[2]

RUNTIME_OPTIONS: dict[str, Any] = {
    "check_pages": False,
}

BAYONET_SPEC = {
    "collar_od_mm": 72.0,
    "spigot_od_mm": 58.0,
    "throat_id_mm": 58.6,
    "bore_id_mm": 48.0,
    "insertion_depth_mm": 12.0,
    "twist_angle_deg": 50.0,
    "hard_stop_deg": 72.0,
    "lug_spans_deg": (40.0, 30.0, 30.0),
    "lug_angles_deg": (0.0, 120.0, 240.0),
    "bus_pitch_radius_mm": 26.5,
    "bus_pin_spacing_deg": 60.0,
    "ptc_limit_ma": 500.0,
}

PORT_SPECS = {
    "HEAD": {"coords": (0.0, 0.0, 82.0), "allowed": ("head_dome",), "default_module_id": "head_dome"},
    "BRAIN": {"coords": (0.0, 50.0, 16.0), "allowed": ("brain_puck",), "default_module_id": "brain_puck"},
    "SPINE": {"coords": (0.0, -50.0, 0.0), "allowed": ("spinal_cpg",), "default_module_id": "spinal_cpg"},
    "ARM_L": {"coords": (-52.0, 0.0, 40.0), "allowed": ("arm_left",), "default_module_id": "arm_left"},
    "ARM_R": {"coords": (52.0, 0.0, 40.0), "allowed": ("arm_right",), "default_module_id": "arm_right"},
    "LEG_L": {"coords": (-52.0, 0.0, -40.0), "allowed": ("leg_left",), "default_module_id": "leg_left"},
    "LEG_R": {"coords": (52.0, 0.0, -40.0), "allowed": ("leg_right",), "default_module_id": "leg_right"},
}

STL_PARTS = {
    "jewelry_case_tray": {
        "path": "cad/stl/jewelry_case_tray.stl",
        "nominal_bbox": (216.0, 216.0, 108.0),
        "tol": 4.0,
    },
    "jewelry_case_lid": {
        "path": "cad/stl/jewelry_case_lid.stl",
        "nominal_bbox": (216.0, 216.0, 32.0),
        "tol": 4.0,
    },
    "torso_docking_hub": {
        "path": "cad/stl/torso_docking_hub.stl",
        "nominal_bbox": (104.0, 100.0, 164.0),
        "tol": 4.0,
    },
    "cognitive_brain_puck": {
        "path": "cad/stl/cognitive_brain_puck.stl",
        "nominal_bbox": (74.0, 74.0, 44.0),
        "tol": 3.0,
    },
    "sensory_head_dome": {
        "path": "cad/stl/sensory_head_dome.stl",
        "nominal_bbox": (74.0, 74.0, 64.0),
        "tol": 3.0,
    },
    "limb_spine_coupler_ring": {
        "path": "cad/stl/limb_spine_coupler_ring.stl",
        "nominal_bbox": (72.0, 72.0, 24.0),
        "tol": 3.0,
    },
}

SISTER_COORDS = {
    "zoe": (0, 0),
    "gemma": (0, -1),
    "tosi": (1, -1),
    "mono": (2, -1),
    "tetra": (1, 0),
    "eliza": (0, 1),
    "sage": (-1, 1),
    "flora": (-2, 1),
    "lumen": (-1, 0),
}


class E2EContractError(AssertionError):
    """Structured opaque-box failure carrying an explicit diagnostic error_code."""

    def __init__(self, error_code: str, message: str) -> None:
        self.error_code = error_code
        super().__init__(f"[{error_code}] {message}")


def require_file(rel_path: str) -> Path:
    """Return absolute path for repo-relative file or raise MISSING_ARTIFACT."""
    target = REPO_ROOT / rel_path
    if not target.is_file():
        raise E2EContractError("MISSING_ARTIFACT", f"Required file missing: {rel_path}")
    return target


def require_dir(rel_path: str) -> Path:
    """Return absolute path for repo-relative directory or raise MISSING_ARTIFACT."""
    target = REPO_ROOT / rel_path
    if not target.is_dir():
        raise E2EContractError("MISSING_ARTIFACT", f"Required directory missing: {rel_path}/")
    return target


def read_json(rel_path: str) -> Any:
    """Parse JSON file at repo-relative path."""
    path = require_file(rel_path)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise E2EContractError("VALIDATION_ERROR", f"Invalid JSON in {rel_path}: {exc}") from exc


def import_pkg(submodule: str = "") -> Any:
    """Import jewelry_case_os or a submodule via public package path."""
    pkg_dir = REPO_ROOT / "jewelry_case_os"
    if not pkg_dir.is_dir():
        raise E2EContractError(
            "MISSING_ARTIFACT",
            "jewelry_case_os/ package directory does not exist in repository",
        )
    repo_str = str(REPO_ROOT)
    if repo_str not in sys.path:
        sys.path.insert(0, repo_str)
    target = f"jewelry_case_os.{submodule}" if submodule else "jewelry_case_os"
    try:
        return importlib.import_module(target)
    except Exception as exc:
        raise E2EContractError("IMPORT_ERROR", f"Cannot import {target}: {exc}") from exc


def run_runtime_cli(
    args: tuple[str, ...] = (),
    strip_pythonpath: bool = True,
    timeout: float = 30.0,
) -> subprocess.CompletedProcess[str]:
    """Run `/usr/bin/python3 -m jewelry_case_os ...` in an isolated pure-stdlib env."""
    require_dir("jewelry_case_os")
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if strip_pythonpath:
        env.pop("PYTHONPATH", None)
        env.pop("PYTHONHOME", None)
    cmd = [find_system_python(), "-B", "-m", "jewelry_case_os", *args]
    try:
        return subprocess.run(
            cmd,
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except Exception as exc:
        raise E2EContractError("VALIDATION_ERROR", f"CLI execution failed: {exc}") from exc


def run_inline_pure_python(code: str, timeout: float = 30.0) -> subprocess.CompletedProcess[str]:
    """Execute an inline Python probe under clean system `/usr/bin/python3`."""
    require_dir("jewelry_case_os")
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    cmd = [find_system_python(), "-B", "-c", code]
    return subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def get_attr_or_key(obj: Any, *names: str, default: Any = None) -> Any:
    """Read a public attribute or dict key across documented field names."""
    for name in names:
        if isinstance(obj, dict) and name in obj:
            return obj[name]
        if hasattr(obj, name):
            return getattr(obj, name)
    return default


def resolve_class(submodule: str, candidates: tuple[str, ...]) -> Any:
    """Resolve a documented public class from a jewelry_case_os submodule."""
    mod = import_pkg(submodule)
    for name in candidates:
        cls = getattr(mod, name, None)
        if cls is not None:
            return cls
    raise E2EContractError(
        "CONTRACT_MISMATCH",
        f"None of {candidates} found in jewelry_case_os.{submodule}",
    )


def call_matching(obj: Any, method_names: tuple[str, ...], *args: Any, **kwargs: Any) -> Any:
    """Invoke first matching public method, passing only non-overlapping accepted kwargs."""
    for name in method_names:
        fn = getattr(obj, name, None)
        if callable(fn):
            sig = inspect.signature(fn)
            params = list(sig.parameters.values())
            pos_names = {
                p.name
                for p in params[: len(args)]
                if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
            }
            has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params)
            if has_var_kw:
                filtered_kw = {k: v for k, v in kwargs.items() if k not in pos_names}
            else:
                accepted = {p.name for p in params}
                filtered_kw = {
                    k: v for k, v in kwargs.items() if k in accepted and k not in pos_names
                }
            return fn(*args, **filtered_kw)
    raise E2EContractError(
        "CONTRACT_MISMATCH",
        f"None of public methods {method_names} found on {type(obj).__name__}",
    )


def make_system() -> Any:
    """Instantiate JewelryCaseSystem."""
    cls = resolve_class("system", ("JewelryCaseSystem",))
    return cls()


def make_brain_puck() -> Any:
    """Instantiate BrainPuckModule / BrainPuck."""
    cls = resolve_class("brain_puck", ("BrainPuckModule", "BrainPuck", "CognitiveBrainPuck"))
    return cls()


def make_head_dome() -> Any:
    """Instantiate HeadDomeModule."""
    cls = resolve_class("modules", ("HeadDomeModule", "SensoryHeadDomeModule"))
    return cls()


def make_torso_hub() -> Any:
    """Instantiate TorsoHubController or TorsoHubModule."""
    mod_bus = import_pkg("bus")
    for name in ("TorsoHubController", "TwistLockBus"):
        cls = getattr(mod_bus, name, None)
        if cls is not None:
            return cls()
    cls = resolve_class("modules", ("TorsoHubModule",))
    return cls()


def make_spinal_cpg() -> Any:
    """Instantiate SpinalCPGModule."""
    cls = resolve_class("modules", ("SpinalCPGModule",))
    return cls()


def make_arm(side: str = "left") -> Any:
    """Instantiate GentleTouchArmModule for 'left' or 'right'."""
    cls = resolve_class("modules", ("GentleTouchArmModule", "GentleTouchArm"))
    sig = inspect.signature(cls)
    if "side" in sig.parameters:
        return cls(side=side)
    if "module_type" in sig.parameters:
        return cls(module_type=f"arm_{side}")
    try:
        return cls(side)
    except TypeError:
        return cls()


def make_leg(side: str = "left") -> Any:
    """Instantiate AssistiveStrideLegModule for 'left' or 'right'."""
    cls = resolve_class("modules", ("AssistiveStrideLegModule", "AssistiveStrideLeg"))
    sig = inspect.signature(cls)
    if "side" in sig.parameters:
        return cls(side=side)
    if "module_type" in sig.parameters:
        return cls(module_type=f"leg_{side}")
    try:
        return cls(side)
    except TypeError:
        return cls()


# ---------------------------------------------------------------------------
# Opaque-box public contract wrappers bridging documented API conventions
# ---------------------------------------------------------------------------


def sys_dock(sys_obj: Any, port_id: str, mod_or_id: Any = None, **kwargs: Any) -> Any:
    """Dock module into JewelryCaseSystem port via public dock_module / dock."""
    if mod_or_id is None:
        mod_id = PORT_SPECS[port_id]["default_module_id"]
    elif isinstance(mod_or_id, str):
        mod_id = mod_or_id
    else:
        mod_id = getattr(mod_or_id, "module_id", PORT_SPECS[port_id]["default_module_id"])
    if hasattr(sys_obj, "dock_module"):
        return call_matching(sys_obj, ("dock_module",), mod_id, port_id, **kwargs)
    return call_matching(sys_obj, ("dock", "attach"), port_id, mod_or_id, **kwargs)


def sys_pluck(sys_obj: Any, port_id: str) -> Any:
    """Detach module from JewelryCaseSystem port."""
    return call_matching(sys_obj, ("detach_module", "pluck", "detach"), port_id)


def sys_step(sys_obj: Any, **kwargs: Any) -> dict[str, Any]:
    """Run one system step and normalize return dict containing 'receipt'."""
    res = call_matching(sys_obj, ("step", "tick", "emit_receipt"), **kwargs)
    if isinstance(res, dict) and "receipt" in res:
        return res
    return {"receipt": res, "mode": get_attr_or_key(res, "mode"), "safety_checks": get_attr_or_key(res, "safety_checks", default=res), "topology": get_attr_or_key(res, "topology")}


def sys_get_module(sys_obj: Any, module_id: str) -> Any:
    """Fetch a registered module instance from JewelryCaseSystem.modules."""
    mods = getattr(sys_obj, "modules", None)
    if isinstance(mods, dict) and module_id in mods:
        return mods[module_id]
    raise E2EContractError("CONTRACT_MISMATCH", f"Module {module_id} not in JewelryCaseSystem.modules")


def hub_insert(hub: Any, port_id: str, module: Any, **kwargs: Any) -> Any:
    """Insert module into TorsoHubController port (handles (module, port_id) vs (port_id, module))."""
    if hasattr(hub, "dock"):
        sig = inspect.signature(hub.dock)
        first = next(iter(sig.parameters.keys()))
        if first == "module":
            return call_matching(hub, ("dock",), module, port_id, **kwargs)
    return call_matching(hub, ("insert", "insert_module", "dock", "attach"), port_id, module, **kwargs)


def hub_lock(hub: Any, port_id: str, angle_deg: float = 50.0, **kwargs: Any) -> Any:
    """Twist-lock an inserted TorsoHubController port."""
    return call_matching(hub, ("twist_lock", "lock"), port_id, angle_deg, **kwargs)


def hub_dock_and_lock(hub: Any, port_id: str, module: Any, angle_deg: float = 50.0, **kwargs: Any) -> Any:
    """Insert and twist-lock module on TorsoHubController."""
    hub_insert(hub, port_id, module, **kwargs)
    return hub_lock(hub, port_id, angle_deg=angle_deg, **kwargs)


def hub_status(hub: Any) -> dict[str, Any]:
    """Return TorsoHubController topology / port status dict."""
    if hasattr(hub, "read_hub_topology"):
        return hub.read_hub_topology()
    if hasattr(hub, "ports"):
        return {k: vars(v) if hasattr(v, "__dict__") else v for k, v in hub.ports.items()}
    return call_matching(hub, ("port_status", "get_port_status", "status"))


def hub_route_packet(
    hub: Any,
    source_module: Any,
    lease_token: Any,
    target_port_id: str,
    topic: str,
    payload: dict[str, Any],
) -> Any:
    """Route a BusPacket via TorsoHubController.send_packet."""
    if hasattr(hub, "send_packet"):
        return hub.send_packet(source_module, lease_token, target_port_id, topic, payload)
    return call_matching(
        hub,
        ("route_packet", "dispatch_packet"),
        src_port=getattr(source_module, "preferred_port", "BRAIN"),
        dst_port=target_port_id,
        payload=payload,
    )


def mod_snapshot(mod: Any) -> dict[str, Any]:
    """Read deep-copied public state snapshot from any module."""
    return call_matching(mod, ("get_snapshot", "get_state", "snapshot", "status"))


def mod_write_private(mod: Any, key: str, value: Any) -> None:
    """Write private state into module's own ModuleSandbox via its own module_id."""
    if hasattr(mod, "sandbox") and hasattr(mod.sandbox, "write_private"):
        mod.sandbox.write_private(mod.module_id, {key: value})
        return
    call_matching(mod, ("write_private", "set_note", "write_sandbox"), key, value)


def mod_safety_status(mod: Any) -> dict[str, Any]:
    """Return safety_status dict from module."""
    return call_matching(mod, ("safety_status", "get_snapshot", "status"))


def brain_sisters() -> list[dict[str, Any]]:
    """Return 9-Sister Honeycomb grid descriptors."""
    bp = import_pkg("brain_puck")
    grid = getattr(bp, "SISTERS_GRID", None)
    if grid is not None:
        return [n.to_dict() if hasattr(n, "to_dict") else dict(n) for n in grid]
    const = import_pkg("constants")
    sc = getattr(const, "SISTERS_CANONICAL", None)
    if sc is not None:
        return [dict(x) for x in sc]
    puck = make_brain_puck()
    return call_matching(puck, ("get_honeycomb_grid", "honeycomb_grid", "list_sisters"))


def brain_hex_path(src: str, dst: str) -> list[str]:
    """Compute shortest axial hex route between two sisters."""
    bp = import_pkg("brain_puck")
    fn = getattr(bp, "hex_shortest_path", None)
    if callable(fn):
        return list(fn(src, dst))
    puck = make_brain_puck()
    return list(call_matching(puck, ("hex_shortest_path", "shortest_hex_path", "shortest_path"), src, dst))


def brain_route_stem(puck: Any, prompt: str, tau: float = 0.08) -> dict[str, Any]:
    """Run Kloster A_tau(p) offline stem routing on BrainPuckModule."""
    return call_matching(puck, ("evaluate_stem", "route_stem", "route", "decide_stem"), prompt, tau=tau)


def head_encode_braille(dome: Any, text: str) -> list[dict[str, Any]]:
    """Encode ASCII text into 2x4 Braille cell dicts."""
    res = call_matching(dome, ("encode_braille_2x4", "encode_braille", "braille_encode", "to_braille"), text)
    if isinstance(res, dict) and "cells" in res:
        return list(res["cells"])
    return list(res)


def export_web_bundle_to(output_path: Path) -> Any:
    """Invoke jewelry_case_os.system.export_web_bundle(output_path) via public contract."""
    sys_mod = import_pkg("system")
    fn = getattr(sys_mod, "export_web_bundle", None)
    if not callable(fn):
        raise E2EContractError(
            "CONTRACT_MISMATCH",
            "jewelry_case_os.system.export_web_bundle is missing",
        )
    fn(output_path)
    if not output_path.is_file():
        raise E2EContractError(
            "CONTRACT_MISMATCH",
            f"export_web_bundle did not create output file: {output_path.name}",
        )
    return json.loads(output_path.read_text(encoding="utf-8"))
