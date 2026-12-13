"""Pure-stdlib closed-manifold B-rep CAD kernel and binary STL verifier.

Implements three topologically watertight 2-manifold mesh builders with zero
mesh-boolean CSG cracks:
1. Conformal thick-shell grid builder (make_shell_grid_solid)
2. Eberly bridge-slit + ear-clipping 2D polygon-with-holes extruder
3. Conformal 3-zone U-clevis manifold builder (make_u_clevis_solid)

Includes binary STL serialization and full topological/geometric verification.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import math
from pathlib import Path
import struct
from typing import Callable, Sequence

Vec2 = tuple[float, float]
Vec3 = tuple[float, float, float]


@dataclass(frozen=True)
class MeshReport:
    """Topological and geometric verification report for a binary STL mesh."""

    triangle_count: int
    vertex_count: int
    edge_count: int
    open_edges: int
    non_manifold_edges: int
    degenerate_triangles: int
    signed_volume_mm3: float
    surface_area_mm2: float
    bbox_min: Vec3
    bbox_max: Vec3
    euler_characteristic: int
    expected_file_bytes: int
    actual_file_bytes: int
    header_text: str
    is_watertight: bool


def _sub3(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross3(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _dot3(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norm3(v: Vec3) -> float:
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _normalize3(v: Vec3) -> Vec3:
    n = _norm3(v)
    if n <= 1e-15:
        return (0.0, 0.0, 0.0)
    return (v[0] / n, v[1] / n, v[2] / n)


class SolidMesh:
    """Indexed triangle mesh representing a closed 2-manifold solid in millimeters."""

    def __init__(self) -> None:
        self.vertices: list[Vec3] = []
        self.faces: list[tuple[int, int, int]] = []

    def add_vertex(self, x: float, y: float, z: float) -> int:
        idx = len(self.vertices)
        self.vertices.append((float(x), float(y), float(z)))
        return idx

    def add_triangle(self, a: int, b: int, c: int) -> None:
        if a == b or b == c or c == a:
            raise ValueError(f"Degenerate triangle vertex indices: {(a, b, c)}")
        self.faces.append((a, b, c))

    def add_quad(self, a: int, b: int, c: int, d: int) -> None:
        """Emit two CCW triangles (a, b, c) and (a, c, d)."""
        self.add_triangle(a, b, c)
        self.add_triangle(a, c, d)

    def translated(self, dx: float, dy: float, dz: float) -> SolidMesh:
        out = SolidMesh()
        out.vertices = [(x + dx, y + dy, z + dz) for x, y, z in self.vertices]
        out.faces = list(self.faces)
        return out

    def rotated_x(self, angle_deg: float) -> SolidMesh:
        rad = math.radians(angle_deg)
        c, s = math.cos(rad), math.sin(rad)
        out = SolidMesh()
        out.vertices = [(x, c * y - s * z, s * y + c * z) for x, y, z in self.vertices]
        out.faces = list(self.faces)
        return out

    def rotated_y(self, angle_deg: float) -> SolidMesh:
        rad = math.radians(angle_deg)
        c, s = math.cos(rad), math.sin(rad)
        out = SolidMesh()
        out.vertices = [(c * x + s * z, y, -s * x + c * z) for x, y, z in self.vertices]
        out.faces = list(self.faces)
        return out

    def rotated_z(self, angle_deg: float) -> SolidMesh:
        rad = math.radians(angle_deg)
        c, s = math.cos(rad), math.sin(rad)
        out = SolidMesh()
        out.vertices = [(c * x - s * y, s * x + c * y, z) for x, y, z in self.vertices]
        out.faces = list(self.faces)
        return out

    def merge_disjoint(self, other: SolidMesh) -> None:
        """Merge a strictly non-touching SolidMesh into self."""
        offset = len(self.vertices)
        self.vertices.extend(other.vertices)
        for a, b, c in other.faces:
            self.faces.append((a + offset, b + offset, c + offset))

    def to_stl_bytes(
        self,
        header_text: str = "zoe-gentle-stride preclinical research CAD",
    ) -> bytes:
        if "/home/" in header_text or "\\Users\\" in header_text:
            raise ValueError("header_text must not contain local user home paths")
        header_bytes = header_text.encode("ascii", "replace")[:80].ljust(80, b"\x00")
        chunks = [header_bytes, struct.pack("<I", len(self.faces))]
        verts = self.vertices
        for a, b, c in self.faces:
            va = verts[a]
            vb = verts[b]
            vc = verts[c]
            n = _normalize3(_cross3(_sub3(vb, va), _sub3(vc, va)))
            chunks.append(
                struct.pack(
                    "<12fH",
                    n[0],
                    n[1],
                    n[2],
                    va[0],
                    va[1],
                    va[2],
                    vb[0],
                    vb[1],
                    vb[2],
                    vc[0],
                    vc[1],
                    vc[2],
                    0,
                )
            )
        return b"".join(chunks)

    def write_stl(
        self,
        path: Path | str,
        header_text: str = "zoe-gentle-stride preclinical research CAD",
    ) -> MeshReport:
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        data = self.to_stl_bytes(header_text=header_text)
        out_path.write_bytes(data)
        return verify_stl_mesh(data)


def verify_stl_mesh(stl_bytes_or_path: bytes | bytearray | Path | str) -> MeshReport:
    """Verify binary STL structure, watertightness, manifoldness, and positive volume."""
    if isinstance(stl_bytes_or_path, (Path, str)):
        data = Path(stl_bytes_or_path).read_bytes()
    else:
        data = bytes(stl_bytes_or_path)

    actual_bytes = len(data)
    if actual_bytes < 84:
        return MeshReport(
            triangle_count=0,
            vertex_count=0,
            edge_count=0,
            open_edges=0,
            non_manifold_edges=0,
            degenerate_triangles=0,
            signed_volume_mm3=0.0,
            surface_area_mm2=0.0,
            bbox_min=(0.0, 0.0, 0.0),
            bbox_max=(0.0, 0.0, 0.0),
            euler_characteristic=0,
            expected_file_bytes=84,
            actual_file_bytes=actual_bytes,
            header_text="",
            is_watertight=False,
        )

    header_text = data[:80].split(b"\x00", 1)[0].decode("ascii", "replace").strip()
    tri_count = struct.unpack_from("<I", data, 80)[0]
    expected_bytes = 84 + 50 * tri_count

    if tri_count == 0 or actual_bytes != expected_bytes:
        return MeshReport(
            triangle_count=tri_count,
            vertex_count=0,
            edge_count=0,
            open_edges=0,
            non_manifold_edges=0,
            degenerate_triangles=0,
            signed_volume_mm3=0.0,
            surface_area_mm2=0.0,
            bbox_min=(0.0, 0.0, 0.0),
            bbox_max=(0.0, 0.0, 0.0),
            euler_characteristic=0,
            expected_file_bytes=expected_bytes,
            actual_file_bytes=actual_bytes,
            header_text=header_text,
            is_watertight=False,
        )

    vert_map: dict[bytes, int] = {}
    dir_edges: Counter[tuple[int, int]] = Counter()
    undir_edges: Counter[tuple[int, int]] = Counter()

    degen = 0
    vol6 = 0.0
    area_sum = 0.0
    min_x = float("inf")
    min_y = float("inf")
    min_z = float("inf")
    max_x = float("-inf")
    max_y = float("-inf")
    max_z = float("-inf")

    for t_idx in range(tri_count):
        off = 84 + t_idx * 50
        raw_v0 = data[off + 12 : off + 24]
        raw_v1 = data[off + 24 : off + 36]
        raw_v2 = data[off + 36 : off + 48]

        i0 = vert_map.get(raw_v0)
        if i0 is None:
            i0 = len(vert_map)
            vert_map[raw_v0] = i0
        i1 = vert_map.get(raw_v1)
        if i1 is None:
            i1 = len(vert_map)
            vert_map[raw_v1] = i1
        i2 = vert_map.get(raw_v2)
        if i2 is None:
            i2 = len(vert_map)
            vert_map[raw_v2] = i2

        x0, y0, z0, x1, y1, z1, x2, y2, z2 = struct.unpack_from("<9f", data, off + 12)
        coords = (x0, y0, z0, x1, y1, z1, x2, y2, z2)
        if not all(math.isfinite(c) for c in coords):
            degen += 1
            continue

        min_x = min(min_x, x0, x1, x2)
        min_y = min(min_y, y0, y1, y2)
        min_z = min(min_z, z0, z1, z2)
        max_x = max(max_x, x0, x1, x2)
        max_y = max(max_y, y0, y1, y2)
        max_z = max(max_z, z0, z1, z2)

        v0 = (x0, y0, z0)
        v1 = (x1, y1, z1)
        v2 = (x2, y2, z2)
        cross = _cross3(_sub3(v1, v0), _sub3(v2, v0))
        area = 0.5 * _norm3(cross)
        if len({i0, i1, i2}) < 3 or area < 1e-10:
            degen += 1
        else:
            area_sum += area
            vol6 += _dot3(v0, _cross3(v1, v2))

        for a, b in ((i0, i1), (i1, i2), (i2, i0)):
            dir_edges[(a, b)] += 1
            undir_edges[(a, b) if a < b else (b, a)] += 1

    open_edges = sum(1 for c in undir_edges.values() if c == 1)
    non_manifold_edges = sum(1 for c in undir_edges.values() if c > 2) + sum(
        1 for c in dir_edges.values() if c > 1
    )
    signed_volume_mm3 = vol6 / 6.0
    v_count = len(vert_map)
    e_count = len(undir_edges)
    euler = v_count - e_count + tri_count

    if not math.isfinite(min_x):
        bbox_min = (0.0, 0.0, 0.0)
        bbox_max = (0.0, 0.0, 0.0)
    else:
        bbox_min = (min_x, min_y, min_z)
        bbox_max = (max_x, max_y, max_z)

    is_watertight = (
        actual_bytes == expected_bytes
        and tri_count > 0
        and open_edges == 0
        and non_manifold_edges == 0
        and degen == 0
        and signed_volume_mm3 > 0.0
    )

    return MeshReport(
        triangle_count=tri_count,
        vertex_count=v_count,
        edge_count=e_count,
        open_edges=open_edges,
        non_manifold_edges=non_manifold_edges,
        degenerate_triangles=degen,
        signed_volume_mm3=signed_volume_mm3,
        surface_area_mm2=area_sum,
        bbox_min=bbox_min,
        bbox_max=bbox_max,
        euler_characteristic=euler,
        expected_file_bytes=expected_bytes,
        actual_file_bytes=actual_bytes,
        header_text=header_text,
        is_watertight=is_watertight,
    )


# ---------------------------------------------------------------------------
# 1. Conformal Thick Shell Grid Builder
# ---------------------------------------------------------------------------

def _validate_no_checkerboard(
    solid_mask: Sequence[Sequence[bool]],
    nu: int,
    nv: int,
    periodic_u: bool,
) -> None:
    u_limit = nu if periodic_u else nu - 1
    for i in range(u_limit):
        i1 = (i + 1) % nu
        for j in range(nv - 1):
            a = bool(solid_mask[i][j])
            b = bool(solid_mask[i1][j])
            c = bool(solid_mask[i][j + 1])
            d = bool(solid_mask[i1][j + 1])
            if a == d and b == c and a != b:
                raise ValueError(
                    f"Non-manifold checkerboard pinch at cell ({i}, {j}); adjust mask"
                )


def make_shell_grid_solid(
    nu: int,
    nv: int,
    solid_mask: Sequence[Sequence[bool]],
    pt_out: Callable[[int, int], Vec3],
    pt_in: Callable[[int, int], Vec3],
    periodic_u: bool = True,
) -> SolidMesh:
    """Build a closed 2-manifold thick shell from a boolean cell grid.

    Convention: du x dv must align with (pt_out - pt_in) everywhere.
    """
    if nu < 3 or nv < 1:
        raise ValueError("nu must be >= 3 and nv >= 1")
    if len(solid_mask) != nu or any(len(row) != nv for row in solid_mask):
        raise ValueError("solid_mask dimensions must match (nu, nv)")

    _validate_no_checkerboard(solid_mask, nu, nv, periodic_u)

    nu_pts = nu if periodic_u else nu + 1
    nv_pts = nv + 1

    mesh = SolidMesh()
    out_idx: list[list[int]] = [[-1] * nv_pts for _ in range(nu_pts)]
    in_idx: list[list[int]] = [[-1] * nv_pts for _ in range(nu_pts)]

    def get_out(i: int, j: int) -> int:
        ii = i % nu if periodic_u else i
        idx = out_idx[ii][j]
        if idx < 0:
            idx = mesh.add_vertex(*pt_out(ii, j))
            out_idx[ii][j] = idx
        return idx

    def get_in(i: int, j: int) -> int:
        ii = i % nu if periodic_u else i
        idx = in_idx[ii][j]
        if idx < 0:
            idx = mesh.add_vertex(*pt_in(ii, j))
            in_idx[ii][j] = idx
        return idx

    def is_solid(i: int, j: int) -> bool:
        if j < 0 or j >= nv:
            return False
        if periodic_u:
            return bool(solid_mask[i % nu][j])
        if i < 0 or i >= nu:
            return False
        return bool(solid_mask[i][j])

    for i in range(nu):
        if not any(solid_mask[i]):
            continue
        i1 = (i + 1) % nu if periodic_u else (i + 1)
        for j in range(nv):
            if not solid_mask[i][j]:
                continue
            j1 = j + 1
            po00 = get_out(i, j)
            po10 = get_out(i1, j)
            po11 = get_out(i1, j1)
            po01 = get_out(i, j1)

            pi00 = get_in(i, j)
            pi10 = get_in(i1, j)
            pi11 = get_in(i1, j1)
            pi01 = get_in(i, j1)

            # Outer and inner faces
            mesh.add_quad(po00, po10, po11, po01)
            mesh.add_quad(pi00, pi01, pi11, pi10)

            # Side boundary walls where neighbor is empty
            if not is_solid(i, j - 1):
                mesh.add_quad(pi00, pi10, po10, po00)
            if not is_solid(i, j + 1):
                mesh.add_quad(po01, po11, pi11, pi01)
            if not is_solid(i - 1, j):
                mesh.add_quad(po00, po01, pi01, pi00)
            if not is_solid(i + 1, j):
                mesh.add_quad(pi10, pi11, po11, po10)

    return mesh


# ---------------------------------------------------------------------------
# 2. Planar Polygon-with-Holes Extrusion (Eberly Bridge + Ear Clipping)
# ---------------------------------------------------------------------------

def signed_area_2d(loop: Sequence[Vec2]) -> float:
    """Return signed 2D shoelace area (positive if CCW, negative if CW)."""
    n = len(loop)
    if n < 3:
        return 0.0
    total = 0.0
    for i in range(n):
        x1, y1 = loop[i]
        x2, y2 = loop[(i + 1) % n]
        total += x1 * y2 - x2 * y1
    return 0.5 * total


def _cross2d(a: Vec2, b: Vec2, c: Vec2) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _point_in_triangle_2d(p: Vec2, a: Vec2, b: Vec2, c: Vec2) -> bool:
    c1 = _cross2d(a, b, p)
    c2 = _cross2d(b, c, p)
    c3 = _cross2d(c, a, p)
    return c1 >= -1e-11 and c2 >= -1e-11 and c3 >= -1e-11


def _same_pt2(a: Vec2, b: Vec2, tol: float = 1e-10) -> bool:
    return abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol


def _merge_holes_into_outer(
    outer_ccw: Sequence[Vec2],
    holes_cw: Sequence[Sequence[Vec2]],
) -> tuple[list[Vec2], list[int], list[list[int]]]:
    """Merge CW holes into a CCW outer loop via Eberly horizontal +x bridges."""
    pts: list[Vec2] = [(float(x), float(y)) for x, y in outer_ccw]
    outer_ring: list[int] = list(range(len(pts)))
    boundary_loops: list[list[int]] = [list(outer_ring)]

    hole_entries: list[tuple[float, list[int]]] = []
    for hole in holes_cw:
        start = len(pts)
        for x, y in hole:
            pts.append((float(x), float(y)))
        h_indices = list(range(start, len(pts)))
        boundary_loops.append(h_indices)
        max_x = max(pts[idx][0] for idx in h_indices)
        hole_entries.append((max_x, h_indices))

    # Process rightmost hole first (Eberly invariant)
    hole_entries.sort(key=lambda item: item[0], reverse=True)

    for _, h_indices in hole_entries:
        h_pos = max(range(len(h_indices)), key=lambda k: (pts[h_indices[k]][0], pts[h_indices[k]][1]))
        m_idx = h_indices[h_pos]
        mx, my = pts[m_idx]

        # Find closest +x ray intersection with current outer_ring
        best_ix = float("inf")
        best_edge_pos = -1
        n_ring = len(outer_ring)
        for r_pos in range(n_ring):
            ia = outer_ring[r_pos]
            ib = outer_ring[(r_pos + 1) % n_ring]
            ax, ay = pts[ia]
            bx, by = pts[ib]
            if (ay <= my < by) or (by <= my < ay):
                t = (my - ay) / (by - ay)
                ix = ax + t * (bx - ax)
                if ix >= mx - 1e-11 and ix < best_ix:
                    best_ix = ix
                    best_edge_pos = r_pos

        if best_edge_pos < 0:
            raise ValueError("Hole does not lie strictly inside outer polygon")

        ia = outer_ring[best_edge_pos]
        ib = outer_ring[(best_edge_pos + 1) % n_ring]
        p_pos = best_edge_pos if pts[ia][0] >= pts[ib][0] else (best_edge_pos + 1) % n_ring
        p_idx = outer_ring[p_pos]
        p_pt = pts[p_idx]
        i_pt = (best_ix, my)

        # Check all reflex vertices inside triangle (M, I, P)
        best_vis_pos = p_pos
        best_angle = float("inf")
        best_dist2 = float("inf")
        for r_pos in range(n_ring):
            v_idx = outer_ring[r_pos]
            if v_idx == p_idx:
                continue
            v_pt = pts[v_idx]
            if _same_pt2(v_pt, p_pt):
                continue
            prev_pt = pts[outer_ring[(r_pos - 1) % n_ring]]
            next_pt = pts[outer_ring[(r_pos + 1) % n_ring]]
            # Reflex check in CCW ring: cross < 0
            if _cross2d(prev_pt, v_pt, next_pt) >= -1e-12:
                continue
            # Check inside triangle (M, I, P)
            tri_area = _cross2d((mx, my), i_pt, p_pt)
            if abs(tri_area) <= 1e-12:
                continue
            a, b, c = ((mx, my), i_pt, p_pt) if tri_area > 0 else ((mx, my), p_pt, i_pt)
            if _point_in_triangle_2d(v_pt, a, b, c):
                dx = v_pt[0] - mx
                dy = v_pt[1] - my
                ang = abs(math.atan2(dy, dx))
                d2 = dx * dx + dy * dy
                if ang < best_angle - 1e-12 or (abs(ang - best_angle) <= 1e-12 and d2 < best_dist2):
                    best_angle = ang
                    best_dist2 = d2
                    best_vis_pos = r_pos

        vis_idx = outer_ring[best_vis_pos]
        rotated_hole = h_indices[h_pos:] + h_indices[:h_pos]
        inserted = rotated_hole + [m_idx, vis_idx]
        outer_ring = outer_ring[: best_vis_pos + 1] + inserted + outer_ring[best_vis_pos + 1 :]

    return pts, outer_ring, boundary_loops


def _ear_clip_ring(pts: Sequence[Vec2], ring_init: Sequence[int]) -> list[tuple[int, int, int]]:
    """Triangulate a simple (possibly bridge-slit) CCW ring via ear clipping."""
    ring = list(ring_init)
    tris: list[tuple[int, int, int]] = []
    guard = 0
    max_iters = max(16, len(ring) * len(ring))

    while len(ring) > 3 and guard < max_iters:
        guard += 1
        n = len(ring)
        clipped = False
        for i in range(n):
            ia = ring[(i - 1) % n]
            ib = ring[i]
            ic = ring[(i + 1) % n]
            # Collapse zero-area bridge foldback if encountered
            if ia == ic:
                del ring[i]
                clipped = True
                break
            if ia == ib or ib == ic:
                del ring[i]
                clipped = True
                break
            a, b, c = pts[ia], pts[ib], pts[ic]
            area2 = _cross2d(a, b, c)
            if area2 <= 1e-11:
                continue

            contains_other = False
            for j in range(n):
                ij = ring[j]
                if ij in (ia, ib, ic):
                    continue
                pj = pts[ij]
                if _same_pt2(pj, a) or _same_pt2(pj, b) or _same_pt2(pj, c):
                    continue
                if _point_in_triangle_2d(pj, a, b, c):
                    contains_other = True
                    break
            if not contains_other:
                tris.append((ia, ib, ic))
                del ring[i]
                clipped = True
                break

        if not clipped:
            # Relax zero-area bridge collinear vertices if strictly needed
            for i in range(n):
                ia = ring[(i - 1) % n]
                ib = ring[i]
                ic = ring[(i + 1) % n]
                if abs(_cross2d(pts[ia], pts[ib], pts[ic])) <= 1e-11:
                    del ring[i]
                    clipped = True
                    break
            if not clipped:
                raise ValueError("Ear-clipping failed to find a valid ear; check polygon simplicity")

    if len(ring) == 3:
        ia, ib, ic = ring[0], ring[1], ring[2]
        if len({ia, ib, ic}) == 3 and _cross2d(pts[ia], pts[ib], pts[ic]) > 1e-11:
            tris.append((ia, ib, ic))
    return tris


def _triangulate_polygon_with_holes(
    outer_ccw: Sequence[Vec2],
    holes_cw: Sequence[Sequence[Vec2]],
) -> tuple[list[Vec2], list[tuple[int, int, int]], list[list[int]]]:
    if signed_area_2d(outer_ccw) <= 0.0:
        raise ValueError("outer_ccw must have positive CCW signed area")
    for hole in holes_cw:
        if signed_area_2d(hole) >= 0.0:
            raise ValueError("each hole loop must have negative CW signed area")

    if not holes_cw:
        pts = [(float(x), float(y)) for x, y in outer_ccw]
        ring = list(range(len(pts)))
        tris = _ear_clip_ring(pts, ring)
        return pts, tris, [ring]

    pts, merged_ring, boundary_loops = _merge_holes_into_outer(outer_ccw, holes_cw)
    tris = _ear_clip_ring(pts, merged_ring)
    return pts, tris, boundary_loops


def _map_uvw(u: float, v: float, w: float, axis: str) -> Vec3:
    if axis == "z":
        return (u, v, w)
    if axis == "x":
        return (w, u, v)
    if axis == "y":
        return (v, w, u)
    raise ValueError(f"Unsupported extrusion axis {axis!r}; expected 'x', 'y', or 'z'")


def extrude_polygon_with_holes(
    outer_ccw: Sequence[Vec2],
    holes_cw: Sequence[Sequence[Vec2]],
    z0: float,
    z1: float,
    axis: str = "z",
) -> SolidMesh:
    """Extrude a 2D CCW polygon with CW holes along 'z', 'x', or 'y'."""
    if z1 <= z0:
        raise ValueError("z1 must be strictly greater than z0")

    pts, tris_2d, boundary_loops = _triangulate_polygon_with_holes(outer_ccw, holes_cw)
    m = len(pts)
    mesh = SolidMesh()

    for u, v in pts:
        mesh.add_vertex(*_map_uvw(u, v, z0, axis))
    for u, v in pts:
        mesh.add_vertex(*_map_uvw(u, v, z1, axis))

    # Top cap (+w normal) and bottom cap (-w normal)
    for a, b, c in tris_2d:
        mesh.add_triangle(m + a, m + b, m + c)
        mesh.add_triangle(a, c, b)

    # Side walls along original outer CCW loop and CW hole loops
    for loop in boundary_loops:
        k = len(loop)
        for idx in range(k):
            u_i = loop[idx]
            v_i = loop[(idx + 1) % k]
            mesh.add_quad(u_i, v_i, m + v_i, m + u_i)

    return mesh


# ---------------------------------------------------------------------------
# 3. Conformal 3-Zone U-Clevis Manifold Builder
# ---------------------------------------------------------------------------

def make_u_clevis_solid(
    bot_outer_yz: Sequence[Vec2],
    hole_loops_yz: Sequence[Sequence[Vec2]],
    bridge_yz: Sequence[Vec2],
    seam_count: int,
    x_planes: tuple[float, float, float, float],
) -> SolidMesh:
    """Build a zero-internal-face 3-zone U-clevis solid spanning x_planes=(x0,x1,x2,x3).

    Contract in the YZ plane (u=Y, v=Z, extruded along +X):
    - bot_outer_yz is a CCW loop whose LAST `seam_count` vertices form the seam
      S = [s_0, s_1, ..., s_{k-1}] along z = z_seam (with s_0 -> ... -> s_{k-1}).
    - bridge_yz is a CCW loop whose FIRST `seam_count` vertices are the exact
      reversed seam [s_{k-1}, ..., s_1, s_0].
    - Therefore, splicing bot_outer_yz[:-seam_count+1] + bridge_yz[seam_count-1:]
      produces the exact combined CCW full outer loop with shared vertices!
    """
    x0, x1, x2, x3 = x_planes
    if not (x0 < x1 < x2 < x3):
        raise ValueError("x_planes must satisfy x0 < x1 < x2 < x3")
    if seam_count < 2:
        raise ValueError("seam_count must be >= 2")
    if signed_area_2d(bot_outer_yz) <= 0.0:
        raise ValueError("bot_outer_yz must be CCW")
    if signed_area_2d(bridge_yz) <= 0.0:
        raise ValueError("bridge_yz must be CCW")

    seam_bot = list(bot_outer_yz[-seam_count:])
    seam_bridge_rev = list(reversed(bridge_yz[:seam_count]))
    for p1, p2 in zip(seam_bot, seam_bridge_rev):
        if not _same_pt2(p1, p2, tol=1e-7):
            raise ValueError(f"Seam vertex mismatch between bot_outer_yz and bridge_yz: {p1} vs {p2}")

    # Full outer CCW loop = bot non-seam chain (seam_end .. s_0) + bridge non-seam chain (s_0 .. seam_end)
    # Wait: bot ends with [s_0, ..., s_{k-1}], bridge starts with [s_{k-1}, ..., s_0].
    # So bot[:-seam_count] goes from after s_{k-1} up to before s_0.
    # Including s_0 at start of bridge[seam_count-1:] and s_{k-1} at end of bridge[seam_count-1:] + [bridge[0]]:
    full_outer_yz = (
        list(bot_outer_yz[: len(bot_outer_yz) - seam_count])
        + list(bridge_yz[seam_count - 1 :])
        + [bridge_yz[0]]
    )

    # Triangulate full cheek (for x0, x3) and lower cheek (for x1, x2)
    pts_full, tris_full, loops_full = _triangulate_polygon_with_holes(full_outer_yz, hole_loops_yz)
    pts_bot, tris_bot, loops_bot = _triangulate_polygon_with_holes(bot_outer_yz, hole_loops_yz)

    mesh = SolidMesh()

    # Helper: vertex table per x-plane indexed by exact (round(y, 7), round(z, 7))
    plane_maps: dict[int, dict[tuple[float, float], int]] = {0: {}, 1: {}, 2: {}, 3: {}}
    xs = (x0, x1, x2, x3)

    def v_on_plane(p_idx: int, pt2: Vec2) -> int:
        key = (round(pt2[0], 7), round(pt2[1], 7))
        pmap = plane_maps[p_idx]
        vid = pmap.get(key)
        if vid is None:
            # Map (u=Y, v=Z, w=X) -> (X, Y, Z) via axis="x"
            vid = mesh.add_vertex(xs[p_idx], pt2[0], pt2[1])
            pmap[key] = vid
        return vid

    # 1. X0 (-X outer left cheek) and X3 (+X outer right cheek)
    x0_ids = [v_on_plane(0, p) for p in pts_full]
    x3_ids = [v_on_plane(3, p) for p in pts_full]
    for a, b, c in tris_full:
        mesh.add_triangle(x0_ids[a], x0_ids[c], x0_ids[b])  # normal -X
        mesh.add_triangle(x3_ids[a], x3_ids[b], x3_ids[c])  # normal +X

    # 2. X1 (+X inner left cheek) and X2 (-X inner right cheek)
    x1_ids = [v_on_plane(1, p) for p in pts_bot]
    x2_ids = [v_on_plane(2, p) for p in pts_bot]
    for a, b, c in tris_bot:
        mesh.add_triangle(x1_ids[a], x1_ids[b], x1_ids[c])  # normal +X
        mesh.add_triangle(x2_ids[a], x2_ids[c], x2_ids[b])  # normal -X

    # 3. Hole bore walls across [x0, x1] and [x2, x3]
    for h_loop in loops_bot[1:]:
        k = len(h_loop)
        for idx in range(k):
            p_a = pts_bot[h_loop[idx]]
            p_b = pts_bot[h_loop[(idx + 1) % k]]
            mesh.add_quad(v_on_plane(0, p_a), v_on_plane(0, p_b), v_on_plane(1, p_b), v_on_plane(1, p_a))
            mesh.add_quad(v_on_plane(2, p_a), v_on_plane(2, p_b), v_on_plane(3, p_b), v_on_plane(3, p_a))

    # 4. Lower cheek outer perimeter walls (all bot_outer_yz edges EXCEPT the seam edges)
    n_bot_outer = len(bot_outer_yz)
    seam_start_pos = n_bot_outer - seam_count
    # Seam edges are (seam_start_pos + j) -> (seam_start_pos + j + 1) for j in 0..seam_count-2
    bot_seam_edge_indices = set(range(seam_start_pos, n_bot_outer - 1))
    for idx in range(n_bot_outer):
        if idx in bot_seam_edge_indices:
            continue
        p_a = bot_outer_yz[idx]
        p_b = bot_outer_yz[(idx + 1) % n_bot_outer]
        mesh.add_quad(v_on_plane(0, p_a), v_on_plane(0, p_b), v_on_plane(1, p_b), v_on_plane(1, p_a))
        mesh.add_quad(v_on_plane(2, p_a), v_on_plane(2, p_b), v_on_plane(3, p_b), v_on_plane(3, p_a))

    # 5. Upper bridge outer perimeter walls spanning [x0, x1], [x1, x2], [x2, x3]
    # Bridge edges EXCEPT seam edges (0 .. seam_count - 2)
    n_bridge = len(bridge_yz)
    bridge_seam_edge_indices = set(range(0, seam_count - 1))
    for idx in range(n_bridge):
        if idx in bridge_seam_edge_indices:
            continue
        p_a = bridge_yz[idx]
        p_b = bridge_yz[(idx + 1) % n_bridge]
        for p_lo, p_hi in ((0, 1), (1, 2), (2, 3)):
            mesh.add_quad(
                v_on_plane(p_lo, p_a),
                v_on_plane(p_lo, p_b),
                v_on_plane(p_hi, p_b),
                v_on_plane(p_hi, p_a),
            )

    # 6. Bridge underside floor along the seam across [x1, x2]
    # Seam in bot order is s_0 -> s_1 -> ... -> s_{k-1}; floor edge on x1 must go s_{j+1} -> s_j for -Z normal
    for j in range(seam_count - 1):
        p_a = seam_bot[j]
        p_b = seam_bot[j + 1]
        mesh.add_quad(v_on_plane(1, p_b), v_on_plane(1, p_a), v_on_plane(2, p_a), v_on_plane(2, p_b))

    return mesh


# ---------------------------------------------------------------------------
# 4. Analytical 2D Profile Helpers
# ---------------------------------------------------------------------------

def d_profile_radius(theta: float, r_circ: float, flat_offset_mm: float) -> float:
    """Compute radius of a circle clipped by an anti-rotation D-flat at x = flat_offset_mm."""
    c = math.cos(theta)
    if c > 1e-6:
        return min(r_circ, flat_offset_mm / c)
    return r_circ


def circle_loop(cx: float, cy: float, r: float, n: int = 32, ccw: bool = True, phase_rad: float = 0.03) -> list[Vec2]:
    """Generate a circular 2D polygon loop (default phase avoids horizontal ray ties)."""
    if r <= 0.0:
        raise ValueError("Circle radius must be > 0")
    pts: list[Vec2] = []
    for k in range(n):
        ang = phase_rad + (2.0 * math.pi * k / n) * (1.0 if ccw else -1.0)
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return pts


def rounded_rect_loop(
    cx: float,
    cy: float,
    w: float,
    h: float,
    r_corner: float,
    n_corner: int = 6,
    ccw: bool = True,
) -> list[Vec2]:
    """Generate a rounded rectangle 2D polygon loop centered at (cx, cy)."""
    r = min(r_corner, 0.45 * min(w, h))
    hw = w / 2.0 - r
    hh = h / 2.0 - r
    corners = [
        (cx + hw, cy + hh, 0.0),
        (cx - hw, cy + hh, 0.5 * math.pi),
        (cx - hw, cy - hh, math.pi),
        (cx + hw, cy - hh, 1.5 * math.pi),
    ]
    pts: list[Vec2] = []
    for ccx, ccy, start_ang in corners:
        for k in range(n_corner):
            ang = start_ang + (0.5 * math.pi) * k / max(1, n_corner - 1)
            pts.append((ccx + r * math.cos(ang), ccy + r * math.sin(ang)))
    if not ccw:
        pts.reverse()
    return pts
