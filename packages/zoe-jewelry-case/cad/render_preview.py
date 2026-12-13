"""High-DPI (2400x1600, 300 DPI) Z-buffered STL preview sheet renderer for zoe-jewelry-case M2.

Rasterizes the actual binary .STL meshes from cad/stl/*.stl using a NumPy Z-buffer,
draws ZJC-BAY-72-3L / ZJC-BUS-6 engineering schematics, displays live verification metrics,
and enforces textbbox() non-overlap + R5 non-clinical research prototype framing.
"""

from __future__ import annotations

import json
import math
import struct
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from cad import verify_cad


FONT_BOLD_PATH = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
FONT_REG_PATH = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = FONT_BOLD_PATH if bold else FONT_REG_PATH
    if path.exists():
        return ImageFont.truetype(str(path), size=size)
    return ImageFont.load_default()


def _load_stl_triangles(stl_path: Path) -> tuple[np.ndarray, np.ndarray]:
    """Read binary STL into (M, 3, 3) float32 vertices and (M, 3) float32 normals."""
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
    verts = np.stack([arr["v0"], arr["v1"], arr["v2"]], axis=1).astype(np.float64)
    normals = arr["normal"].astype(np.float64)
    return verts, normals


def _rotation_matrix(elev_deg: float, azim_deg: float) -> np.ndarray:
    """Camera view rotation mapping world (X,Y,Z) to view (X_right, Y_up, Z_towards_cam)."""
    az = math.radians(azim_deg)
    el = math.radians(elev_deg)
    # Rotate around Z by -azim, then tilt around X by (90 - elev) so +Z goes up
    rz = np.array(
        [
            [math.cos(az), -math.sin(az), 0.0],
            [math.sin(az), math.cos(az), 0.0],
            [0.0, 0.0, 1.0],
        ]
    )
    rx = np.array(
        [
            [1.0, 0.0, 0.0],
            [0.0, math.sin(el), math.cos(el)],
            [0.0, -math.cos(el), math.sin(el)],
        ]
    )
    return rx @ rz


def rasterize_stl_panel(
    stl_path: Path,
    width: int,
    height: int,
    base_rgb: tuple[int, int, int],
    bg_rgb: tuple[int, int, int] = (248, 250, 252),
    elev_deg: float = 28.0,
    azim_deg: float = -38.0,
    margin_frac: float = 0.12,
) -> Image.Image:
    """Orthographic Z-buffered triangle rasterizer over an actual binary .STL mesh."""
    verts, normals = _load_stl_triangles(stl_path)
    rot = _rotation_matrix(elev_deg, azim_deg)

    # Center mesh before rotating
    v_flat = verts.reshape(-1, 3)
    center = 0.5 * (v_flat.min(axis=0) + v_flat.max(axis=0))
    v_rot = (verts - center) @ rot.T
    n_rot = normals @ rot.T

    # Backface cull in camera view space (+Z points toward viewer)
    front_mask = n_rot[:, 2] > 1e-4
    v_rot = v_rot[front_mask]
    n_rot = n_rot[front_mask]

    # Auto-scale to fit (width, height) with margin
    vx = v_rot[:, :, 0]
    vy = v_rot[:, :, 1]
    min_x, max_x = float(vx.min()), float(vx.max())
    min_y, max_y = float(vy.min()), float(vy.max())
    span_x = max(1e-3, max_x - min_x)
    span_y = max(1e-3, max_y - min_y)
    scale = min(
        width * (1.0 - 2.0 * margin_frac) / span_x,
        height * (1.0 - 2.0 * margin_frac) / span_y,
    )
    cx_p = width * 0.5 - 0.5 * (min_x + max_x) * scale
    cy_p = height * 0.5 + 0.5 * (min_y + max_y) * scale

    sx = v_rot[:, :, 0] * scale + cx_p
    sy = height - (v_rot[:, :, 1] * scale + cy_p)
    sz = v_rot[:, :, 2]

    # Compute screen-space signed area (note sy is flipped, so edge cross flips sign)
    x0, y0, z0 = sx[:, 0], sy[:, 0], sz[:, 0]
    x1, y1, z1 = sx[:, 1], sy[:, 1], sz[:, 1]
    x2, y2, z2 = sx[:, 2], sy[:, 2], sz[:, 2]
    area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
    keep = np.abs(area) > 0.02
    x0, y0, z0 = x0[keep], y0[keep], z0[keep]
    x1, y1, z1 = x1[keep], y1[keep], z1[keep]
    x2, y2, z2 = x2[keep], y2[keep], z2[keep]
    area = area[keep]
    n_rot = n_rot[keep]

    # Per-triangle Phong/Lambertian + silhouette rim shading
    key_dir = np.array([0.42, 0.52, 0.74])
    key_dir /= np.linalg.norm(key_dir)
    fill_dir = np.array([-0.62, -0.18, 0.76])
    fill_dir /= np.linalg.norm(fill_dir)

    diff_key = np.clip(n_rot @ key_dir, 0.0, 1.0)
    diff_fill = np.clip(n_rot @ fill_dir, 0.0, 1.0)
    nz = np.clip(n_rot[:, 2], 0.0, 1.0)
    spec = (nz ** 14) * 0.28
    silhouette = np.where(nz < 0.22, 0.78 + 0.22 * (nz / 0.22), 1.0)
    intensity = np.clip((0.26 + 0.62 * diff_key + 0.24 * diff_fill) * silhouette, 0.12, 1.15)

    base_arr = np.array(base_rgb, dtype=np.float64)
    tri_colors = np.clip(
        intensity[:, None] * base_arr[None, :] + spec[:, None] * 255.0, 0.0, 255.0
    ).astype(np.uint8)

    # Bounding boxes
    ix0 = np.maximum(0, np.floor(np.minimum(np.minimum(x0, x1), x2)).astype(np.int32))
    ix1 = np.minimum(width - 1, np.ceil(np.maximum(np.maximum(x0, x1), x2)).astype(np.int32))
    iy0 = np.maximum(0, np.floor(np.minimum(np.minimum(y0, y1), y2)).astype(np.int32))
    iy1 = np.minimum(height - 1, np.ceil(np.maximum(np.maximum(y0, y1), y2)).astype(np.int32))

    # Render back-to-front or Z-buffer per triangle
    # Use Z-buffer initialized to -inf (larger Z is closer to viewer)
    zbuf = np.full((height, width), -1e9, dtype=np.float64)
    img = np.empty((height, width, 3), dtype=np.uint8)
    img[:, :] = bg_rgb

    px_grid = np.arange(width, dtype=np.float64) + 0.5
    py_grid = np.arange(height, dtype=np.float64) + 0.5

    inv_area = 1.0 / area
    # Sort triangles slightly so most front triangles win early, though Z-buffer is exact
    for i in range(len(area)):
        bx0, bx1 = int(ix0[i]), int(ix1[i])
        by0, by1 = int(iy0[i]), int(iy1[i])
        if bx1 < bx0 or by1 < by0:
            continue

        xs = px_grid[bx0 : bx1 + 1][None, :]
        ys = py_grid[by0 : by1 + 1][:, None]

        # Barycentric weights (handle negative area when sy flipped)
        ia = inv_area[i]
        w0 = ((x1[i] - xs) * (y2[i] - ys) - (x2[i] - xs) * (y1[i] - ys)) * ia
        w1 = ((x2[i] - xs) * (y0[i] - ys) - (x0[i] - xs) * (y2[i] - ys)) * ia
        w2 = 1.0 - w0 - w1

        inside = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
        if not np.any(inside):
            continue

        zp = w0 * z0[i] + w1 * z1[i] + w2 * z2[i]
        zb_sub = zbuf[by0 : by1 + 1, bx0 : bx1 + 1]
        hit = inside & (zp > zb_sub)
        if np.any(hit):
            zb_sub[hit] = zp[hit]
            img[by0 : by1 + 1, bx0 : bx1 + 1][hit] = tri_colors[i]

    return Image.fromarray(img, mode="RGB")


class TextLayoutGuard:
    """Tracks rendered text bounding boxes to guarantee zero overlapping labels."""

    def __init__(self, draw: ImageDraw.ImageDraw) -> None:
        self.draw = draw
        self.boxes: list[tuple[int, int, int, int, str]] = []

    def text(
        self,
        xy: tuple[float, float],
        msg: str,
        font: ImageFont.ImageFont,
        fill: tuple[int, int, int],
        anchor: str = "la",
        bounds: tuple[int, int, int, int] | None = None,
    ) -> tuple[int, int, int, int]:
        bbox = self.draw.textbbox(xy, msg, font=font, anchor=anchor)
        x0, y0, x1, y1 = [int(v) for v in bbox]
        if bounds is not None:
            bx0, by0, bx1, by1 = bounds
            if x0 < bx0 or y0 < by0 or x1 > bx1 or y1 > by1:
                raise ValueError(
                    f"Text '{msg}' bbox {bbox} exceeds panel bounds {bounds}"
                )
        for ox0, oy0, ox1, oy1, omsg in self.boxes:
            if not (x1 <= ox0 or x0 >= ox1 or y1 <= oy0 or y0 >= oy1):
                raise ValueError(
                    f"Text '{msg}' bbox {bbox} overlaps '{omsg}' bbox {(ox0, oy0, ox1, oy1)}"
                )
        self.boxes.append((x0, y0, x1, y1, msg))
        self.draw.text(xy, msg, font=font, fill=fill, anchor=anchor)
        return (x0, y0, x1, y1)


def _draw_bayonet_schematic(
    draw: ImageDraw.ImageDraw,
    guard: TextLayoutGuard,
    box: tuple[int, int, int, int],
    spec: dict[str, Any],
    font_b: ImageFont.ImageFont,
    font_r: ImageFont.ImageFont,
    font_s: ImageFont.ImageFont,
) -> None:
    x0, y0, x1, y1 = box
    guard.text((x0 + 18, y0 + 14), "ZJC-BAY-72-3L BAYONET & ZJC-BUS-6 SCHEMATIC", font_b, (15, 23, 42), bounds=box)

    # Left circle: Bayonet Female/Male concentric interface (center at x0+280, y0+340)
    cx, cy = x0 + 275, y0 + 345
    scale = 5.4  # 1 mm = 5.4 px (R=36 -> 194 px)
    for diam, color, width in (
        (72.0, (30, 41, 59), 3),
        (66.0, (100, 116, 139), 2),
        (65.2, (13, 148, 136), 3),
        (58.6, (2, 132, 199), 2),
        (58.0, (51, 65, 85), 2),
        (48.0, (15, 23, 42), 3),
    ):
        r = diam * 0.5 * scale
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=color, width=width)

    # Draw 3 asymmetric lugs (40° at 0°, 30° at 120°, 30° at 240°)
    for lug in spec["bayonet_standard"]["lugs"]:
        c = lug["center_deg"]
        hs = lug["male_span_deg"] * 0.5
        r_in = 29.0 * scale
        r_out = 32.6 * scale
        pts = []
        for deg in np.linspace(c - hs, c + hs, 16):
            rad = math.radians(deg)
            pts.append((cx + r_out * math.cos(rad), cy - r_out * math.sin(rad)))
        for deg in np.linspace(c + hs, c - hs, 16):
            rad = math.radians(deg)
            pts.append((cx + r_in * math.cos(rad), cy - r_in * math.sin(rad)))
        draw.polygon(pts, fill=(13, 148, 136, 128), outline=(15, 118, 110))

    # Draw 6 ZJC-BUS-6 pogo/pad nodes at R=26.5 mm (60° pitch)
    r_bus = 26.5 * scale
    for idx, ang in enumerate(spec["bayonet_standard"]["bus_6"]["pad_angles_deg"]):
        rad = math.radians(ang)
        px = cx + r_bus * math.cos(rad)
        py = cy - r_bus * math.sin(rad)
        col = (220, 38, 38) if idx == 0 else ((217, 119, 6) if idx == 1 else (37, 99, 235))
        draw.ellipse((px - 7, py - 7, px + 7, py + 7), fill=col, outline=(15, 23, 42), width=2)

    # Clear callout table on right half of Panel 4 (derived from spec)
    bay = spec["bayonet_standard"]
    bus = bay["bus_6"]
    lugs = bay["lugs"]
    tx = x0 + 540
    ty = y0 + 78
    rows = [
        ("Standard", f"{spec['standard']} (3-Lead Hermit-Shell)"),
        ("Collar / Pocket OD/ID", f"{bay['collar_od_mm']:.2f} mm / {bay['pocket_id_mm']:.2f} mm"),
        ("Lug / Throat / Spigot", f"{bay['lug_od_mm']:.2f} / {bay['throat_id_mm']:.2f} / {bay['spigot_od_mm']:.2f} mm"),
        ("Central Plenum Bore", f"{bay['bore_id_mm']:.2f} mm ({len(spec['torso_ports'])} Ports, Zero Collision)"),
        (
            "Asymmetric Key Lugs",
            ", ".join(f"{int(l['male_span_deg'])} deg @ {int(l['center_deg'])}" for l in lugs),
        ),
        ("Twist / Hard Stop", f"{bay['twist_cw_deg']:.1f} deg CW / {bay['hard_stop_deg']:.1f} deg Stop"),
        ("Axial Lug / Groove", f"{bay['lug_thickness_mm']:.2f} mm in {bay['groove_height_mm']:.2f} mm (+{bay['wave_washer_mm']:.0f} mm Wave)"),
        ("ZJC-BUS-6 Pitch", f"PCD {bus['pcd_mm']:.2f} mm (R={bus['pitch_radius_mm']:.2f}, 60 deg)"),
        ("Pin 1 (Red)", "GND (First-Make 42 deg CW)"),
        ("Pin 2 (Amber)", "VBUS_5V (Last-Make, 500 mA PTC)"),
        ("Pins 3-6 (Blue)", "BUS_TX, BUS_RX, MOD_ID, INTERLOCK"),
    ]
    for idx, (k, v) in enumerate(rows):
        ry = ty + idx * 44
        guard.text((tx, ry), f"{k}:", font_b, (30, 41, 59), bounds=box)
        guard.text((tx + 245, ry), v, font_r, (51, 65, 85), bounds=box)

    guard.text(
        (cx, y1 - 36),
        f"OD {bay['collar_od_mm']:.0f} | LUG {bay['lug_od_mm']:.1f} | THROAT {bay['throat_id_mm']:.1f} | SPIGOT {bay['spigot_od_mm']:.0f} | BORE {bay['bore_id_mm']:.0f} mm",
        font_s,
        (51, 65, 85),
        anchor="ma",
        bounds=box,
    )


def format_mesh_status_row(
    part_name: str,
    part_spec: dict[str, Any],
    m: dict[str, Any],
) -> tuple[list[str], list[tuple[int, int, int]]]:
    """Derive Panel 5 row strings and colors strictly from verify_cad STL metrics."""
    bb = m.get("bbox_mm", part_spec["nominal_bbox_mm"])
    tris = int(m.get("triangles", 0))
    vol_cm3 = float(m.get("signed_volume_mm3", 0.0)) / 1000.0

    req_keys = (
        "open_edges",
        "non_manifold_edges",
        "non_manifold_vertices",
        "degenerate",
        "connected_components",
        "passed",
    )
    if any(k not in m or m[k] is None for k in req_keys):
        counts_str = "? / ? / ? / ?"
        status_str = "DEFECT"
        ok = False
    else:
        open_e = int(m["open_edges"])
        nm_total = int(m["non_manifold_edges"]) + int(m["non_manifold_vertices"])
        deg_t = int(m["degenerate"])
        comp = int(m["connected_components"])
        counts_str = f"{open_e} / {nm_total} / {deg_t} / {comp}"
        ok = bool(m["passed"]) and open_e == 0 and nm_total == 0 and deg_t == 0 and comp == 1
        status_str = "WATERTIGHT" if ok else "DEFECT"

    status_col = (22, 163, 74) if ok else (185, 28, 28)
    vals = [
        part_name,
        f"{bb[0]:.1f}x{bb[1]:.1f}x{bb[2]:.1f}",
        f"{tris:,}",
        f"{vol_cm3:.1f}",
        counts_str,
        status_str,
    ]
    colors = [(30, 41, 59), (51, 65, 85), (51, 65, 85), (51, 65, 85), status_col, status_col]
    return vals, colors


def render_preview_sheet(
    spec_or_path: dict[str, Any] | Path | str,
    metrics: dict[str, dict[str, Any]],
    out_png: Path | str,
    stl_dir: Path | str | None = None,
    verification_report: dict[str, Any] | None = None,
) -> Path:
    """Render 2400x1600 px 300 DPI CAD verification sheet from actual .STL meshes."""
    if isinstance(spec_or_path, (str, Path)):
        spec_path = Path(spec_or_path)
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        repo_root = spec_path.parent.parent
    else:
        spec = spec_or_path
        repo_root = Path(out_png).resolve().parent.parent

    stl_root = Path(stl_dir) if stl_dir is not None else (repo_root / "cad" / "stl")
    out_path = Path(out_png)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    W, H = 2400, 1600
    canvas = Image.new("RGB", (W, H), (241, 245, 249))
    draw = ImageDraw.Draw(canvas)
    guard = TextLayoutGuard(draw)

    f_title = _load_font(34, bold=True)
    f_sub = _load_font(20, bold=False)
    f_h2 = _load_font(22, bold=True)
    f_body = _load_font(17, bold=False)
    f_body_b = _load_font(17, bold=True)
    f_small = _load_font(15, bold=False)
    f_warn = _load_font(22, bold=True)
    f_warn_s = _load_font(17, bold=True)

    # Top Header Bar
    draw.rectangle((0, 0, W, 102), fill=(15, 23, 42))
    guard.text(
        (36, 18),
        "ZOE JEWELRY CASE — MODULAR HARDWARE CAD KIT (ZJC-BAY-72-3L / ZJC-BUS-6)",
        f_title,
        (248, 250, 252),
        bounds=(0, 0, W, 102),
    )
    guard.text(
        (36, 66),
        "220 x 220 x 220 mm Print-Bed Envelope | 7-Port Universal Twist-Lock Hub | Watertight STL Z-Buffer Sheet (300 DPI)",
        f_sub,
        (148, 163, 184),
        bounds=(0, 0, W, 102),
    )

    # Panel boxes
    p1 = (30, 120, 790, 760)
    p2 = (810, 120, 1590, 760)
    p3 = (1610, 120, 2370, 760)
    p4 = (30, 780, 1190, 1410)
    p5 = (1210, 780, 2370, 1410)
    for box in (p1, p2, p3, p4, p5):
        draw.rectangle(box, fill=(255, 255, 255), outline=(203, 213, 225), width=2)

    # --- Panel 1: Tray & Lid STL Renders ---
    guard.text((p1[0] + 18, p1[1] + 14), "1. HEIRLOOM 5-BAY TRAY & LID (216x216 mm)", f_h2, (15, 23, 42), bounds=p1)
    tray_img = rasterize_stl_panel(stl_root / "jewelry_case_tray.stl", 420, 420, (59, 110, 140), bg_rgb=(255, 255, 255), elev_deg=32, azim_deg=-42)
    lid_img = rasterize_stl_panel(stl_root / "jewelry_case_lid.stl", 300, 300, (90, 143, 168), bg_rgb=(255, 255, 255), elev_deg=28, azim_deg=-38)
    canvas.paste(tray_img, (p1[0] + 16, p1[1] + 100))
    canvas.paste(lid_img, (p1[0] + 444, p1[1] + 160))
    guard.text((p1[0] + 225, p1[1] + 545), "Tray: 216 x 216 x 108 mm", f_body_b, (30, 41, 59), anchor="ma", bounds=p1)
    guard.text((p1[0] + 594, p1[1] + 545), "Lid: 216 x 216 x 32 mm", f_body_b, (30, 41, 59), anchor="ma", bounds=p1)
    guard.text((p1[0] + 380, p1[3] - 42), "Simultaneous 8-Part Fit | 3.5 mm Skirt (1.5 mm Clearance)", f_small, (71, 85, 105), anchor="ma", bounds=p1)

    # --- Panel 2: Torso Docking Hub STL Render ---
    guard.text((p2[0] + 18, p2[1] + 14), "2. 7-PORT TORSO DOCKING HUB (104x100x164 mm)", f_h2, (15, 23, 42), bounds=p2)
    hub_img = rasterize_stl_panel(stl_root / "torso_docking_hub.stl", 540, 500, (45, 125, 111), bg_rgb=(255, 255, 255), elev_deg=20, azim_deg=-35)
    canvas.paste(hub_img, (p2[0] + 20, p2[1] + 75))
    port_notes = [
        ("HEAD (+Z)", "(0, 0, +82) -> head_dome"),
        ("BRAIN (+Y)", "(0, +50, +16) -> brain_puck"),
        ("SPINE (-Y)", "(0, -50, 0) -> spinal_cpg"),
        ("ARM_L (-X)", "(-52, 0, +40) -> arm_left"),
        ("ARM_R (+X)", "(+52, 0, +40) -> arm_right"),
        ("LEG_L (-X)", "(-52, 0, -40) -> leg_left"),
        ("LEG_R (+X)", "(+52, 0, -40) -> leg_right"),
    ]
    for idx, (pn, pd) in enumerate(port_notes):
        ry = p2[1] + 110 + idx * 62
        guard.text((p2[0] + 555, ry), pn, f_body_b, (13, 148, 136), bounds=p2)
        guard.text((p2[0] + 555, ry + 22), pd, f_small, (71, 85, 105), bounds=p2)
    min_gap, min_pair, _ = verify_cad.compute_min_collar_rim_gap(spec)
    guard.text(
        (p2[0] + 390, p2[3] - 42),
        f"Min Collar Rim Gap: {min_gap:.2f} mm ({min_pair}) | {int(spec['bayonet_standard']['bore_id_mm'])} mm Plenum",
        f_small,
        (71, 85, 105),
        anchor="ma",
        bounds=p2,
    )

    # --- Panel 3: Snap-In Modules STL Renders ---
    guard.text((p3[0] + 18, p3[1] + 14), "3. SNAP-IN MODULES & COUPLER RING", f_h2, (15, 23, 42), bounds=p3)
    brain_img = rasterize_stl_panel(stl_root / "cognitive_brain_puck.stl", 230, 260, (155, 89, 182), bg_rgb=(255, 255, 255), elev_deg=30, azim_deg=-35)
    head_img = rasterize_stl_panel(stl_root / "sensory_head_dome.stl", 230, 260, (217, 119, 6), bg_rgb=(255, 255, 255), elev_deg=20, azim_deg=155)
    coupler_img = rasterize_stl_panel(stl_root / "limb_spine_coupler_ring.stl", 230, 260, (75, 85, 99), bg_rgb=(255, 255, 255), elev_deg=34, azim_deg=-35)
    canvas.paste(brain_img, (p3[0] + 20, p3[1] + 115))
    canvas.paste(head_img, (p3[0] + 265, p3[1] + 115))
    canvas.paste(coupler_img, (p3[0] + 510, p3[1] + 115))

    guard.text((p3[0] + 135, p3[1] + 400), "Brain Puck", f_body_b, (126, 34, 206), anchor="ma", bounds=p3)
    guard.text((p3[0] + 135, p3[1] + 428), "74 x 74 x 44 mm", f_small, (51, 65, 85), anchor="ma", bounds=p3)
    guard.text((p3[0] + 135, p3[1] + 455), "9-Petal + Button Well", f_small, (100, 116, 139), anchor="ma", bounds=p3)

    guard.text((p3[0] + 380, p3[1] + 400), "Head Dome", f_body_b, (180, 83, 9), anchor="ma", bounds=p3)
    guard.text((p3[0] + 380, p3[1] + 428), "74 x 74 x 64 mm", f_small, (51, 65, 85), anchor="ma", bounds=p3)
    guard.text((p3[0] + 380, p3[1] + 455), "Stereo + 2x4 Braille", f_small, (100, 116, 139), anchor="ma", bounds=p3)

    guard.text((p3[0] + 625, p3[1] + 400), "Coupler Ring (x5)", f_body_b, (55, 65, 81), anchor="ma", bounds=p3)
    guard.text((p3[0] + 625, p3[1] + 428), "72 x 72 x 24 mm", f_small, (51, 65, 85), anchor="ma", bounds=p3)
    guard.text((p3[0] + 625, p3[1] + 455), "4x M3 + 2x Dowel", f_small, (100, 116, 139), anchor="ma", bounds=p3)

    guard.text((p3[0] + 380, p3[3] - 42), "All 3 Modules Share Identical ZJC-BAY-72-3L Spigot & ZJC-BUS-6 Pads", f_small, (71, 85, 105), anchor="ma", bounds=p3)

    # --- Panel 4: Bayonet Schematic ---
    _draw_bayonet_schematic(draw, guard, p4, spec, f_body_b, f_body, f_small)

    # --- Panel 5: Live Verification Metrics & Packing Table ---
    guard.text((p5[0] + 18, p5[1] + 14), "VERIFIED MESH INTEGRITY & 5-BAY TRAY PACKING", f_h2, (15, 23, 42), bounds=p5)
    cols_x = [p5[0] + 22, p5[0] + 285, p5[0] + 485, p5[0] + 610, p5[0] + 740, p5[0] + 995]
    hy = p5[1] + 66
    for cx, hdr in zip(cols_x, ["STL Part", "BBox (mm)", "Tris", "Vol (cm3)", "Open/NM/Deg/Comp", "Status"]):
        guard.text((cx, hy), hdr, f_body_b, (15, 23, 42), bounds=p5)
    draw.line((p5[0] + 18, hy + 28, p5[2] - 18, hy + 28), fill=(148, 163, 184), width=2)

    verif_parts = verification_report.get("stl", {}).get("parts", {}) if verification_report is not None else {}
    req_metric_keys = (
        "open_edges",
        "non_manifold_edges",
        "non_manifold_vertices",
        "degenerate",
        "connected_components",
        "passed",
    )
    for idx, part in enumerate(spec["parts"]):
        name = part["name"]
        m = verif_parts.get(name) or metrics.get(name, {})
        if any(k not in m or m[k] is None for k in req_metric_keys):
            stl_file = stl_root / f"{name}.stl"
            if stl_file.exists():
                m = verify_cad.verify_stl_file(
                    stl_file,
                    expected_bbox_mm=part["nominal_bbox_mm"],
                    max_bed_mm=float(spec["bed_envelope_mm"][0]),
                )
        ry = hy + 40 + idx * 42
        vals, colors = format_mesh_status_row(name, part, m)
        for cx, val, col in zip(cols_x, vals, colors):
            guard.text((cx, ry), val, f_small, col, bounds=p5)

    # Reconciled 5-Bay summary below table
    tp = spec["tray_packing"]
    cav = tp["internal_cavity_mm"]
    b1 = tp["bays"][0]
    total_packed = sum(int(b["qty"]) for b in tp["bays"])
    skirt_clr = (tp["tray_outer_mm"][2] - tp["lid_skirt_drop_mm"]) - (tp["floor_mm"] + b1["packed_dims_mm"][2])
    by0 = p5[1] + 355
    draw.line((p5[0] + 18, by0 - 12, p5[2] - 18, by0 - 12), fill=(203, 213, 225), width=2)
    guard.text(
        (p5[0] + 22, by0),
        f"RECONCILED 5-BAY TRAY PACKING ({int(cav[0])}x{int(cav[1])}x{int(cav[2])} mm CAVITY):",
        f_body_b,
        (15, 23, 42),
        bounds=p5,
    )
    for idx, bay_cfg in enumerate(tp["bays"]):
        ry = by0 + 34 + idx * 34
        line = (
            f"{bay_cfg['bay_id']} ({bay_cfg['inner_mm'][0]:.1f}x{bay_cfg['inner_mm'][1]:.1f} mm): "
            f"{bay_cfg['qty']}x {bay_cfg['part_name']} [{bay_cfg['packed_orientation']}]"
        )
        guard.text((p5[0] + 28, ry), line, f_small, (51, 65, 85), bounds=p5)
    guard.text(
        (p5[0] + 22, p5[3] - 38),
        f"All {total_packed} printable parts pack simultaneously; Lid {tp['lid_skirt_drop_mm']:.1f} mm skirt clears Torso Hub by {skirt_clr:.1f} mm.",
        f_small,
        (22, 101, 52),
        bounds=p5,
    )

    # --- Bottom R5 Safety Banner ---
    b_box = (30, 1430, 2370, 1580)
    draw.rectangle(b_box, fill=(254, 242, 242), outline=(185, 28, 28), width=4)
    r5 = spec["r5_safety"]
    fl = r5["safety_flags"]
    guard.text(
        (52, 1446),
        f"R5 SAFETY NOTICE: {r5['framing']}",
        f_warn,
        (153, 27, 27),
        bounds=b_box,
    )
    guard.text(
        (52, 1484),
        r5["clinical_oversight_notice"],
        f_warn_s,
        (127, 29, 29),
        bounds=b_box,
    )
    guard.text(
        (52, 1522),
        (
            f"Safety Flags: medical_device_cleared={fl['medical_device_cleared']} | "
            f"clinical_action_authorized={fl['clinical_action_authorized']} | "
            f"cure_claim={fl['cure_claim']} | sentience_claimed={fl['sentience_claimed']} | "
            f"executed={fl['executed']} | tokens_used={fl['tokens_used']}"
        ),
        f_body_b,
        (153, 27, 27),
        bounds=b_box,
    )

    canvas.save(out_path, format="PNG", dpi=(300, 300))
    return out_path
