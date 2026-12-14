"""Independent verification suite for Milestone M2 CAD deliverables.

Verifies:
- Binary .STL topological watertightness (open=0, non_manifold_edges=0,
  non_manifold_vertices=0 via vertex-fan cycle check, degenerate=0,
  signed_volume>0, outward normals, <=220 mm envelope, spec bbox parity,
  non-'solid ' header, <50 MB)
- Pure-stdlib AST audit of cad/dxf_generator.py
- AutoCAD R12 (AC1009) structure & R5 text verification of cad/dxf/*.dxf
- Parametric .SCAD delimiter balance, spec parity & R5 comments
- TOLERANCE_STACKUP.{json,txt}, BOM.{csv,txt}, PRINT_GUIDE.txt completeness & R5 flags
- cad/cad_preview_sheet.png resolution (>=2400x1600), 300 DPI, 4-quadrant variance
- Workspace hygiene: zero .md files and zero absolute user-home path leaks under repo root
"""

from __future__ import annotations

import ast
import csv
import json
import math
import re
import struct
import sys
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image


REQUIRED_SAFETY_FLAGS = {
    "medical_device_cleared": False,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "sentience_claimed": False,
    "executed": False,
    "tokens_used": 0,
}

HOME_LEAK_RE = re.compile(r"/" + r"home/[a-zA-Z0-9._-]+")


def _has_home_leak_text(text: str) -> bool:
    home_str = str(Path.home())
    if len(home_str) > 1 and home_str in text:
        return True
    return bool(HOME_LEAK_RE.search(text))


def _has_home_leak_bytes(data: bytes) -> bool:
    home_bytes = str(Path.home()).encode("utf-8", errors="ignore")
    if len(home_bytes) > 1 and home_bytes in data:
        return True
    return bool(HOME_LEAK_RE.search(data.decode("latin1", errors="ignore")))


def compute_min_collar_rim_gap(spec: dict[str, Any], n_pts: int = 360) -> tuple[float, str, int]:
    """Return (min_gap_mm, 'PORTA<->PORTB', total_pairs) across all Torso Hub port pairs."""
    ports = list(spec["torso_ports"].items())
    r_collar = float(spec["bayonet_standard"]["collar_od_mm"]) * 0.5
    thetas = np.linspace(0.0, 2.0 * math.pi, n_pts, endpoint=False)
    cos_t = np.cos(thetas)[:, None]
    sin_t = np.sin(thetas)[:, None]

    rims: dict[str, np.ndarray] = {}
    for name, cfg in ports:
        n = np.asarray(cfg["normal"], dtype=np.float64)
        n /= np.linalg.norm(n)
        ref = np.array([1.0, 0.0, 0.0]) if abs(n[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
        u = np.cross(n, ref)
        u /= np.linalg.norm(u)
        v = np.cross(n, u)
        p = np.asarray(cfg["pos_mm"], dtype=np.float64)
        rims[name] = p[None, :] + r_collar * (cos_t * u[None, :] + sin_t * v[None, :])

    min_gap = float("inf")
    min_pair = ""
    pair_count = 0
    for i in range(len(ports)):
        for j in range(i + 1, len(ports)):
            pair_count += 1
            p1, p2 = ports[i][0], ports[j][0]
            a, b = rims[p1], rims[p2]
            d2 = np.sum((a[:, None, :] - b[None, :, :]) ** 2, axis=2)
            gap = float(np.sqrt(d2.min()))
            if gap < min_gap:
                min_gap = gap
                min_pair = f"{p1}<->{p2}"
    return min_gap, min_pair, pair_count


def verify_stl_file(
    stl_path: Path | str,
    expected_bbox_mm: list[float] | tuple[float, float, float] | None = None,
    max_bed_mm: float = 220.0,
) -> dict[str, Any]:
    """Full topological and geometric verification of a binary .STL file."""
    p = Path(stl_path)
    if not p.exists():
        return {"file": p.name, "passed": False, "error": "file missing"}

    data = p.read_bytes()
    size_bytes = len(data)
    if size_bytes < 84:
        return {"file": p.name, "passed": False, "error": "file < 84 bytes"}
    if size_bytes >= 50_000_000:
        return {"file": p.name, "passed": False, "error": "file >= 50 MB"}

    header = data[:80]
    if header[:6].lower().startswith(b"solid "):
        return {"file": p.name, "passed": False, "error": "header starts with 'solid '"}
    if _has_home_leak_bytes(header):
        return {"file": p.name, "passed": False, "error": "home path leak in header"}

    tri_count = struct.unpack("<I", data[80:84])[0]
    if size_bytes != 84 + 50 * tri_count or tri_count == 0:
        return {
            "file": p.name,
            "passed": False,
            "error": f"byte size {size_bytes} != 84 + 50*{tri_count}",
        }

    stl_dtype = np.dtype(
        [
            ("normal", "<f4", (3,)),
            ("v0", "<f4", (3,)),
            ("v1", "<f4", (3,)),
            ("v2", "<f4", (3,)),
            ("attr", "<u2"),
        ]
    )
    arr = np.frombuffer(data, dtype=stl_dtype, offset=84, count=tri_count)
    raw_verts = np.stack([arr["v0"], arr["v1"], arr["v2"]], axis=1)  # (M, 3, 3)
    stored_normals = arr["normal"].astype(np.float64)
    if not (np.all(np.isfinite(raw_verts)) and np.all(np.isfinite(stored_normals))):
        return {"file": p.name, "passed": False, "error": "non-finite floats"}

    # Deduplicate exact float32 vertex triplets
    flat_v = np.ascontiguousarray(raw_verts.reshape(-1, 3))
    raw_view = flat_v.view(np.dtype((np.void, 12))).ravel()
    _, uniq_idx, inv_idx = np.unique(raw_view, return_index=True, return_inverse=True)
    verts = flat_v[uniq_idx]
    tris = inv_idx.reshape(tri_count, 3)

    # Degenerate check (index + area)
    idx_degen = int(
        np.sum(
            (tris[:, 0] == tris[:, 1])
            | (tris[:, 1] == tris[:, 2])
            | (tris[:, 2] == tris[:, 0])
        )
    )
    v0 = verts[tris[:, 0]].astype(np.float64)
    v1 = verts[tris[:, 1]].astype(np.float64)
    v2 = verts[tris[:, 2]].astype(np.float64)
    cross = np.cross(v1 - v0, v2 - v0)
    norms = np.linalg.norm(cross, axis=1)
    areas = 0.5 * norms
    area_degen = int(np.sum(areas <= 1e-8))
    degenerate = idx_degen + area_degen

    # Normal agreement & signed volume
    unit_geom = np.divide(
        cross,
        np.where(norms[:, None] > 0.0, norms[:, None], 1.0),
    )
    dots = np.sum(stored_normals * unit_geom, axis=1)
    bad_normals = int(np.sum(dots < 0.99))
    signed_volume = float(np.sum(np.einsum("ij,ij->i", v0, cross)) / 6.0)

    # Directed half-edge & undirected edge checks
    he = np.concatenate(
        [tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]], axis=0
    )
    u_min = np.minimum(he[:, 0], he[:, 1])
    u_max = np.maximum(he[:, 0], he[:, 1])
    undir = np.stack([u_min, u_max], axis=1)
    _, edge_counts = np.unique(undir, axis=0, return_counts=True)
    open_edges = int(np.sum(edge_counts == 1))
    non_manifold_edges = int(np.sum(edge_counts > 2))

    # Orientation mismatch check via sorted directed half-edges
    fwd = he[he[:, 0] < he[:, 1]]
    rev = he[he[:, 0] > he[:, 1]][:, ::-1]
    if len(fwd) != len(rev):
        winding_mismatch = abs(len(fwd) - len(rev))
    else:
        fwd_s = fwd[np.lexsort((fwd[:, 1], fwd[:, 0]))]
        rev_s = rev[np.lexsort((rev[:, 1], rev[:, 0]))]
        winding_mismatch = int(np.sum(np.any(fwd_s != rev_s, axis=1)))

    # Per-vertex fan cycle check (catches vertex-only pinch singularities)
    non_manifold_vertices = 0
    if open_edges == 0 and non_manifold_edges == 0 and degenerate == 0:
        adj_next: list[dict[int, int]] = [{} for _ in range(len(verts))]
        deg_v = [0] * len(verts)
        for a, b, c in tris.tolist():
            if b in adj_next[a] or c in adj_next[b] or a in adj_next[c]:
                non_manifold_vertices += 1
            adj_next[a][b] = c
            adj_next[b][c] = a
            adj_next[c][a] = b
            deg_v[a] += 1
            deg_v[b] += 1
            deg_v[c] += 1
        for vid in range(len(verts)):
            d = deg_v[vid]
            link = adj_next[vid]
            if d == 0 or len(link) != d:
                non_manifold_vertices += 1
                continue
            start = next(iter(link))
            cur = start
            visited = 0
            while visited < d:
                cur = link.get(cur, -1)
                visited += 1
                if cur == -1 or (cur == start and visited < d):
                    break
            if cur != start or visited != d:
                non_manifold_vertices += 1

    # Connected-components BFS over triangle-edge adjacency
    edge_tris: dict[int, list[int]] = defaultdict(list)
    tri_edges: list[tuple[int, int, int]] = []
    for ti, (a, b, c) in enumerate(tris.tolist()):
        e0 = (a << 32) | b if a < b else (b << 32) | a
        e1 = (b << 32) | c if b < c else (c << 32) | b
        e2 = (c << 32) | a if c < a else (a << 32) | c
        tri_edges.append((e0, e1, e2))
        edge_tris[e0].append(ti)
        edge_tris[e1].append(ti)
        edge_tris[e2].append(ti)

    visited_t = [False] * len(tri_edges)
    connected_components = 0
    for start_t in range(len(tri_edges)):
        if visited_t[start_t]:
            continue
        connected_components += 1
        q = deque([start_t])
        visited_t[start_t] = True
        while q:
            cur_t = q.popleft()
            for e in tri_edges[cur_t]:
                for nb_t in edge_tris[e]:
                    if not visited_t[nb_t]:
                        visited_t[nb_t] = True
                        q.append(nb_t)

    bmin = verts.min(axis=0)
    bmax = verts.max(axis=0)
    bbox = (bmax - bmin).astype(np.float64)
    envelope_ok = bool(np.all(bbox <= max_bed_mm + 1e-4))
    spec_match = True
    if expected_bbox_mm is not None:
        exp = np.asarray(expected_bbox_mm, dtype=np.float64)
        spec_match = bool(np.max(np.abs(bbox - exp)) <= 0.05)

    passed = (
        open_edges == 0
        and non_manifold_edges == 0
        and non_manifold_vertices == 0
        and degenerate == 0
        and winding_mismatch == 0
        and bad_normals == 0
        and connected_components == 1
        and signed_volume > 0.0
        and envelope_ok
        and spec_match
    )
    return {
        "file": p.name,
        "passed": passed,
        "bytes": size_bytes,
        "triangles": int(tri_count),
        "vertices": int(len(verts)),
        "open_edges": open_edges,
        "non_manifold_edges": non_manifold_edges,
        "non_manifold_vertices": non_manifold_vertices,
        "degenerate": degenerate,
        "winding_mismatch": winding_mismatch,
        "bad_normals": bad_normals,
        "connected_components": connected_components,
        "signed_volume_mm3": round(signed_volume, 2),
        "bbox_mm": [round(float(x), 3) for x in bbox],
        "envelope_ok": envelope_ok,
        "spec_match": spec_match,
    }


def verify_dxf_generator_ast(py_path: Path | str) -> dict[str, Any]:
    """AST-audit dxf_generator.py to ensure pure Python stdlib imports only."""
    p = Path(py_path)
    src = p.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(p))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    allowed = {"json", "math", "os", "pathlib"}
    non_stdlib = imported - set(sys.stdlib_module_names)
    unexpected = imported - allowed
    passed = (len(non_stdlib) == 0) and (len(unexpected) == 0) and (not _has_home_leak_text(src))
    return {
        "file": p.name,
        "passed": passed,
        "imported_modules": sorted(imported),
        "non_stdlib": sorted(non_stdlib),
        "unexpected": sorted(unexpected),
    }


def verify_dxf_file(dxf_path: Path | str) -> dict[str, Any]:
    """Parse AutoCAD R12 (AC1009) DXF structure, layers, coords, and R5 text."""
    p = Path(dxf_path)
    if not p.exists():
        return {"file": p.name, "passed": False, "error": "file missing"}
    raw = p.read_text(encoding="ascii")
    if _has_home_leak_text(raw):
        return {"file": p.name, "passed": False, "error": "home path leak"}

    lines = raw.splitlines()
    if len(lines) % 2 != 0:
        return {"file": p.name, "passed": False, "error": "odd number of DXF lines"}

    pairs: list[tuple[int, str]] = []
    for idx in range(0, len(lines), 2):
        pairs.append((int(lines[idx].strip()), lines[idx + 1].strip()))

    if pairs[-1] != (0, "EOF"):
        return {"file": p.name, "passed": False, "error": "missing EOF marker"}

    # Extract AC1009, declared layers, entities, and TEXT strings
    acadver = None
    in_layer_table = False
    declared_layers: set[str] = set()
    in_entities = False
    entity_types: list[str] = []
    entity_layers: set[str] = set()
    texts: list[str] = []
    bad_nums = 0
    coord_codes = {10, 20, 30, 11, 21, 31, 40, 50, 51}

    i = 0
    n = len(pairs)
    while i < n:
        code, val = pairs[i]
        if code == 9 and val == "$ACADVER" and i + 1 < n and pairs[i + 1][0] == 1:
            acadver = pairs[i + 1][1]
        if code == 0 and val == "TABLE" and i + 1 < n and pairs[i + 1] == (2, "LAYER"):
            in_layer_table = True
        elif in_layer_table and code == 0 and val == "ENDTAB":
            in_layer_table = False
        elif in_layer_table and code == 2 and i > 0 and pairs[i - 1] == (0, "LAYER"):
            declared_layers.add(val)

        if code == 0 and val == "SECTION" and i + 1 < n and pairs[i + 1] == (2, "ENTITIES"):
            in_entities = True
        elif in_entities and code == 0 and val == "ENDSEC":
            in_entities = False
        elif in_entities:
            if code == 0:
                entity_types.append(val)
            elif code == 8:
                entity_layers.add(val)
            elif code == 1:
                texts.append(val)
            elif code in coord_codes:
                try:
                    fv = float(val)
                    if not math.isfinite(fv):
                        bad_nums += 1
                except ValueError:
                    bad_nums += 1
        i += 1

    r2000_only = {"LWPOLYLINE", "MTEXT", "SPLINE"} & set(entity_types)
    undeclared = entity_layers - declared_layers
    joined_text = "\n".join(texts)
    has_r5 = (
        "Open-Source Educational, Robotics & Preclinical Biomechanics Research Prototype ONLY" in joined_text
        and "CPO" in joined_text
        and "FDA/IRB" in joined_text
        and "medical_device_cleared=False" in joined_text
        and "clinical_action_authorized=False" in joined_text
        and "cure_claim=False" in joined_text
        and "sentience_claimed=False" in joined_text
        and "executed=False" in joined_text
        and "tokens_used=0" in joined_text
    )

    passed = (
        acadver == "AC1009"
        and len(declared_layers) >= 6
        and len(entity_types) > 20
        and not r2000_only
        and not undeclared
        and bad_nums == 0
        and has_r5
    )
    return {
        "file": p.name,
        "passed": passed,
        "acadver": acadver,
        "entity_count": len(entity_types),
        "declared_layers": sorted(declared_layers),
        "undeclared_layers": sorted(undeclared),
        "r2000_only_entities": sorted(r2000_only),
        "bad_numeric_coords": bad_nums,
        "has_r5_disclaimer": has_r5,
    }


def _strip_scad_comments_and_strings(text: str) -> str:
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            while i < n and text[i] != "\n":
                i += 1
        elif ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
        elif ch == '"':
            i += 1
            while i < n:
                if text[i] == "\\" and i + 1 < n:
                    i += 2
                elif text[i] == '"':
                    i += 1
                    break
                else:
                    i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def verify_scad_files(scad_dir: Path | str, spec: dict[str, Any]) -> dict[str, Any]:
    """Check syntax balance, include/instantiation, R5 comments & spec parity for all 7 SCADs."""
    d = Path(scad_dir)
    expected_files = ["zjc_params.scad"] + [f"{p['name']}.scad" for p in spec["parts"]]
    results: dict[str, Any] = {}
    all_ok = True

    pairs = {"{": "}", "(": ")", "[": "]"}
    closing = set(pairs.values())

    for fname in expected_files:
        p = d / fname
        if not p.exists():
            results[fname] = {"passed": False, "error": "missing"}
            all_ok = False
            continue
        raw = p.read_text(encoding="utf-8")
        if _has_home_leak_text(raw):
            results[fname] = {"passed": False, "error": "home path leak"}
            all_ok = False
            continue

        stripped = _strip_scad_comments_and_strings(raw)
        stack: list[str] = []
        balanced = True
        for ch in stripped:
            if ch in pairs:
                stack.append(pairs[ch])
            elif ch in closing:
                if not stack or stack.pop() != ch:
                    balanced = False
                    break
        if stack:
            balanced = False

        has_r5 = (
            "Open-Source Educational, Robotics & Preclinical Biomechanics Research Prototype ONLY" in raw
            and "FDA/IRB" in raw
            and "medical_device_cleared=False" in raw
            and "tokens_used=0" in raw
        )

        extra_ok = True
        if fname != "zjc_params.scad":
            part_name = fname[:-5]
            extra_ok = (
                "include <zjc_params.scad>;" in raw
                and f"module {part_name}()" in raw
                and f"{part_name}();" in raw
            )
        else:
            # Cross-check scalar constants with cad_spec.json
            scalars = {
                k: float(v)
                for k, v in re.findall(r"^([A-Z0-9_]+)\s*=\s*(-?\d+(?:\.\d+)?)\s*;", raw, re.MULTILINE)
            }
            tp = spec["tray_packing"]
            bay = spec["bayonet_standard"]
            checks = [
                ("BED_MAX_X", spec["bed_envelope_mm"][0]),
                ("BAY_COLLAR_OD", bay["collar_od_mm"]),
                ("TRAY_W", tp["tray_outer_mm"][0]),
                ("LID_SKIRT_OD", tp["lid_skirt_od_mm"]),
                ("LID_SKIRT_DROP", tp["lid_skirt_drop_mm"]),
                ("BAY1_W", tp["bays"][0]["inner_mm"][0]),
                ("BAY3_W", tp["bays"][2]["inner_mm"][0]),
                ("BAY4_W", tp["bays"][3]["inner_mm"][0]),
                ("BAY5_W", tp["bays"][4]["inner_mm"][0]),
            ]
            for key, exp in checks:
                if key not in scalars or abs(scalars[key] - exp) > 1e-6:
                    extra_ok = False

        ok = balanced and has_r5 and extra_ok
        if not ok:
            all_ok = False
        results[fname] = {"passed": ok, "balanced": balanced, "has_r5": has_r5, "spec_ok": extra_ok}

    return {"passed": all_ok, "files": results}


def _has_all_r5_text(text: str) -> bool:
    return (
        "Open-Source Educational, Robotics & Preclinical Biomechanics Research Prototype ONLY" in text
        and "CPO" in text
        and "FDA/IRB" in text
        and "medical_device_cleared=False" in text
        and "clinical_action_authorized=False" in text
        and "cure_claim=False" in text
        and "sentience_claimed=False" in text
        and "executed=False" in text
        and "tokens_used=0" in text
    )


def verify_docs_and_safety(repo_root: Path | str, spec: dict[str, Any]) -> dict[str, Any]:
    """Verify TOLERANCE_STACKUP.{json,txt}, BOM.{csv,txt}, and PRINT_GUIDE.txt."""
    root = Path(repo_root)
    stack_json = root / "cad" / "TOLERANCE_STACKUP.json"
    stack_txt = root / "cad" / "TOLERANCE_STACKUP.txt"
    bom_csv = root / "cad" / "BOM.csv"
    bom_txt = root / "cad" / "BOM.txt"
    print_guide = root / "PRINT_GUIDE.txt"

    checks: dict[str, Any] = {}
    all_ok = True
    for label, p in (
        ("TOLERANCE_STACKUP.json", stack_json),
        ("TOLERANCE_STACKUP.txt", stack_txt),
        ("BOM.csv", bom_csv),
        ("BOM.txt", bom_txt),
        ("PRINT_GUIDE.txt", print_guide),
    ):
        if not p.exists():
            checks[label] = {"passed": False, "error": "missing"}
            all_ok = False
            continue
        raw = p.read_text(encoding="utf-8")
        if _has_home_leak_text(raw):
            checks[label] = {"passed": False, "error": "home path leak"}
            all_ok = False
            continue
        if p.suffix == ".json":
            data = json.loads(raw)
            flags_ok = data.get("safety_flags") == REQUIRED_SAFETY_FLAGS
            stack_ok = all(item.get("pass") is True for item in data.get("stackups", []))
            pack_ok = all(item.get("pass") is True for item in data.get("tray_packing_checks", []))
            bench_ok = "500 mA" in data.get("electrical_bench_limit", "")
            exp_gap, _, _ = compute_min_collar_rim_gap(spec)
            gap_items = [
                item for item in data.get("tray_packing_checks", [])
                if item.get("id") == "torso_min_collar_rim_gap"
            ]
            gap_ok = (
                len(gap_items) == 1
                and abs(float(gap_items[0].get("value_mm", -1.0)) - round(exp_gap, 3)) <= 0.05
                and bool(gap_items[0].get("pass")) is (exp_gap >= float(gap_items[0].get("limit_mm", 5.0)))
            )
            ok = (
                flags_ok
                and stack_ok
                and pack_ok
                and bench_ok
                and gap_ok
                and "CPO" in data.get("clinical_oversight_notice", "")
            )
        elif p.suffix == ".csv":
            with p.open("r", encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
            ok = len(rows) >= 15 and _has_all_r5_text(raw) and "500 mA" in raw
        else:
            ok = _has_all_r5_text(raw) and ("500 mA" in raw or "500mA" in raw)
        if not ok:
            all_ok = False
        checks[label] = {"passed": ok}

    return {"passed": all_ok, "files": checks}


def verify_preview_png(png_path: Path | str) -> dict[str, Any]:
    """Verify >=2400x1600, ~300 DPI, <50 MB, and non-blank pixel variance across all quadrants."""
    p = Path(png_path)
    if not p.exists():
        return {"file": p.name, "passed": False, "error": "missing"}
    size_bytes = p.stat().st_size
    if size_bytes >= 50_000_000:
        return {"file": p.name, "passed": False, "error": ">= 50 MB"}

    with Image.open(p) as im:
        w, h = im.size
        dpi = im.info.get("dpi", (0, 0))
        arr = np.asarray(im.convert("RGB"), dtype=np.float32)

    dpi_ok = round(float(dpi[0])) == 300 and round(float(dpi[1])) == 300
    res_ok = w >= 2400 and h >= 1600
    hw, hh = w // 2, h // 2
    q_stds = [
        float(arr[:hh, :hw].std()),
        float(arr[:hh, hw:].std()),
        float(arr[hh:, :hw].std()),
        float(arr[hh:, hw:].std()),
    ]
    var_ok = all(s > 10.0 for s in q_stds)
    passed = res_ok and dpi_ok and var_ok
    return {
        "file": p.name,
        "passed": passed,
        "width": w,
        "height": h,
        "dpi": [round(float(dpi[0]), 4), round(float(dpi[1]), 4)],
        "quadrant_stds": [round(s, 2) for s in q_stds],
        "bytes": size_bytes,
    }


def verify_repo_hygiene(repo_root: Path | str) -> dict[str, Any]:
    """Verify zero stray .md files (allowing package root README.md) and zero absolute user-home path leaks inside repo_root."""
    root = Path(repo_root)
    md_files: list[str] = []
    home_leaks: list[str] = []
    for path in sorted(root.rglob("*")):
        if ".git" in path.parts or "__pycache__" in path.parts or ".pytest_cache" in path.parts:
            continue
        if path.is_file():
            rel = str(path.relative_to(root))
            if path.suffix.lower() == ".md" and rel != "README.md":
                md_files.append(rel)
            if path.suffix.lower() != ".png":
                try:
                    data = path.read_bytes()
                    if _has_home_leak_bytes(data):
                        home_leaks.append(rel)
                except OSError:
                    pass
    return {
        "passed": len(md_files) == 0 and len(home_leaks) == 0,
        "md_files": md_files,
        "home_leaks": home_leaks,
    }


def run_all_checks(repo_root: Path | str) -> dict[str, Any]:
    """Run complete M2 verification suite and return structured report."""
    root = Path(repo_root)
    spec = json.loads((root / "cad" / "cad_spec.json").read_text(encoding="utf-8"))

    stl_results = {}
    stls_ok = True
    for part in spec["parts"]:
        res = verify_stl_file(
            root / part["stl_path"],
            expected_bbox_mm=part["nominal_bbox_mm"],
            max_bed_mm=float(spec["bed_envelope_mm"][0]),
        )
        stl_results[part["name"]] = res
        if not res["passed"]:
            stls_ok = False

    dxf_ast = verify_dxf_generator_ast(root / "cad" / "dxf_generator.py")
    dxf_1 = verify_dxf_file(root / "cad" / "dxf" / "zjc_bayonet_72_3l_standard.dxf")
    dxf_2 = verify_dxf_file(root / "cad" / "dxf" / "jewelry_case_assembly_2d.dxf")
    dxfs_ok = dxf_ast["passed"] and dxf_1["passed"] and dxf_2["passed"]

    scad_res = verify_scad_files(root / "cad" / "scad", spec)
    docs_res = verify_docs_and_safety(root, spec)
    png_res = verify_preview_png(root / "cad" / "cad_preview_sheet.png")
    hygiene_res = verify_repo_hygiene(root)

    all_passed = (
        stls_ok
        and dxfs_ok
        and scad_res["passed"]
        and docs_res["passed"]
        and png_res["passed"]
        and hygiene_res["passed"]
    )
    return {
        "all_passed": all_passed,
        "stl": {"passed": stls_ok, "parts": stl_results},
        "dxf": {"passed": dxfs_ok, "ast": dxf_ast, "files": [dxf_1, dxf_2]},
        "scad": scad_res,
        "docs_safety": docs_res,
        "preview_png": png_res,
        "hygiene": hygiene_res,
    }


if __name__ == "__main__":
    repo = Path(__file__).resolve().parent.parent
    report = run_all_checks(repo)
    print(json.dumps(report, indent=2))
    sys.exit(0 if report["all_passed"] else 1)
