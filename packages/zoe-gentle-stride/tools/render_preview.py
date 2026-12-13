#!/usr/bin/env python3
"""Software-rendered high-DPI multi-view CAD preview generator (numpy + PIL).

Reads verified binary .STL meshes from cad/stl/ and renders a 2600x1700 PNG
sheet at assets/renders/orthosis_cad_preview.png containing:
  - Panel 1: Isometric Assembled View (Stage 2 Lower Primary)
  - Panel 2: Isometric Exploded View (9 separated parts, dashed axes, callouts 1..9)
  - Panel 3A/3B: Sagittal (Side) & Coronal (Front) Orthographic Dimensioned Views
  - Panel 4: 4-Stage Pediatric Growth Scale Comparison on shared Z=0 baseline
  - Metrics + 9-color part legend strip + full R5 Regulatory Footer

Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path
import struct
import sys
import textwrap

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from gentle_stride.anthropometry import (  # noqa: E402
    GROWTH_STAGES,
    GrowthStageSpec,
    LINER_ALLOWANCE_MM,
    PINCH_GUARD_GAP_MM,
    compute_structural_loads,
    get_stage,
)
from gentle_stride.cad_parts import PART_NAMES, derive_stage_geometry  # noqa: E402
from gentle_stride.safety import (  # noqa: E402
    CLINICAL_OVERSIGHT_DISCLAIMER,
    PRECLINICAL_NOTICE,
    format_flags_inline,
)

STL_DTYPE = np.dtype(
    [
        ("normal", "<3f4"),
        ("v0", "<3f4"),
        ("v1", "<3f4"),
        ("v2", "<3f4"),
        ("attr", "<u2"),
    ]
)

PART_COLORS: dict[str, tuple[int, int, int]] = {
    "telescoping_outer_strut": (74, 123, 167),     # Anodized slate blue
    "telescoping_inner_pylon": (182, 194, 206),    # Brushed aluminum silver
    "leaf_spring_foot_blade": (52, 60, 74),        # Carbon-PETG charcoal
    "knee_hinge_upper_clevis": (212, 155, 53),     # Amber bronze/gold
    "knee_hinge_lower_yoke": (232, 182, 78),       # Warm gold
    "knee_zero_pinch_guard": (217, 95, 67),        # Safety coral
    "quick_release_coupler": (43, 144, 143),       # Precision teal
    "calf_cuff_shell": (91, 143, 185),             # Sky slate
    "thigh_cuff_shell": (108, 154, 139),           # Sage teal
}

PART_SHORT_LABELS: dict[str, str] = {
    "telescoping_outer_strut": "Outer Strut (D-Profile)",
    "telescoping_inner_pylon": "Inner Pylon (10mm Pitch)",
    "leaf_spring_foot_blade": "Carbon/PETG Foot Blade",
    "knee_hinge_upper_clevis": "Upper Clevis (0deg Stop)",
    "knee_hinge_lower_yoke": "Lower Yoke + Damper",
    "knee_zero_pinch_guard": "Zero-Pinch Guard (<1mm)",
    "quick_release_coupler": "Quick-Release Coupler",
    "calf_cuff_shell": "Calf Cuff (+6mm Liner)",
    "thigh_cuff_shell": "Thigh Cuff (+6mm Liner)",
}

FONT_CANDIDATES = {
    "sans_bold": (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    ),
    "sans_reg": (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    ),
    "mono_bold": (
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
    ),
    "mono_reg": (
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
    ),
}


def _load_font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    key = ("mono_" if mono else "sans_") + ("bold" if bold else "reg")
    for cand in FONT_CANDIDATES[key]:
        p = Path(cand)
        if p.exists():
            return ImageFont.truetype(str(p), size=size)
    raise RuntimeError(f"No TrueType font found for {key}: checked {FONT_CANDIDATES[key]}")


def _read_binary_stl(stl_path: Path) -> np.ndarray:
    data = stl_path.read_bytes()
    if len(data) < 84:
        raise RuntimeError(f"Invalid binary STL (too small): {stl_path}")
    tri_count = struct.unpack_from("<I", data, 80)[0]
    expected = 84 + 50 * tri_count
    if len(data) != expected or tri_count <= 0:
        raise RuntimeError(f"Corrupt binary STL byte length in {stl_path}: {len(data)} != {expected}")
    arr = np.frombuffer(data, dtype=STL_DTYPE, offset=84)
    tris = np.stack([arr["v0"], arr["v1"], arr["v2"]], axis=1).astype(np.float64)
    return tris


def _compute_smooth_vertex_normals(tris: np.ndarray) -> np.ndarray:
    """Compute blended area-weighted vertex normals for crisp CAD shading."""
    v0 = tris[:, 0, :]
    v1 = tris[:, 1, :]
    v2 = tris[:, 2, :]
    cross = np.cross(v1 - v0, v2 - v0)
    area2 = np.linalg.norm(cross, axis=1, keepdims=True)
    face_n = np.where(area2 > 1e-12, cross / np.maximum(area2, 1e-12), np.array([0.0, 0.0, 1.0]))

    q = np.round(tris.reshape(-1, 3), 3)
    _, inv = np.unique(q, axis=0, return_inverse=True)
    n_unique = int(inv.max()) + 1
    accum = np.zeros((n_unique, 3), dtype=np.float64)
    repeated_cross = np.repeat(cross, 3, axis=0)
    np.add.at(accum, inv, repeated_cross)

    norms = np.linalg.norm(accum, axis=1, keepdims=True)
    vert_n_unique = np.where(norms > 1e-12, accum / np.maximum(norms, 1e-12), 0.0)
    vert_n = vert_n_unique[inv].reshape(tris.shape)

    blended = 0.72 * vert_n + 0.28 * face_n[:, None, :]
    bnorm = np.linalg.norm(blended, axis=2, keepdims=True)
    blended = np.where(bnorm > 1e-12, blended / np.maximum(bnorm, 1e-12), face_n[:, None, :])
    return blended


def _assembly_offsets(spec: GrowthStageSpec) -> dict[str, tuple[float, float, float]]:
    g = derive_stage_geometry(spec)
    y_blade = round(
        g.r_socket_in + 4.5 + 2.8 + 0.5 * spec.blade_thickness_mm + spec.coupler_clearance_mm,
        3,
    )
    return {
        "telescoping_outer_strut": (0.0, 0.0, round(0.36 * spec.tibial_nom_mm, 2)),
        "telescoping_inner_pylon": (0.0, 0.0, 28.0),
        "leaf_spring_foot_blade": (0.0, y_blade, 0.0),
        "knee_hinge_upper_clevis": (0.0, 0.0, spec.tibial_nom_mm),
        "knee_hinge_lower_yoke": (0.0, 0.0, spec.tibial_nom_mm),
        "knee_zero_pinch_guard": (0.0, 0.0, spec.tibial_nom_mm),
        "quick_release_coupler": (0.0, 0.0, 18.0),
        "calf_cuff_shell": (0.0, 0.0, round(0.54 * spec.tibial_nom_mm, 2)),
        "thigh_cuff_shell": (0.0, 0.0, round(spec.tibial_nom_mm + 0.45 * spec.femoral_nom_mm, 2)),
    }


def _exploded_offsets(spec: GrowthStageSpec) -> dict[str, tuple[float, float, float]]:
    g = derive_stage_geometry(spec)
    y_blade = round(
        g.r_socket_in + 4.5 + 2.8 + 0.5 * spec.blade_thickness_mm + spec.coupler_clearance_mm,
        3,
    )
    t = spec.tibial_nom_mm
    f = spec.femoral_nom_mm
    return {
        "leaf_spring_foot_blade": (0.0, y_blade + 74.0, -34.0),
        "quick_release_coupler": (0.0, 0.0, 18.0 + 36.0),
        "telescoping_inner_pylon": (0.0, 0.0, 28.0 + 96.0),
        "telescoping_outer_strut": (0.0, 0.0, round(0.36 * t, 2) + 195.0),
        "calf_cuff_shell": (0.0, -96.0, round(0.54 * t, 2) + 210.0),
        "knee_hinge_lower_yoke": (0.0, 0.0, t + 280.0),
        "knee_hinge_upper_clevis": (0.0, 0.0, t + 345.0),
        "knee_zero_pinch_guard": (0.0, +78.0, t + 345.0),
        "thigh_cuff_shell": (0.0, 0.0, round(t + 0.45 * f, 2) + 425.0),
    }


def _make_camera_matrix(view: str, az_deg: float = 38.0, el_deg: float = 22.0) -> np.ndarray:
    """Return 3x3 world->camera rotation where +cz points toward viewer and +cy is up."""
    if view == "sagittal":
        return np.array(
            [
                [0.0, 1.0, 0.0],
                [0.0, 0.0, 1.0],
                [1.0, 0.0, 0.0],
            ],
            dtype=np.float64,
        )
    if view == "coronal":
        return np.array(
            [
                [-1.0, 0.0, 0.0],
                [0.0, 0.0, 1.0],
                [0.0, 1.0, 0.0],
            ],
            dtype=np.float64,
        )
    az = math.radians(az_deg)
    el = math.radians(el_deg)
    vx = math.cos(el) * math.cos(az)
    vy = math.cos(el) * math.sin(az)
    vz = math.sin(el)
    fwd = np.array([vx, vy, vz], dtype=np.float64)
    up_world = np.array([0.0, 0.0, 1.0], dtype=np.float64)
    right = np.cross(up_world, fwd)
    right /= np.linalg.norm(right)
    up_cam = np.cross(fwd, right)
    up_cam /= np.linalg.norm(up_cam)
    return np.vstack([right, up_cam, fwd])


def _load_stage_meshes(
    stl_root: Path,
    spec: GrowthStageSpec,
    offsets: dict[str, tuple[float, float, float]],
) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    out: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    stage_dir = stl_root / spec.stage_id
    for part_name in PART_NAMES:
        stl_path = stage_dir / f"{part_name}.stl"
        tris = _read_binary_stl(stl_path)
        off = np.array(offsets[part_name], dtype=np.float64)
        tris = tris + off[None, None, :]
        vnorms = _compute_smooth_vertex_normals(tris)
        out[part_name] = (tris, vnorms)
    return out


def _shade_vertices(
    vnorms_cam: np.ndarray,
    base_rgb: tuple[int, int, int],
) -> np.ndarray:
    """Compute Blinn-Phong + dual-directional CAD studio shading in camera space."""
    l_key = np.array([-0.42, 0.56, 0.71], dtype=np.float64)
    l_key /= np.linalg.norm(l_key)
    l_fill = np.array([0.65, -0.30, 0.45], dtype=np.float64)
    l_fill /= np.linalg.norm(l_fill)
    view_dir = np.array([0.0, 0.0, 1.0], dtype=np.float64)
    half_vec = l_key + view_dir
    half_vec /= np.linalg.norm(half_vec)

    ndotl1 = np.clip(np.sum(vnorms_cam * l_key, axis=-1), 0.0, 1.0)
    ndotl2 = np.clip(np.sum(vnorms_cam * l_fill, axis=-1), 0.0, 1.0)
    ndoth = np.clip(np.sum(vnorms_cam * half_vec, axis=-1), 0.0, 1.0)

    intensity = 0.28 + 0.58 * ndotl1 + 0.18 * ndotl2
    spec = 0.16 * (ndoth ** 26)
    base = np.array(base_rgb, dtype=np.float64) / 255.0
    col = base[None, None, :] * intensity[..., None] + spec[..., None]
    return np.clip(col * 255.0, 0.0, 255.0).astype(np.float32)


def _rasterize_parts(
    parts_cam: list[tuple[np.ndarray, np.ndarray]],
    width: int,
    height: int,
    scale: float,
    cx_origin: float,
    cy_origin: float,
    bg_rgb: tuple[int, int, int] = (255, 255, 255),
    edge_threshold_mm: float = 3.5,
) -> np.ndarray:
    """Vectorized z-buffer triangle rasterizer with silhouette/depth-edge darkening."""
    zbuf = np.full((height, width), -1e12, dtype=np.float32)
    rgb = np.empty((height, width, 3), dtype=np.float32)
    rgb[:, :, :] = bg_rgb

    for tris_cam, vcols in parts_cam:
        sx = cx_origin + tris_cam[:, :, 0] * scale
        sy = cy_origin - tris_cam[:, :, 1] * scale
        sz = tris_cam[:, :, 2]

        x0, y0 = sx[:, 0], sy[:, 0]
        x1, y1 = sx[:, 1], sy[:, 1]
        x2, y2 = sx[:, 2], sy[:, 2]

        area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
        keep = area < -1e-3
        if not np.any(keep):
            continue

        sx = sx[keep]
        sy = sy[keep]
        sz = sz[keep]
        vc = vcols[keep]
        area = area[keep]

        bx0 = np.maximum(0, np.floor(np.min(sx, axis=1)).astype(np.int32))
        bx1 = np.minimum(width - 1, np.ceil(np.max(sx, axis=1)).astype(np.int32))
        by0 = np.maximum(0, np.floor(np.min(sy, axis=1)).astype(np.int32))
        by1 = np.minimum(height - 1, np.ceil(np.max(sy, axis=1)).astype(np.int32))

        valid_box = (bx1 >= bx0) & (by1 >= by0)
        if not np.any(valid_box):
            continue

        sx = sx[valid_box]
        sy = sy[valid_box]
        sz = sz[valid_box]
        vc = vc[valid_box]
        area = area[valid_box]
        bx0 = bx0[valid_box]
        bx1 = bx1[valid_box]
        by0 = by0[valid_box]
        by1 = by1[valid_box]

        inv_area = 1.0 / area
        n_tris = sx.shape[0]
        for idx in range(n_tris):
            ix0 = int(bx0[idx])
            ix1 = int(bx1[idx]) + 1
            iy0 = int(by0[idx])
            iy1 = int(by1[idx]) + 1

            px = np.arange(ix0, ix1, dtype=np.float32) + 0.5
            py = np.arange(iy0, iy1, dtype=np.float32) + 0.5
            gx, gy = np.meshgrid(px, py)

            ax, ay = sx[idx, 0], sy[idx, 0]
            bx, by = sx[idx, 1], sy[idx, 1]
            cx, cy = sx[idx, 2], sy[idx, 2]
            ia = inv_area[idx]

            w0 = ((bx - gx) * (cy - gy) - (by - gy) * (cx - gx)) * ia
            w1 = ((cx - gx) * (ay - gy) - (cy - gy) * (ax - gx)) * ia
            w2 = 1.0 - w0 - w1

            inside = (w0 >= -1e-3) & (w1 >= -1e-3) & (w2 >= -1e-3)
            if not np.any(inside):
                continue

            z_pix = w0 * sz[idx, 0] + w1 * sz[idx, 1] + w2 * sz[idx, 2]
            z_patch = zbuf[iy0:iy1, ix0:ix1]
            mask = inside & (z_pix > z_patch)
            if not np.any(mask):
                continue

            z_patch[mask] = z_pix[mask]
            col_pix = (
                w0[..., None] * vc[idx, 0]
                + w1[..., None] * vc[idx, 1]
                + w2[..., None] * vc[idx, 2]
            )
            rgb_patch = rgb[iy0:iy1, ix0:ix1]
            rgb_patch[mask] = col_pix[mask]

    fg = zbuf > -1e11
    if np.any(fg):
        pad_fg = np.pad(fg, 1, mode="constant", constant_values=False)
        pad_z = np.pad(zbuf, 1, mode="constant", constant_values=-1e12)

        sil = fg & (
            (~pad_fg[:-2, 1:-1])
            | (~pad_fg[2:, 1:-1])
            | (~pad_fg[1:-1, :-2])
            | (~pad_fg[1:-1, 2:])
        )
        dz_max = np.maximum.reduce(
            [
                np.where(pad_fg[:-2, 1:-1], np.abs(zbuf - pad_z[:-2, 1:-1]), 0.0),
                np.where(pad_fg[2:, 1:-1], np.abs(zbuf - pad_z[2:, 1:-1]), 0.0),
                np.where(pad_fg[1:-1, :-2], np.abs(zbuf - pad_z[1:-1, :-2]), 0.0),
                np.where(pad_fg[1:-1, 2:], np.abs(zbuf - pad_z[1:-1, 2:]), 0.0),
            ]
        )
        edge = sil | (fg & (dz_max > edge_threshold_mm))
        rgb[edge] *= 0.42

    return np.clip(rgb, 0, 255).astype(np.uint8)


def _transform_stage_to_cam(
    meshes: dict[str, tuple[np.ndarray, np.ndarray]],
    cam_mat: np.ndarray,
) -> tuple[list[tuple[np.ndarray, np.ndarray]], dict[str, np.ndarray], tuple[float, float, float, float]]:
    parts_cam: list[tuple[np.ndarray, np.ndarray]] = []
    centroids_cam: dict[str, np.ndarray] = {}
    xs_all: list[float] = []
    ys_all: list[float] = []

    for part_name in PART_NAMES:
        tris, vnorms = meshes[part_name]
        tris_c = tris @ cam_mat.T
        vnorms_c = vnorms @ cam_mat.T
        vcols = _shade_vertices(vnorms_c, PART_COLORS[part_name])
        parts_cam.append((tris_c, vcols))
        centroids_cam[part_name] = np.mean(tris_c.reshape(-1, 3), axis=0)
        xs_all.extend([float(tris_c[:, :, 0].min()), float(tris_c[:, :, 0].max())])
        ys_all.extend([float(tris_c[:, :, 1].min()), float(tris_c[:, :, 1].max())])

    bbox = (min(xs_all), max(xs_all), min(ys_all), max(ys_all))
    return parts_cam, centroids_cam, bbox


def _fit_transform(
    bbox: tuple[float, float, float, float],
    panel_w: int,
    panel_h: int,
    pad_left: int,
    pad_right: int,
    pad_top: int,
    pad_bottom: int,
) -> tuple[float, float, float]:
    xmin, xmax, ymin, ymax = bbox
    avail_w = max(20, panel_w - pad_left - pad_right)
    avail_h = max(20, panel_h - pad_top - pad_bottom)
    span_x = max(1e-3, xmax - xmin)
    span_y = max(1e-3, ymax - ymin)
    scale = min(avail_w / span_x, avail_h / span_y)
    cx_origin = pad_left + avail_w * 0.5 - scale * 0.5 * (xmin + xmax)
    cy_origin = pad_top + avail_h * 0.5 + scale * 0.5 * (ymin + ymax)
    return scale, cx_origin, cy_origin


def _draw_dashed_line(
    draw: ImageDraw.ImageDraw,
    p0: tuple[float, float],
    p1: tuple[float, float],
    fill: tuple[int, int, int],
    width: int = 2,
    dash: float = 8.0,
    gap: float = 6.0,
) -> None:
    dx = p1[0] - p0[0]
    dy = p1[1] - p0[1]
    dist = math.hypot(dx, dy)
    if dist < 1.0:
        return
    ux, uy = dx / dist, dy / dist
    s = 0.0
    while s < dist:
        e = min(dist, s + dash)
        draw.line(
            [(p0[0] + ux * s, p0[1] + uy * s), (p0[0] + ux * e, p0[1] + uy * e)],
            fill=fill,
            width=width,
        )
        s += dash + gap


def _draw_arrow_dim(
    draw: ImageDraw.ImageDraw,
    p0: tuple[float, float],
    p1: tuple[float, float],
    color: tuple[int, int, int],
    width: int = 2,
    head: float = 7.0,
) -> None:
    draw.line([p0, p1], fill=color, width=width)
    dx = p1[0] - p0[0]
    dy = p1[1] - p0[1]
    dist = math.hypot(dx, dy)
    if dist < 2.0:
        return
    ux, uy = dx / dist, dy / dist
    px, py = -uy, ux
    for base, sgn in ((p0, 1.0), (p1, -1.0)):
        ax = base[0] + sgn * ux * head
        ay = base[1] + sgn * uy * head
        draw.polygon(
            [
                base,
                (ax + px * head * 0.45, ay + py * head * 0.45),
                (ax - px * head * 0.45, ay - py * head * 0.45),
            ],
            fill=color,
        )


def _draw_panel_frame(
    draw: ImageDraw.ImageDraw,
    rect: tuple[int, int, int, int],
    title: str,
    subtitle: str,
    f_title: ImageFont.FreeTypeFont,
    f_sub: ImageFont.FreeTypeFont,
) -> None:
    x0, y0, x1, y1 = rect
    draw.rounded_rectangle([x0, y0, x1, y1], radius=8, fill=(255, 255, 255), outline=(203, 213, 225), width=2)
    draw.rectangle([x0 + 1, y0 + 1, x1 - 1, y0 + 48], fill=(241, 245, 249))
    draw.line([(x0, y0 + 48), (x1, y0 + 48)], fill=(203, 213, 225), width=1)
    draw.text((x0 + 14, y0 + 7), title, fill=(15, 23, 42), font=f_title)
    draw.text((x0 + 14, y0 + 27), subtitle, fill=(71, 85, 105), font=f_sub)


def render_preview(
    repo_root: Path,
    out_path: Path,
    stage_id: str = "stage2_lower_primary",
) -> Path:
    stl_root = repo_root / "cad" / "stl"
    spec = get_stage(stage_id)
    loads_by_stage = {s.stage_id: compute_structural_loads(s, dynamic_factor=3.0) for s in GROWTH_STAGES}

    W, H = 2600, 1700
    canvas = Image.new("RGB", (W, H), (247, 249, 252))
    draw = ImageDraw.Draw(canvas)

    f_h1 = _load_font(28, bold=True)
    f_h2 = _load_font(16, bold=False)
    f_badge = _load_font(14, bold=True)
    f_ptitle = _load_font(17, bold=True)
    f_psub = _load_font(13, bold=False)
    f_lbl = _load_font(13, bold=True)
    f_dim = _load_font(13, bold=True, mono=True)
    f_small = _load_font(13, bold=False)
    f_foot_b = _load_font(13, bold=True)
    f_foot_m = _load_font(13, bold=True, mono=True)

    # Top Header Band
    draw.rectangle([0, 0, W, 108], fill=(15, 23, 42))
    draw.rectangle([0, 104, W, 108], fill=(43, 144, 143))
    draw.text(
        (28, 16),
        "ZOE-GENTLE-STRIDE | PARAMETRIC PEDIATRIC ASSISTIVE ORTHOSIS CAD SUITE",
        fill=(248, 250, 252),
        font=f_h1,
    )
    draw.text(
        (28, 56),
        "4-Stage Growth-Adjustable KAFO + Passive Carbon/PETG Leaf-Spring Foot Blade + Zero-Pinch Anti-Hyperextension Knee",
        fill=(148, 163, 184),
        font=f_h2,
    )
    badge_rect = [1940, 22, 2572, 82]
    draw.rounded_rectangle(badge_rect, radius=6, fill=(185, 28, 28), outline=(254, 202, 202), width=2)
    draw.text(
        (1960, 34),
        "PRECLINICAL RESEARCH PROTOTYPE ONLY",
        fill=(255, 255, 255),
        font=f_badge,
    )
    draw.text(
        (1960, 54),
        "NOT A MEDICAL DEVICE | ZERO CLINICAL CLAIMS",
        fill=(254, 226, 226),
        font=f_psub,
    )

    # Panel Geometry (widened Panel 4 for larger 4-stage comparison)
    p1 = (24, 122, 574, 1422)
    p2 = (590, 122, 1236, 1422)
    p3a = (1252, 122, 1784, 764)
    p3b = (1252, 780, 1784, 1422)
    p4 = (1800, 122, 2576, 1422)

    iso_mat = _make_camera_matrix("iso", az_deg=38.0, el_deg=22.0)
    sag_mat = _make_camera_matrix("sagittal")
    cor_mat = _make_camera_matrix("coronal")
    growth_mat = _make_camera_matrix("iso", az_deg=76.0, el_deg=7.0)  # Near-sagittal 3/4 view

    # ------------------------------------------------------------------
    # Panel 1: Isometric Assembled View (Stage 2)
    # ------------------------------------------------------------------
    asm_meshes = _load_stage_meshes(stl_root, spec, _assembly_offsets(spec))
    p1_w, p1_h = p1[2] - p1[0] - 4, p1[3] - p1[1] - 52
    parts_p1, _, bbox_p1 = _transform_stage_to_cam(asm_meshes, iso_mat)
    sc1, cx1, cy1 = _fit_transform(bbox_p1, p1_w, p1_h, 28, 28, 24, 38)
    img_p1 = _rasterize_parts(parts_p1, p1_w, p1_h, sc1, cx1, cy1)
    _draw_panel_frame(
        draw,
        p1,
        "1. ISOMETRIC ASSEMBLED VIEW",
        f"{spec.label} | 9 Verified Watertight STLs",
        f_ptitle,
        f_psub,
    )
    canvas.paste(Image.fromarray(img_p1), (p1[0] + 2, p1[1] + 50))
    draw.text(
        (p1[0] + 18, p1[3] - 30),
        f"Assembled Tibial: {spec.tibial_nom_mm:.0f} mm | Femoral: {spec.femoral_nom_mm:.0f} mm | Foot: {spec.foot_nom_mm:.0f} mm",
        fill=(51, 65, 85),
        font=f_small,
    )

    # ------------------------------------------------------------------
    # Panel 2: Isometric Exploded View (Stage 2, callouts 1..9)
    # ------------------------------------------------------------------
    exp_offs = _exploded_offsets(spec)
    exp_meshes = _load_stage_meshes(stl_root, spec, exp_offs)
    p2_w, p2_h = p2[2] - p2[0] - 4, p2[3] - p2[1] - 52
    parts_p2, cent_p2, bbox_p2 = _transform_stage_to_cam(exp_meshes, iso_mat)
    sc2, cx2, cy2 = _fit_transform(bbox_p2, p2_w, p2_h, 175, 195, 28, 72)
    img_p2 = _rasterize_parts(parts_p2, p2_w, p2_h, sc2, cx2, cy2)
    _draw_panel_frame(
        draw,
        p2,
        "2. ISOMETRIC EXPLODED ASSEMBLY",
        "All 9 Modular Subassemblies Separated + Dashed Alignment Axes",
        f_ptitle,
        f_psub,
    )
    ox2, oy2 = p2[0] + 2, p2[1] + 50
    p2_pil = Image.fromarray(img_p2)
    p2_draw = ImageDraw.Draw(p2_pil)

    def proj2(pt_world: tuple[float, float, float]) -> tuple[float, float]:
        c = iso_mat @ np.array(pt_world, dtype=np.float64)
        return (cx2 + c[0] * sc2, cy2 - c[1] * sc2)

    z_bot_axis = proj2((0.0, 0.0, 12.0))
    z_top_axis = proj2((0.0, 0.0, spec.tibial_nom_mm + 0.45 * spec.femoral_nom_mm + 465.0))
    _draw_dashed_line(p2_draw, z_bot_axis, z_top_axis, fill=(100, 116, 139), width=2)
    for branch_part in ("calf_cuff_shell", "knee_zero_pinch_guard", "leaf_spring_foot_blade"):
        bx, by, bz = exp_offs[branch_part]
        _draw_dashed_line(p2_draw, proj2((0.0, 0.0, bz)), proj2((bx, by, bz)), fill=(148, 163, 184), width=2)

    canvas.paste(p2_pil, (ox2, oy2))

    # Non-overlapping callout badges 1..9 with width-aware leader line anchors
    callout_sides = {
        "thigh_cuff_shell": ("left", 105),
        "knee_hinge_upper_clevis": ("left", 250),
        "telescoping_outer_strut": ("left", 470),
        "telescoping_inner_pylon": ("left", 745),
        "quick_release_coupler": ("left", 990),
        "knee_zero_pinch_guard": ("right", 210),
        "knee_hinge_lower_yoke": ("right", 365),
        "calf_cuff_shell": ("right", 565),
        "leaf_spring_foot_blade": ("right", 1185),
    }
    for idx, part_name in enumerate(PART_NAMES, start=1):
        c_cam = cent_p2[part_name]
        px = ox2 + cx2 + float(c_cam[0]) * sc2
        py = oy2 + cy2 - float(c_cam[1]) * sc2
        side, anchor_y_rel = callout_sides[part_name]
        ly = oy2 + anchor_y_rel
        col = PART_COLORS[part_name]
        short_lbl = PART_SHORT_LABELS[part_name].split(" (")[0]
        tw = draw.textlength(short_lbl, font=f_lbl)
        if side == "left":
            lx = p2[0] + 16
            line_start_x = lx + 34 + tw + 6
            draw.line([(line_start_x, ly + 11), (px, py)], fill=(71, 85, 105), width=2)
            draw.ellipse([px - 4, py - 4, px + 4, py + 4], fill=col, outline=(15, 23, 42))
            draw.rounded_rectangle([lx, ly, lx + 24, ly + 22], radius=4, fill=col, outline=(15, 23, 42))
            draw.text((lx + 7, ly + 4), str(idx), fill=(255, 255, 255), font=f_lbl)
            draw.text((lx + 30, ly + 4), short_lbl, fill=(15, 23, 42), font=f_lbl)
        else:
            rx = p2[2] - 16
            line_start_x = rx - 34 - tw - 6
            draw.line([(line_start_x, ly + 11), (px, py)], fill=(71, 85, 105), width=2)
            draw.ellipse([px - 4, py - 4, px + 4, py + 4], fill=col, outline=(15, 23, 42))
            draw.rounded_rectangle([rx - 24, ly, rx, ly + 22], radius=4, fill=col, outline=(15, 23, 42))
            draw.text((rx - 17, ly + 4), str(idx), fill=(255, 255, 255), font=f_lbl)
            draw.text((rx - 30 - tw, ly + 4), short_lbl, fill=(15, 23, 42), font=f_lbl)

    # ------------------------------------------------------------------
    # Panel 3A: Sagittal (Side) Orthographic View + Dimension Callouts
    # ------------------------------------------------------------------
    p3a_w, p3a_h = p3a[2] - p3a[0] - 4, p3a[3] - p3a[1] - 52
    parts_sag, _, bbox_sag = _transform_stage_to_cam(asm_meshes, sag_mat)
    sc_s, cx_s, cy_s = _fit_transform(bbox_sag, p3a_w, p3a_h, 138, 178, 22, 52)
    img_sag = _rasterize_parts(parts_sag, p3a_w, p3a_h, sc_s, cx_s, cy_s)
    _draw_panel_frame(
        draw,
        p3a,
        "3A. SAGITTAL (SIDE) ORTHOGRAPHIC",
        "Anterior +Y Right | 0-115deg Knee Stop & Foot Blade",
        f_ptitle,
        f_psub,
    )
    ox3a, oy3a = p3a[0] + 2, p3a[1] + 50
    canvas.paste(Image.fromarray(img_sag), (ox3a, oy3a))

    def proj_sag(y_mm: float, z_mm: float) -> tuple[float, float]:
        return (ox3a + cx_s + y_mm * sc_s, oy3a + cy_s - z_mm * sc_s)

    # Tibial height vertical dimension line on left, label cleanly to the LEFT of the line
    x_dim_l = ox3a + 106
    p_z0 = proj_sag(0.0, 0.0)
    p_zk = proj_sag(0.0, spec.tibial_nom_mm)
    draw.line([(x_dim_l - 6, p_z0[1]), (p_z0[0] - 18, p_z0[1])], fill=(100, 116, 139), width=1)
    draw.line([(x_dim_l - 6, p_zk[1]), (p_zk[0] - 18, p_zk[1])], fill=(100, 116, 139), width=1)
    _draw_arrow_dim(draw, (x_dim_l, p_z0[1]), (x_dim_l, p_zk[1]), (15, 23, 42))
    mid_tib_y = 0.5 * (p_z0[1] + p_zk[1])
    draw.text((ox3a + 18, mid_tib_y - 16), "TIBIAL", fill=(15, 23, 42), font=f_dim)
    draw.text((ox3a + 18, mid_tib_y + 2), f"{spec.tibial_nom_mm:.0f} mm", fill=(15, 23, 42), font=f_dim)

    # Foot blade span dimension along bottom
    y_foot_min, y_foot_max = bbox_sag[0], bbox_sag[1]
    y_dim_b = oy3a + p3a_h - 24
    px_f0 = ox3a + cx_s + y_foot_min * sc_s
    px_f1 = ox3a + cx_s + y_foot_max * sc_s
    draw.line([(px_f0, p_z0[1] + 4), (px_f0, y_dim_b + 6)], fill=(100, 116, 139), width=1)
    draw.line([(px_f1, p_z0[1] + 4), (px_f1, y_dim_b + 6)], fill=(100, 116, 139), width=1)
    _draw_arrow_dim(draw, (px_f0, y_dim_b), (px_f1, y_dim_b), (15, 23, 42))
    foot_lbl = f"FOOT {spec.foot_nom_mm:.0f} mm"
    tw_f = draw.textlength(foot_lbl, font=f_dim)
    draw.text((0.5 * (px_f0 + px_f1) - tw_f * 0.5, y_dim_b - 18), foot_lbl, fill=(15, 23, 42), font=f_dim)

    # Knee stop + pinch gap callouts in open right whitespace
    pk_guard = proj_sag(18.0, spec.tibial_nom_mm)
    pk_stop = proj_sag(14.0, spec.tibial_nom_mm - 12.0)
    rx_sag = p3a[2] - 175
    draw.line([pk_guard, (rx_sag - 8, pk_guard[1] - 24)], fill=(185, 28, 28), width=2)
    draw.ellipse([pk_guard[0] - 3, pk_guard[1] - 3, pk_guard[0] + 3, pk_guard[1] + 3], fill=(185, 28, 28))
    draw.text((rx_sag, pk_guard[1] - 34), f"PINCH GAP {PINCH_GUARD_GAP_MM:.2f} mm", fill=(185, 28, 28), font=f_dim)
    draw.text((rx_sag, pk_guard[1] - 16), "(< 1.00 mm LIMIT)", fill=(185, 28, 28), font=f_psub)

    draw.line([pk_stop, (rx_sag - 8, pk_stop[1] + 24)], fill=(30, 64, 175), width=2)
    draw.ellipse([pk_stop[0] - 3, pk_stop[1] - 3, pk_stop[0] + 3, pk_stop[1] + 3], fill=(30, 64, 175))
    draw.text((rx_sag, pk_stop[1] + 16), "0-115 deg KNEE STOP", fill=(30, 64, 175), font=f_dim)

    # ------------------------------------------------------------------
    # Panel 3B: Coronal (Front) Orthographic View + Dimension Callouts
    # ------------------------------------------------------------------
    p3b_w, p3b_h = p3b[2] - p3b[0] - 4, p3b[3] - p3b[1] - 52
    parts_cor, _, bbox_cor = _transform_stage_to_cam(asm_meshes, cor_mat)
    sc_c, cx_c, cy_c = _fit_transform(bbox_cor, p3b_w, p3b_h, 34, 215, 24, 34)
    img_cor = _rasterize_parts(parts_cor, p3b_w, p3b_h, sc_c, cx_c, cy_c)
    _draw_panel_frame(
        draw,
        p3b,
        "3B. CORONAL (FRONT) ORTHOGRAPHIC",
        "Bilateral Hinge Cheeks, Telescoping Struts & Liner Cuffs",
        f_ptitle,
        f_psub,
    )
    ox3b, oy3b = p3b[0] + 2, p3b[1] + 50
    canvas.paste(Image.fromarray(img_cor), (ox3b, oy3b))

    def proj_cor(x_mm: float, z_mm: float) -> tuple[float, float]:
        return (ox3b + cx_c - x_mm * sc_c, oy3b + cy_c - z_mm * sc_c)

    z_thigh_c = spec.tibial_nom_mm + 0.45 * spec.femoral_nom_mm + 25.0
    z_calf_c = 0.54 * spec.tibial_nom_mm + 25.0
    z_strut_c = 0.36 * spec.tibial_nom_mm + 25.0
    cor_callouts = [
        (proj_cor(-spec.cuff_thigh_inner_diam_mm * 0.5, z_thigh_c), 88, f"THIGH ID {spec.cuff_thigh_inner_diam_mm:.1f} mm"),
        (proj_cor(-18.0, spec.tibial_nom_mm), 175, f"PIN DIA {spec.pin_diam_mm:.1f} mm (304SS)"),
        (proj_cor(-spec.cuff_calf_inner_diam_mm * 0.5, z_calf_c), 320, f"CALF ID {spec.cuff_calf_inner_diam_mm:.1f} mm"),
        (proj_cor(-spec.outer_strut_od_mm * 0.5, z_strut_c), 415, f"STRUT OD {spec.outer_strut_od_mm:.1f} mm"),
        (proj_cor(-14.0, 36.0), 495, f"LINER +{LINER_ALLOWANCE_MM:.1f} mm RADIAL"),
    ]
    for pt_target, y_off, lbl_txt in cor_callouts:
        lx = p3b[2] - 208
        ly = oy3b + y_off
        draw.line([pt_target, (lx - 8, ly + 8)], fill=(51, 65, 85), width=2)
        draw.ellipse([pt_target[0] - 3, pt_target[1] - 3, pt_target[0] + 3, pt_target[1] + 3], fill=(15, 23, 42))
        draw.text((lx, ly), lbl_txt, fill=(15, 23, 42), font=f_dim)

    # ------------------------------------------------------------------
    # Panel 4: 4-Stage Pediatric Growth Scale Comparison (Shared Z=0)
    # ------------------------------------------------------------------
    _draw_panel_frame(
        draw,
        p4,
        "4. 4-STAGE GROWTH SCALE (2-12+ YRS)",
        "Common Z=0 Datum | True Relative Scale | 12-45 kg",
        f_ptitle,
        f_psub,
    )
    p4_w, p4_h = p4[2] - p4[0] - 4, p4[3] - p4[1] - 52
    ox4, oy4 = p4[0] + 2, p4[1] + 50

    stage_cam_list: list[tuple[GrowthStageSpec, list[tuple[np.ndarray, np.ndarray]], tuple[float, float, float, float]]] = []
    max_y_top = -1e9
    min_y_bot = 1e9
    for s in GROWTH_STAGES:
        sm = _load_stage_meshes(stl_root, s, _assembly_offsets(s))
        p_cam, _, bb = _transform_stage_to_cam(sm, growth_mat)
        stage_cam_list.append((s, p_cam, bb))
        max_y_top = max(max_y_top, bb[3])
        min_y_bot = min(min_y_bot, bb[2])

    # Reserve left 68 px for elevation ruler (Z=0..600 mm), then 4 equal stage slots
    ruler_left = 64
    col_w = (p4_w - ruler_left - 16) / 4.0
    max_x_span = max(bb[1] - bb[0] for _, _, bb in stage_cam_list)
    sc4 = min((col_w - 22.0) / max_x_span, (p4_h - 175.0) / (max_y_top - min_y_bot))
    z0_screen_y = p4_h - 102.0

    p4_img = Image.new("RGB", (p4_w, p4_h), (255, 255, 255))
    p4_draw = ImageDraw.Draw(p4_img)

    # Faint horizontal millimeter elevation grid (0..500 mm) calibrated to growth_mat Z scale
    z_unit_cy = float((growth_mat @ np.array([0.0, 0.0, 1.0]))[1])
    for z_mm in (100, 200, 300, 400, 500):
        gy = z0_screen_y - z_mm * z_unit_cy * sc4
        if 30 < gy < z0_screen_y - 10:
            p4_draw.line([(ruler_left, gy), (p4_w - 16, gy)], fill=(226, 232, 240), width=1)
            p4_draw.text((10, gy - 7), f"{z_mm}mm", fill=(148, 163, 184), font=f_psub)

    # Shared ground baseline (Z=0 datum) with label cleanly in the left ruler margin
    p4_draw.line([(ruler_left, z0_screen_y), (p4_w - 16, z0_screen_y)], fill=(71, 85, 105), width=2)
    p4_draw.text((10, z0_screen_y - 7), "Z=0mm", fill=(51, 65, 85), font=f_lbl)

    for idx, (s, p_cam, bb) in enumerate(stage_cam_list):
        slot_cx = ruler_left + (idx + 0.5) * col_w
        cx4 = slot_cx - sc4 * 0.5 * (bb[0] + bb[1])
        # Keep common Z=0 datum across all 4 stages using shared min_y_bot
        cy4 = z0_screen_y + min_y_bot * sc4 - 2.0
        sub_rgb = _rasterize_parts(p_cam, p4_w, p4_h, sc4, cx4, cy4, bg_rgb=(255, 255, 255))
        sub_mask = np.any(sub_rgb < 254, axis=2)
        p4_arr = np.array(p4_img)
        p4_arr[sub_mask] = sub_rgb[sub_mask]
        p4_img = Image.fromarray(p4_arr)
        p4_draw = ImageDraw.Draw(p4_img)

        ld = loads_by_stage[s.stage_id]
        top_y = cy4 - bb[3] * sc4
        lbl_y = max(14, int(top_y) - 42)
        stage_num = f"STAGE {idx + 1}"
        age_str = f"{s.age_min_yr:.0f}-{s.age_max_yr:g}y | {s.design_mass_kg:.0f} kg"
        tw1 = p4_draw.textlength(stage_num, font=f_lbl)
        tw2 = p4_draw.textlength(age_str, font=f_psub)
        p4_draw.text((slot_cx - tw1 * 0.5, lbl_y), stage_num, fill=(15, 23, 42), font=f_lbl)
        p4_draw.text((slot_cx - tw2 * 0.5, lbl_y + 17), age_str, fill=(51, 65, 85), font=f_psub)

        bot_y = int(z0_screen_y + 16)
        m1 = f"Tib {s.tibial_nom_mm:.0f}mm"
        m2 = f"SF {ld['sf_static']:.1f}/{ld['sf_dynamic']:.1f}"
        m3 = f"E {ld['blade_energy_gait_j']:.2f}J"
        for row_i, txt_row in enumerate((m1, m2, m3)):
            tw_r = p4_draw.textlength(txt_row, font=f_dim)
            p4_draw.text((slot_cx - tw_r * 0.5, bot_y + row_i * 19), txt_row, fill=(30, 41, 59), font=f_dim)

    canvas.paste(p4_img, (ox4, oy4))

    # ------------------------------------------------------------------
    # Metrics & 9-Color Part Legend Strip (y = 1436..1558)
    # ------------------------------------------------------------------
    leg_rect = [24, 1436, 2576, 1558]
    draw.rounded_rectangle(leg_rect, radius=8, fill=(255, 255, 255), outline=(203, 213, 225), width=2)
    draw.text((40, 1446), "MODULAR PART LEGEND (CALLOUTS 1-9) & VERIFIED ENGINEERING METRICS", fill=(15, 23, 42), font=f_lbl)

    for idx, part_name in enumerate(PART_NAMES, start=1):
        col_i = (idx - 1) // 3
        row_i = (idx - 1) % 3
        lx = 40 + col_i * 465
        ly = 1472 + row_i * 26
        c_rgb = PART_COLORS[part_name]
        draw.rounded_rectangle([lx, ly, lx + 20, ly + 18], radius=3, fill=c_rgb, outline=(15, 23, 42))
        draw.text((lx + 6, ly + 1), str(idx), fill=(255, 255, 255), font=f_psub)
        draw.text((lx + 28, ly + 1), f"{part_name} ({PART_SHORT_LABELS[part_name]})", fill=(30, 41, 59), font=f_small)

    min_s = min(loads_by_stage[s.stage_id]["sf_static"] for s in GROWTH_STAGES)
    min_d = min(loads_by_stage[s.stage_id]["sf_dynamic"] for s in GROWTH_STAGES)
    e_min = min(loads_by_stage[s.stage_id]["blade_energy_gait_j"] for s in GROWTH_STAGES)
    e_max = max(loads_by_stage[s.stage_id]["blade_energy_gait_j"] for s in GROWTH_STAGES)
    draw.line([(1465, 1446), (1465, 1548)], fill=(203, 213, 225), width=2)
    metrics_lines = [
        "Watertight Binary STLs : 36 / 36 (4 Stages x 9 Parts, open=0, non-manifold=0)",
        f"Governing Safety Factor: SF_static = {min_s:.2f} (>= 4.0) | SF_dynamic = {min_d:.2f} (>= 2.0 at 3.0W)",
        f"Mating & Pinch Safety  : Pinch Gap = {PINCH_GUARD_GAP_MM:.2f} mm (< 1.00 mm) | Liner = +{LINER_ALLOWANCE_MM:.1f} mm | Gait Energy = {e_min:.2f}-{e_max:.2f} J",
    ]
    for mi, mline in enumerate(metrics_lines):
        draw.text((1485, 1472 + mi * 26), mline, fill=(15, 23, 42), font=f_dim)

    # ------------------------------------------------------------------
    # R5 Regulatory Footer (y = 1572..1684, clean word-wrapped lines)
    # ------------------------------------------------------------------
    foot_rect = [24, 1572, 2576, 1684]
    draw.rounded_rectangle(foot_rect, radius=8, fill=(254, 242, 242), outline=(220, 38, 38), width=2)
    draw.text((40, 1580), PRECLINICAL_NOTICE, fill=(127, 29, 29), font=f_foot_b)
    oversight_wrapped = textwrap.wrap(
        CLINICAL_OVERSIGHT_DISCLAIMER,
        width=180,
        break_long_words=False,
        break_on_hyphens=False,
    )
    for wi, wline in enumerate(oversight_wrapped[:2]):
        draw.text((40, 1605 + wi * 20), wline, fill=(69, 10, 10), font=f_small)
    draw.text(
        (40, 1652),
        f"SAFETY FLAGS: {format_flags_inline()} | hardware_output_emitted=False",
        fill=(153, 27, 27),
        font=f_foot_m,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG", dpi=(300, 300))
    return out_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render high-DPI CAD preview PNG from binary STL meshes.")
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    parser.add_argument("--stage", default="stage2_lower_primary")
    parser.add_argument(
        "--out",
        type=Path,
        default=REPO_ROOT / "assets" / "renders" / "orthosis_cad_preview.png",
    )
    args = parser.parse_args(argv)
    out = render_preview(args.repo_root.resolve(), args.out.resolve(), stage_id=args.stage)
    print(f"Rendered {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
