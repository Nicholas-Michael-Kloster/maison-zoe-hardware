"""Independent opaque-box verification oracles and harness utilities.

All module-level imports are strictly Python standard library so Tiers 1-2
run cleanly under bare /usr/bin/python3. Optional E2E tools (Playwright,
python-pptx, Pillow) are imported lazily inside helper functions after
calling ensure_e2e_site_packages().
"""

from __future__ import annotations

import ast
import contextlib
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import functools
import getpass
import http.server
import importlib
import json
import math
import os
from pathlib import Path
import re
import socketserver
import struct
import subprocess
import sys
import threading
import urllib.parse
import zipfile


PART_NAMES = (
    "telescoping_outer_strut",
    "telescoping_inner_pylon",
    "leaf_spring_foot_blade",
    "knee_hinge_upper_clevis",
    "knee_hinge_lower_yoke",
    "knee_zero_pinch_guard",
    "quick_release_coupler",
    "calf_cuff_shell",
    "thigh_cuff_shell",
)

STAGE_IDS = (
    "stage1_early_childhood",
    "stage2_lower_primary",
    "stage3_upper_primary",
    "stage4_pre_teen",
)

DXF_SHEETS = (
    "sheet01_general_assembly.dxf",
    "sheet02_telescoping_struts_coupler.dxf",
    "sheet03_knee_hinge_zero_pinch_guard.dxf",
    "sheet04_leaf_spring_blade_cuffs.dxf",
)

SCAD_FILES = (
    "orthosis_params.scad",
    *(f"{name}.scad" for name in PART_NAMES),
    "assembly.scad",
)

EXPECTED_SAFETY_FLAGS = {
    "executed": False,
    "clinical_action_authorized": False,
    "medical_device_cleared": False,
    "cure_claim": False,
    "sentience_claimed": False,
    "tokens_used": 0,
}

MAX_FILE_BYTES = 50 * 1024 * 1024

TEXT_SCAN_SUFFIXES = {
    ".txt",
    ".html",
    ".htm",
    ".js",
    ".css",
    ".dxf",
    ".scad",
    ".json",
    ".py",
    ".svg",
    ".csv",
}


def default_repo_root() -> Path:
    """Resolve repository root relative to this file."""
    return Path(__file__).resolve().parents[2]


def home_leak_patterns() -> list[str]:
    """Return user-specific path prefixes without embedding literals."""
    user = getpass.getuser()
    candidates = {
        str(Path.home()),
        "/home/" + user,
        "/media/" + user,
    }
    return sorted(p for p in candidates if len(p) > 2)


def ensure_e2e_site_packages() -> Path | None:
    """Append security-tools site-packages for E2E browser/PPTX/PIL harnesses."""
    candidate = (
        Path.home()
        / "security-tools"
        / "lib"
        / f"python{sys.version_info.major}.{sys.version_info.minor}"
        / "site-packages"
    )
    if candidate.is_dir() and str(candidate) not in sys.path:
        sys.path.append(str(candidate))
    return candidate if candidate.is_dir() else None


def clean_stdlib_env(repo_root: Path) -> dict[str, str]:
    """Build subprocess env isolated to repo_root/src with no third-party PYTHONPATH."""
    env = dict(os.environ)
    env["PYTHONPATH"] = str(repo_root / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def run_cpg_cli(
    repo_root: Path,
    args: list[str],
    timeout_s: float = 30.0,
) -> subprocess.CompletedProcess[str]:
    """Run /usr/bin/python3 -m gentle_stride.cpg_sim in a pure-stdlib subprocess."""
    src_dir = repo_root / "src"
    if not src_dir.is_dir():
        raise AssertionError(f"Missing src directory: {src_dir}")
    cmd = ["/usr/bin/python3", "-m", "gentle_stride.cpg_sim", *args]
    return subprocess.run(
        cmd,
        cwd=str(repo_root),
        env=clean_stdlib_env(repo_root),
        capture_output=True,
        text=True,
        timeout=timeout_s,
    )


def load_public_module(repo_root: Path, module_name: str):
    """Import a public gentle_stride.* module scoped to repo_root/src."""
    src_dir = (repo_root / "src").resolve()
    if not (src_dir / "gentle_stride").is_dir():
        raise AssertionError(f"Missing package directory: {src_dir / 'gentle_stride'}")
    src_str = str(src_dir)
    if sys.path[0] != src_str:
        if src_str in sys.path:
            sys.path.remove(src_str)
        sys.path.insert(0, src_str)
    existing = sys.modules.get("gentle_stride")
    if existing is not None:
        existing_file = getattr(existing, "__file__", "") or ""
        if src_str not in str(Path(existing_file).resolve()):
            for k in [name for name in sys.modules if name == "gentle_stride" or name.startswith("gentle_stride.")]:
                del sys.modules[k]
    return importlib.import_module(module_name)


# ---------------------------------------------------------------------------
# Independent Binary STL Oracle
# ---------------------------------------------------------------------------

@dataclass
class StlReport:
    format_ok: bool
    error: str | None
    byte_length: int
    header_text: str
    tri_count: int
    non_finite_count: int
    open_edges: int
    non_manifold_edges: int
    degenerate_triangles: int
    signed_volume_mm3: float
    bbox_min: tuple[float, float, float]
    bbox_max: tuple[float, float, float]

    @property
    def is_watertight(self) -> bool:
        return (
            self.format_ok
            and self.tri_count > 0
            and self.non_finite_count == 0
            and self.open_edges == 0
            and self.non_manifold_edges == 0
            and self.degenerate_triangles == 0
            and self.signed_volume_mm3 > 0.0
        )

    @property
    def dimensions_mm(self) -> tuple[float, float, float]:
        return (
            self.bbox_max[0] - self.bbox_min[0],
            self.bbox_max[1] - self.bbox_min[1],
            self.bbox_max[2] - self.bbox_min[2],
        )


def _quantize_vertex(v: tuple[float, float, float], digits: int = 5) -> tuple[float, float, float]:
    return (
        round(v[0], digits) + 0.0,
        round(v[1], digits) + 0.0,
        round(v[2], digits) + 0.0,
    )


def validate_binary_stl(path_or_bytes: Path | str | bytes) -> StlReport:
    """Independently parse and verify a binary STL file using struct only."""
    if isinstance(path_or_bytes, (Path, str)):
        p = Path(path_or_bytes)
        if not p.is_file():
            return StlReport(
                format_ok=False,
                error=f"Missing STL file: {p}",
                byte_length=0,
                header_text="",
                tri_count=0,
                non_finite_count=0,
                open_edges=0,
                non_manifold_edges=0,
                degenerate_triangles=0,
                signed_volume_mm3=0.0,
                bbox_min=(0.0, 0.0, 0.0),
                bbox_max=(0.0, 0.0, 0.0),
            )
        data = p.read_bytes()
    else:
        data = bytes(path_or_bytes)

    byte_len = len(data)
    if byte_len < 84:
        return StlReport(
            format_ok=False,
            error=f"STL too short ({byte_len} bytes < 84)",
            byte_length=byte_len,
            header_text="",
            tri_count=0,
            non_finite_count=0,
            open_edges=0,
            non_manifold_edges=0,
            degenerate_triangles=0,
            signed_volume_mm3=0.0,
            bbox_min=(0.0, 0.0, 0.0),
            bbox_max=(0.0, 0.0, 0.0),
        )

    header_text = data[:80].decode("ascii", errors="replace").rstrip("\x00 ").strip()
    tri_count = struct.unpack_from("<I", data, 80)[0]
    expected_len = 84 + 50 * tri_count
    if tri_count == 0 or byte_len != expected_len:
        return StlReport(
            format_ok=False,
            error=f"Binary STL length mismatch: got {byte_len} bytes, expected {expected_len} for {tri_count} triangles",
            byte_length=byte_len,
            header_text=header_text,
            tri_count=tri_count,
            non_finite_count=0,
            open_edges=0,
            non_manifold_edges=0,
            degenerate_triangles=0,
            signed_volume_mm3=0.0,
            bbox_min=(0.0, 0.0, 0.0),
            bbox_max=(0.0, 0.0, 0.0),
        )

    directed: dict[tuple[tuple[float, float, float], tuple[float, float, float]], int] = {}
    undirected: dict[tuple[tuple[float, float, float], tuple[float, float, float]], int] = {}
    non_finite = 0
    degenerate = 0
    signed_vol_6 = 0.0

    min_x = min_y = min_z = math.inf
    max_x = max_y = max_z = -math.inf

    for idx in range(tri_count):
        rec = struct.unpack_from("<12fH", data, 84 + idx * 50)
        floats = rec[:12]
        if not all(math.isfinite(val) for val in floats):
            non_finite += 1
            continue
        v0 = (floats[3], floats[4], floats[5])
        v1 = (floats[6], floats[7], floats[8])
        v2 = (floats[9], floats[10], floats[11])

        for vx, vy, vz in (v0, v1, v2):
            if vx < min_x:
                min_x = vx
            if vy < min_y:
                min_y = vy
            if vz < min_z:
                min_z = vz
            if vx > max_x:
                max_x = vx
            if vy > max_y:
                max_y = vy
            if vz > max_z:
                max_z = vz

        k0 = _quantize_vertex(v0)
        k1 = _quantize_vertex(v1)
        k2 = _quantize_vertex(v2)

        e1 = (v1[0] - v0[0], v1[1] - v0[1], v1[2] - v0[2])
        e2 = (v2[0] - v0[0], v2[1] - v0[1], v2[2] - v0[2])
        cx = e1[1] * e2[2] - e1[2] * e2[1]
        cy = e1[2] * e2[0] - e1[0] * e2[2]
        cz = e1[0] * e2[1] - e1[1] * e2[0]
        area = 0.5 * math.sqrt(cx * cx + cy * cy + cz * cz)
        if len({k0, k1, k2}) < 3 or area <= 1e-9:
            degenerate += 1

        for a, b in ((k0, k1), (k1, k2), (k2, k0)):
            directed[(a, b)] = directed.get((a, b), 0) + 1
            u = (a, b) if a <= b else (b, a)
            undirected[u] = undirected.get(u, 0) + 1

        c12_x = v1[1] * v2[2] - v1[2] * v2[1]
        c12_y = v1[2] * v2[0] - v1[0] * v2[2]
        c12_z = v1[0] * v2[1] - v1[1] * v2[0]
        signed_vol_6 += v0[0] * c12_x + v0[1] * c12_y + v0[2] * c12_z

    open_edges = 0
    non_manifold_edges = 0
    for (u, v), count in undirected.items():
        if count == 1:
            open_edges += 1
        elif count > 2:
            non_manifold_edges += 1
        elif count == 2:
            if directed.get((u, v), 0) != 1 or directed.get((v, u), 0) != 1:
                non_manifold_edges += 1

    if not math.isfinite(min_x):
        bbox_min = (0.0, 0.0, 0.0)
        bbox_max = (0.0, 0.0, 0.0)
    else:
        bbox_min = (min_x, min_y, min_z)
        bbox_max = (max_x, max_y, max_z)

    return StlReport(
        format_ok=True,
        error=None,
        byte_length=byte_len,
        header_text=header_text,
        tri_count=tri_count,
        non_finite_count=non_finite,
        open_edges=open_edges,
        non_manifold_edges=non_manifold_edges,
        degenerate_triangles=degenerate,
        signed_volume_mm3=signed_vol_6 / 6.0,
        bbox_min=bbox_min,
        bbox_max=bbox_max,
    )


def make_synthetic_box_stl(
    x0: float = 0.0,
    y0: float = 0.0,
    z0: float = 0.0,
    x1: float = 10.0,
    y1: float = 10.0,
    z1: float = 10.0,
    *,
    drop_last_face: bool = False,
    add_non_manifold_fin: bool = False,
    add_degenerate_tri: bool = False,
    invert_winding: bool = False,
) -> bytes:
    """Synthesize a binary STL box (valid or intentionally defective) for oracle testing."""
    v = [
        (x0, y0, z0),
        (x1, y0, z0),
        (x1, y1, z0),
        (x0, y1, z0),
        (x0, y0, z1),
        (x1, y0, z1),
        (x1, y1, z1),
        (x0, y1, z1),
    ]
    tris = [
        (v[0], v[2], v[1]), (v[0], v[3], v[2]),  # bottom (-z)
        (v[4], v[5], v[6]), (v[4], v[6], v[7]),  # top (+z)
        (v[0], v[1], v[5]), (v[0], v[5], v[4]),  # front (-y)
        (v[2], v[3], v[7]), (v[2], v[7], v[6]),  # back (+y)
        (v[0], v[4], v[7]), (v[0], v[7], v[3]),  # left (-x)
        (v[1], v[2], v[6]), (v[1], v[6], v[5]),  # right (+x)
    ]
    if drop_last_face:
        tris = tris[:-2]
    if invert_winding:
        tris = [(a, c, b) for (a, b, c) in tris]
    if add_non_manifold_fin:
        tris.append((v[0], v[1], (0.5 * (x0 + x1), y0 - 5.0, z0 - 5.0)))
    if add_degenerate_tri:
        tris.append((v[0], v[0], v[1]))

    header = b"synthetic-e2e-box".ljust(80, b" ")
    chunks = [header, struct.pack("<I", len(tris))]
    for a, b, c in tris:
        e1 = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        e2 = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
        nx = e1[1] * e2[2] - e1[2] * e2[1]
        ny = e1[2] * e2[0] - e1[0] * e2[2]
        nz = e1[0] * e2[1] - e1[1] * e2[0]
        ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
        chunks.append(
            struct.pack(
                "<12fH",
                nx / ln,
                ny / ln,
                nz / ln,
                a[0], a[1], a[2],
                b[0], b[1], b[2],
                c[0], c[1], c[2],
                0,
            )
        )
    return b"".join(chunks)


# ---------------------------------------------------------------------------
# Independent ASCII DXF Oracle
# ---------------------------------------------------------------------------

@dataclass
class DxfAnnotationBox:
    entity_type: str
    text: str
    xmin: float
    ymin: float
    xmax: float
    ymax: float


@dataclass
class DxfReport:
    format_ok: bool
    error: str | None
    has_header: bool
    has_entities: bool
    has_eof: bool
    entity_counts: dict[str, int]
    non_finite_count: int
    zero_length_lines: int
    invalid_radii: int
    bbox_min: tuple[float, float]
    bbox_max: tuple[float, float]
    text_lines: list[str]
    annotation_boxes: list[DxfAnnotationBox]
    overlaps: list[tuple[str, str, float]]
    dimension_layer_text_count: int = 0
    dimension_layer_line_count: int = 0
    border_bbox: tuple[float, float, float, float] | None = None
    out_of_border_entities: list[str] = field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n".join(self.text_lines)

    @property
    def total_geometric_entities(self) -> int:
        keys = ("LINE", "CIRCLE", "ARC", "LWPOLYLINE", "POLYLINE", "DIMENSION")
        return sum(self.entity_counts.get(k, 0) for k in keys)


def _dxf_arc_bbox(cx: float, cy: float, r: float, start_deg: float, end_deg: float) -> tuple[float, float, float, float]:
    """Compute exact 2D bounding box of a CCW DXF circular arc."""
    a0 = start_deg % 360.0
    a1 = end_deg % 360.0
    sweep = (a1 - a0) % 360.0
    if sweep == 0.0 and abs(end_deg - start_deg) >= 360.0 - 1e-6:
        return (cx - r, cy - r, cx + r, cy + r)
    angles = [a0, a1]
    for card in (0.0, 90.0, 180.0, 270.0):
        if (card - a0) % 360.0 <= sweep + 1e-9:
            angles.append(card)
    xs = [cx + r * math.cos(math.radians(a)) for a in angles]
    ys = [cy + r * math.sin(math.radians(a)) for a in angles]
    return (min(xs), min(ys), max(xs), max(ys))


def _clean_mtext(raw: str) -> str:
    txt = raw.replace("\\P", "\n").replace("\\n", "\n")
    txt = re.sub(r"\\[A-Za-z][^;]*;", "", txt)
    txt = txt.replace("{", "").replace("}", "")
    return txt.strip()


def _boxes_overlap(a: DxfAnnotationBox, b: DxfAnnotationBox, eps: float = 0.05) -> float:
    ox = min(a.xmax, b.xmax) - max(a.xmin, b.xmin)
    oy = min(a.ymax, b.ymax) - max(a.ymin, b.ymin)
    if ox > eps and oy > eps:
        return ox * oy
    return 0.0


def validate_dxf(path_or_text: Path | str) -> DxfReport:
    """Independently parse an ASCII DXF file and detect entity/overlap/EOF errors."""
    if isinstance(path_or_text, Path):
        if not path_or_text.is_file():
            return DxfReport(
                format_ok=False,
                error=f"Missing DXF file: {path_or_text}",
                has_header=False,
                has_entities=False,
                has_eof=False,
                entity_counts={},
                non_finite_count=0,
                zero_length_lines=0,
                invalid_radii=0,
                bbox_min=(0.0, 0.0),
                bbox_max=(0.0, 0.0),
                text_lines=[],
                annotation_boxes=[],
                overlaps=[],
            )
        raw = path_or_text.read_text(encoding="utf-8")
    elif isinstance(path_or_text, str) and "\n" not in path_or_text and Path(path_or_text).exists():
        raw = Path(path_or_text).read_text(encoding="utf-8")
    else:
        raw = str(path_or_text)

    lines = raw.splitlines()
    if len(lines) < 4 or len(lines) % 2 != 0:
        return DxfReport(
            format_ok=False,
            error=f"Invalid DXF pair line count: {len(lines)}",
            has_header=False,
            has_entities=False,
            has_eof=False,
            entity_counts={},
            non_finite_count=0,
            zero_length_lines=0,
            invalid_radii=0,
            bbox_min=(0.0, 0.0),
            bbox_max=(0.0, 0.0),
            text_lines=[],
            annotation_boxes=[],
            overlaps=[],
        )

    pairs: list[tuple[int, str]] = []
    for i in range(0, len(lines), 2):
        code_str = lines[i].strip()
        val_str = lines[i + 1].strip()
        try:
            code = int(code_str)
        except ValueError:
            return DxfReport(
                format_ok=False,
                error=f"Non-integer DXF group code at line {i + 1}: {code_str!r}",
                has_header=False,
                has_entities=False,
                has_eof=False,
                entity_counts={},
                non_finite_count=0,
                zero_length_lines=0,
                invalid_radii=0,
                bbox_min=(0.0, 0.0),
                bbox_max=(0.0, 0.0),
                text_lines=[],
                annotation_boxes=[],
                overlaps=[],
            )
        pairs.append((code, val_str))

    has_header = False
    has_entities = False
    has_eof = len(pairs) > 0 and pairs[-1] == (0, "EOF")
    in_section = False
    current_section: str | None = None
    unclosed_sections = 0

    entity_counts: dict[str, int] = {}
    entities: list[tuple[str, list[tuple[int, str]]]] = []
    cur_entity: tuple[str, list[tuple[int, str]]] | None = None

    idx = 0
    while idx < len(pairs):
        code, val = pairs[idx]
        if code == 0 and val == "SECTION":
            in_section = True
            unclosed_sections += 1
            if idx + 1 < len(pairs) and pairs[idx + 1][0] == 2:
                current_section = pairs[idx + 1][1]
                if current_section == "HEADER":
                    has_header = True
                elif current_section == "ENTITIES":
                    has_entities = True
                idx += 2
                continue
        elif code == 0 and val == "ENDSEC":
            if cur_entity is not None:
                entities.append(cur_entity)
                cur_entity = None
            in_section = False
            current_section = None
            unclosed_sections = max(0, unclosed_sections - 1)
        elif in_section and current_section == "ENTITIES":
            if code == 0:
                if cur_entity is not None:
                    entities.append(cur_entity)
                cur_entity = (val, [])
            elif cur_entity is not None:
                cur_entity[1].append((code, val))
        idx += 1

    if cur_entity is not None:
        entities.append(cur_entity)

    non_finite = 0
    zero_lines = 0
    invalid_radii = 0
    min_x = min_y = math.inf
    max_x = max_y = -math.inf
    text_lines: list[str] = []
    boxes: list[DxfAnnotationBox] = []
    dimension_layer_text_count = 0
    dimension_layer_line_count = 0
    # (etype, layer, xmin, ymin, xmax, ymax)
    entity_bboxes: list[tuple[str, str, float, float, float, float]] = []
    active_poly_layer: str | None = None
    active_poly_pts: list[tuple[float, float]] = []

    def _record_xy(x: float, y: float) -> bool:
        nonlocal min_x, min_y, max_x, max_y, non_finite
        if not (math.isfinite(x) and math.isfinite(y)):
            non_finite += 1
            return False
        if x < min_x:
            min_x = x
        if y < min_y:
            min_y = y
        if x > max_x:
            max_x = x
        if y > max_y:
            max_y = y
        return True

    def _parse_float(s: str) -> float:
        nonlocal non_finite
        try:
            v = float(s)
        except ValueError:
            non_finite += 1
            return math.nan
        if not math.isfinite(v):
            non_finite += 1
        return v

    def _parse_int(s: str, default: int = 0) -> int:
        v = _parse_float(s)
        if not math.isfinite(v):
            return default
        return int(v)

    for etype, props in entities:
        entity_counts[etype] = entity_counts.get(etype, 0) + 1
        by_code: dict[int, list[str]] = {}
        for c, v in props:
            by_code.setdefault(c, []).append(v)

        layer = by_code.get(8, ["0"])[0].strip()
        if layer.upper() == "DIMENSION":
            if etype in ("TEXT", "MTEXT"):
                dimension_layer_text_count += 1
            elif etype == "LINE":
                dimension_layer_line_count += 1

        # Check all standard coordinate group codes for finite values
        for c in (10, 20, 30, 11, 21, 31, 13, 23, 14, 24, 40, 41, 50, 51):
            for raw_num in by_code.get(c, []):
                _parse_float(raw_num)

        if etype == "LINE":
            x0 = _parse_float(by_code.get(10, ["0"])[0])
            y0 = _parse_float(by_code.get(20, ["0"])[0])
            x1 = _parse_float(by_code.get(11, ["0"])[0])
            y1 = _parse_float(by_code.get(21, ["0"])[0])
            ok0 = _record_xy(x0, y0)
            ok1 = _record_xy(x1, y1)
            if ok0 and ok1:
                entity_bboxes.append(("LINE", layer, min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)))
                if math.hypot(x1 - x0, y1 - y0) <= 1e-9:
                    zero_lines += 1

        elif etype == "CIRCLE":
            cx = _parse_float(by_code.get(10, ["0"])[0])
            cy = _parse_float(by_code.get(20, ["0"])[0])
            r = _parse_float(by_code.get(40, ["0"])[0])
            okc = _record_xy(cx, cy)
            if math.isfinite(r):
                if r <= 0.0:
                    invalid_radii += 1
                else:
                    _record_xy(cx - r, cy - r)
                    _record_xy(cx + r, cy + r)
                    if okc:
                        entity_bboxes.append(("CIRCLE", layer, cx - r, cy - r, cx + r, cy + r))

        elif etype == "ARC":
            cx = _parse_float(by_code.get(10, ["0"])[0])
            cy = _parse_float(by_code.get(20, ["0"])[0])
            r = _parse_float(by_code.get(40, ["0"])[0])
            a0 = _parse_float(by_code.get(50, ["0"])[0])
            a1 = _parse_float(by_code.get(51, ["360"])[0])
            okc = _record_xy(cx, cy)
            if math.isfinite(r):
                if r <= 0.0:
                    invalid_radii += 1
                else:
                    _record_xy(cx - r, cy - r)
                    _record_xy(cx + r, cy + r)
                    if okc and math.isfinite(a0) and math.isfinite(a1):
                        ax0, ay0, ax1, ay1 = _dxf_arc_bbox(cx, cy, r, a0, a1)
                        entity_bboxes.append(("ARC", layer, ax0, ay0, ax1, ay1))

        elif etype == "POLYLINE":
            active_poly_layer = layer
            active_poly_pts = []

        elif etype == "VERTEX":
            xs = by_code.get(10, [])
            ys = by_code.get(20, [])
            for xs_i, ys_i in zip(xs, ys):
                vx, vy = _parse_float(xs_i), _parse_float(ys_i)
                if _record_xy(vx, vy) and active_poly_layer is not None:
                    active_poly_pts.append((vx, vy))

        elif etype == "SEQEND":
            if active_poly_layer is not None and active_poly_pts:
                pxs = [pt[0] for pt in active_poly_pts]
                pys = [pt[1] for pt in active_poly_pts]
                entity_bboxes.append(("POLYLINE", active_poly_layer, min(pxs), min(pys), max(pxs), max(pys)))
            active_poly_layer = None
            active_poly_pts = []

        elif etype == "LWPOLYLINE":
            xs = by_code.get(10, [])
            ys = by_code.get(20, [])
            pts: list[tuple[float, float]] = []
            for xs_i, ys_i in zip(xs, ys):
                lx, ly = _parse_float(xs_i), _parse_float(ys_i)
                if _record_xy(lx, ly):
                    pts.append((lx, ly))
            if pts:
                pxs = [pt[0] for pt in pts]
                pys = [pt[1] for pt in pts]
                entity_bboxes.append(("LWPOLYLINE", layer, min(pxs), min(pys), max(pxs), max(pys)))

        elif etype == "TEXT":
            txt = "".join(by_code.get(1, [""])).strip()
            if txt:
                text_lines.append(txt)
            h = _parse_float(by_code.get(40, ["2.5"])[0])
            rot_raw = _parse_float(by_code.get(50, ["0.0"])[0])
            rot = (rot_raw % 360.0) if math.isfinite(rot_raw) else 0.0
            halign = _parse_int(by_code.get(72, ["0"])[0]) if 72 in by_code else 0
            valign = _parse_int(by_code.get(73, ["0"])[0]) if 73 in by_code else 0
            if (halign != 0 or valign != 0) and 11 in by_code and 21 in by_code:
                x = _parse_float(by_code[11][0])
                y = _parse_float(by_code[21][0])
            else:
                x = _parse_float(by_code.get(10, ["0"])[0])
                y = _parse_float(by_code.get(20, ["0"])[0])
            if _record_xy(x, y):
                if math.isfinite(h) and h > 0 and txt:
                    w = max(1, len(txt)) * 0.55 * h
                    gh = 0.85 * h
                    if 45.0 < rot < 135.0 or 225.0 < rot < 315.0:
                        w, gh = gh, w
                    if halign == 1:  # center
                        xmin, xmax = x - 0.5 * w, x + 0.5 * w
                    elif halign == 2:  # right
                        xmin, xmax = x - w, x
                    else:
                        xmin, xmax = x, x + w
                    if valign == 2:  # middle
                        ymin, ymax = y - 0.5 * gh, y + 0.5 * gh
                    elif valign == 3:  # top
                        ymin, ymax = y - gh, y
                    else:
                        ymin, ymax = y, y + gh
                    boxes.append(DxfAnnotationBox("TEXT", txt, xmin, ymin, xmax, ymax))
                    entity_bboxes.append(("TEXT", layer, x, y, x, y))
                else:
                    entity_bboxes.append(("TEXT", layer, x, y, x, y))

        elif etype == "MTEXT":
            raw_t = "".join(by_code.get(3, [])) + "".join(by_code.get(1, [""]))
            txt = _clean_mtext(raw_t)
            if txt:
                text_lines.extend(line for line in txt.splitlines() if line.strip())
            x = _parse_float(by_code.get(10, ["0"])[0])
            y = _parse_float(by_code.get(20, ["0"])[0])
            h = _parse_float(by_code.get(40, ["2.5"])[0])
            if _record_xy(x, y):
                entity_bboxes.append(("MTEXT", layer, x, y, x, y))
                if math.isfinite(h) and h > 0 and txt:
                    sublines = [ln for ln in txt.splitlines() if ln.strip()] or [txt]
                    max_chars = max(len(ln) for ln in sublines)
                    w = max(1, max_chars) * 0.55 * h
                    gh = len(sublines) * 1.15 * h
                    attach = _parse_int(by_code.get(71, ["1"])[0], 1) if 71 in by_code else 1
                    # Attachment 1..3 = top, 4..6 = middle, 7..9 = bottom
                    if attach in (1, 2, 3):
                        ymin, ymax = y - gh, y
                    elif attach in (4, 5, 6):
                        ymin, ymax = y - 0.5 * gh, y + 0.5 * gh
                    else:
                        ymin, ymax = y, y + gh
                    if attach in (2, 5, 8):
                        xmin, xmax = x - 0.5 * w, x + 0.5 * w
                    elif attach in (3, 6, 9):
                        xmin, xmax = x - w, x
                    else:
                        xmin, xmax = x, x + w
                    boxes.append(DxfAnnotationBox("MTEXT", txt, xmin, ymin, xmax, ymax))

        elif etype == "DIMENSION":
            dim_txt = "".join(by_code.get(1, [""])).strip()
            if dim_txt:
                text_lines.append(dim_txt)
            dim_pts: list[tuple[float, float]] = []
            for cx_k, cy_k in ((10, 20), (11, 21), (13, 23), (14, 24)):
                if cx_k in by_code and cy_k in by_code:
                    dx_val, dy_val = _parse_float(by_code[cx_k][0]), _parse_float(by_code[cy_k][0])
                    if _record_xy(dx_val, dy_val):
                        dim_pts.append((dx_val, dy_val))
            if dim_pts:
                dxs = [p[0] for p in dim_pts]
                dys = [p[1] for p in dim_pts]
                entity_bboxes.append(("DIMENSION", layer, min(dxs), min(dys), max(dxs), max(dys)))
            if 11 in by_code and 21 in by_code:
                lx = _parse_float(by_code[11][0])
                ly = _parse_float(by_code[21][0])
            elif 13 in by_code and 23 in by_code and 14 in by_code and 24 in by_code:
                lx = 0.5 * (_parse_float(by_code[13][0]) + _parse_float(by_code[14][0]))
                ly = 0.5 * (_parse_float(by_code[23][0]) + _parse_float(by_code[24][0]))
            else:
                lx = _parse_float(by_code.get(10, ["0"])[0])
                ly = _parse_float(by_code.get(20, ["0"])[0])
            h = _parse_float(by_code.get(40, ["2.5"])[0])
            if math.isfinite(lx) and math.isfinite(ly) and math.isfinite(h) and h > 0:
                label_len = len(dim_txt) if dim_txt and dim_txt != "<>" else 5
                w = max(4, label_len) * 0.52 * h
                gh = 0.85 * h
                boxes.append(
                    DxfAnnotationBox(
                        "DIMENSION",
                        dim_txt or "<dim>",
                        lx - 0.5 * w,
                        ly - 0.5 * gh,
                        lx + 0.5 * w,
                        ly + 0.5 * gh,
                    )
                )

    overlaps: list[tuple[str, str, float]] = []
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            area = _boxes_overlap(boxes[i], boxes[j])
            if area > 0.0:
                overlaps.append((boxes[i].text, boxes[j].text, area))

    # Extract sheet border bounding box (BORDER/FRAME layer or outer frame POLYLINE/LWPOLYLINE)
    border_bbox: tuple[float, float, float, float] | None = None
    border_layer_ents = [
        eb for eb in entity_bboxes
        if ("BORDER" in eb[1].upper() or "FRAME" in eb[1].upper())
    ]
    if border_layer_ents:
        bx0 = min(eb[2] for eb in border_layer_ents)
        by0 = min(eb[3] for eb in border_layer_ents)
        bx1 = max(eb[4] for eb in border_layer_ents)
        by1 = max(eb[5] for eb in border_layer_ents)
        if (bx1 - bx0) >= 50.0 and (by1 - by0) >= 50.0:
            border_bbox = (bx0, by0, bx1, by1)
    else:
        frame_cands = [
            eb for eb in entity_bboxes
            if eb[0] in ("POLYLINE", "LWPOLYLINE")
            and eb[1].upper() in ("TITLEBLOCK", "BORDER", "FRAME", "SHEET", "0")
            and (eb[4] - eb[2]) >= 100.0
            and (eb[5] - eb[3]) >= 100.0
        ]
        if not frame_cands:
            frame_cands = [
                eb for eb in entity_bboxes
                if eb[0] in ("POLYLINE", "LWPOLYLINE")
                and (eb[4] - eb[2]) >= 100.0
                and (eb[5] - eb[3]) >= 100.0
            ]
        if frame_cands:
            largest = max(frame_cands, key=lambda eb: (eb[4] - eb[2]) * (eb[5] - eb[3]))
            border_bbox = (largest[2], largest[3], largest[4], largest[5])

    out_of_border_entities: list[str] = []
    if border_bbox is not None:
        bx0, by0, bx1, by1 = border_bbox
        eps = 0.5
        for etype, layer, ex0, ey0, ex1, ey1 in entity_bboxes:
            if "BORDER" in layer.upper() or "FRAME" in layer.upper():
                continue
            if ex0 < bx0 - eps or ex1 > bx1 + eps or ey0 < by0 - eps or ey1 > by1 + eps:
                out_of_border_entities.append(
                    f"{etype}@{layer}({ex0:.2f},{ey0:.2f}..{ex1:.2f},{ey1:.2f})"
                )

    format_ok = (
        has_header
        and has_entities
        and has_eof
        and unclosed_sections == 0
        and non_finite == 0
    )
    if not math.isfinite(min_x):
        bbox_min = (0.0, 0.0)
        bbox_max = (0.0, 0.0)
    else:
        bbox_min = (min_x, min_y)
        bbox_max = (max_x, max_y)

    error = None
    if not has_header:
        error = "Missing HEADER section"
    elif not has_entities:
        error = "Missing ENTITIES section"
    elif not has_eof:
        error = "Missing or non-terminal EOF marker"
    elif unclosed_sections != 0:
        error = "Unclosed DXF SECTION"
    elif non_finite > 0:
        error = f"Detected {non_finite} non-finite numeric values"

    return DxfReport(
        format_ok=format_ok,
        error=error,
        has_header=has_header,
        has_entities=has_entities,
        has_eof=has_eof,
        entity_counts=entity_counts,
        non_finite_count=non_finite,
        zero_length_lines=zero_lines,
        invalid_radii=invalid_radii,
        bbox_min=bbox_min,
        bbox_max=bbox_max,
        text_lines=text_lines,
        annotation_boxes=boxes,
        overlaps=overlaps,
        dimension_layer_text_count=dimension_layer_text_count,
        dimension_layer_line_count=dimension_layer_line_count,
        border_bbox=border_bbox,
        out_of_border_entities=out_of_border_entities,
    )


def make_synthetic_dxf(
    *,
    overlapping_labels: bool = False,
    missing_eof: bool = False,
    trailing_after_eof: bool = False,
    out_of_border: bool = False,
    r12_dimension_layer: bool = False,
    un_dimensioned: bool = False,
) -> str:
    """Create a clean or intentionally defective ASCII DXF for oracle self-tests."""
    y_dim = 120.0 if overlapping_labels else 155.0
    pairs = [
        (0, "SECTION"), (2, "HEADER"), (9, "$ACADVER"), (1, "AC1009" if r12_dimension_layer else "AC1015"), (0, "ENDSEC"),
        (0, "SECTION"), (2, "ENTITIES"),
        (0, "LINE"), (8, "BORDER"), (10, "0.0"), (20, "0.0"), (11, "420.0"), (21, "0.0"),
        (0, "LINE"), (8, "BORDER"), (10, "420.0"), (20, "0.0"), (11, "420.0"), (21, "297.0"),
        (0, "LINE"), (8, "BORDER"), (10, "420.0"), (20, "297.0"), (11, "0.0"), (21, "297.0"),
        (0, "LINE"), (8, "BORDER"), (10, "0.0"), (20, "297.0"), (11, "0.0"), (21, "0.0"),
        (0, "CIRCLE"), (8, "GEOM"), (10, "100.0"), (20, "120.0"), (40, "25.0"),
    ]
    if out_of_border:
        pairs.extend([(0, "CIRCLE"), (8, "GEOM"), (10, "600.0"), (20, "100.0"), (40, "20.0")])
    if not un_dimensioned:
        if r12_dimension_layer:
            pairs.extend([
                (0, "LINE"), (8, "DIMENSION"), (10, "75.0"), (20, f"{y_dim:.1f}"), (11, "125.0"), (21, f"{y_dim:.1f}"),
                (0, "LINE"), (8, "DIMENSION"), (10, "75.0"), (20, "120.0"), (11, "75.0"), (21, f"{y_dim:.1f}"),
                (0, "LINE"), (8, "DIMENSION"), (10, "125.0"), (20, "120.0"), (11, "125.0"), (21, f"{y_dim:.1f}"),
                (0, "TEXT"), (8, "DIMENSION"), (10, "92.0"), (20, f"{y_dim + 2.0:.1f}"), (40, "4.0"), (1, "50.0 mm"),
            ])
        else:
            pairs.extend([
                (0, "DIMENSION"), (8, "DIM"), (10, "75.0"), (20, "120.0"), (11, "100.0"), (21, f"{y_dim:.1f}"),
                (13, "75.0"), (23, "120.0"), (14, "125.0"), (24, "120.0"), (40, "4.0"), (1, "50.0 mm"),
            ])
    pairs.extend([
        (0, "TEXT"), (8, "NOTES"), (10, "90.0"), (20, "118.0"), (40, "4.0"), (1, "DIAMETER REF"),
        (0, "TEXT"), (8, "TITLE"), (10, "10.0"), (20, "45.0"), (40, "3.5"),
        (1, "Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY"),
        (0, "TEXT"), (8, "TITLE"), (10, "10.0"), (20, "34.0"), (40, "3.0"),
        (1, "Oversight: licensed pediatric neurologists, orthopedic surgeons, Certified Prosthetist-Orthotists (CPO), physical therapists, FDA/IRB"),
        (0, "TEXT"), (8, "TITLE"), (10, "10.0"), (20, "22.0"), (40, "3.0"),
        (1, "executed=False clinical_action_authorized=False medical_device_cleared=False cure_claim=False sentience_claimed=False tokens_used=0"),
        (0, "ENDSEC"),
    ])
    if not missing_eof:
        pairs.append((0, "EOF"))
    if trailing_after_eof:
        pairs.append((0, "GARBAGE"))
    return "\n".join(f"{code}\n{val}" for code, val in pairs) + "\n"


# ---------------------------------------------------------------------------
# Independent SCAD Lexical Oracle
# ---------------------------------------------------------------------------

@dataclass
class ScadReport:
    balanced: bool
    balance_error: str | None
    bad_tokens: list[str]
    numeric_params: dict[str, float]
    all_numbers: list[float]
    path_leaks: list[str]


def _strip_scad_comments_and_strings(text: str) -> tuple[str, str]:
    """Return (code_without_comments, code_without_comments_or_strings)."""
    out_no_comments: list[str] = []
    out_code_only: list[str] = []
    i = 0
    n = len(text)
    in_line_comment = False
    in_block_comment = False
    in_string = False
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
                out_no_comments.append(ch)
                out_code_only.append(ch)
            i += 1
        elif in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
            else:
                if ch == "\n":
                    out_no_comments.append("\n")
                    out_code_only.append("\n")
                i += 1
        elif in_string:
            out_no_comments.append(ch)
            if ch == "\\" and i + 1 < n:
                out_no_comments.append(nxt)
                i += 2
            else:
                if ch == '"':
                    in_string = False
                i += 1
        else:
            if ch == "/" and nxt == "/":
                in_line_comment = True
                i += 2
            elif ch == "/" and nxt == "*":
                in_block_comment = True
                i += 2
            elif ch == '"':
                in_string = True
                out_no_comments.append(ch)
                i += 1
            else:
                out_no_comments.append(ch)
                out_code_only.append(ch)
                i += 1
    return "".join(out_no_comments), "".join(out_code_only)


def validate_scad(path_or_text: Path | str) -> ScadReport:
    """Validate OpenSCAD syntax delimiters, parameter values, and leaks."""
    if isinstance(path_or_text, Path):
        if not path_or_text.is_file():
            return ScadReport(
                balanced=False,
                balance_error=f"Missing SCAD file: {path_or_text}",
                bad_tokens=[],
                numeric_params={},
                all_numbers=[],
                path_leaks=[],
            )
        raw = path_or_text.read_text(encoding="utf-8")
    elif isinstance(path_or_text, str) and "\n" not in path_or_text and Path(path_or_text).exists():
        raw = Path(path_or_text).read_text(encoding="utf-8")
    else:
        raw = str(path_or_text)

    _, code_only = _strip_scad_comments_and_strings(raw)

    stack: list[str] = []
    matching = {")": "(", "}": "{", "]": "["}
    balance_error = None
    for ch in code_only:
        if ch in "({[":
            stack.append(ch)
        elif ch in ")}]":
            if not stack or stack[-1] != matching[ch]:
                balance_error = f"Unmatched closing delimiter {ch!r}"
                break
            stack.pop()
    if balance_error is None and stack:
        balance_error = f"Unclosed delimiter(s): {''.join(stack)}"

    bad_tokens = re.findall(r"\b(?:NaN|nan|undef|None|Infinity|inf)\b", code_only)
    numeric_params: dict[str, float] = {}
    for m in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*=\s*([-+]?\d+(?:\.\d+)?)\s*;", code_only):
        numeric_params[m.group(1)] = float(m.group(2))

    all_numbers = [
        float(m.group(0))
        for m in re.finditer(r"(?<![A-Za-z0-9_])[-+]?\d+(?:\.\d+)?(?![A-Za-z0-9_])", code_only)
    ]

    leaks = [pat for pat in home_leak_patterns() if pat in raw]
    return ScadReport(
        balanced=(balance_error is None),
        balance_error=balance_error,
        bad_tokens=bad_tokens,
        numeric_params=numeric_params,
        all_numbers=all_numbers,
        path_leaks=leaks,
    )


# ---------------------------------------------------------------------------
# Independent AST Stdlib-Only Oracle
# ---------------------------------------------------------------------------

@dataclass
class AstReport:
    files_checked: int
    violations: list[str]

    @property
    def is_stdlib_only(self) -> bool:
        return self.files_checked > 0 and len(self.violations) == 0


def check_ast_stdlib_source(source: str, filename: str = "<snippet>") -> list[str]:
    """Return list of non-stdlib import or dynamic-execution violations via AST inspection."""
    allowed = sys.stdlib_module_names | {"gentle_stride"}
    violations: list[str] = []
    tree = ast.parse(source, filename=filename)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                if top not in allowed:
                    violations.append(f"{filename}:{node.lineno} disallowed import '{alias.name}'")
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                top = node.module.split(".")[0]
                if top not in allowed:
                    violations.append(f"{filename}:{node.lineno} disallowed from-import '{node.module}'")
        elif isinstance(node, ast.Name) and node.id in ("__import__", "import_module"):
            violations.append(f"{filename}:{node.lineno} disallowed dynamic import reference '{node.id}'")
        elif isinstance(node, ast.Attribute) and node.attr in ("__import__", "import_module"):
            violations.append(f"{filename}:{node.lineno} disallowed dynamic import attribute '{node.attr}'")
        elif isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Name) and fn.id in ("exec", "eval"):
                violations.append(f"{filename}:{node.lineno} disallowed dynamic execution '{fn.id}'")
            elif isinstance(fn, ast.Attribute) and fn.attr in ("exec", "eval"):
                violations.append(f"{filename}:{node.lineno} disallowed dynamic execution '.{fn.attr}'")
            elif isinstance(fn, ast.Name) and fn.id == "getattr" and len(node.args) >= 2:
                arg1 = node.args[1]
                if isinstance(arg1, ast.Constant) and arg1.value in ("__import__", "import_module", "exec", "eval"):
                    violations.append(f"{filename}:{node.lineno} disallowed getattr(..., '{arg1.value}')")
    return violations


def validate_stdlib_only(src_pkg_dir: Path) -> AstReport:
    """Audit all *.py files under src_pkg_dir for strict Python stdlib-only imports."""
    if not src_pkg_dir.is_dir():
        return AstReport(files_checked=0, violations=[f"Missing directory: {src_pkg_dir}"])
    py_files = sorted(src_pkg_dir.rglob("*.py"))
    violations: list[str] = []
    for py_file in py_files:
        violations.extend(check_ast_stdlib_source(py_file.read_text(encoding="utf-8"), str(py_file)))
    return AstReport(files_checked=len(py_files), violations=violations)


# ---------------------------------------------------------------------------
# Independent R5 Regulatory, Claim & Workspace Hygiene Oracles
# ---------------------------------------------------------------------------

def check_r5_text(text: str, *, require_all_roles: bool = True, require_flags: bool = True) -> list[str]:
    """Return missing R5 notice/oversight/flag items in text."""
    lower = text.lower()
    missing: list[str] = []

    if not ("educational" in lower and "preclinical" in lower and ("research" in lower or "prototype" in lower)):
        missing.append("preclinical/educational research prototype framing")

    if require_all_roles:
        role_checks = [
            ("pediatric neurologist", "pediatric neurologist" in lower),
            ("orthopedic surgeon", "orthopedic surgeon" in lower),
            ("CPO", ("certified prosthetist-orthotist" in lower or re.search(r"\bcpo\b", lower) is not None)),
            ("physical therapist", "physical therapist" in lower),
            ("FDA/IRB", ("fda" in lower and "irb" in lower)),
        ]
        for label, ok in role_checks:
            if not ok:
                missing.append(f"oversight role: {label}")

    if require_flags:
        for flag_name, expected_val in EXPECTED_SAFETY_FLAGS.items():
            val_pat = "false" if expected_val is False else "0"
            pat = rf"""["']?{flag_name}["']?\s*[:=]\s*{val_pat}\b"""
            if re.search(pat, lower) is None:
                missing.append(f"flag {flag_name}={expected_val}")

    return missing


_FLAG_FALSE_RE = re.compile(
    r"""["']?[a-z_][a-z0-9_]*["']?\s*[:=]\s*(?:false|0)\b"""
)
_HTML_BLOCK_TAG_RE = re.compile(
    r"</?(?:div|p|li|ul|ol|tr|td|th|table|thead|tbody|h[1-6]|br|hr|section|article|header|footer|nav|main|aside|blockquote|pre|figcaption|caption)\b[^>]*>"
)
_HTML_INLINE_TAG_RE = re.compile(
    r"</?(?:b|strong|i|em|u|span|small|code|sup|sub)\b[^>]*>"
)
_CLAUSE_SPLIT_RE = re.compile(r"[\r\n:;|!?]+|(?<!\d)\.(?!\d)")
_CLAUSE_NEG_RE = re.compile(
    r"\b(?:not|never|neither|nor|without|cannot|can't|doesn't|don't|isn't|aren't|won't)\b"
    r"|\bzero\s+(?:cure|cures|clinical|fda|ce|regulatory|medical)\b"
    r"|\bnon[\s-]*(?=fda\b|ce\b|cur|clear|approv|authoriz)"
    r"|\bun(?:cleared|approved|authorized)\b"
)
_SUBCLAUSE_NO_RE = re.compile(r"\bno\b(?!-)")


def check_prohibited_clinical_claims(text: str) -> list[str]:
    """Detect positive clinical/clearance claims or flipped R5 flags."""
    hits: list[str] = []
    lower = text.lower()

    flipped_patterns = [
        r"""["']?executed["']?\s*[:=]\s*true\b""",
        r"""["']?clinical_action_authorized["']?\s*[:=]\s*true\b""",
        r"""["']?medical_device_cleared["']?\s*[:=]\s*true\b""",
        r"""["']?cure_claim["']?\s*[:=]\s*true\b""",
        r"""["']?sentience_claimed["']?\s*[:=]\s*true\b""",
        r"""["']?tokens_used["']?\s*[:=]\s*[1-9]\d*\b""",
    ]
    for pat in flipped_patterns:
        if re.search(pat, lower):
            hits.append(f"flipped flag matched /{pat}/")

    normalized = _HTML_BLOCK_TAG_RE.sub("\n", lower)
    if (
        "<!doctype" in normalized
        or "<html" in normalized
        or re.search(r"</(?:b|strong|i|em|u|span|small|code|sup|sub)>", normalized)
    ):
        normalized = _HTML_INLINE_TAG_RE.sub(" ", normalized)
    # Strip key=False / key=0 assignments as clause breaks so e.g. sentience_claimed=False
    # never acts as a prose negation for subsequent claims even on the same line.
    normalized = _FLAG_FALSE_RE.sub("\n", normalized)

    claim_patterns = [
        r"\bfda[\s-]*(?:510\(?k\)?[\s-]*)?(?:cleared|approved)\b",
        r"\bce[\s-]*marked\b",
        r"\bcur(?:e|es|ed|ing)\s+(?:for\s+|of\s+)?(?:pediatric\s+)?(?:paralysis|spinal[\s-]+cord[\s-]+injur(?:y|ies)|sci)\b",
    ]
    for clause in _CLAUSE_SPLIT_RE.split(normalized):
        if not clause.strip():
            continue
        for pat in claim_patterns:
            for m in re.finditer(pat, clause):
                prefix = clause[:m.start()]
                last_comma = prefix.rfind(",")
                sub_prefix = prefix[last_comma + 1:] if last_comma != -1 else prefix
                if _CLAUSE_NEG_RE.search(prefix) or _SUBCLAUSE_NO_RE.search(sub_prefix):
                    continue
                hits.append(f"un-negated clinical claim: {m.group(0)!r}")

    return hits


@dataclass
class HygieneReport:
    md_files: list[str] = field(default_factory=list)
    oversized_files: list[tuple[str, int]] = field(default_factory=list)
    path_leaks: list[str] = field(default_factory=list)
    scanned_files: int = 0


def _extract_pptx_text_via_zip(pptx_path: Path) -> str:
    """Pure-stdlib XML text extraction from a .pptx zip container."""
    chunks: list[str] = []
    with zipfile.ZipFile(pptx_path, "r") as zf:
        for name in sorted(zf.namelist()):
            if name.endswith(".xml"):
                xml_text = zf.read(name).decode("utf-8", errors="replace")
                chunks.append(xml_text)
    return "\n".join(chunks)


def audit_workspace_hygiene(repo_root: Path) -> HygieneReport:
    """Audit repo_root for .md files, >=50MB files, and home-path leaks."""
    report = HygieneReport()
    patterns = home_leak_patterns()

    for dirpath, dirnames, filenames in os.walk(repo_root):
        dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__")]
        for fname in filenames:
            fpath = Path(dirpath) / fname
            rel = str(fpath.relative_to(repo_root))
            report.scanned_files += 1

            if fname.lower().endswith(".md"):
                report.md_files.append(rel)

            size = fpath.stat().st_size
            if size >= MAX_FILE_BYTES:
                report.oversized_files.append((rel, size))

            if fpath.suffix.lower() in TEXT_SCAN_SUFFIXES:
                content = fpath.read_text(encoding="utf-8", errors="replace")
                for pat in patterns:
                    if pat in content:
                        report.path_leaks.append(f"{rel} contains {pat}")
                        break
            elif fpath.suffix.lower() == ".pptx":
                try:
                    xml_blob = _extract_pptx_text_via_zip(fpath)
                except zipfile.BadZipFile:
                    xml_blob = ""
                for pat in patterns:
                    if pat in xml_blob:
                        report.path_leaks.append(f"{rel} XML contains {pat}")
                        break

    return report


# ---------------------------------------------------------------------------
# Lazy Browser & Document Pipeline Harnesses (Tiers 3-4 & --self-test)
# ---------------------------------------------------------------------------

class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        return


@contextlib.contextmanager
def local_http_server(root_dir: Path):
    """Serve root_dir on ephemeral 127.0.0.1:0 (never fixed ports)."""
    handler = functools.partial(_QuietHandler, directory=str(root_dir))

    class _ReusableTCPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
        allow_reuse_address = True
        daemon_threads = True

    server = _ReusableTCPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


@contextlib.contextmanager
def chrome_page(
    *,
    viewport: tuple[int, int] = (1440, 900),
    allowed_origin: str | None = None,
):
    """Launch headless Google Chrome with SwiftShader WebGL and strict zero-CDN routing."""
    ensure_e2e_site_packages()
    from playwright.sync_api import sync_playwright

    console_errors: list[str] = []
    page_errors: list[str] = []
    blocked_requests: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path="/usr/bin/google-chrome",
            headless=True,
            args=["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader"],
        )
        context = browser.new_context(viewport={"width": viewport[0], "height": viewport[1]})
        page = context.new_page()

        def _handle_route(route):
            url = route.request.url
            parsed = urllib.parse.urlparse(url)
            is_local = (
                parsed.scheme in ("file", "data", "blob", "about")
                or (
                    parsed.scheme in ("http", "https")
                    and parsed.hostname in ("127.0.0.1", "localhost")
                    and (allowed_origin is None or url.startswith(allowed_origin))
                )
            )
            if is_local:
                route.continue_()
            else:
                blocked_requests.append(url)
                route.abort()

        page.route("**/*", _handle_route)
        page.on(
            "console",
            lambda msg: console_errors.append(msg.text) if msg.type == "error" else None,
        )
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        try:
            yield {
                "page": page,
                "console_errors": console_errors,
                "page_errors": page_errors,
                "blocked_requests": blocked_requests,
            }
        finally:
            context.close()
            browser.close()


def image_variance_stats(png_bytes_or_path: bytes | Path) -> tuple[int, int, float, int]:
    """Return (width, height, mean_channel_stddev, unique_quantized_colors) via PIL."""
    ensure_e2e_site_packages()
    import io
    from PIL import Image, ImageStat

    if isinstance(png_bytes_or_path, Path):
        img = Image.open(png_bytes_or_path).convert("RGB")
    else:
        img = Image.open(io.BytesIO(png_bytes_or_path)).convert("RGB")
    stat = ImageStat.Stat(img)
    mean_std = sum(stat.stddev) / len(stat.stddev)
    thumb = img.resize((96, 96))
    quantized = {
        (r >> 4, g >> 4, b >> 4)
        for (r, g, b) in thumb.getdata()
    }
    return img.width, img.height, mean_std, len(quantized)


def convert_pptx_to_pngs(pptx_path: Path, out_dir: Path) -> tuple[Path, list[Path]]:
    """Convert a .pptx file to PDF via LibreOffice and PNG slides via pdftoppm."""
    lo_profile = out_dir / "lo_profile"
    lo_profile.mkdir(parents=True, exist_ok=True)
    cmd_lo = [
        "/usr/bin/libreoffice",
        "--headless",
        "--norestore",
        f"-env:UserInstallation={lo_profile.as_uri()}",
        "--convert-to",
        "pdf",
        "--outdir",
        str(out_dir),
        str(pptx_path),
    ]
    proc_lo = subprocess.run(cmd_lo, capture_output=True, text=True, timeout=120)
    if proc_lo.returncode != 0:
        raise AssertionError(f"LibreOffice failed ({proc_lo.returncode}): {proc_lo.stderr}\n{proc_lo.stdout}")

    pdf_path = out_dir / f"{pptx_path.stem}.pdf"
    if not pdf_path.is_file() or pdf_path.stat().st_size == 0:
        raise AssertionError(f"LibreOffice did not create non-empty PDF: {pdf_path}")

    prefix = out_dir / "slide"
    cmd_ppm = ["/usr/bin/pdftoppm", "-png", "-r", "150", str(pdf_path), str(prefix)]
    proc_ppm = subprocess.run(cmd_ppm, capture_output=True, text=True, timeout=120)
    if proc_ppm.returncode != 0:
        raise AssertionError(f"pdftoppm failed ({proc_ppm.returncode}): {proc_ppm.stderr}")

    pngs = sorted(out_dir.glob("slide-*.png"))
    if not pngs:
        raise AssertionError(f"pdftoppm produced zero slide PNGs in {out_dir}")
    return pdf_path, pngs


def load_stage_spec_fields(stage_obj) -> dict:
    """Normalize a GrowthStageSpec dataclass or dict into a dict."""
    if isinstance(stage_obj, dict):
        return dict(stage_obj)
    return {
        name: getattr(stage_obj, name)
        for name in dir(stage_obj)
        if not name.startswith("_") and not callable(getattr(stage_obj, name))
    }


def extract_mesh_report_fields(rep) -> dict:
    """Normalize a MeshReport object or dict from gentle_stride.cad_kernel."""
    if isinstance(rep, dict):
        return dict(rep)
    return {
        name: getattr(rep, name)
        for name in dir(rep)
        if not name.startswith("_") and not callable(getattr(rep, name))
    }


def pick_field(mapping: dict, candidates: tuple[str, ...], *, context: str = "object"):
    """Return the first present key from candidates in mapping, searching one level of sub-dicts."""
    for key in candidates:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    for sub in mapping.values():
        if isinstance(sub, dict):
            for key in candidates:
                if key in sub and sub[key] is not None:
                    return sub[key]
    raise KeyError(f"None of {candidates} found in {context}: keys={sorted(mapping.keys())}")


# ---------------------------------------------------------------------------
# Semantic Playwright UI Locators & Helpers (Zero Hardcoded IDs)
# ---------------------------------------------------------------------------

def assert_zero_browser_errors(ctx: dict, context_label: str) -> None:
    """Fail if Chrome emitted console errors, uncaught pageerrors, or external requests."""
    if ctx["blocked_requests"]:
        raise AssertionError(f"{context_label}: blocked external CDN/network requests: {ctx['blocked_requests']}")
    if ctx["console_errors"]:
        raise AssertionError(f"{context_label}: console errors: {ctx['console_errors']}")
    if ctx["page_errors"]:
        raise AssertionError(f"{context_label}: page errors: {ctx['page_errors']}")


def canvas_pixel_stats(page) -> tuple[float, float, int, int]:
    """Capture first visible <canvas> screenshot and return (width, height, stddev, unique_colors)."""
    canvas = page.locator("canvas").first
    box = canvas.bounding_box()
    if not box or box["width"] <= 0 or box["height"] <= 0:
        raise AssertionError(f"Canvas missing or zero-sized: {box}")
    png_bytes = canvas.screenshot()
    _, _, mean_std, unique = image_variance_stats(png_bytes)
    return box["width"], box["height"], mean_std, unique


def find_stage_select(page):
    """Locate the <select> control offering pediatric growth stages."""
    selects = page.locator("select")
    count = selects.count()
    for i in range(count):
        sel = selects.nth(i)
        opt_text = " ".join(sel.locator("option").all_inner_texts()).lower()
        opt_vals = " ".join(
            (sel.locator("option").nth(j).get_attribute("value") or "")
            for j in range(sel.locator("option").count())
        ).lower()
        if "stage1" in opt_vals or "early" in opt_text or "stage 1" in opt_text:
            return sel
    return None


def select_stage_in_ui(page, stage_id: str) -> None:
    """Select stage_id via <select> or stage button without assuming element IDs."""
    sel = find_stage_select(page)
    if sel is not None:
        options = sel.locator("option")
        for j in range(options.count()):
            val = options.nth(j).get_attribute("value") or ""
            txt = (options.nth(j).inner_text() or "").lower()
            short_num = stage_id.split("_")[0].replace("stage", "")
            if val == stage_id or stage_id in val or f"stage {short_num}" in txt or f"stage{short_num}" in txt:
                sel.select_option(value=val)
                return
    short_num = stage_id.split("_")[0].replace("stage", "")
    btn = page.locator("button").filter(has_text=re.compile(rf"stage\s*{short_num}", re.I))
    if btn.count() > 0:
        btn.first.click()
        return
    raise AssertionError(f"Could not locate stage selector control for {stage_id}")


def find_range_input_by_keywords(page, keywords: tuple[str, ...]):
    """Find an <input type='range'> whose isolated label metadata matches keywords."""
    ranges = page.locator("input[type='range']")
    for i in range(ranges.count()):
        el = ranges.nth(i)
        meta = get_control_label_meta(el)
        if any(kw in meta for kw in keywords):
            return el
    return None


def _extract_pptx_shape_text(shape) -> list[str]:
    chunks: list[str] = []
    if getattr(shape, "has_text_frame", False):
        chunks.append(shape.text_frame.text)
    if getattr(shape, "has_table", False):
        for row in shape.table.rows:
            for cell in row.cells:
                chunks.append(cell.text)
    if hasattr(shape, "shapes"):
        for sub in shape.shapes:
            chunks.extend(_extract_pptx_shape_text(sub))
    return chunks


def extract_pptx_slide_chunks(slide) -> list[str]:
    """Extract independent text chunks from a PPTX slide (shapes, table cells, groups, notes)."""
    chunks: list[str] = []
    for shape in slide.shapes:
        chunks.extend(_extract_pptx_shape_text(shape))
    if getattr(slide, "has_notes_slide", False):
        notes_tf = getattr(slide.notes_slide, "notes_text_frame", None)
        if notes_tf is not None and notes_tf.text:
            chunks.append(notes_tf.text)
    return chunks


def extract_pptx_slide_text(slide) -> str:
    """Extract text from a PPTX slide across text frames, tables, groups, and speaker notes."""
    return "\n".join(extract_pptx_slide_chunks(slide))


def _canonical_decimal_str(d: Decimal) -> str:
    s = format(d, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def set_range_slider(
    slider,
    target_value: float | str | None = None,
    *,
    fraction: float | None = None,
) -> str:
    """Snap target_value or fraction to an <input type='range'> min/max/step and apply it."""
    attrs = slider.evaluate(
        "(el) => ({min: el.min ?? '', max: el.max ?? '', step: el.step ?? '', value: el.value ?? ''})"
    )
    try:
        d_min = Decimal(str(attrs["min"]).strip()) if str(attrs["min"]).strip() else Decimal("0")
    except InvalidOperation:
        d_min = Decimal("0")
    try:
        d_max = Decimal(str(attrs["max"]).strip()) if str(attrs["max"]).strip() else Decimal("100")
    except InvalidOperation:
        d_max = Decimal("100")
    if d_max < d_min:
        d_min, d_max = d_max, d_min

    if fraction is not None:
        frac = max(0.0, min(1.0, float(fraction)))
        raw_target = d_min + (d_max - d_min) * Decimal(str(frac))
    elif target_value is not None:
        raw_target = Decimal(str(target_value))
    else:
        raise ValueError("set_range_slider requires target_value or fraction")

    if raw_target < d_min:
        raw_target = d_min
    elif raw_target > d_max:
        raw_target = d_max

    raw_step = str(attrs["step"]).strip().lower()
    if not raw_step:
        d_step: Decimal | None = Decimal("1")
    elif raw_step == "any":
        d_step = None
    else:
        try:
            parsed_step = Decimal(raw_step)
            d_step = parsed_step if parsed_step > 0 else Decimal("1")
        except InvalidOperation:
            d_step = Decimal("1")

    if d_step is None:
        snapped = raw_target
    else:
        steps = ((raw_target - d_min) / d_step).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        snapped = d_min + steps * d_step
        if snapped > d_max:
            snapped = d_min + (steps - Decimal("1")) * d_step
        if snapped < d_min:
            snapped = d_min

    canonical = _canonical_decimal_str(snapped)
    slider.fill(canonical)
    slider.dispatch_event("input")
    slider.dispatch_event("change")
    return canonical


def get_control_label_meta(el) -> str:
    """Return lowercased control-specific label metadata without sibling bleed."""
    return el.evaluate(
        """(node) => {
            const explicitLabels = [];
            const ariaLabel = (node.getAttribute('aria-label') || '').trim();
            if (ariaLabel) explicitLabels.push(ariaLabel);

            const labelledBy = (node.getAttribute('aria-labelledby') || '').trim();
            if (labelledBy) {
                for (const refId of labelledBy.split(/\\s+/)) {
                    const refEl = document.getElementById(refId);
                    const refTxt = refEl ? (refEl.innerText || '').trim() : '';
                    if (refTxt) explicitLabels.push(refTxt);
                }
            }

            const title = (node.title || '').trim();
            if (title) explicitLabels.push(title);

            if (node.id) {
                const escId = (typeof CSS !== 'undefined' && CSS.escape)
                    ? CSS.escape(node.id)
                    : node.id.replace(/"/g, '\\\\"');
                document.querySelectorAll(`label[for="${escId}"]`).forEach((lbl) => {
                    const txt = (lbl.innerText || '').trim();
                    if (txt) explicitLabels.push(txt);
                });
            }

            const parentLabel = node.closest('label');
            if (parentLabel) {
                const txt = (parentLabel.innerText || '').trim();
                if (txt) explicitLabels.push(txt);
            }

            const parts = [node.id || '', node.name || '', ...explicitLabels];
            if (explicitLabels.length === 0 && node.parentElement) {
                const ctrlCount = node.parentElement.querySelectorAll(
                    'input,select,textarea,button'
                ).length;
                if (ctrlCount <= 1) {
                    parts.push(node.parentElement.innerText || '');
                }
            }
            return parts.join(' ').replace(/\\s+/g, ' ').trim().toLowerCase();
        }"""
    )


def find_checkbox_by_keywords(page, keywords: tuple[str, ...]):
    """Find a checkbox/button toggle matching keywords."""
    inputs = page.locator("input[type='checkbox']")
    for i in range(inputs.count()):
        el = inputs.nth(i)
        meta = get_control_label_meta(el)
        if any(kw in meta for kw in keywords):
            return el
    btns = page.locator("button")
    for i in range(btns.count()):
        b = btns.nth(i)
        txt = (
            (b.inner_text() or "")
            + " "
            + (b.get_attribute("aria-label") or "")
            + " "
            + (b.get_attribute("title") or "")
        ).lower()
        if any(kw in txt for kw in keywords):
            return b
    return None

