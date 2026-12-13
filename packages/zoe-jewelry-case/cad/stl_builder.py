"""Watertight indexed 2-manifold binary .STL generator for zoe-jewelry-case M2.

Generates all 6 printable parts directly from cad/cad_spec.json using Python + NumPy:
1. jewelry_case_tray.stl (216 x 216 x 108 mm)
2. jewelry_case_lid.stl (216 x 216 x 32 mm)
3. torso_docking_hub.stl (104 x 100 x 164 mm)
4. cognitive_brain_puck.stl (74 x 74 x 44 mm)
5. sensory_head_dome.stl (74 x 74 x 64 mm)
6. limb_spine_coupler_ring.stl (72 x 72 x 24 mm)

Framing: Open-Source Educational, Robotics & Preclinical Biomechanics Research Prototype ONLY.
"""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path
from typing import Any

import numpy as np


STL_HEADER_TEXT = (
    b"ZJC-72 RESEARCH PROTOTYPE NON-CLINICAL STL - NOT A MEDICAL DEVICE"
)


class IndexedMesh:
    """Indexed triangle mesh builder with float32 quantization and manifold checks."""

    def __init__(self) -> None:
        self._verts: list[tuple[float, float, float]] = []
        self._vmap: dict[tuple[float, float, float], int] = {}
        self._tris: list[tuple[int, int, int]] = []

    def add_vertex(self, x: float, y: float, z: float) -> int:
        pt = (
            float(np.float32(round(float(x), 5))),
            float(np.float32(round(float(y), 5))),
            float(np.float32(round(float(z), 5))),
        )
        idx = self._vmap.get(pt)
        if idx is None:
            idx = len(self._verts)
            self._verts.append(pt)
            self._vmap[pt] = idx
        return idx

    def add_tri(self, a: int, b: int, c: int) -> None:
        if a != b and b != c and c != a:
            self._tris.append((a, b, c))

    def add_quad(self, a: int, b: int, c: int, d: int) -> None:
        self.add_tri(a, b, c)
        self.add_tri(a, c, d)

    def to_arrays(self) -> tuple[np.ndarray, np.ndarray]:
        verts = np.asarray(self._verts, dtype=np.float32)
        tris = np.asarray(self._tris, dtype=np.int64)
        return verts, tris


def write_binary_stl(
    verts_f32: np.ndarray,
    tris: np.ndarray,
    out_path: Path,
) -> dict[str, Any]:
    """Quantize, validate topology, compute normals, and write binary STL."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    verts = np.asarray(verts_f32, dtype=np.float32)

    # Deduplicate exact float32 vertices
    raw_view = np.ascontiguousarray(verts).view(np.dtype((np.void, 12))).ravel()
    _, unique_idx, inv_idx = np.unique(
        raw_view, return_index=True, return_inverse=True
    )
    verts = np.ascontiguousarray(verts[unique_idx], dtype=np.float32)
    tris = inv_idx[np.asarray(tris, dtype=np.int64)]

    # Drop any collapsed triangles if any occurred under float32 quantization
    valid_idx = (
        (tris[:, 0] != tris[:, 1])
        & (tris[:, 1] != tris[:, 2])
        & (tris[:, 2] != tris[:, 0])
    )
    tris = tris[valid_idx]

    v0 = verts[tris[:, 0]].astype(np.float64)
    v1 = verts[tris[:, 1]].astype(np.float64)
    v2 = verts[tris[:, 2]].astype(np.float64)
    cross = np.cross(v1 - v0, v2 - v0)
    norms = np.linalg.norm(cross, axis=1)
    areas = 0.5 * norms
    min_area = float(areas.min()) if len(areas) else 0.0
    if min_area <= 1e-8:
        raise ValueError(
            f"{out_path.name}: degenerate triangle detected (min_area={min_area})"
        )

    signed_volume = float(np.sum(np.einsum("ij,ij->i", v0, cross)) / 6.0)
    if signed_volume <= 0.0:
        raise ValueError(
            f"{out_path.name}: non-positive signed volume ({signed_volume})"
        )

    # Half-edge & undirected edge manifold check
    he0 = np.stack([tris[:, 0], tris[:, 1]], axis=1)
    he1 = np.stack([tris[:, 1], tris[:, 2]], axis=1)
    he2 = np.stack([tris[:, 2], tris[:, 0]], axis=1)
    half_edges = np.concatenate([he0, he1, he2], axis=0)
    u_min = np.minimum(half_edges[:, 0], half_edges[:, 1])
    u_max = np.maximum(half_edges[:, 0], half_edges[:, 1])
    undir = np.stack([u_min, u_max], axis=1)
    _, counts = np.unique(undir, axis=0, return_counts=True)
    if not np.all(counts == 2):
        bad = int(np.sum(counts != 2))
        raise ValueError(f"{out_path.name}: {bad} non-manifold/open undirected edges")

    # Oriented half-edge check: every (u, v) must pair with exactly one (v, u)
    fwd = half_edges[half_edges[:, 0] < half_edges[:, 1]]
    rev = half_edges[half_edges[:, 0] > half_edges[:, 1]][:, ::-1]
    if len(fwd) != len(rev):
        raise ValueError(f"{out_path.name}: orientation mismatch ({len(fwd)} vs {len(rev)})")
    fwd_s = fwd[np.lexsort((fwd[:, 1], fwd[:, 0]))]
    rev_s = rev[np.lexsort((rev[:, 1], rev[:, 0]))]
    if not np.array_equal(fwd_s, rev_s):
        raise ValueError(f"{out_path.name}: inconsistent triangle winding detected")

    unit_normals = (cross / norms[:, None]).astype(np.float32)

    tri_count = len(tris)
    header = STL_HEADER_TEXT[:80].ljust(80, b" ")
    assert not header.lower().startswith(b"solid ")

    stl_dtype = np.dtype(
        [
            ("normal", "<f4", (3,)),
            ("v0", "<f4", (3,)),
            ("v1", "<f4", (3,)),
            ("v2", "<f4", (3,)),
            ("attr", "<u2"),
        ]
    )
    buf = np.zeros(tri_count, dtype=stl_dtype)
    buf["normal"] = unit_normals
    buf["v0"] = verts[tris[:, 0]]
    buf["v1"] = verts[tris[:, 1]]
    buf["v2"] = verts[tris[:, 2]]
    buf["attr"] = 0

    with out_path.open("wb") as fh:
        fh.write(header)
        fh.write(struct.pack("<I", tri_count))
        fh.write(buf.tobytes())

    bmin = verts.min(axis=0)
    bmax = verts.max(axis=0)
    bbox = (bmax - bmin).tolist()
    return {
        "file": str(out_path.name),
        "triangles": int(tri_count),
        "vertices": int(len(verts)),
        "bytes": int(out_path.stat().st_size),
        "bbox_min_mm": [round(float(x), 3) for x in bmin],
        "bbox_max_mm": [round(float(x), 3) for x in bmax],
        "bbox_mm": [round(float(x), 3) for x in bbox],
        "signed_volume_mm3": round(signed_volume, 2),
        "min_tri_area_mm2": round(min_area, 6),
    }


# ---------------------------------------------------------------------------
# Family A: Conformal Non-Uniform Cartesian Grid (Tray & Lid)
# ---------------------------------------------------------------------------


def _build_cartesian_voxel_mesh(
    xs: list[float],
    ys: list[float],
    zs: list[float],
    solid_fn: Any,
) -> IndexedMesh:
    """Emit outward-CCW boundary mesh from non-uniform grid with pinch guards."""
    xs = sorted(set(round(float(v), 4) for v in xs))
    ys = sorted(set(round(float(v), 4) for v in ys))
    zs = sorted(set(round(float(v), 4) for v in zs))

    nx, ny, nz = len(xs) - 1, len(ys) - 1, len(zs) - 1
    for arr, name in ((xs, "xs"), (ys, "ys"), (zs, "zs")):
        diffs = np.diff(arr)
        if np.any(diffs < 0.2):
            raise ValueError(f"Grid {name} has step < 0.2 mm: {diffs.min()}")

    mx = np.array([(xs[i] + xs[i + 1]) * 0.5 for i in range(nx)])
    my = np.array([(ys[j] + ys[j + 1]) * 0.5 for j in range(ny)])
    mz = np.array([(zs[k] + zs[k + 1]) * 0.5 for k in range(nz)])
    gx, gy, gz = np.meshgrid(mx, my, mz, indexing="ij")
    solid = np.asarray(solid_fn(gx, gy, gz), dtype=bool)

    # Pad with 1 False voxel around all 6 sides for uniform boundary checks
    pad = np.zeros((nx + 2, ny + 2, nz + 2), dtype=bool)
    pad[1:-1, 1:-1, 1:-1] = solid

    # Check 2x2 edge pinches in XY, XZ, YZ planes
    def _has_2x2_pinch(a: np.ndarray, b: np.ndarray, c: np.ndarray, d: np.ndarray) -> bool:
        return bool(np.any((a == d) & (b == c) & (a != b)))

    if _has_2x2_pinch(
        pad[:-1, :-1, :], pad[1:, :-1, :], pad[:-1, 1:, :], pad[1:, 1:, :]
    ):
        raise ValueError("XY 2x2 edge pinch detected in Cartesian grid")
    if _has_2x2_pinch(
        pad[:-1, :, :-1], pad[1:, :, :-1], pad[:-1, :, 1:], pad[1:, :, 1:]
    ):
        raise ValueError("XZ 2x2 edge pinch detected in Cartesian grid")
    if _has_2x2_pinch(
        pad[:, :-1, :-1], pad[:, 1:, :-1], pad[:, :-1, 1:], pad[:, 1:, 1:]
    ):
        raise ValueError("YZ 2x2 edge pinch detected in Cartesian grid")

    # Check 2x2x2 diagonal vertex-only pinches (2 opposite corners solid, 6 empty)
    c000 = pad[:-1, :-1, :-1]
    c100 = pad[1:, :-1, :-1]
    c010 = pad[:-1, 1:, :-1]
    c110 = pad[1:, 1:, :-1]
    c001 = pad[:-1, :-1, 1:]
    c101 = pad[1:, :-1, 1:]
    c011 = pad[:-1, 1:, 1:]
    c111 = pad[1:, 1:, 1:]
    diag_pairs = (
        (c000 & c111 & ~c100 & ~c010 & ~c110 & ~c001 & ~c101 & ~c011)
        | (c100 & c011 & ~c000 & ~c010 & ~c110 & ~c001 & ~c101 & ~c111)
        | (c010 & c101 & ~c000 & ~c100 & ~c110 & ~c001 & ~c011 & ~c111)
        | (c110 & c001 & ~c000 & ~c100 & ~c010 & ~c101 & ~c011 & ~c111)
    )
    if np.any(diag_pairs):
        raise ValueError("2x2x2 vertex-only diagonal pinch detected")

    mesh = IndexedMesh()

    def vid(i: int, j: int, k: int) -> int:
        return mesh.add_vertex(xs[i], ys[j], zs[k])

    # X-faces (between i-1 and i in pad; solid voxel at i,j,k -> pad[i+1,j+1,k+1])
    for i in range(nx + 1):
        for j in range(ny):
            for k in range(nz):
                s_neg = pad[i, j + 1, k + 1]
                s_pos = pad[i + 1, j + 1, k + 1]
                if s_neg and not s_pos:
                    # +X normal
                    mesh.add_quad(
                        vid(i, j, k),
                        vid(i, j + 1, k),
                        vid(i, j + 1, k + 1),
                        vid(i, j, k + 1),
                    )
                elif s_pos and not s_neg:
                    # -X normal
                    mesh.add_quad(
                        vid(i, j, k),
                        vid(i, j, k + 1),
                        vid(i, j + 1, k + 1),
                        vid(i, j + 1, k),
                    )

    # Y-faces
    for j in range(ny + 1):
        for i in range(nx):
            for k in range(nz):
                s_neg = pad[i + 1, j, k + 1]
                s_pos = pad[i + 1, j + 1, k + 1]
                if s_neg and not s_pos:
                    # +Y normal
                    mesh.add_quad(
                        vid(i, j, k),
                        vid(i, j, k + 1),
                        vid(i + 1, j, k + 1),
                        vid(i + 1, j, k),
                    )
                elif s_pos and not s_neg:
                    # -Y normal
                    mesh.add_quad(
                        vid(i, j, k),
                        vid(i + 1, j, k),
                        vid(i + 1, j, k + 1),
                        vid(i, j, k + 1),
                    )

    # Z-faces
    for k in range(nz + 1):
        for i in range(nx):
            for j in range(ny):
                s_neg = pad[i + 1, j + 1, k]
                s_pos = pad[i + 1, j + 1, k + 1]
                if s_neg and not s_pos:
                    # +Z normal
                    mesh.add_quad(
                        vid(i, j, k),
                        vid(i + 1, j, k),
                        vid(i + 1, j + 1, k),
                        vid(i, j + 1, k),
                    )
                elif s_pos and not s_neg:
                    # -Z normal
                    mesh.add_quad(
                        vid(i, j, k),
                        vid(i, j + 1, k),
                        vid(i + 1, j + 1, k),
                        vid(i + 1, j, k),
                    )

    return mesh


def build_jewelry_case_tray(spec: dict[str, Any]) -> IndexedMesh:
    """216x216x108 mm 5-bay heirloom organizer tray with flush rear M3 hinge clevises."""
    tp = spec["tray_packing"]
    W, D, H = tp["tray_outer_mm"]
    wall = tp["wall_outer_mm"]
    floor = tp["floor_mm"]
    div = tp["divider_mm"]
    div_top = tp["divider_top_z_mm"]

    # Bay boundaries from reconciled spec
    b1_x1 = tp["bays"][0]["x_range_mm"][1]  # 168.4
    b2_x0 = tp["bays"][1]["x_range_mm"][0]  # 170.8
    r1_y1 = tp["bays"][0]["y_range_mm"][1]  # 108.4
    r2_y0 = tp["bays"][2]["y_range_mm"][0]  # 110.8
    b3_x1 = tp["bays"][2]["x_range_mm"][1]  # 78.5
    b4_x0 = tp["bays"][3]["x_range_mm"][0]  # 80.9
    b4_x1 = tp["bays"][3]["x_range_mm"][1]  # 126.9
    b5_x0 = tp["bays"][4]["x_range_mm"][0]  # 129.3

    xs = [
        0.0, wall,
        40.0, 44.0, 52.0, 56.0,
        b3_x1, b4_x0,
        96.0, 120.0,
        b4_x1, b5_x0,
        160.0, 164.0, b1_x1, b2_x0, 172.0, 176.0,
        W - wall, W,
    ]
    ys = [
        0.0, 1.5, wall,
        r1_y1, r2_y0,
        210.0, 211.3, 212.0, D - wall, 214.7, D,
    ]
    zs = [
        0.0, floor,
        96.0, 99.0, div_top, 102.3, 105.7, H,
    ]

    def solid_fn(x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
        in_outer = (x >= 0.0) & (x <= W) & (y >= 0.0) & (y <= D) & (z >= 0.0) & (z <= H)
        in_cavity = (x >= wall) & (x <= W - wall) & (y >= wall) & (y <= D - wall) & (z >= floor)
        s = in_outer & ~in_cavity

        # Internal dividers (stop at div_top=100.0 so lid skirt at 104.5..108 clears)
        z_div = (z >= floor) & (z <= div_top)
        div_row = z_div & (x >= wall) & (x <= W - wall) & (y >= r1_y1) & (y <= r2_y0)
        div_lower = z_div & (x >= b1_x1) & (x <= b2_x0) & (y >= wall) & (y <= r1_y1)
        div_upper_1 = z_div & (x >= b3_x1) & (x <= b4_x0) & (y >= r2_y0) & (y <= D - wall)
        div_upper_2 = z_div & (x >= b4_x1) & (x <= b5_x0) & (y >= r2_y0) & (y <= D - wall)
        s = s | div_row | div_lower | div_upper_1 | div_upper_2

        # Rear hinge reinforcement blocks (Y in [210.0, 216.0], Z in [96.0, 108.0])
        h_left_block = (x >= 40.0) & (x <= 56.0) & (y >= 210.0) & (y <= D) & (z >= 96.0) & (z <= H)
        h_right_block = (x >= 160.0) & (x <= 176.0) & (y >= 210.0) & (y <= D) & (z >= 96.0) & (z <= H)
        s = s | h_left_block | h_right_block

        # Carve central tongue slots & M3 bores (3.4x3.4 mm centered at Y=213.0, Z=104.0)
        slot_l = (x >= 44.0) & (x <= 52.0) & (y >= 210.0) & (y <= D) & (z >= 99.0) & (z <= H)
        slot_r = (x >= 164.0) & (x <= 172.0) & (y >= 210.0) & (y <= D) & (z >= 99.0) & (z <= H)
        bore_l = (x >= 40.0) & (x <= 56.0) & (y >= 211.3) & (y <= 214.7) & (z >= 102.3) & (z <= 105.7)
        bore_r = (x >= 160.0) & (x <= 176.0) & (y >= 211.3) & (y <= 214.7) & (z >= 102.3) & (z <= 105.7)
        s = s & ~(slot_l | slot_r | bore_l | bore_r)

        # Front thumb-clasp recess on outer front wall
        front_recess = (x >= 96.0) & (x <= 120.0) & (y >= 0.0) & (y <= 1.5) & (z >= div_top) & (z <= H)
        s = s & ~front_recess
        return s

    return _build_cartesian_voxel_mesh(xs, ys, zs, solid_fn)


def build_jewelry_case_lid(spec: dict[str, Any]) -> IndexedMesh:
    """216x216x32 mm hinged lid with 3.5 mm locating skirt (0.35 mm clearance) & rear hinge tongues."""
    tp = spec["tray_packing"]
    W, D, H = tp["lid_outer_mm"]  # 216, 216, 32
    wall = tp["wall_outer_mm"]  # 3.0
    skirt_od = tp["lid_skirt_od_mm"]  # 209.3
    skirt_wall = tp["lid_skirt_wall_mm"]  # 2.4
    skirt_drop = tp["lid_skirt_drop_mm"]  # 3.5

    # Lid coordinates:
    # Z = 8.0 is resting flange bottom (meets Z_tray = 108.0).
    # Z = 4.5..8.0 is 3.5 mm locating skirt (meets Z_tray = 104.5..108.0).
    # Z = 0.0..8.0 at rear hinge tongues (bore center at Z = 4.0 -> Z_tray = 104.0).
    # Z = 8.0..32.0 is main hollow lid crown (24.0 mm high, 3.0 mm top wall -> 21.0 mm interior headroom).
    z_flange = 8.0
    z_skirt_bot = z_flange - skirt_drop  # 4.5
    z_top_in = H - wall  # 29.0
    sk_min = (W - skirt_od) * 0.5  # 3.35
    sk_max = W - sk_min  # 212.65
    sk_in_min = sk_min + skirt_wall  # 5.75
    sk_in_max = sk_max - skirt_wall  # 210.25

    xs = [
        0.0, wall, sk_min, sk_in_min,
        39.0, 44.3, 51.7, 57.0,
        96.5, 119.5,
        159.0, 164.3, 171.7, 177.0,
        sk_in_max, sk_max, W - wall, W,
    ]
    ys = [
        0.0, 1.2, wall, sk_min, sk_in_min,
        209.0, sk_in_max, 211.3, sk_max, D - wall, 214.7, 215.5, D,
    ]
    zs = [
        0.0, 2.3, z_skirt_bot, 5.7, z_flange, 10.4, z_top_in, H,
    ]

    def solid_fn(x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
        # Upper lid dome shell (Z in [8.0, 32.0])
        upper_outer = (x >= 0.0) & (x <= W) & (y >= 0.0) & (y <= D) & (z >= z_flange) & (z <= H)
        upper_cavity = (x >= wall) & (x <= W - wall) & (y >= wall) & (y <= D - wall) & (z >= z_flange) & (z <= z_top_in)
        s = upper_outer & ~upper_cavity

        # 2.40 mm internal flange ledge (Z in [8.0, 10.4]) joining skirt & rear bar solidly to outer walls
        flange_outer = (x >= wall) & (x <= W - wall) & (y >= wall) & (y <= D - wall) & (z >= z_flange) & (z <= 10.4)
        flange_inner = (x >= sk_in_min) & (x <= sk_in_max) & (y >= sk_in_min) & (y <= sk_in_max) & (z >= z_flange) & (z <= 10.4)
        s = s | (flange_outer & ~flange_inner)

        # 3.5 mm locating skirt (Z in [4.5, 8.0]), notched cleanly over rear hinge zones (Z <= 8.0)
        skirt_outer = (x >= sk_min) & (x <= sk_max) & (y >= sk_min) & (y <= sk_max) & (z >= z_skirt_bot) & (z <= z_flange)
        skirt_inner = (x >= sk_in_min) & (x <= sk_in_max) & (y >= sk_in_min) & (y <= sk_in_max) & (z >= z_skirt_bot) & (z <= z_flange)
        skirt = skirt_outer & ~skirt_inner
        hinge_notch = (y >= 209.0) & (z <= z_flange) & (((x >= 39.0) & (x <= 57.0)) | ((x >= 159.0) & (x <= 177.0)))
        s = s | (skirt & ~hinge_notch)

        # Rear hinge tongues dropping to Z = 0.0..8.0 with M3 bore at Y=[211.3..214.7], Z=[2.3..5.7]
        t_left = (x >= 44.3) & (x <= 51.7) & (y >= sk_in_max) & (y <= 215.5) & (z >= 0.0) & (z <= z_flange)
        t_right = (x >= 164.3) & (x <= 171.7) & (y >= sk_in_max) & (y <= 215.5) & (z >= 0.0) & (z <= z_flange)
        s = s | t_left | t_right

        # Carve M3 pin bores in tongues
        bore = (y >= 211.3) & (y <= 214.7) & (z >= 2.3) & (z <= 5.7) & (
            ((x >= 44.3) & (x <= 51.7)) | ((x >= 164.3) & (x <= 171.7))
        )
        s = s & ~bore

        # Front snap thumb tab (Z in [4.5, 8.0], Y in [0, 1.2], X in [96.5, 119.5] -> 0.30 mm clearance vs Y=1.5 recess)
        front_tab = (x >= 96.5) & (x <= 119.5) & (y >= 0.0) & (y <= 1.2) & (z >= z_skirt_bot) & (z <= z_flange)
        s = s | front_tab
        return s

    return _build_cartesian_voxel_mesh(xs, ys, zs, solid_fn)


# ---------------------------------------------------------------------------
# Shared Polar / Bayonet Helpers
# ---------------------------------------------------------------------------


def _angle_in_arc(deg: float, center: float, span: float) -> float:
    """Signed angular distance inside arc; <=0 inside, >0 outside."""
    diff = abs(((deg - center + 180.0) % 360.0) - 180.0)
    return diff - span * 0.5


def _male_spigot_outer_r(deg: float, z: float) -> float:
    """ZJC-BAY-72-3L male spigot outer radius for Z in [0.0, 12.0]."""
    r_spigot = 29.0
    r_lug = 32.6  # OD 65.2 mm
    # Lug axial band: Z in [4.40, 8.00] (d = 4.00..7.60 at 12 mm insertion) with 0.15 mm internal chamfers
    if z <= 4.40 or z >= 8.00:
        return r_spigot
    if z < 4.55:
        z_t = (z - 4.40) / 0.15
    elif z > 7.85:
        z_t = (8.00 - z) / 0.15
    else:
        z_t = 1.0

    # 3 asymmetric lugs: 40° at 0°, 30° at 120°, 30° at 240° (1° flank bevel + 5° center detent pocket R=32.0)
    lug_specs = ((0.0, 40.0), (120.0, 30.0), (240.0, 30.0))
    ang_w = 0.0
    r_target = r_lug
    for c_deg, span in lug_specs:
        d = _angle_in_arc(deg, c_deg, span)
        if d <= 0.0:
            ang_w = 1.0
            det_d = _angle_in_arc(deg, c_deg, 5.0)
            if det_d <= 0.0:
                r_target = 32.0
            elif det_d < 1.0:
                r_target = 32.0 + (r_lug - 32.0) * det_d
            break
        if d < 1.0:
            ang_w = max(ang_w, 1.0 - d)
    return r_spigot + (r_target - r_spigot) * z_t * ang_w


def _pad_pocket_z(deg: float, r: float) -> float:
    """ZJC-BUS-6 recessed pad pocket depth on spigot bottom face (Z=0..0.8)."""
    if r <= 25.0 or r >= 28.0:
        return 0.0
    r_w = 1.0
    if r < 25.2:
        r_w = (r - 25.0) / 0.2
    elif r > 27.8:
        r_w = (28.0 - r) / 0.2

    # 6 pads for -50 deg CW twist onto pogo_angles_deg=[50,110,170,230,290,350]:
    # Pin 1 (GND, 100°±8°) makes first at 42° CW; Pin 2 (VBUS_5V, 160°±5°) makes last at 45° CW; Pin 6 at 46° CW
    pad_defs = (
        (100.0, 16.0),
        (160.0, 10.0),
        (220.0, 12.0),
        (280.0, 12.0),
        (340.0, 12.0),
        (40.0, 8.0),
    )
    a_w = 0.0
    for c_deg, span in pad_defs:
        d = _angle_in_arc(deg, c_deg, span)
        if d <= 0.0:
            a_w = 1.0
            break
        if d < 1.0:
            a_w = max(a_w, 1.0 - d)
    return 0.8 * r_w * a_w


def _bridge_rings(
    mesh: IndexedMesh,
    ring_a: list[int],
    ring_b: list[int],
    flip: bool = False,
) -> None:
    """Bridge two closed vertex rings of equal length with quads."""
    n = len(ring_a)
    assert len(ring_b) == n
    for i in range(n):
        j = (i + 1) % n
        if not flip:
            mesh.add_quad(ring_a[i], ring_a[j], ring_b[j], ring_b[i])
        else:
            mesh.add_quad(ring_a[i], ring_b[i], ring_b[j], ring_a[j])


# ---------------------------------------------------------------------------
# Family B: Torso Docking Hub (Genus-6 Single-Shell Conformal Manifold)
# ---------------------------------------------------------------------------


def _female_socket_r(deg: float, zone: str) -> float:
    """ZJC-BAY-72-3L female socket inner radius at angle deg and axial zone."""
    r_throat = 29.3  # ID 58.6 mm
    r_groove = 33.0  # ID 66.0 mm
    r_detent = 32.5  # 0.5 mm tactile detent bump at 50°

    if zone == "throat":
        return r_throat

    if zone == "lip":
        # 3 entry slots: 46° at 0°, 36° at 120°, 36° at 240°
        slots = ((0.0, 46.0), (120.0, 36.0), (240.0, 36.0))
        for c_deg, span in slots:
            d = _angle_in_arc(deg, c_deg, span)
            if d <= 0.0:
                return r_groove
            if d < 1.0:
                return r_groove + (r_throat - r_groove) * d
        return r_throat

    if zone == "groove":
        # CW hard stop walls at -72° CW from entry (28.5°, 148.5°, 263.5°, span 7.0°)
        for stop_center in (28.5, 148.5, 263.5):
            d = _angle_in_arc(deg, stop_center, 7.0)
            if d <= 0.0:
                return r_throat
            if d < 1.0:
                return r_throat + (r_groove - r_throat) * d
        # CW tactile detent ridges at -50° CW from slot centers (310.0°, 70.0°, 190.0°)
        for det_center in (310.0, 70.0, 190.0):
            d = _angle_in_arc(deg, det_center, 2.0)
            if d <= 0.0:
                return r_detent
            if d < 1.0:
                return r_detent + (r_groove - r_detent) * d
        return r_groove

    raise ValueError(f"Unknown socket zone: {zone}")


def _map_circle_to_rect(
    u_min: float, u_max: float, v_min: float, v_max: float, n_side: int
) -> list[tuple[float, float]]:
    """Return 4*n_side boundary (u, v) points on rectangle CCW matching angle [-45..315]."""
    pts: list[tuple[float, float]] = []
    # Right edge: -45°..+45° (u=u_max, v: v_min -> v_max)
    for k in range(n_side):
        t = k / n_side
        pts.append((u_max, v_min + t * (v_max - v_min)))
    # Top edge: +45°..+135° (v=v_max, u: u_max -> u_min)
    for k in range(n_side):
        t = k / n_side
        pts.append((u_max - t * (u_max - u_min), v_max))
    # Left edge: +135°..+225° (u=u_min, v: v_max -> v_min)
    for k in range(n_side):
        t = k / n_side
        pts.append((u_min, v_max - t * (v_max - v_min)))
    # Bottom edge: +225°..+315° (v=v_min, u: u_min -> u_max)
    for k in range(n_side):
        t = k / n_side
        pts.append((u_min + t * (u_max - u_min), v_min))
    return pts


def _map_circle_to_octagon_edges(
    u_half: float, v_half: float, chamfer: float, n_side: int
) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    """Return 4*n_side points along the 4 flat edges of a chamfered rectangle + 4 corner chamfer pairs."""
    u_c = u_half - chamfer
    v_c = v_half - chamfer
    pts: list[tuple[float, float]] = []
    # Right (+u_half, v: -v_c -> +v_c)
    for k in range(n_side):
        t = k / (n_side - 1) if k == n_side - 1 else k / n_side
        # Wait: to share corner vertices cleanly, divide each flat edge into n_side segments:
        # indices 0..n_side-1? Better: n_side segments per edge, so 4*(n_side) vertices total,
        # where corner triangles span between end of one flat edge and start of next!
        pass
    pts.clear()
    # Let's make each flat edge have n_side vertices (n_side - 1 segments) OR n_side segments:
    # Vertical side faces have n_side segments along X/Y top edge (n_side+1 vertices).
    # For 1-to-1 vertex sharing between +Z face and +X/+Y/-X/-Y side faces:
    # Each flat edge MUST have n_side segments (n_side + 1 vertices)!
    #Wait: 4 flat edges * n_side segments + 4 chamfer edges * 1 segment = 4*n_side + 4 edges around octagon!
    # While the circle has 4*n_side vertices (4*n_side segments)!
    # Let's check how a circle of 4*n_side points stitches to an octagon of 4*n_side + 4 points:
    # Let circle start at angle -45° + 0.5*dtheta? Even cleaner:
    # Quadrant 0 (k=0..n_side): n_side+1 vertices on circle [-45°..+45°] map to n_side+1 vertices on +X edge!
    # Wait: if k=n_side on Right edge is (+u_half, +v_c) and k=0 on Top edge is (+u_c, +v_half),
    # BOTH share the circle vertex at theta = +45°!
    # So the corner triangle is simply ( (+u_half, +v_c), (+u_c, +v_half), circle(+45°) )!
    # Let's verify the count:
    # Circle has 4*n_side distinct vertices: indices 0, n_side, 2*n_side, 3*n_side are at 45°, 135°, 225°, 315°?
    # Yes! If i=0 is -45°, i=n_side is +45°, i=2*n_side is +135°, i=3*n_side is +225°!
    # Then each edge i in [q*n_side .. (q+1)*n_side] has n_side segments (n_side+1 vertices) on BOTH the circle and the flat octagon edge!
    # And the 4 corner chamfer edges connect the end of edge q to the start of edge q+1, sharing the single circle vertex at (q+1)*n_side!
    return [], []


def _stitch_octagon_to_circle(
    mesh: IndexedMesh,
    origin: tuple[float, float, float],
    u_vec: tuple[float, float, float],
    v_vec: tuple[float, float, float],
    u_half: float,
    v_half: float,
    chamfer: float,
    circle_r: float,
    n_side: int,
    flip: bool = False,
) -> tuple[list[int], list[list[int]]]:
    """Build planar chamfered octagon face with circular aperture; return circle ring and 4 flat edge vertex lists."""

    def pt3(u: float, v: float) -> int:
        return mesh.add_vertex(
            origin[0] + u * u_vec[0] + v * v_vec[0],
            origin[1] + u * u_vec[1] + v * v_vec[1],
            origin[2] + u * u_vec[2] + v * v_vec[2],
        )

    n_circ = 4 * n_side
    circ_ring: list[int] = []
    for i in range(n_circ):
        # i=0 at -45°, i=n_side at +45°, i=2*n_side at +135°, i=3*n_side at +225°
        ang = math.radians(-45.0 + 360.0 * i / n_circ)
        circ_ring.append(pt3(circle_r * math.cos(ang), circle_r * math.sin(ang)))

    uc = u_half - chamfer
    vc = v_half - chamfer
    edge_defs = [
        # (u0, v0) -> (u1, v1) CCW
        ((u_half, -vc), (u_half, vc)),
        ((uc, v_half), (-uc, v_half)),
        ((-u_half, vc), (-u_half, -vc)),
        ((-uc, -v_half), (uc, -v_half)),
    ]

    flat_edges: list[list[int]] = []
    for q, ((u0, v0), (u1, v1)) in enumerate(edge_defs):
        e_verts: list[int] = []
        for k in range(n_side + 1):
            t = k / n_side
            e_verts.append(pt3(u0 + t * (u1 - u0), v0 + t * (v1 - v0)))
        flat_edges.append(e_verts)

        # Bridge n_side quads between circle quadrant and flat edge
        base_c = q * n_side
        for k in range(n_side):
            c0 = circ_ring[(base_c + k) % n_circ]
            c1 = circ_ring[(base_c + k + 1) % n_circ]
            o0 = e_verts[k]
            o1 = e_verts[k + 1]
            if not flip:
                mesh.add_quad(c0, o0, o1, c1)
            else:
                mesh.add_quad(c0, c1, o1, o0)

    # 4 corner chamfer triangles connecting end of edge q to start of edge (q+1)%4
    for q in range(4):
        c_corner = circ_ring[((q + 1) * n_side) % n_circ]
        o_prev = flat_edges[q][-1]
        o_next = flat_edges[(q + 1) % 4][0]
        if not flip:
            mesh.add_tri(c_corner, o_prev, o_next)
        else:
            mesh.add_tri(c_corner, o_next, o_prev)

    return circ_ring, flat_edges


def _stitch_rect_to_circle(
    mesh: IndexedMesh,
    origin: tuple[float, float, float],
    u_vec: tuple[float, float, float],
    v_vec: tuple[float, float, float],
    u_bounds: tuple[float, float],
    v_bounds: tuple[float, float],
    uv_center: tuple[float, float],
    circle_r: float,
    n_side: int,
    flip: bool = False,
) -> tuple[list[int], list[list[int]]]:
    """Build planar rectangular face with circular aperture; return circle ring and 4 edge vertex lists."""

    def pt3(u: float, v: float) -> int:
        return mesh.add_vertex(
            origin[0] + u * u_vec[0] + v * v_vec[0],
            origin[1] + u * u_vec[1] + v * v_vec[1],
            origin[2] + u * u_vec[2] + v * v_vec[2],
        )

    n_circ = 4 * n_side
    cu, cv = uv_center
    circ_ring: list[int] = []
    for i in range(n_circ):
        ang = math.radians(-45.0 + 360.0 * i / n_circ)
        circ_ring.append(pt3(cu + circle_r * math.cos(ang), cv + circle_r * math.sin(ang)))

    u0, u1 = u_bounds
    v0, v1 = v_bounds
    edge_defs = [
        ((u1, v0), (u1, v1)),  # Right
        ((u1, v1), (u0, v1)),  # Top
        ((u0, v1), (u0, v0)),  # Left
        ((u0, v0), (u1, v0)),  # Bottom
    ]
    flat_edges: list[list[int]] = []
    for q, ((eu0, ev0), (eu1, ev1)) in enumerate(edge_defs):
        e_verts: list[int] = []
        for k in range(n_side + 1):
            t = k / n_side
            e_verts.append(pt3(eu0 + t * (eu1 - eu0), ev0 + t * (ev1 - ev0)))
        flat_edges.append(e_verts)

        base_c = q * n_side
        for k in range(n_side):
            c0 = circ_ring[(base_c + k) % n_circ]
            c1 = circ_ring[(base_c + k + 1) % n_circ]
            o0 = e_verts[k]
            o1 = e_verts[k + 1]
            if not flip:
                mesh.add_quad(c0, o0, o1, c1)
            else:
                mesh.add_quad(c0, c1, o1, o0)

    return circ_ring, flat_edges


def _stitch_chamfer_strip_1to1(
    mesh: IndexedMesh,
    edge_a: list[int],
    edge_b: list[int],
    flip: bool = False,
) -> None:
    """Bridge two matched vertical edges of equal length."""
    assert len(edge_a) == len(edge_b)
    for i in range(len(edge_a) - 1):
        if not flip:
            mesh.add_quad(edge_a[i], edge_a[i + 1], edge_b[i + 1], edge_b[i])
        else:
            mesh.add_quad(edge_a[i], edge_b[i], edge_b[i + 1], edge_a[i + 1])


def _stitch_chamfer_strip_2to1(
    mesh: IndexedMesh,
    edge_fine: list[int],
    edge_coarse: list[int],
    flip: bool = False,
) -> None:
    """Bridge 2*N segment edge_fine to N segment edge_coarse with 3 triangles per pair."""
    n_c = len(edge_coarse) - 1
    assert len(edge_fine) - 1 == 2 * n_c
    for i in range(n_c):
        f0 = edge_fine[2 * i]
        f1 = edge_fine[2 * i + 1]
        f2 = edge_fine[2 * i + 2]
        c0 = edge_coarse[i]
        c1 = edge_coarse[i + 1]
        if not flip:
            mesh.add_tri(f0, c0, f1)
            mesh.add_tri(f1, c0, c1)
            mesh.add_tri(f1, c1, f2)
        else:
            mesh.add_tri(f0, f1, c0)
            mesh.add_tri(f1, c1, c0)
            mesh.add_tri(f1, f2, c1)


def _add_female_port_tunnel(
    mesh: IndexedMesh,
    port_pos: tuple[float, float, float],
    u_vec: tuple[float, float, float],
    v_vec: tuple[float, float, float],
    n_vec: tuple[float, float, float],
    outer_ring: list[int],
    plenum_ring: list[int],
    total_depth: float,
    n_side: int,
) -> None:
    """Connect outer R=36.0 face aperture -> 4 mm boss -> ZJC-BAY-72-3L socket -> Ø48 tunnel -> plenum ring."""
    n_circ = 4 * n_side
    assert len(outer_ring) == n_circ and len(plenum_ring) == n_circ

    # Determine angular offset so outer_ring[i] at ang = -45° + 360*i/n_circ matches
    angles = [-45.0 + 360.0 * i / n_circ for i in range(n_circ)]

    def make_ring(depth_from_face: float, radii: list[float] | float) -> list[int]:
        ring: list[int] = []
        for i, deg in enumerate(angles):
            r = radii[i] if isinstance(radii, list) else radii
            ang = math.radians(deg)
            cu = r * math.cos(ang)
            cv = r * math.sin(ang)
            px = port_pos[0] - depth_from_face * n_vec[0] + cu * u_vec[0] + cv * v_vec[0]
            py = port_pos[1] - depth_from_face * n_vec[1] + cu * u_vec[1] + cv * v_vec[1]
            pz = port_pos[2] - depth_from_face * n_vec[2] + cu * u_vec[2] + cv * v_vec[2]
            ring.append(mesh.add_vertex(px, py, pz))
        return ring

    # Boss front outer rim (depth=0.0, R=36.0)
    r_boss_front = make_ring(0.0, 36.0)
    _bridge_rings(mesh, outer_ring, r_boss_front, flip=False)

    # Socket profile rings (all at unique (d, R) pairs to avoid zero-area rings)
    r_lip_arr = [_female_socket_r(deg, "lip") for deg in angles]
    r_groove_arr = [_female_socket_r(deg, "groove") for deg in angles]

    ring_lip_top = make_ring(0.0, r_lip_arr)
    ring_lip_bot = make_ring(3.45, r_lip_arr)
    ring_bev_top = make_ring(3.58, r_groove_arr)
    ring_grv_bot = make_ring(7.82, r_groove_arr)
    ring_bev_bot = make_ring(7.95, 29.3)
    ring_guide_bot = make_ring(12.30, 29.3)

    _bridge_rings(mesh, r_boss_front, ring_lip_top, flip=False)
    _bridge_rings(mesh, ring_lip_top, ring_lip_bot, flip=False)
    _bridge_rings(mesh, ring_lip_bot, ring_bev_top, flip=False)
    _bridge_rings(mesh, ring_bev_top, ring_grv_bot, flip=False)
    _bridge_rings(mesh, ring_grv_bot, ring_bev_bot, flip=False)
    _bridge_rings(mesh, ring_bev_bot, ring_guide_bot, flip=False)

    # If tunnel extends beyond 12.3 mm (all ports except HEAD where total_depth == 12.3 mm),
    # step to R=24.0 at d=12.30 and then bridge to plenum_ring at d=total_depth.
    if total_depth > 12.31:
        ring_conduit_start = make_ring(12.30, 24.0)
        _bridge_rings(mesh, ring_guide_bot, ring_conduit_start, flip=False)
        _bridge_rings(mesh, ring_conduit_start, plenum_ring, flip=False)
    else:
        # HEAD: total_depth == 12.30 mm, plenum_ring is already at d=12.30, R=24.0
        _bridge_rings(mesh, ring_guide_bot, plenum_ring, flip=False)


def build_torso_docking_hub(spec: dict[str, Any]) -> IndexedMesh:
    """104x100x164 mm genus-6 7-port Torso Docking Hub with ZJC-BAY-72-3L sockets & plenum."""
    mesh = IndexedMesh()
    n_side = 90  # 360 segments per port (1.0° resolution)

    # Outer body: X in [-48, 48], Y in [-46, 46], Z in [-82, 78], chamfer = 8.0
    # 1. Outer +Z face (Z=+78) with HEAD aperture R=36
    head_outer_ring, top_edges = _stitch_octagon_to_circle(
        mesh,
        origin=(0.0, 0.0, 78.0),
        u_vec=(1.0, 0.0, 0.0),
        v_vec=(0.0, 1.0, 0.0),
        u_half=48.0,
        v_half=46.0,
        chamfer=8.0,
        circle_r=36.0,
        n_side=n_side,
        flip=False,
    )
    # top_edges order: 0:+X, 1:+Y, 2:-X, 3:-Y (CCW in XY from +Z)

    # 2. Outer -Z solid floor (Z=-82) matching top_edges X/Y boundary layout
    def pt_bot(x: float, y: float) -> int:
        return mesh.add_vertex(x, y, -82.0)

    bot_center = pt_bot(0.0, 0.0)
    bot_edge_defs = [
        ((48.0, -38.0), (48.0, 38.0)),
        ((40.0, 46.0), (-40.0, 46.0)),
        ((-48.0, 38.0), (-48.0, -38.0)),
        ((-40.0, -46.0), (40.0, -46.0)),
    ]
    bot_edges: list[list[int]] = []
    bot_perim: list[int] = []
    for (x0, y0), (x1, y1) in bot_edge_defs:
        ev = [pt_bot(x0 + (k / n_side) * (x1 - x0), y0 + (k / n_side) * (y1 - y0)) for k in range(n_side + 1)]
        bot_edges.append(ev)
        bot_perim.extend(ev)
    for i in range(len(bot_perim)):
        v_a = bot_perim[i]
        v_b = bot_perim[(i + 1) % len(bot_perim)]
        # Outward normal -Z -> clockwise in XY
        mesh.add_tri(bot_center, v_b, v_a)

    # 3. Outer +Y face (Y=+46) with BRAIN aperture (0, +46, +16)
    brain_outer_ring, brain_edges = _stitch_rect_to_circle(
        mesh,
        origin=(0.0, 46.0, 0.0),
        u_vec=(-1.0, 0.0, 0.0),
        v_vec=(0.0, 0.0, 1.0),
        u_bounds=(-40.0, 40.0),
        v_bounds=(-82.0, 78.0),
        uv_center=(0.0, 16.0),
        circle_r=36.0,
        n_side=n_side,
        flip=False,
    )
    # Stitch +Y top edge (brain_edges[1]: X=-40->+40, Z=78) to top_edges[1] (X=+40->-40)
    # Wait: brain u_vec=(-1,0,0), so u=-40 is X=+40 and u=+40 is X=-40!
    # brain_edges[1] goes u1->u0 = +40 -> -40 -> X=-40 -> X=+40!
    # top_edges[1] goes X=+40 -> X=-40. Reversed top_edges[1] matches brain_edges[1].
    # And brain_edges[3] (Z=-82) goes u0->u1 = -40 -> +40 -> X=+40 -> X=-40, matching bot_edges[1]!
    # Check vertices share exact coordinates, so bridge/merge is automatic via IndexedMesh.add_vertex!

    # 4. Outer -Y face (Y=-46) with SPINE aperture (0, -46, 0)
    spine_outer_ring, spine_edges = _stitch_rect_to_circle(
        mesh,
        origin=(0.0, -46.0, 0.0),
        u_vec=(1.0, 0.0, 0.0),
        v_vec=(0.0, 0.0, 1.0),
        u_bounds=(-40.0, 40.0),
        v_bounds=(-82.0, 78.0),
        uv_center=(0.0, 0.0),
        circle_r=36.0,
        n_side=n_side,
        flip=False,
    )

    # 5. Outer +X face (X=+48) split at Z=-2.0: ARM_R (Z=+40) & LEG_R (Z=-40)
    arm_r_outer_ring, arm_r_edges = _stitch_rect_to_circle(
        mesh,
        origin=(48.0, 0.0, 0.0),
        u_vec=(0.0, 1.0, 0.0),
        v_vec=(0.0, 0.0, 1.0),
        u_bounds=(-38.0, 38.0),
        v_bounds=(-2.0, 78.0),
        uv_center=(0.0, 40.0),
        circle_r=36.0,
        n_side=n_side,
        flip=False,
    )
    leg_r_outer_ring, leg_r_edges = _stitch_rect_to_circle(
        mesh,
        origin=(48.0, 0.0, 0.0),
        u_vec=(0.0, 1.0, 0.0),
        v_vec=(0.0, 0.0, 1.0),
        u_bounds=(-38.0, 38.0),
        v_bounds=(-82.0, -2.0),
        uv_center=(0.0, -40.0),
        circle_r=36.0,
        n_side=n_side,
        flip=False,
    )

    # 6. Outer -X face (X=-48) split at Z=-2.0: ARM_L (Z=+40) & LEG_L (Z=-40)
    arm_l_outer_ring, arm_l_edges = _stitch_rect_to_circle(
        mesh,
        origin=(-48.0, 0.0, 0.0),
        u_vec=(0.0, -1.0, 0.0),
        v_vec=(0.0, 0.0, 1.0),
        u_bounds=(-38.0, 38.0),
        v_bounds=(-2.0, 78.0),
        uv_center=(0.0, 40.0),
        circle_r=36.0,
        n_side=n_side,
        flip=False,
    )
    leg_l_outer_ring, leg_l_edges = _stitch_rect_to_circle(
        mesh,
        origin=(-48.0, 0.0, 0.0),
        u_vec=(0.0, -1.0, 0.0),
        v_vec=(0.0, 0.0, 1.0),
        u_bounds=(-38.0, 38.0),
        v_bounds=(-82.0, -2.0),
        uv_center=(0.0, -40.0),
        circle_r=36.0,
        n_side=n_side,
        flip=False,
    )

    # 7. Four 8mm corner vertical chamfer strips (2-to-1 from split ±X edges to ±Y edges)
    # Corner (+X,+Y): (+48,+38) to (+40,+46).
    # arm_r_edges[0] is u=+38 (Y=+38), v=-2..+78; leg_r_edges[0] is u=+38 (Y=+38), v=-82..-2.
    # brain_edges[2] is u=+40 (X=-40)?? Let's check: brain u_vec=(-1,0,0) -> u=+40 is X=-40; u=-40 is X=+40!
    # So brain_edges[0] (u=+40) is X=-40, Z=-82..+78; brain_edges[2] (u=-40) is X=+40, Z=+78..-82!
    plus_x_plus_y_fine = leg_r_edges[0] + arm_r_edges[0][1:]  # Z: -82 -> +78
    plus_x_plus_y_coarse = list(reversed(brain_edges[2]))     # X=+40, Y=+46, Z: -82 -> +78
    _stitch_chamfer_strip_2to1(mesh, plus_x_plus_y_fine, plus_x_plus_y_coarse, flip=False)

    minus_x_plus_y_fine = list(reversed(leg_l_edges[2])) + list(reversed(arm_l_edges[2]))[1:]  # Z: -82 -> +78
    minus_x_plus_y_coarse = brain_edges[0]  # X=-40, Y=+46, Z: -82 -> +78
    _stitch_chamfer_strip_2to1(mesh, minus_x_plus_y_fine, minus_x_plus_y_coarse, flip=True)

    minus_x_minus_y_fine = leg_l_edges[0] + arm_l_edges[0][1:]  # Z: -82 -> +78
    minus_x_minus_y_coarse = list(reversed(spine_edges[2]))     # X=-40, Y=-46, Z: -82 -> +78
    _stitch_chamfer_strip_2to1(mesh, minus_x_minus_y_fine, minus_x_minus_y_coarse, flip=False)

    plus_x_minus_y_fine = list(reversed(leg_r_edges[2])) + list(reversed(arm_r_edges[2]))[1:]  # Z: -82 -> +78
    plus_x_minus_y_coarse = spine_edges[0]  # X=+40, Y=-46, Z: -82 -> +78
    _stitch_chamfer_strip_2to1(mesh, plus_x_minus_y_fine, plus_x_minus_y_coarse, flip=True)

    # -----------------------------------------------------------------------
    # Inner Plenum Box: X in [-28, 28], Y in [-28, 28], Z in [-70.3, 69.7], chamfer=2.0
    # Normals point INWARD into the cavity (flip=True on _stitch_* calls).
    # -----------------------------------------------------------------------
    pl_head_ring, _ = _stitch_octagon_to_circle(
        mesh,
        origin=(0.0, 0.0, 69.7),
        u_vec=(1.0, 0.0, 0.0),
        v_vec=(0.0, 1.0, 0.0),
        u_half=28.0,
        v_half=28.0,
        chamfer=2.0,
        circle_r=24.0,
        n_side=n_side,
        flip=True,
    )

    def pt_pbot(x: float, y: float) -> int:
        return mesh.add_vertex(x, y, -70.3)

    pbot_c = pt_pbot(0.0, 0.0)
    pbot_defs = [
        ((28.0, -26.0), (28.0, 26.0)),
        ((26.0, 28.0), (-26.0, 28.0)),
        ((-28.0, 26.0), (-28.0, -26.0)),
        ((-26.0, -28.0), (26.0, -28.0)),
    ]
    pbot_perim: list[int] = []
    for (x0, y0), (x1, y1) in pbot_defs:
        pbot_perim.extend(
            pt_pbot(x0 + (k / n_side) * (x1 - x0), y0 + (k / n_side) * (y1 - y0))
            for k in range(n_side + 1)
        )
    for i in range(len(pbot_perim)):
        # Inward normal +Z -> CCW in XY
        mesh.add_tri(pbot_c, pbot_perim[i], pbot_perim[(i + 1) % len(pbot_perim)])

    pl_brain_ring, pl_brain_edges = _stitch_rect_to_circle(
        mesh,
        origin=(0.0, 28.0, 0.0),
        u_vec=(-1.0, 0.0, 0.0),
        v_vec=(0.0, 0.0, 1.0),
        u_bounds=(-26.0, 26.0),
        v_bounds=(-70.3, 69.7),
        uv_center=(0.0, 16.0),
        circle_r=24.0,
        n_side=n_side,
        flip=True,
    )
    pl_spine_ring, pl_spine_edges = _stitch_rect_to_circle(
        mesh,
        origin=(0.0, -28.0, 0.0),
        u_vec=(1.0, 0.0, 0.0),
        v_vec=(0.0, 0.0, 1.0),
        u_bounds=(-26.0, 26.0),
        v_bounds=(-70.3, 69.7),
        uv_center=(0.0, 0.0),
        circle_r=24.0,
        n_side=n_side,
        flip=True,
    )
    pl_arm_r_ring, pl_arm_r_edges = _stitch_rect_to_circle(
        mesh,
        origin=(28.0, 0.0, 0.0),
        u_vec=(0.0, 1.0, 0.0),
        v_vec=(0.0, 0.0, 1.0),
        u_bounds=(-26.0, 26.0),
        v_bounds=(0.0, 69.7),
        uv_center=(0.0, 40.0),
        circle_r=24.0,
        n_side=n_side,
        flip=True,
    )
    pl_leg_r_ring, pl_leg_r_edges = _stitch_rect_to_circle(
        mesh,
        origin=(28.0, 0.0, 0.0),
        u_vec=(0.0, 1.0, 0.0),
        v_vec=(0.0, 0.0, 1.0),
        u_bounds=(-26.0, 26.0),
        v_bounds=(-70.3, 0.0),
        uv_center=(0.0, -40.0),
        circle_r=24.0,
        n_side=n_side,
        flip=True,
    )
    pl_arm_l_ring, pl_arm_l_edges = _stitch_rect_to_circle(
        mesh,
        origin=(-28.0, 0.0, 0.0),
        u_vec=(0.0, -1.0, 0.0),
        v_vec=(0.0, 0.0, 1.0),
        u_bounds=(-26.0, 26.0),
        v_bounds=(0.0, 69.7),
        uv_center=(0.0, 40.0),
        circle_r=24.0,
        n_side=n_side,
        flip=True,
    )
    pl_leg_l_ring, pl_leg_l_edges = _stitch_rect_to_circle(
        mesh,
        origin=(-28.0, 0.0, 0.0),
        u_vec=(0.0, -1.0, 0.0),
        v_vec=(0.0, 0.0, 1.0),
        u_bounds=(-26.0, 26.0),
        v_bounds=(-70.3, 0.0),
        uv_center=(0.0, -40.0),
        circle_r=24.0,
        n_side=n_side,
        flip=True,
    )

    # Inner plenum 2 mm chamfer strips (reversed winding vs outer)
    _stitch_chamfer_strip_2to1(
        mesh,
        pl_leg_r_edges[0] + pl_arm_r_edges[0][1:],
        list(reversed(pl_brain_edges[2])),
        flip=True,
    )
    _stitch_chamfer_strip_2to1(
        mesh,
        list(reversed(pl_leg_l_edges[2])) + list(reversed(pl_arm_l_edges[2]))[1:],
        pl_brain_edges[0],
        flip=False,
    )
    _stitch_chamfer_strip_2to1(
        mesh,
        pl_leg_l_edges[0] + pl_arm_l_edges[0][1:],
        list(reversed(pl_spine_edges[2])),
        flip=True,
    )
    _stitch_chamfer_strip_2to1(
        mesh,
        list(reversed(pl_leg_r_edges[2])) + list(reversed(pl_arm_r_edges[2]))[1:],
        pl_spine_edges[0],
        flip=False,
    )

    # -----------------------------------------------------------------------
    # Bridge all 7 female ZJC-BAY-72-3L sockets + conduits
    # -----------------------------------------------------------------------
    port_configs = [
        ((0.0, 0.0, 82.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), head_outer_ring, pl_head_ring, 12.3),
        ((0.0, 50.0, 16.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), brain_outer_ring, pl_brain_ring, 22.0),
        ((0.0, -50.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, -1.0, 0.0), spine_outer_ring, pl_spine_ring, 22.0),
        ((52.0, 0.0, 40.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), arm_r_outer_ring, pl_arm_r_ring, 24.0),
        ((52.0, 0.0, -40.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), leg_r_outer_ring, pl_leg_r_ring, 24.0),
        ((-52.0, 0.0, 40.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), (-1.0, 0.0, 0.0), arm_l_outer_ring, pl_arm_l_ring, 24.0),
        ((-52.0, 0.0, -40.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), (-1.0, 0.0, 0.0), leg_l_outer_ring, pl_leg_l_ring, 24.0),
    ]
    for p_pos, u_v, v_v, n_v, o_ring, p_ring, depth in port_configs:
        _add_female_port_tunnel(mesh, p_pos, u_v, v_v, n_v, o_ring, p_ring, depth, n_side)

    return mesh


# ---------------------------------------------------------------------------
# Family C1: Limb/Spine Coupler Ring (72 x 72 x 24 mm, Genus-7)
# ---------------------------------------------------------------------------


def _build_sector_annulus(
    mesh: IndexedMesh,
    z: float,
    r_in: float,
    r_out: float,
    n_arc: int,
    n_rad: int,
    flip: bool,
    hole_spec: tuple[int, float, float, float, int] | None,
) -> tuple[list[int], list[int], dict[int, list[int]]]:
    """Build 8x45° sectoral inner flange annulus with 6 precision bolt/dowel bores.

    hole_spec: None or (n_sectors=8, r_hole_center=19.0, ...). Actually handles per-sector holes.
    Returns: (inner_r_ring_360, outer_r_ring_360, {sector_idx: hole_ring})
    """
    n_sec = 8
    n_perim = 120  # Per-hole perimeter vertex count
    inner_ring: list[int] = []
    outer_ring: list[int] = []
    hole_rings: dict[int, list[int]] = {}

    # Sectors 0,4 -> Ø3.0 mm dowel (r=1.5); sectors 1,3,5,7 -> Ø3.4 mm M3 (r=1.7); sectors 2,6 -> solid
    sec_holes: dict[int, float] = {
        0: 1.5,
        1: 1.7,
        3: 1.7,
        4: 1.5,
        5: 1.7,
        7: 1.7,
    }

    # Precompute boundary radial rays (8 rays at s*45° - 22.5°)
    ray_verts: list[list[int]] = []
    for s in range(n_sec):
        ang = math.radians(s * 45.0 - 22.5)
        ca, sa = math.cos(ang), math.sin(ang)
        ray = [
            mesh.add_vertex(
                (r_in + (j / n_rad) * (r_out - r_in)) * ca,
                (r_in + (j / n_rad) * (r_out - r_in)) * sa,
                z,
            )
            for j in range(n_rad + 1)
        ]
        ray_verts.append(ray)

    for s in range(n_sec):
        a0 = math.radians(s * 45.0 - 22.5)
        a1 = math.radians((s + 1) * 45.0 - 22.5)
        ray0 = ray_verts[s]
        ray1 = ray_verts[(s + 1) % n_sec]

        # Inner and outer arcs for this 45° sector
        arc_in = [ray0[0]]
        arc_out = [ray0[-1]]
        for k in range(1, n_arc):
            ang = a0 + (k / n_arc) * (a1 - a0)
            arc_in.append(mesh.add_vertex(r_in * math.cos(ang), r_in * math.sin(ang), z))
            arc_out.append(mesh.add_vertex(r_out * math.cos(ang), r_out * math.sin(ang), z))
        inner_ring.extend(arc_in)
        outer_ring.extend(arc_out)
        arc_in_full = arc_in + [ray1[0]]
        arc_out_full = arc_out + [ray1[-1]]

        if s not in sec_holes:
            # Solid polar grid
            grid: list[list[int]] = [ray0]
            for k in range(1, n_arc):
                ang = a0 + (k / n_arc) * (a1 - a0)
                ca, sa = math.cos(ang), math.sin(ang)
                col = [arc_in_full[k]]
                for j in range(1, n_rad):
                    rr = r_in + (j / n_rad) * (r_out - r_in)
                    col.append(mesh.add_vertex(rr * ca, rr * sa, z))
                col.append(arc_out_full[k])
                grid.append(col)
            grid.append(ray1)

            for k in range(n_arc):
                for j in range(n_rad):
                    if not flip:
                        # (+r) x (+theta) = +Z
                        mesh.add_quad(grid[k][j], grid[k][j + 1], grid[k + 1][j + 1], grid[k + 1][j])
                    else:
                        mesh.add_quad(grid[k][j], grid[k + 1][j], grid[k + 1][j + 1], grid[k][j + 1])
        else:
            # Star-triangulate from hole perimeter to sector perimeter (both traced CCW)
            r_h = sec_holes[s]
            a_mid = 0.5 * (a0 + a1)
            cx = 19.0 * math.cos(a_mid)
            cy = 19.0 * math.sin(a_mid)

            # Outer boundary of sector in CCW order:
            # 1) inner arc a1->a0? Wait: CCW around the sector area (so interior is on LEFT):
            # - inner arc: a0 -> a1 (CCW around origin, area at larger R is on LEFT!)
            # - ray1: R_in -> R_out (at a1, area at smaller angle is on LEFT!)
            # - outer arc: a1 -> a0 (CW around origin, area at smaller R is on LEFT!)
            # - ray0: R_out -> R_in (at a0, area at larger angle is on LEFT!)
            perim: list[int] = []
            perim.extend(arc_in_full[:-1])              # n_arc
            perim.extend(ray1[:-1])                     # n_rad
            perim.extend(list(reversed(arc_out_full))[:-1])  # n_arc
            perim.extend(list(reversed(ray0))[:-1])     # n_rad
            assert len(perim) == n_perim  # 2*45 + 2*15 = 120!

            # Hole perimeter traced CCW around hole center (a_start aligned to a0 side)
            # Wait: for each edge (perim[k], perim[k+1]) and hole_ring[k], hole_ring[k+1]:
            # Map k=0..119 around perim starting at (R_in, a0) -> angle from hole center (cx, cy)
            # Let's place hole_ring[0] pointing toward (R_in*cos(a0), R_in*sin(a0)) and march CCW!
            x_start = r_in * math.cos(a0)
            y_start = r_in * math.sin(a0)
            theta_start = math.atan2(y_start - cy, x_start - cx)

            h_ring: list[int] = []
            for k in range(n_perim):
                ang_h = theta_start - 2.0 * math.pi * k / n_perim
                h_ring.append(mesh.add_vertex(cx + r_h * math.cos(ang_h), cy + r_h * math.sin(ang_h), z))
            hole_rings[s] = h_ring

            # Connect perim to h_ring: flip=False gives (+Z) via (+r) x (+theta)
            for k in range(n_perim):
                p0 = perim[k]
                p1 = perim[(k + 1) % n_perim]
                h0 = h_ring[k]
                h1 = h_ring[(k + 1) % n_perim]
                if not flip:
                    mesh.add_quad(p0, h0, h1, p1)
                else:
                    mesh.add_quad(p0, p1, h1, h0)

    return inner_ring, outer_ring, hole_rings


def build_limb_spine_coupler_ring(spec: dict[str, Any]) -> IndexedMesh:
    """72x72x24 mm genus-7 coupler ring with ZJC-BAY-72-3L male spigot, ZJC-BUS-6 pads, 4x M3 & 2x dowels."""
    mesh = IndexedMesh()
    n_arc = 44
    n_rad = 16
    n_circ = 8 * n_arc  # 352 (sector midpoints hit 0°, 90°, 180°, 270° exact)

    # Top flange face Z=24.0 (R in [11.0, 24.0], +Z outward)
    top_in_ring, top_mid_ring, top_holes = _build_sector_annulus(
        mesh, z=24.0, r_in=11.0, r_out=24.0, n_arc=n_arc, n_rad=n_rad, flip=False, hole_spec=None
    )
    # Bottom flange face Z=12.0 (R in [11.0, 24.0], -Z outward)
    bot_in_ring, bot_mid_ring, bot_holes = _build_sector_annulus(
        mesh, z=12.0, r_in=11.0, r_out=24.0, n_arc=n_arc, n_rad=n_rad, flip=True, hole_spec=None
    )

    # Central Ø22 mm bore wall (Z=24..12, R=11.0, inward normal -e_r)
    _bridge_rings(mesh, top_in_ring, bot_in_ring, flip=False)

    # 6 bolt/dowel bore cylinder walls (Z=24..12, inward normal -e_r_h)
    for s, t_h in top_holes.items():
        b_h = bot_holes[s]
        _bridge_rings(mesh, t_h, b_h, flip=True)

    # Flange outer band Z=24.0 (R=24.0 -> R=36.0, +Z outward)
    angles = [s * 360.0 / n_circ - 22.5 for s in range(n_circ)]

    def make_ring_at(r: float, z: float) -> list[int]:
        return [
            mesh.add_vertex(r * math.cos(math.radians(a)), r * math.sin(math.radians(a)), z)
            for a in angles
        ]

    top_outer = make_ring_at(36.0, 24.0)
    _bridge_rings(mesh, top_mid_ring, top_outer, flip=True)

    # Outer flange cylinder wall (Z=24.0 -> Z=12.0, R=36.0, +e_r outward)
    flange_bot_outer = make_ring_at(36.0, 12.0)
    _bridge_rings(mesh, top_outer, flange_bot_outer, flip=True)

    # Flange underside step (Z=12.0, R=36.0 -> R=29.0, -Z outward)
    spigot_top_outer = make_ring_at(29.0, 12.0)
    _bridge_rings(mesh, flange_bot_outer, spigot_top_outer, flip=True)

    # Male spigot outer wall Z=12.0 -> Z=0.0 with 40°/30°/30° lugs at Z=4.40..8.00 (+e_r outward)
    z_levels = [12.0, 8.00, 7.85, 4.55, 4.40, 0.0]
    prev_ring = spigot_top_outer
    for zv in z_levels[1:]:
        cur_ring = [
            mesh.add_vertex(
                _male_spigot_outer_r(deg, zv) * math.cos(math.radians(deg)),
                _male_spigot_outer_r(deg, zv) * math.sin(math.radians(deg)),
                zv,
            )
            for deg in angles
        ]
        _bridge_rings(mesh, prev_ring, cur_ring, flip=True)
        prev_ring = cur_ring

    # Spigot end-face Z=0.0..0.8 (R=29.0 -> 28.0 -> 27.8 -> 25.2 -> 25.0 -> 24.0) with ZJC-BUS-6 pad pockets (-Z outward)
    r_steps = [28.0, 27.8, 25.2, 25.0, 24.0]
    for rv in r_steps:
        cur_ring = [
            mesh.add_vertex(
                rv * math.cos(math.radians(deg)),
                rv * math.sin(math.radians(deg)),
                _pad_pocket_z(deg, rv),
            )
            for deg in angles
        ]
        _bridge_rings(mesh, prev_ring, cur_ring, flip=True)
        prev_ring = cur_ring

    # Spigot inner bore wall R=24.0 (Z=0.0 -> Z=12.0 -> connects to bot_mid_ring, -e_r inward into bore)
    _bridge_rings(mesh, prev_ring, bot_mid_ring, flip=True)

    return mesh


# ---------------------------------------------------------------------------
# Family C2: Cognitive Brain Puck (74 x 74 x 44 mm exact)
# ---------------------------------------------------------------------------


def build_cognitive_brain_puck(spec: dict[str, Any]) -> IndexedMesh:
    """74x74x44 mm Cognitive Brain Puck with 9-petal crown, central button well, Ø44x18 cavity & spigot."""
    mesh = IndexedMesh()
    n_circ = 360
    angles = [360.0 * i / n_circ for i in range(n_circ)]

    # Internal bore & cavity (from bottom Z=0.0 up to cavity roof Z=30.0):
    # Pole at center of cavity roof (0, 0, 30.0)
    cav_apex = mesh.add_vertex(0.0, 0.0, 30.0)

    def make_ring(r: float, z: float) -> list[int]:
        return [
            mesh.add_vertex(r * math.cos(math.radians(a)), r * math.sin(math.radians(a)), z)
            for a in angles
        ]

    # Cavity roof R=0 -> R=22.0 at Z=30.0 (downward-facing normal)
    cav_roof = make_ring(22.0, 30.0)
    for i in range(n_circ):
        mesh.add_tri(cav_apex, cav_roof[(i + 1) % n_circ], cav_roof[i])

    # Cavity wall R=22.0 from Z=30.0 down to Z=12.0
    cav_wall_bot = make_ring(22.0, 12.0)
    _bridge_rings(mesh, cav_roof, cav_wall_bot, flip=False)

    # Step outward from R=22.0 to spigot bore R=24.0 at Z=12.0
    spig_bore_top = make_ring(24.0, 12.0)
    _bridge_rings(mesh, cav_wall_bot, spig_bore_top, flip=False)

    # Spigot inner bore R=24.0 from Z=12.0 down to Z=0.0
    spig_bore_bot = make_ring(24.0, 0.0)
    _bridge_rings(mesh, spig_bore_top, spig_bore_bot, flip=False)

    # Spigot bottom face with ZJC-BUS-6 pad pockets (R=24.0 -> 29.0)
    prev_ring = spig_bore_bot
    for rv in [25.0, 25.2, 27.8, 28.0, 29.0]:
        cur = [
            mesh.add_vertex(
                rv * math.cos(math.radians(deg)),
                rv * math.sin(math.radians(deg)),
                _pad_pocket_z(deg, rv),
            )
            for deg in angles
        ]
        _bridge_rings(mesh, prev_ring, cur, flip=False)
        prev_ring = cur

    # Male spigot outer wall Z=0.0 -> 12.0 with lugs
    for zv in [4.40, 4.55, 7.85, 8.00, 12.0]:
        cur = [
            mesh.add_vertex(
                _male_spigot_outer_r(deg, zv) * math.cos(math.radians(deg)),
                _male_spigot_outer_r(deg, zv) * math.sin(math.radians(deg)),
                zv,
            )
            for deg in angles
        ]
        _bridge_rings(mesh, prev_ring, cur, flip=False)
        prev_ring = cur

    # Hermit-shell body Z=12.0 -> Z=22.0, expanding to exact circular R=37.00 mm (74.00x74.00 mm) at Z=18.0
    # Slight 9-lobe sculpting above Z=19.0 while keeping X,Y extrema exact ±37.00 mm
    body_profiles = [
        (12.0, 34.0, 0.0),
        (15.0, 36.2, 0.0),
        (18.0, 37.0, 0.0),   # Exact 74.00 x 74.00 mm equatorial grip bezel
        (21.0, 36.4, 0.4),   # Subtle 9-lobe ribs (max 36.8 < 37.0)
        (24.0, 35.0, 0.5),
        (27.0, 32.8, 0.5),
        (30.0, 30.0, 0.4),
    ]
    for zv, r_base, r_amp in body_profiles:
        cur = []
        for deg in angles:
            rad = math.radians(deg)
            rr = r_base + r_amp * math.cos(9.0 * rad)
            cur.append(mesh.add_vertex(rr * math.cos(rad), rr * math.sin(rad), zv))
        _bridge_rings(mesh, prev_ring, cur, flip=False)
        prev_ring = cur

    # Top crown dome from R=30.0 down to R=0.0 with exact peak Z=44.00 mm at crown crest ring (r=9.0 mm)
    # Central Ø12 mm button well (r<=6.0) at Z=42.00 mm, 9-petal crown recesses (-1.2 mm) at r in [12, 28].
    def crown_z(r: float, deg: float) -> float:
        # Smooth baseline peaking at r=9.0 -> Z=44.00 mm, tapering to Z=30.0 at r=30.0
        if r <= 9.0:
            z_base = 44.00
        else:
            t = (r - 9.0) / 21.0  # 0 at r=9, 1 at r=30
            z_base = 30.0 + 14.0 * math.sqrt(max(0.0, 1.0 - t * t))

        # Central button well: r <= 6.0 recessed by -2.0 mm (transition r in [5.5, 7.0])
        if r <= 5.5:
            z_base -= 2.0
        elif r < 7.0:
            z_base -= 2.0 * (7.0 - r) / 1.5

        # 9-petal crown recesses: r in [12.0, 27.5], angular lobes
        if 12.0 < r < 27.5:
            rw = math.sin(math.pi * (r - 12.0) / 15.5) ** 0.7
            ang_lobe = max(0.0, math.cos(9.0 * math.radians(deg))) ** 2
            z_base -= 1.2 * rw * ang_lobe
        return z_base

    r_crown_steps = [
        28.5, 27.0, 25.0, 23.0, 21.0, 19.0, 17.0, 15.0, 13.0, 11.5,
        9.5, 9.0, 8.0, 7.0, 5.5, 4.0, 2.0,
    ]
    for rv in r_crown_steps:
        cur = [
            mesh.add_vertex(
                rv * math.cos(math.radians(deg)),
                rv * math.sin(math.radians(deg)),
                crown_z(rv, deg),
            )
            for deg in angles
        ]
        _bridge_rings(mesh, prev_ring, cur, flip=False)
        prev_ring = cur

    top_center = mesh.add_vertex(0.0, 0.0, crown_z(0.0, 0.0))
    for i in range(n_circ):
        mesh.add_tri(prev_ring[i], prev_ring[(i + 1) % n_circ], top_center)

    return mesh


# ---------------------------------------------------------------------------
# Family C3: Sensory Head Dome (74 x 74 x 64 mm exact)
# ---------------------------------------------------------------------------


def build_sensory_head_dome(spec: dict[str, Any]) -> IndexedMesh:
    """74x74x64 mm Sensory Head Dome with stereo lens recesses, 6x acoustic grille, 2x4 Braille dots & spigot."""
    mesh = IndexedMesh()
    n_circ = 540  # 0.67° resolution (0.43 mm surface pitch)
    angles = [360.0 * i / n_circ for i in range(n_circ)]

    def make_ring(r: float, z: float) -> list[int]:
        return [
            mesh.add_vertex(r * math.cos(math.radians(a)), r * math.sin(math.radians(a)), z)
            for a in angles
        ]

    # Internal cavity: R_in = 28.0 mm from Z=12.0 to Z=55.0
    cav_apex = mesh.add_vertex(0.0, 0.0, 55.0)
    cav_top_ring = make_ring(24.0, 55.0)
    for i in range(n_circ):
        mesh.add_tri(cav_apex, cav_top_ring[(i + 1) % n_circ], cav_top_ring[i])

    cav_shoulder = make_ring(28.0, 50.0)
    _bridge_rings(mesh, cav_top_ring, cav_shoulder, flip=False)

    cav_bot = make_ring(28.0, 12.0)
    _bridge_rings(mesh, cav_shoulder, cav_bot, flip=False)

    # Step inward to spigot bore R=24.0 at Z=12.0
    spig_bore_top = make_ring(24.0, 12.0)
    _bridge_rings(mesh, cav_bot, spig_bore_top, flip=False)

    spig_bore_bot = make_ring(24.0, 0.0)
    _bridge_rings(mesh, spig_bore_top, spig_bore_bot, flip=False)

    # Spigot bottom face with ZJC-BUS-6 pad pockets (R=24.0 -> 29.0)
    prev_ring = spig_bore_bot
    for rv in [25.0, 25.2, 27.8, 28.0, 29.0]:
        cur = [
            mesh.add_vertex(
                rv * math.cos(math.radians(deg)),
                rv * math.sin(math.radians(deg)),
                _pad_pocket_z(deg, rv),
            )
            for deg in angles
        ]
        _bridge_rings(mesh, prev_ring, cur, flip=False)
        prev_ring = cur

    # Male spigot outer wall Z=0.0 -> 12.0
    for zv in [4.40, 4.55, 7.85, 8.00, 12.0]:
        cur = [
            mesh.add_vertex(
                _male_spigot_outer_r(deg, zv) * math.cos(math.radians(deg)),
                _male_spigot_outer_r(deg, zv) * math.sin(math.radians(deg)),
                zv,
            )
            for deg in angles
        ]
        _bridge_rings(mesh, prev_ring, cur, flip=False)
        prev_ring = cur

    # Head dome outer profile Z=12.0 -> Z=64.0
    # Cylindrical band Z in [15.0, 38.0] at R = 37.00 mm (74.00 x 74.00 mm exact),
    # Ellipsoidal dome cap Z in [38.0, 64.0] tapering to R = 0 at Z = 64.00 mm.
    def base_head_r(z: float) -> float:
        if z < 15.0:
            t = (z - 12.0) / 3.0
            return 34.0 + 3.0 * math.sin(t * math.pi * 0.5)
        if z <= 38.0:
            return 37.0
        t = (z - 38.0) / 26.0
        return 37.0 * math.sqrt(max(0.0, 1.0 - t * t))

    def head_disp(deg: float, z: float, r_base: float) -> float:
        rad = math.radians(deg)
        x = r_base * math.cos(rad)
        y = r_base * math.sin(rad)
        if y <= 5.0:
            return 0.0  # Only displace front +Y face

        disp = 0.0
        # 1. Dual Ø14 mm stereo lens pockets (X=±15.0, Z=36.0, 30 mm IPD) + Ø10 mm inner 5 mm step
        for lx in (-15.0, 15.0):
            d_lens = math.hypot(x - lx, z - 36.0)
            if d_lens < 7.0:
                if d_lens <= 5.0:
                    disp = min(disp, -5.0)
                elif d_lens < 5.6:
                    disp = min(disp, -5.0 + 2.0 * (d_lens - 5.0) / 0.6)
                elif d_lens <= 6.4:
                    disp = min(disp, -3.0)
                else:
                    disp = min(disp, -3.0 * (7.0 - d_lens) / 0.6)

        # 2. 6x vertical acoustic grille slots (Z in [18.0, 27.0], X at -10,-6,-2,2,6,10)
        if 17.6 <= z <= 27.4:
            zw = 1.0
            if z < 18.2:
                zw = (z - 17.6) / 0.6
            elif z > 26.8:
                zw = (27.4 - z) / 0.6
            for gx in (-10.0, -6.0, -2.0, 2.0, 6.0, 10.0):
                dx = abs(x - gx)
                if dx < 1.1:
                    xw = 1.0 if dx <= 0.7 else (1.1 - dx) / 0.4
                    disp = min(disp, -1.2 * xw * zw)

        # 3. 2x4 raised Braille tactile dots (X = ±1.25, ±3.75; Z = 49.0, 51.5; Ø1.5 mm, +0.6 mm relief)
        for bx in (-3.75, -1.25, 1.25, 3.75):
            for bz in (49.0, 51.5):
                db = math.hypot(x - bx, z - bz)
                if db < 0.95:
                    if db <= 0.55:
                        disp = max(disp, 0.6)
                    else:
                        disp = max(disp, 0.6 * (0.95 - db) / 0.40)

        return disp

    # Dense Z-rings clustered around grille (17..28), lenses (29..43), and Braille (47..53)
    zs_outer: list[float] = [12.0, 13.5, 15.0, 16.5]
    zs_outer.extend(np.linspace(17.4, 27.6, 20).tolist())
    zs_outer.extend(np.linspace(28.5, 43.2, 42).tolist())
    zs_outer.extend(np.linspace(44.5, 47.5, 4).tolist())
    zs_outer.extend(np.linspace(48.0, 52.6, 16).tolist())
    zs_outer.extend(np.linspace(53.5, 62.5, 10).tolist())
    zs_outer = sorted(set(round(float(z), 4) for z in zs_outer))

    for zv in zs_outer:
        rb = base_head_r(zv)
        cur = []
        for deg in angles:
            rad = math.radians(deg)
            rr = rb + head_disp(deg, zv, rb)
            cur.append(mesh.add_vertex(rr * math.cos(rad), rr * math.sin(rad), zv))
        _bridge_rings(mesh, prev_ring, cur, flip=False)
        prev_ring = cur

    # Smooth dome cap closing up to exact Z = 64.00 mm
    for rv in [6.0, 3.0]:
        t = rv / 37.0
        zv = 38.0 + 26.0 * math.sqrt(max(0.0, 1.0 - t * t))
        cur = make_ring(rv, zv)
        _bridge_rings(mesh, prev_ring, cur, flip=False)
        prev_ring = cur

    head_apex = mesh.add_vertex(0.0, 0.0, 64.0)
    for i in range(n_circ):
        mesh.add_tri(prev_ring[i], prev_ring[(i + 1) % n_circ], head_apex)

    return mesh


# ---------------------------------------------------------------------------
# Master Builder
# ---------------------------------------------------------------------------


BUILDERS = {
    "jewelry_case_tray": build_jewelry_case_tray,
    "jewelry_case_lid": build_jewelry_case_lid,
    "torso_docking_hub": build_torso_docking_hub,
    "cognitive_brain_puck": build_cognitive_brain_puck,
    "sensory_head_dome": build_sensory_head_dome,
    "limb_spine_coupler_ring": build_limb_spine_coupler_ring,
}


def build_all_stls(
    spec_or_path: dict[str, Any] | Path | str,
    out_dir: Path | str,
) -> dict[str, dict[str, Any]]:
    """Build and write all 6 binary STL files; return per-part summary metrics."""
    if isinstance(spec_or_path, (str, Path)):
        spec = json.loads(Path(spec_or_path).read_text(encoding="utf-8"))
    else:
        spec = spec_or_path

    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    results: dict[str, dict[str, Any]] = {}
    for part in spec["parts"]:
        name = part["name"]
        mesh = BUILDERS[name](spec)
        verts, tris = mesh.to_arrays()
        stl_file = out_path / f"{name}.stl"
        metrics = write_binary_stl(verts, tris, stl_file)
        results[name] = metrics
    return results


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    summary = build_all_stls(root / "cad" / "cad_spec.json", root / "cad" / "stl")
    print(json.dumps(summary, indent=2))
