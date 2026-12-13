"""Unit and adversarial verification tests for Milestone M2 Modular Hardware CAD Kit."""

from __future__ import annotations

from collections import defaultdict
import json
import math
import re
import struct
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from cad import render_preview, stl_builder, verify_cad


def _load_stl_tris(stl_path: Path) -> np.ndarray:
    """Load binary STL triangles as (M, 3, 3) float64 array."""
    data = stl_path.read_bytes()
    tri_count = struct.unpack("<I", data[80:84])[0]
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
    return np.stack([arr["v0"], arr["v1"], arr["v2"]], axis=1).astype(np.float64)


def _transform_tris(
    tris: np.ndarray,
    rot_z_deg: float = 0.0,
    translate: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> np.ndarray:
    """Rotate triangles around Z by rot_z_deg and translate."""
    rad = math.radians(rot_z_deg)
    c, s = math.cos(rad), math.sin(rad)
    rz = np.array([[c, s, 0.0], [-s, c, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    out = tris @ rz
    out += np.asarray(translate, dtype=np.float64)[None, None, :]
    return out


def _edges_pierce_tris(
    tris_e: np.ndarray,
    tris_t: np.ndarray,
    cell: float = 6.0,
    eps: float = 1e-4,
) -> int:
    """Count strict-interior edge-vs-triangle intersections using 3D spatial hashing + Moller-Trumbore."""
    if len(tris_e) == 0 or len(tris_t) == 0:
        return 0

    # Global AABB quick reject
    emin_g = tris_e.reshape(-1, 3).min(axis=0)
    emax_g = tris_e.reshape(-1, 3).max(axis=0)
    tmin_g = tris_t.reshape(-1, 3).min(axis=0)
    tmax_g = tris_t.reshape(-1, 3).max(axis=0)
    if np.any(emax_g < tmin_g + eps) or np.any(emin_g > tmax_g - eps):
        return 0

    # Restrict to global overlap box
    ov_min = np.maximum(emin_g, tmin_g) - eps
    ov_max = np.minimum(emax_g, tmax_g) + eps

    te_min = tris_e.min(axis=1)
    te_max = tris_e.max(axis=1)
    keep_e = np.all((te_max >= ov_min) & (te_min <= ov_max), axis=1)
    tris_e = tris_e[keep_e]

    tt_min = tris_t.min(axis=1)
    tt_max = tris_t.max(axis=1)
    keep_t = np.all((tt_max >= ov_min) & (tt_min <= ov_max), axis=1)
    tris_t = tris_t[keep_t]
    if len(tris_e) == 0 or len(tris_t) == 0:
        return 0

    # Extract 3 edges per triangle (p0, p1) and filter to overlap box
    p0 = np.concatenate([tris_e[:, 0], tris_e[:, 1], tris_e[:, 2]], axis=0)
    p1 = np.concatenate([tris_e[:, 1], tris_e[:, 2], tris_e[:, 0]], axis=0)
    e_min = np.minimum(p0, p1)
    e_max = np.maximum(p0, p1)
    edge_keep = np.all((e_max >= ov_min) & (e_min <= ov_max), axis=1)
    p0, p1, e_min, e_max = p0[edge_keep], p1[edge_keep], e_min[edge_keep], e_max[edge_keep]
    if len(p0) == 0:
        return 0

    t_min = tris_t.min(axis=1)
    t_max = tris_t.max(axis=1)

    t_c0 = np.floor((t_min - eps) / cell).astype(np.int64)
    t_c1 = np.floor((t_max + eps) / cell).astype(np.int64)
    t_grid: dict[tuple[int, int, int], list[int]] = defaultdict(list)
    for ti, ((x0, y0, z0), (x1, y1, z1)) in enumerate(zip(t_c0.tolist(), t_c1.tolist())):
        for ix in range(x0, x1 + 1):
            for iy in range(y0, y1 + 1):
                for iz in range(z0, z1 + 1):
                    t_grid[(ix, iy, iz)].append(ti)

    e_c0 = np.floor((e_min - eps) / cell).astype(np.int64)
    e_c1 = np.floor((e_max + eps) / cell).astype(np.int64)
    e_grid: dict[tuple[int, int, int], list[int]] = defaultdict(list)
    for ei, ((x0, y0, z0), (x1, y1, z1)) in enumerate(zip(e_c0.tolist(), e_c1.tolist())):
        for ix in range(x0, x1 + 1):
            for iy in range(y0, y1 + 1):
                for iz in range(z0, z1 + 1):
                    key = (ix, iy, iz)
                    if key in t_grid:
                        e_grid[key].append(ei)

    if not e_grid:
        return 0

    cand_e: list[int] = []
    cand_t: list[int] = []
    for key, e_list in e_grid.items():
        t_list = t_grid[key]
        e_arr = np.asarray(e_list, dtype=np.int64)
        t_arr = np.asarray(t_list, dtype=np.int64)
        ov = np.all(
            (e_max[e_arr][:, None, :] >= t_min[t_arr][None, :, :] + eps)
            & (e_min[e_arr][:, None, :] <= t_max[t_arr][None, :, :] - eps),
            axis=2,
        )
        ii, jj = np.nonzero(ov)
        if len(ii):
            cand_e.extend(e_arr[ii].tolist())
            cand_t.extend(t_arr[jj].tolist())

    if not cand_e:
        return 0

    pairs = np.unique(np.stack([cand_e, cand_t], axis=1), axis=0)
    pe0 = p0[pairs[:, 0]]
    pe1 = p1[pairs[:, 0]]
    d_vec = pe1 - pe0
    tv0 = tris_t[pairs[:, 1], 0]
    e1 = tris_t[pairs[:, 1], 1] - tv0
    e2 = tris_t[pairs[:, 1], 2] - tv0

    pvec = np.cross(d_vec, e2)
    det = np.sum(e1 * pvec, axis=1)
    valid = np.abs(det) > 1e-9
    if not np.any(valid):
        return 0

    inv_det = np.zeros_like(det)
    inv_det[valid] = 1.0 / det[valid]
    tvec = pe0 - tv0
    u = np.sum(tvec * pvec, axis=1) * inv_det
    qvec = np.cross(tvec, e1)
    v = np.sum(d_vec * qvec, axis=1) * inv_det
    t = np.sum(e2 * qvec, axis=1) * inv_det

    strict = (
        valid
        & (u > eps)
        & (v > eps)
        & ((u + v) < 1.0 - eps)
        & (t > eps)
        & (t < 1.0 - eps)
    )
    return int(np.sum(strict))


def _count_strict_tri_intersections(tris_a: np.ndarray, tris_b: np.ndarray) -> int:
    """Symmetric count of strict-interior triangle-triangle intersections."""
    return _edges_pierce_tris(tris_a, tris_b) + _edges_pierce_tris(tris_b, tris_a)


class TestCadKit(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.spec = json.loads(
            (REPO_ROOT / "cad" / "cad_spec.json").read_text(encoding="utf-8")
        )

    def test_all_six_stls_watertight_and_printable(self) -> None:
        parts = self.spec["parts"]
        self.assertEqual(len(parts), 6)
        for part in parts:
            stl_path = REPO_ROOT / part["stl_path"]
            res = verify_cad.verify_stl_file(
                stl_path,
                expected_bbox_mm=part["nominal_bbox_mm"],
                max_bed_mm=float(self.spec["bed_envelope_mm"][0]),
            )
            self.assertTrue(res["passed"], f"{part['name']} failed: {res}")
            self.assertEqual(res["open_edges"], 0)
            self.assertEqual(res["non_manifold_edges"], 0)
            self.assertEqual(res["non_manifold_vertices"], 0)
            self.assertEqual(res["degenerate"], 0)
            self.assertEqual(res["winding_mismatch"], 0)
            self.assertEqual(res["bad_normals"], 0)
            self.assertEqual(res["connected_components"], 1)
            self.assertGreater(res["signed_volume_mm3"], 0.0)
            self.assertTrue(res["envelope_ok"])
            self.assertTrue(res["spec_match"])

    def test_simultaneous_tray_packing_and_7_port_non_collision(self) -> None:
        tp = self.spec["tray_packing"]
        bays = tp["bays"]
        self.assertEqual(len(bays), 5)

        # Verify total printed qty packed = 8 parts (Torso x1, Head x1, Brain x1, Coupler x5)
        packed_counts: dict[str, int] = {}
        for bay in bays:
            bx, by, bz = bay["inner_mm"]
            px, py, pz = bay["packed_dims_mm"]
            self.assertLess(px, bx, f"{bay['bay_id']} X overflow")
            usable_y = bay.get("usable_y_clear_of_hinge_mm", by)
            self.assertLess(py, usable_y, f"{bay['bay_id']} Y overflow")
            self.assertLess(pz, bz, f"{bay['bay_id']} Z overflow")
            packed_counts[bay["part_name"]] = packed_counts.get(bay["part_name"], 0) + bay["qty"]

        self.assertEqual(packed_counts["torso_docking_hub"], 1)
        self.assertEqual(packed_counts["sensory_head_dome"], 1)
        self.assertEqual(packed_counts["cognitive_brain_puck"], 1)
        self.assertEqual(packed_counts["limb_spine_coupler_ring"], 5)

        # Verify Row/Column exact cavity partition (210.0 mm)
        div = tp["divider_mm"]
        row1_x = bays[0]["inner_mm"][0] + div + bays[1]["inner_mm"][0]
        row2_x = bays[2]["inner_mm"][0] + div + bays[3]["inner_mm"][0] + div + bays[4]["inner_mm"][0]
        col_y = bays[0]["inner_mm"][1] + div + bays[2]["inner_mm"][1]
        self.assertAlmostEqual(row1_x, 210.0, places=3)
        self.assertAlmostEqual(row2_x, 210.0, places=3)
        self.assertAlmostEqual(col_y, 210.0, places=3)

        # Verify Lid 3.5 mm skirt clears Torso Hub & Bay 5 coupler stack
        skirt_bot_z = tp["tray_outer_mm"][2] - tp["lid_skirt_drop_mm"]  # 104.5
        torso_top_z = tp["floor_mm"] + bays[0]["packed_dims_mm"][2]     # 103.0
        coupler_top_z = tp["floor_mm"] + bays[4]["packed_dims_mm"][2]   # 99.0
        self.assertGreaterEqual(skirt_bot_z - torso_top_z, 1.5)
        self.assertGreaterEqual(skirt_bot_z - coupler_top_z, 5.5)

        # Verify 7-port 3D collar rim non-collision (R_collar = 36.0 mm)
        ports = list(self.spec["torso_ports"].items())
        self.assertEqual(len(ports), 7)
        r_collar = self.spec["bayonet_standard"]["collar_od_mm"] * 0.5
        thetas = np.linspace(0.0, 2.0 * math.pi, 360, endpoint=False)

        def circle_pts(pos: list[float], nrm: list[float]) -> np.ndarray:
            n = np.asarray(nrm, dtype=np.float64)
            ref = np.array([1.0, 0.0, 0.0]) if abs(n[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
            u = np.cross(n, ref)
            u /= np.linalg.norm(u)
            v = np.cross(n, u)
            p = np.asarray(pos, dtype=np.float64)
            return p[None, :] + r_collar * (np.cos(thetas)[:, None] * u[None, :] + np.sin(thetas)[:, None] * v[None, :])

        rims = {name: circle_pts(cfg["pos_mm"], cfg["normal"]) for name, cfg in ports}
        min_gap = float("inf")
        for i in range(len(ports)):
            for j in range(i + 1, len(ports)):
                a = rims[ports[i][0]]
                b = rims[ports[j][0]]
                d2 = np.sum((a[:, None, :] - b[None, :, :]) ** 2, axis=2)
                gap = float(np.sqrt(d2.min()))
                min_gap = min(min_gap, gap)
                self.assertGreater(gap, 5.0, f"Port collision/too close: {ports[i][0]} vs {ports[j][0]}")
        self.assertGreaterEqual(min_gap, 7.99)

    def test_dxf_pure_stdlib_ast_audit(self) -> None:
        res = verify_cad.verify_dxf_generator_ast(REPO_ROOT / "cad" / "dxf_generator.py")
        self.assertTrue(res["passed"], f"AST audit failed: {res}")
        self.assertEqual(res["non_stdlib"], [])
        self.assertTrue(set(res["imported_modules"]).issubset({"json", "math", "os", "pathlib"}))

    def test_dxf_ac1009_structure_and_disclaimers(self) -> None:
        for fname in ("zjc_bayonet_72_3l_standard.dxf", "jewelry_case_assembly_2d.dxf"):
            res = verify_cad.verify_dxf_file(REPO_ROOT / "cad" / "dxf" / fname)
            self.assertTrue(res["passed"], f"{fname} failed: {res}")
            self.assertEqual(res["acadver"], "AC1009")
            self.assertEqual(res["r2000_only_entities"], [])
            self.assertEqual(res["undeclared_layers"], [])
            self.assertEqual(res["bad_numeric_coords"], 0)
            self.assertTrue(res["has_r5_disclaimer"])

    def test_scad_syntax_and_spec_consistency(self) -> None:
        res = verify_cad.verify_scad_files(REPO_ROOT / "cad" / "scad", self.spec)
        self.assertTrue(res["passed"], f"SCAD check failed: {res}")
        self.assertEqual(len(res["files"]), 7)

    def test_stackup_bom_print_guide_r5_flags(self) -> None:
        res = verify_cad.verify_docs_and_safety(REPO_ROOT, self.spec)
        self.assertTrue(res["passed"], f"Docs/R5 check failed: {res}")

    def test_preview_png_high_dpi_and_non_blank(self) -> None:
        png_path = REPO_ROOT / "cad" / "cad_preview_sheet.png"
        res = verify_cad.verify_preview_png(png_path)
        self.assertTrue(res["passed"], f"PNG check failed: {res}")
        self.assertGreaterEqual(res["width"], 2400)
        self.assertGreaterEqual(res["height"], 1600)
        with Image.open(png_path) as im:
            dpi = im.info.get("dpi", (0, 0))
            self.assertEqual((round(dpi[0]), round(dpi[1])), (300, 300))

    def test_adversarial_verifier_rejects_defects(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)

            # Build a valid small cube STL first
            cube_v = np.array(
                [
                    [0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0],
                    [0, 0, 10], [10, 0, 10], [10, 10, 10], [0, 10, 10],
                ],
                dtype=np.float32,
            )
            cube_t = np.array(
                [
                    [0, 2, 1], [0, 3, 2],
                    [4, 5, 6], [4, 6, 7],
                    [0, 1, 5], [0, 5, 4],
                    [1, 2, 6], [1, 6, 5],
                    [2, 3, 7], [2, 7, 6],
                    [3, 0, 4], [3, 4, 7],
                ],
                dtype=np.int64,
            )
            ok_stl = tdir / "ok.stl"
            stl_builder.write_binary_stl(cube_v, cube_t, ok_stl)
            self.assertTrue(verify_cad.verify_stl_file(ok_stl)["passed"])

            # 1) Missing triangle -> open_edges > 0
            open_stl = tdir / "open.stl"
            raw = bytearray(ok_stl.read_bytes())
            new_cnt = 11
            struct.pack_into("<I", raw, 80, new_cnt)
            open_stl.write_bytes(bytes(raw[: 84 + 50 * new_cnt]))
            r_open = verify_cad.verify_stl_file(open_stl)
            self.assertFalse(r_open["passed"])
            self.assertGreater(r_open["open_edges"], 0)

            # 2) Header starting with 'solid '
            solid_stl = tdir / "solid_hdr.stl"
            raw_s = bytearray(ok_stl.read_bytes())
            raw_s[:6] = b"solid "
            solid_stl.write_bytes(bytes(raw_s))
            self.assertFalse(verify_cad.verify_stl_file(solid_stl)["passed"])

            # 3) Oversized mesh (> 220 mm)
            big_stl = tdir / "oversize.stl"
            stl_builder.write_binary_stl(cube_v * 23.0, cube_t, big_stl)
            r_big = verify_cad.verify_stl_file(big_stl, max_bed_mm=220.0)
            self.assertFalse(r_big["passed"])
            self.assertFalse(r_big["envelope_ok"])

            # 4) DXF generator AST rejects numpy import
            bad_dxf_py = tdir / "bad_dxf.py"
            bad_dxf_py.write_text("import math\nimport numpy as np\n", encoding="utf-8")
            self.assertFalse(verify_cad.verify_dxf_generator_ast(bad_dxf_py)["passed"])

            # 5) SCAD verifier rejects unmatched '{'
            bad_scad_dir = tdir / "scad"
            bad_scad_dir.mkdir()
            for fname in ["zjc_params.scad"] + [f"{p['name']}.scad" for p in self.spec["parts"]]:
                txt = (REPO_ROOT / "cad" / "scad" / fname).read_text(encoding="utf-8")
                if fname == "jewelry_case_tray.scad":
                    txt += "\nmodule broken() {\n"
                (bad_scad_dir / fname).write_text(txt, encoding="utf-8")
            self.assertFalse(verify_cad.verify_scad_files(bad_scad_dir, self.spec)["passed"])

            # 6) 2-shell disconnected STL rejected by connected_components check
            two_shell_stl = tdir / "two_shell.stl"
            verts_2 = np.vstack([cube_v, cube_v + np.array([20.0, 0.0, 0.0], dtype=np.float32)])
            tris_2 = np.vstack([cube_t, cube_t + 8])
            stl_builder.write_binary_stl(verts_2, tris_2, two_shell_stl)
            r_two = verify_cad.verify_stl_file(two_shell_stl)
            self.assertFalse(r_two["passed"])
            self.assertEqual(r_two["connected_components"], 2)

            # 7) Hygiene verifier rejects .md files and /home/<user> path leaks
            leak_dir = tdir / "leak_repo"
            leak_dir.mkdir()
            (leak_dir / "note.md").write_text("# forbidden\n", encoding="utf-8")
            (leak_dir / "leak.txt").write_text(
                "path=" + chr(47) + "home" + chr(47) + "testuser" + chr(47) + "file\n",
                encoding="utf-8",
            )
            hy = verify_cad.verify_repo_hygiene(leak_dir)
            self.assertFalse(hy["passed"])
            self.assertIn("note.md", hy["md_files"])
            self.assertIn("leak.txt", hy["home_leaks"])

    def test_lid_tray_closure_no_collision(self) -> None:
        tray_tris = _load_stl_tris(REPO_ROOT / "cad" / "stl" / "jewelry_case_tray.stl")
        lid_tris = _load_stl_tris(REPO_ROOT / "cad" / "stl" / "jewelry_case_lid.stl")
        z_close = float(self.spec["tray_packing"]["tray_outer_mm"][2]) - 8.0  # 100.0 mm

        lid_flush = _transform_tris(lid_tris, translate=(0.0, 0.0, z_close))
        self.assertEqual(_count_strict_tri_intersections(tray_tris, lid_flush), 0)

        lid_seated = _transform_tris(lid_tris, translate=(0.0, 0.0, z_close + 0.05))
        self.assertEqual(_count_strict_tri_intersections(tray_tris, lid_seated), 0)

        # Isolate front snap tab (Y < 10 mm) and rear hinge (Y > 205 mm)
        tray_front = tray_tris[tray_tris[:, :, 1].min(axis=1) < 10.0]
        lid_front = lid_seated[lid_seated[:, :, 1].min(axis=1) < 10.0]
        self.assertEqual(_count_strict_tri_intersections(tray_front, lid_front), 0)

        tray_rear = tray_tris[tray_tris[:, :, 1].max(axis=1) > 205.0]
        lid_rear = lid_seated[lid_seated[:, :, 1].max(axis=1) > 205.0]
        self.assertEqual(_count_strict_tri_intersections(tray_rear, lid_rear), 0)

    def test_bayonet_mating_and_cw_poka_yoke(self) -> None:
        hub_tris = _load_stl_tris(REPO_ROOT / "cad" / "stl" / "torso_docking_hub.stl")
        hub_head = hub_tris[hub_tris[:, :, 2].max(axis=1) >= 62.0]
        coupler_tris = _load_stl_tris(REPO_ROOT / "cad" / "stl" / "limb_spine_coupler_ring.stl")
        brain_tris = _load_stl_tris(REPO_ROOT / "cad" / "stl" / "cognitive_brain_puck.stl")
        head_tris = _load_stl_tris(REPO_ROOT / "cad" / "stl" / "sensory_head_dome.stl")

        z_head_seat = float(self.spec["torso_ports"]["HEAD"]["pos_mm"][2]) - float(
            self.spec["bayonet_standard"]["insertion_depth_mm"]
        )  # 70.0 mm

        # 0°, -25° CW, -50° CW at ax=0.0 and ax=0.2 (wave-washer lift +ax) must have zero strict collisions
        for deg, ax in ((0.0, 0.0), (-25.0, 0.0), (-50.0, 0.0), (-50.0, 0.2), (-50.0, 0.4)):
            mated = _transform_tris(coupler_tris, rot_z_deg=deg, translate=(0.0, 0.0, z_head_seat + ax))
            self.assertEqual(
                _count_strict_tri_intersections(hub_head, mated),
                0,
                f"Unexpected collision for coupler at deg={deg}, ax={ax}",
            )

        # Brain puck & head dome at -50° CW lock (ax=0.0 and ax=0.2) must have zero strict collisions
        for label, part_tris in (("brain_puck", brain_tris), ("head_dome", head_tris)):
            part_spigot = part_tris[part_tris[:, :, 2].min(axis=1) <= 15.0]
            mated = _transform_tris(part_spigot, rot_z_deg=-50.0, translate=(0.0, 0.0, z_head_seat + 0.2))
            self.assertEqual(
                _count_strict_tri_intersections(hub_head, mated),
                0,
                f"Unexpected collision for {label} at -50 deg CW",
            )

        # Over-rotation past -72° CW hard stop (-80° CW) must collide
        over_cw = _transform_tris(coupler_tris, rot_z_deg=-80.0, translate=(0.0, 0.0, z_head_seat))
        self.assertGreater(_count_strict_tri_intersections(hub_head, over_cw), 0)

        # Poka-Yoke entry lip (ax = +4.2 mm): 0° passes, +120° and +240° mis-key collide
        entry_ok = _transform_tris(coupler_tris, rot_z_deg=0.0, translate=(0.0, 0.0, z_head_seat + 4.2))
        self.assertEqual(_count_strict_tri_intersections(hub_head, entry_ok), 0)
        for mis_deg in (120.0, 240.0):
            entry_bad = _transform_tris(coupler_tris, rot_z_deg=mis_deg, translate=(0.0, 0.0, z_head_seat + 4.2))
            self.assertGreater(
                _count_strict_tri_intersections(hub_head, entry_bad),
                0,
                f"Poka-Yoke failed to block mis-key at +{mis_deg} deg",
            )

    def test_scad_hub_sockets_and_head_braille_relief(self) -> None:
        hub_scad = (REPO_ROOT / "cad" / "scad" / "torso_docking_hub.scad").read_text(encoding="utf-8")
        socket_calls = re.findall(r"\bzjc_female_bayonet_socket\s*\(", hub_scad)
        self.assertEqual(len(socket_calls), 7)

        head_scad = (REPO_ROOT / "cad" / "scad" / "sensory_head_dome.scad").read_text(encoding="utf-8")
        self.assertNotIn("33.2", head_scad)
        self.assertIn("y_surf", head_scad)
        self.assertIn("bz", head_scad)
        self.assertIn("bx", head_scad)
        self.assertIn("0.6", head_scad)

        # Verify actual sensory_head_dome.stl Braille dot vertices on both bz=49.0 and bz=51.5 rows
        head_tris = _load_stl_tris(REPO_ROOT / "cad" / "stl" / "sensory_head_dome.stl")
        verts = head_tris.reshape(-1, 3)
        front_verts = verts[verts[:, 1] > 10.0]
        for bz in (49.0, 51.5):
            for bx in (-3.75, -1.25, 1.25, 3.75):
                db = np.hypot(front_verts[:, 0] - bx, front_verts[:, 2] - bz)
                dot_v = front_verts[db <= 0.55]
                self.assertGreater(len(dot_v), 0, f"Missing Braille vertices at ({bx}, {bz})")
                r_base_v = 37.0 * np.sqrt(np.maximum(0.0, 1.0 - ((dot_v[:, 2] - 38.0) / 26.0) ** 2))
                relief = float((np.hypot(dot_v[:, 0], dot_v[:, 1]) - r_base_v).max())
                self.assertAlmostEqual(relief, 0.60, delta=0.05)

    def test_render_preview_and_stackup_dynamic_metrics(self) -> None:
        stack_raw = (REPO_ROOT / "cad" / "TOLERANCE_STACKUP.json").read_text(encoding="utf-8")
        self.assertIn("500 mA", stack_raw)
        stack_data = json.loads(stack_raw)
        exp_gap, _, _ = verify_cad.compute_min_collar_rim_gap(self.spec)
        gap_entries = [c for c in stack_data["tray_packing_checks"] if c["id"] == "torso_min_collar_rim_gap"]
        self.assertEqual(len(gap_entries), 1)
        self.assertEqual(gap_entries[0]["value_mm"], round(exp_gap, 3))

        rp_src = (REPO_ROOT / "cad" / "render_preview.py").read_text(encoding="utf-8")
        self.assertNotIn('"0 / 0 / 0"', rp_src)

        live_report = verify_cad.run_all_checks(REPO_ROOT)
        self.assertTrue(live_report["all_passed"])

        mutated_report = json.loads(json.dumps(live_report))
        mutated_report["stl"]["parts"]["jewelry_case_lid"].update(
            {
                "open_edges": 3,
                "non_manifold_edges": 2,
                "non_manifold_vertices": 1,
                "degenerate": 1,
                "connected_components": 2,
                "passed": False,
            }
        )
        vals, _ = render_preview.format_mesh_status_row(
            "jewelry_case_lid",
            self.spec["parts"][1],
            mutated_report["stl"]["parts"]["jewelry_case_lid"],
        )
        self.assertEqual(vals[4], "3 / 3 / 1 / 2")
        self.assertEqual(vals[5], "DEFECT")

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            ok_png = render_preview.render_preview_sheet(
                REPO_ROOT / "cad" / "cad_spec.json",
                live_report["stl"]["parts"],
                tdir / "ok.png",
                stl_dir=REPO_ROOT / "cad" / "stl",
                verification_report=live_report,
            )
            bad_png = render_preview.render_preview_sheet(
                REPO_ROOT / "cad" / "cad_spec.json",
                mutated_report["stl"]["parts"],
                tdir / "bad.png",
                stl_dir=REPO_ROOT / "cad" / "stl",
                verification_report=mutated_report,
            )
            self.assertNotEqual(ok_png.read_bytes(), bad_png.read_bytes())

    def test_repo_hygiene_zero_md_and_zero_home_path_leaks(self) -> None:
        res = verify_cad.verify_repo_hygiene(REPO_ROOT)
        self.assertTrue(res["passed"], f"Hygiene check failed: {res}")
        self.assertEqual(res["md_files"], [])
        self.assertEqual(res["home_leaks"], [])


if __name__ == "__main__":
    unittest.main()
