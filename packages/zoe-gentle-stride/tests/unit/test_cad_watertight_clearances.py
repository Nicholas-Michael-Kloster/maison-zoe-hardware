"""Unit tests for watertight binary STL CAD kernel, 9 modular parts, and clearances."""

from __future__ import annotations

from pathlib import Path
import math
import struct
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from gentle_stride.anthropometry import GROWTH_STAGES  # noqa: E402
from gentle_stride.cad_kernel import SolidMesh, verify_stl_mesh  # noqa: E402
from gentle_stride.cad_parts import (  # noqa: E402
    PART_NAMES,
    _build_cuff_shell,
    _build_inner_pylon,
    _build_knee_hinge_lower_yoke,
    _build_knee_hinge_upper_clevis,
    _build_knee_zero_pinch_guard,
    _build_leaf_spring_foot_blade,
    _build_outer_strut,
    _build_quick_release_coupler,
    derive_stage_geometry,
    generate_stage_parts,
)


def _tri_tri_overlap_3d(
    t1: tuple[tuple[float, float, float], ...],
    t2: tuple[tuple[float, float, float], ...],
) -> bool:
    for k in range(3):
        if max(v[k] for v in t1) <= min(v[k] for v in t2) + 1e-5:
            return False
        if max(v[k] for v in t2) <= min(v[k] for v in t1) + 1e-5:
            return False

    def sub(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
        return (a[0] - b[0], a[1] - b[1], a[2] - b[2])

    def dot(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
        return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]

    def cross(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
        return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])

    e1 = [sub(t1[1], t1[0]), sub(t1[2], t1[1]), sub(t1[0], t1[2])]
    e2 = [sub(t2[1], t2[0]), sub(t2[2], t2[1]), sub(t2[0], t2[2])]
    axes = [cross(e1[0], e1[1]), cross(e2[0], e2[1])]
    for a in e1:
        for b in e2:
            axes.append(cross(a, b))
    for ax in axes:
        n2 = dot(ax, ax)
        if n2 < 1e-18:
            continue
        p1 = [dot(v, ax) for v in t1]
        p2 = [dot(v, ax) for v in t2]
        eps = 1e-5 * math.sqrt(n2)
        if max(p1) <= min(p2) + eps or max(p2) <= min(p1) + eps:
            return False
    return True


def _count_mesh_intersections(m1: SolidMesh, m2: SolidMesh) -> int:
    def _mesh_aabb(m: SolidMesh) -> tuple[float, float, float, float, float, float]:
        xs = [v[0] for v in m.vertices]
        ys = [v[1] for v in m.vertices]
        zs = [v[2] for v in m.vertices]
        return (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))

    ax0, ax1, ay0, ay1, az0, az1 = _mesh_aabb(m1)
    bx0, bx1, by0, by1, bz0, bz1 = _mesh_aabb(m2)
    ix0, ix1 = max(ax0, bx0), min(ax1, bx1)
    iy0, iy1 = max(ay0, by0), min(ay1, by1)
    iz0, iz1 = max(az0, bz0), min(az1, bz1)
    if ix1 <= ix0 + 1e-5 or iy1 <= iy0 + 1e-5 or iz1 <= iz0 + 1e-5:
        return 0

    def _filtered_boxes(m: SolidMesh) -> list[tuple[float, float, float, float, float, float, tuple[tuple[float, float, float], ...]]]:
        out = []
        verts = m.vertices
        for a, b, c in m.faces:
            va, vb, vc = verts[a], verts[b], verts[c]
            x0, x1 = min(va[0], vb[0], vc[0]), max(va[0], vb[0], vc[0])
            if x1 <= ix0 + 1e-5 or x0 >= ix1 - 1e-5:
                continue
            y0, y1 = min(va[1], vb[1], vc[1]), max(va[1], vb[1], vc[1])
            if y1 <= iy0 + 1e-5 or y0 >= iy1 - 1e-5:
                continue
            z0, z1 = min(va[2], vb[2], vc[2]), max(va[2], vb[2], vc[2])
            if z1 <= iz0 + 1e-5 or z0 >= iz1 - 1e-5:
                continue
            out.append((x0, x1, y0, y1, z0, z1, (va, vb, vc)))
        return out

    boxes1 = _filtered_boxes(m1)
    boxes2 = _filtered_boxes(m2)
    if not boxes1 or not boxes2:
        return 0

    hits = 0
    for x0, x1, y0, y1, z0, z1, t1 in boxes1:
        for tx0, tx1, ty0, ty1, tz0, tz1, t2 in boxes2:
            if x1 <= tx0 + 1e-5 or tx1 <= x0 + 1e-5:
                continue
            if y1 <= ty0 + 1e-5 or ty1 <= y0 + 1e-5:
                continue
            if z1 <= tz0 + 1e-5 or tz1 <= z0 + 1e-5:
                continue
            if _tri_tri_overlap_3d(t1, t2):
                hits += 1
    return hits


class TestCadWatertightAndClearances(unittest.TestCase):
    """Verify all 36 STLs across 4 stages are watertight with exact mating clearances."""

    def test_all_36_stls_watertight_and_clearances_verified(self) -> None:
        forbidden_prefix = "/home/" + "cowboy"
        prev_foot_span = 0.0

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            scad_dir = tmp_root / "scad"

            for spec in GROWTH_STAGES:
                stl_dir = tmp_root / "stl" / spec.stage_id
                res = generate_stage_parts(spec.stage_id, stl_dir, scad_dir)
                self.assertTrue(res["all_watertight"], f"{spec.stage_id} had non-watertight STL")
                self.assertEqual(set(res["parts"].keys()), set(PART_NAMES))

                for part_name, pdata in res["parts"].items():
                    rep = pdata["report"]
                    stl_path = Path(pdata["stl_path"])
                    self.assertTrue(stl_path.exists())
                    self.assertLess(stl_path.stat().st_size, 50 * 1024 * 1024)
                    self.assertEqual(rep.actual_file_bytes, 84 + 50 * rep.triangle_count)
                    self.assertTrue(rep.is_watertight, f"{spec.stage_id}/{part_name} not watertight: {rep}")
                    self.assertEqual(rep.open_edges, 0)
                    self.assertEqual(rep.non_manifold_edges, 0)
                    self.assertEqual(rep.degenerate_triangles, 0)
                    self.assertGreater(rep.signed_volume_mm3, 0.0)
                    self.assertNotIn(forbidden_prefix, rep.header_text)

                clr = res["clearances"]
                self.assertEqual(clr["strut_radial_clearance_mm"], 0.25)
                self.assertGreater(clr["strut_radial_clearance_measured_mm"], 0.15)
                self.assertEqual(clr["pinch_guard_gap_mm"], 0.40)
                self.assertGreater(clr["pinch_guard_gap_measured_mm"], 0.0)
                self.assertLess(clr["pinch_guard_gap_measured_mm"], 1.0)
                self.assertEqual(clr["coupler_clearance_mm"], 0.20)
                self.assertGreater(clr["coupler_clearance_measured_mm"], 0.10)
                self.assertEqual(clr["hinge_axial_clearance_mm"], 0.30)
                self.assertEqual(clr["liner_allowance_mm"], 6.0)
                self.assertAlmostEqual(clr["calf_liner_measured_mm"], 6.0, places=3)
                self.assertAlmostEqual(clr["thigh_liner_measured_mm"], 6.0, places=3)

                blade_rep = res["parts"]["leaf_spring_foot_blade"]["report"]
                foot_span = blade_rep.bbox_max[1] - blade_rep.bbox_min[1]
                self.assertGreater(foot_span, prev_foot_span)
                prev_foot_span = foot_span

            for scad_file in scad_dir.glob("*.scad"):
                txt = scad_file.read_text(encoding="utf-8")
                self.assertNotIn(forbidden_prefix, txt)
                self.assertGreater(len(txt), 50)

    def test_verify_stl_mesh_adversarial_fault_injection(self) -> None:
        # Construct valid unit tetrahedron first
        tet = SolidMesh()
        v0 = tet.add_vertex(0.0, 0.0, 0.0)
        v1 = tet.add_vertex(10.0, 0.0, 0.0)
        v2 = tet.add_vertex(0.0, 10.0, 0.0)
        v3 = tet.add_vertex(0.0, 0.0, 10.0)
        tet.add_triangle(v0, v2, v1)  # z=0 bottom (-Z)
        tet.add_triangle(v0, v1, v3)  # y=0 front (-Y)
        tet.add_triangle(v0, v3, v2)  # x=0 left (-X)
        tet.add_triangle(v1, v2, v3)  # slant (+X+Y+Z)
        valid_bytes = tet.to_stl_bytes()
        rep_ok = verify_stl_mesh(valid_bytes)
        self.assertTrue(rep_ok.is_watertight)
        self.assertGreater(rep_ok.signed_volume_mm3, 0.0)

        # 1. Truncated buffer
        self.assertFalse(verify_stl_mesh(valid_bytes[:-10]).is_watertight)

        # 2. Missing 1 triangle -> open edges
        hdr = valid_bytes[:80]
        tri_drop = hdr + struct.pack("<I", 3) + valid_bytes[84 : 84 + 3 * 50]
        rep_open = verify_stl_mesh(tri_drop)
        self.assertFalse(rep_open.is_watertight)
        self.assertGreater(rep_open.open_edges, 0)

        # 3. Flipped 1 triangle -> non-manifold directed edge
        t0 = bytearray(valid_bytes[84 : 84 + 50])
        # Swap v1 and v2 (bytes 24..36 and 36..48)
        t0[24:36], t0[36:48] = t0[36:48], t0[24:36]
        flipped_one = valid_bytes[:84] + bytes(t0) + valid_bytes[84 + 50 :]
        rep_nm = verify_stl_mesh(flipped_one)
        self.assertFalse(rep_nm.is_watertight)
        self.assertGreater(rep_nm.non_manifold_edges, 0)

        # 4. All triangles inverted -> negative signed volume
        inv_tet = SolidMesh()
        inv_tet.vertices = list(tet.vertices)
        inv_tet.faces = [(a, c, b) for a, b, c in tet.faces]
        rep_neg = verify_stl_mesh(inv_tet.to_stl_bytes())
        self.assertFalse(rep_neg.is_watertight)
        self.assertLess(rep_neg.signed_volume_mm3, 0.0)

        # 5. Zero-area degenerate triangle
        deg_rec = struct.pack("<12fH", 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0)
        deg_bytes = hdr + struct.pack("<I", 5) + valid_bytes[84:] + deg_rec
        rep_deg = verify_stl_mesh(deg_bytes)
        self.assertFalse(rep_deg.is_watertight)
        self.assertGreater(rep_deg.degenerate_triangles, 0)

        # 6. 3 triangles sharing 1 edge -> non-manifold
        extra_rec = valid_bytes[84 : 84 + 50]
        three_edge = hdr + struct.pack("<I", 5) + valid_bytes[84:] + extra_rec
        rep_3 = verify_stl_mesh(three_edge)
        self.assertFalse(rep_3.is_watertight)
        self.assertGreater(rep_3.non_manifold_edges, 0)

    def test_3d_assembly_non_interference_across_all_stages(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            scad_dir = tmp_root / "scad"
            for spec in GROWTH_STAGES:
                g = derive_stage_geometry(spec)
                self.assertGreaterEqual(g.z_seam - g.r_knuckle, 0.50)

                res = generate_stage_parts(spec.stage_id, tmp_root / "stl" / spec.stage_id, scad_dir)
                raw_parts: dict[str, SolidMesh] = {
                    "telescoping_outer_strut": _build_outer_strut(g),
                    "telescoping_inner_pylon": _build_inner_pylon(g),
                    "leaf_spring_foot_blade": _build_leaf_spring_foot_blade(g),
                    "knee_hinge_upper_clevis": _build_knee_hinge_upper_clevis(g),
                    "knee_hinge_lower_yoke": _build_knee_hinge_lower_yoke(g),
                    "knee_zero_pinch_guard": _build_knee_zero_pinch_guard(g),
                    "quick_release_coupler": _build_quick_release_coupler(g),
                    "calf_cuff_shell": _build_cuff_shell(g.r_calf_in, g.h_calf_cuff),
                    "thigh_cuff_shell": _build_cuff_shell(g.r_thigh_in, g.h_thigh_cuff),
                }

                # Axial telescoping & knee-bottom envelope invariants
                z_coupler_top = res["parts"]["quick_release_coupler"]["assembly_offset_mm"][2] + g.h_coupler
                z_outer_start = res["parts"]["telescoping_outer_strut"]["assembly_offset_mm"][2]
                z_outer_top = z_outer_start + g.l_outer_strut
                z_inner_start = res["parts"]["telescoping_inner_pylon"]["assembly_offset_mm"][2]
                z_inner_top = z_inner_start + g.l_inner_pylon
                z_yoke_bot = spec.tibial_nom_mm - (g.r_knuckle + 22.0)

                self.assertGreater(z_outer_start, z_coupler_top + 0.5)
                self.assertLessEqual(z_outer_top, z_yoke_bot - 0.50)
                self.assertLessEqual(z_inner_top, z_outer_top)
                self.assertGreater(z_inner_top - z_outer_start, 50.0)

                # Full-assembly 36-pair 3D triangle-triangle SAT across knee flexion 0..115 deg
                for flex_deg in (0.0, 45.0, 90.0, 115.0):
                    placed: dict[str, SolidMesh] = {}
                    for part_name in PART_NAMES:
                        mesh = raw_parts[part_name]
                        if part_name == "knee_hinge_lower_yoke":
                            mesh = mesh.rotated_x(-flex_deg)
                        off = res["parts"][part_name]["assembly_offset_mm"]
                        placed[part_name] = mesh.translated(*off)

                    pair_count = 0
                    for idx_a in range(len(PART_NAMES)):
                        for idx_b in range(idx_a + 1, len(PART_NAMES)):
                            pair_count += 1
                            na, nb = PART_NAMES[idx_a], PART_NAMES[idx_b]
                            self.assertEqual(
                                _count_mesh_intersections(placed[na], placed[nb]),
                                0,
                                f"3D interference between {na} and {nb} at {spec.stage_id} flex={flex_deg} deg",
                            )
                    self.assertEqual(pair_count, 36)

                coupler_max_y = max(
                    y
                    for _, y, _ in raw_parts["quick_release_coupler"]
                    .translated(*res["parts"]["quick_release_coupler"]["assembly_offset_mm"])
                    .vertices
                )
                blade_min_y = min(
                    y
                    for _, y, _ in raw_parts["leaf_spring_foot_blade"]
                    .translated(*res["parts"]["leaf_spring_foot_blade"]["assembly_offset_mm"])
                    .vertices
                )
                self.assertGreaterEqual(blade_min_y - coupler_max_y, 0.15)

            # Verify SCAD alignment for pinch guard sweep and assembly offsets
            guard_scad = (scad_dir / "knee_zero_pinch_guard.scad").read_text(encoding="utf-8")
            self.assertIn("rotate([10, 0, 0])", guard_scad)
            self.assertIn("rotate([-55, 0, 0])", guard_scad)
            asm_scad = (scad_dir / "assembly.scad").read_text(encoding="utf-8")
            self.assertIn("0.36*t_nom", asm_scad)
            self.assertIn("0.54*t_nom", asm_scad)


if __name__ == "__main__":
    unittest.main()
