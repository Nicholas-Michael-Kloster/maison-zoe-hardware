"""Pure-stdlib AutoCAD R12 (AC1009) ASCII DXF generator and integrity validator.

Supports layered orthographic projections, collision-free linear/radial/diameter
dimension placement via 2D bounding-box checks (including title block avoidance),
R5 regulatory title blocks, and built-in raw DXF entity/overlap verification.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
from typing import Any, Sequence

from .anthropometry import get_stage
from .cad_parts import derive_stage_geometry
from .safety import format_dxf_notice_lines

REQUIRED_LAYERS: tuple[tuple[str, int, str], ...] = (
    ("0", 7, "CONTINUOUS"),
    ("OUTLINE", 7, "CONTINUOUS"),
    ("HIDDEN", 8, "DASHED"),
    ("CENTER", 1, "CENTER"),
    ("DIMENSION", 3, "CONTINUOUS"),
    ("TEXT", 2, "CONTINUOUS"),
    ("TITLEBLOCK", 5, "CONTINUOUS"),
    ("REGULATORY", 1, "CONTINUOUS"),
)

A3_WIDTH_MM: float = 420.0
A3_HEIGHT_MM: float = 297.0
TITLE_BLOCK_BBOX: tuple[float, float, float, float] = (235.0, 15.0, 405.0, 95.0)


@dataclass(frozen=True)
class BBox2D:
    """Axis-aligned 2D bounding box in millimeters."""

    xmin: float
    ymin: float
    xmax: float
    ymax: float

    def intersects(self, other: BBox2D, margin: float = 1.0) -> bool:
        return not (
            self.xmax + margin <= other.xmin
            or other.xmax + margin <= self.xmin
            or self.ymax + margin <= other.ymin
            or other.ymax + margin <= self.ymin
        )


@dataclass(frozen=True)
class DxfIntegrityReport:
    """Validation summary for generated AutoCAD R12 ASCII DXF documents."""

    is_valid: bool
    is_ascii: bool
    even_line_count: bool
    has_required_sections: bool
    has_required_layers: bool
    entity_count: int
    dimension_text_count: int
    overlapping_dimension_count: int
    invalid_geometry_count: int
    unclosed_polylines: int
    has_non_finite: bool
    has_path_leak: bool
    has_r5_notice: bool
    errors: tuple[str, ...]
    out_of_bounds_count: int = 0
    overlapping_text_count: int = 0


def _text_bbox(x: float, y: float, text: str, height: float, angle_deg: float = 0.0) -> BBox2D:
    char_w = 0.72 * height
    w = max(len(text) * char_w, height)
    h = 1.25 * height
    rad = math.radians(angle_deg)
    c, s = math.cos(rad), math.sin(rad)
    corners = [(0.0, 0.0), (w, 0.0), (w, h), (0.0, h)]
    xs = [x + px * c - py * s for px, py in corners]
    ys = [y + px * s + py * c for px, py in corners]
    return BBox2D(min(xs), min(ys), max(xs), max(ys))


def _segment_bbox(x1: float, y1: float, x2: float, y2: float, pad: float = 0.5) -> BBox2D:
    return BBox2D(min(x1, x2) - pad, min(y1, y2) - pad, max(x1, x2) + pad, max(y1, y2) + pad)


def _arc_bbox(cx: float, cy: float, r: float, start_deg: float, end_deg: float) -> BBox2D:
    """Compute exact 2D bounding box of a CCW circular arc from start_deg to end_deg."""
    a0 = start_deg % 360.0
    a1 = end_deg % 360.0
    sweep = (a1 - a0) % 360.0
    if sweep == 0.0 and abs(end_deg - start_deg) >= 360.0 - 1e-6:
        return BBox2D(cx - r, cy - r, cx + r, cy + r)
    angles = [a0, a1]
    for card in (0.0, 90.0, 180.0, 270.0):
        if (card - a0) % 360.0 <= sweep + 1e-9:
            angles.append(card)
    xs = [cx + r * math.cos(math.radians(a)) for a in angles]
    ys = [cy + r * math.sin(math.radians(a)) for a in angles]
    return BBox2D(min(xs), min(ys), max(xs), max(ys))


class DxfDocument:
    """AutoCAD R12 (AC1009) ASCII DXF builder with BBox2D collision avoidance."""

    def __init__(self, width_mm: float = A3_WIDTH_MM, height_mm: float = A3_HEIGHT_MM) -> None:
        self.width_mm = float(width_mm)
        self.height_mm = float(height_mm)
        self._entities: list[list[tuple[int, str]]] = []
        self._geom_boxes: list[BBox2D] = []
        self._dim_text_boxes: list[BBox2D] = []
        self._dim_bar_boxes: list[BBox2D] = []
        self._text_boxes: list[BBox2D] = []
        # Reserve title block region unconditionally so no geometry/dimension ever enters it
        self._reserved_boxes: list[BBox2D] = [BBox2D(*TITLE_BLOCK_BBOX)]

    def register_reserved_box(self, bbox: BBox2D) -> None:
        self._reserved_boxes.append(bbox)

    def _check_finite(self, *vals: float) -> None:
        for v in vals:
            if not math.isfinite(v):
                raise ValueError(f"Non-finite DXF coordinate: {v}")

    def _has_collision(self, box: BBox2D, *, include_geom: bool = True, margin: float = 1.0) -> bool:
        for r in self._reserved_boxes:
            if box.intersects(r, margin=margin):
                return True
        for b in self._dim_text_boxes:
            if box.intersects(b, margin=margin):
                return True
        for b in self._dim_bar_boxes:
            if box.intersects(b, margin=margin):
                return True
        for b in self._text_boxes:
            if box.intersects(b, margin=margin):
                return True
        if include_geom:
            for b in self._geom_boxes:
                if box.intersects(b, margin=margin):
                    return True
        return False

    def add_line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        layer: str = "OUTLINE",
        *,
        register_geom: bool = True,
    ) -> None:
        self._check_finite(x1, y1, x2, y2)
        self._entities.append(
            [
                (0, "LINE"),
                (8, layer),
                (10, f"{x1:.4f}"),
                (20, f"{y1:.4f}"),
                (30, "0.0"),
                (11, f"{x2:.4f}"),
                (21, f"{y2:.4f}"),
                (31, "0.0"),
            ]
        )
        if register_geom:
            self._geom_boxes.append(_segment_bbox(x1, y1, x2, y2, pad=0.5))

    def add_circle(
        self,
        cx: float,
        cy: float,
        r: float,
        layer: str = "OUTLINE",
        *,
        register_geom: bool = True,
    ) -> None:
        self._check_finite(cx, cy, r)
        if r <= 0.0:
            raise ValueError("Circle radius must be > 0")
        self._entities.append(
            [
                (0, "CIRCLE"),
                (8, layer),
                (10, f"{cx:.4f}"),
                (20, f"{cy:.4f}"),
                (30, "0.0"),
                (40, f"{r:.4f}"),
            ]
        )
        if register_geom:
            self._geom_boxes.append(BBox2D(cx - r, cy - r, cx + r, cy + r))

    def add_arc(
        self,
        cx: float,
        cy: float,
        r: float,
        start_deg: float,
        end_deg: float,
        layer: str = "OUTLINE",
        *,
        register_geom: bool = True,
    ) -> None:
        self._check_finite(cx, cy, r, start_deg, end_deg)
        if r <= 0.0:
            raise ValueError("Arc radius must be > 0")
        self._entities.append(
            [
                (0, "ARC"),
                (8, layer),
                (10, f"{cx:.4f}"),
                (20, f"{cy:.4f}"),
                (30, "0.0"),
                (40, f"{r:.4f}"),
                (50, f"{start_deg:.4f}"),
                (51, f"{end_deg:.4f}"),
            ]
        )
        if register_geom:
            self._geom_boxes.append(_arc_bbox(cx, cy, r, start_deg, end_deg))

    def add_polyline(
        self,
        points: Sequence[tuple[float, float]],
        *,
        closed: bool = True,
        layer: str = "OUTLINE",
        register_geom: bool = True,
    ) -> None:
        if len(points) < 2:
            raise ValueError("Polyline requires at least 2 points")
        for x, y in points:
            self._check_finite(x, y)

        pairs: list[tuple[int, str]] = [
            (0, "POLYLINE"),
            (8, layer),
            (66, "1"),
            (70, "1" if closed else "0"),
        ]
        self._entities.append(pairs)
        for x, y in points:
            self._entities.append(
                [
                    (0, "VERTEX"),
                    (8, layer),
                    (10, f"{x:.4f}"),
                    (20, f"{y:.4f}"),
                    (30, "0.0"),
                ]
            )
        self._entities.append([(0, "SEQEND"), (8, layer)])
        if register_geom:
            xs = [p[0] for p in points]
            ys = [p[1] for p in points]
            self._geom_boxes.append(BBox2D(min(xs), min(ys), max(xs), max(ys)))

    def add_rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        layer: str = "OUTLINE",
        *,
        register_geom: bool = True,
    ) -> None:
        self.add_polyline(
            [(x, y), (x + w, y), (x + w, y + h), (x, y + h)],
            closed=True,
            layer=layer,
            register_geom=register_geom,
        )

    def add_text(
        self,
        x: float,
        y: float,
        text: str,
        height: float = 3.0,
        layer: str = "TEXT",
        angle_deg: float = 0.0,
        *,
        check_overlap: bool = True,
    ) -> BBox2D:
        self._check_finite(x, y, height, angle_deg)
        ascii_text = text.encode("ascii", "replace").decode("ascii")
        px, py = float(x), float(y)
        box = _text_bbox(px, py, ascii_text, height, angle_deg)

        if check_overlap:
            for step in range(28):
                cand_y = py + step * (1.5 * height)
                cand_box = _text_bbox(px, cand_y, ascii_text, height, angle_deg)
                if not self._has_collision(cand_box, include_geom=True, margin=0.8):
                    py = cand_y
                    box = cand_box
                    break

        self._entities.append(
            [
                (0, "TEXT"),
                (8, layer),
                (10, f"{px:.4f}"),
                (20, f"{py:.4f}"),
                (30, "0.0"),
                (40, f"{height:.4f}"),
                (1, ascii_text),
                (50, f"{angle_deg:.4f}"),
            ]
        )
        if layer == "DIMENSION":
            self._dim_text_boxes.append(box)
        elif check_overlap:
            self._text_boxes.append(box)
        return box

    def _emit_arrow(self, tip: tuple[float, float], dir_vec: tuple[float, float], layer: str, size: float = 2.6) -> None:
        ux, uy = dir_vec
        nx, ny = -uy, ux
        ang = math.radians(18.0)
        ca, sa = math.cos(ang), math.sin(ang)
        for sign in (1.0, -1.0):
            vx = ux * ca + sign * nx * sa
            vy = uy * ca + sign * ny * sa
            self.add_line(
                tip[0],
                tip[1],
                tip[0] + size * vx,
                tip[1] + size * vy,
                layer=layer,
                register_geom=False,
            )

    def add_linear_dimension(
        self,
        p1: tuple[float, float],
        p2: tuple[float, float],
        *,
        normal_sign: float = 1.0,
        base_offset: float = 10.0,
        label: str | None = None,
        text_height: float = 3.0,
        layer: str = "DIMENSION",
    ) -> BBox2D:
        """Place a non-overlapping linear dimension aligned with segment p1 -> p2."""
        x1, y1 = p1
        x2, y2 = p2
        self._check_finite(x1, y1, x2, y2, normal_sign, base_offset, text_height)
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy)
        if length <= 1e-6:
            raise ValueError("Linear dimension endpoints must be distinct")

        ux, uy = dx / length, dy / length
        nx, ny = normal_sign * (-uy), normal_sign * ux

        # Keep text upright (readable from bottom or right)
        angle_deg = math.degrees(math.atan2(uy, ux))
        if angle_deg > 90.0:
            angle_deg -= 180.0
        elif angle_deg <= -90.0:
            angle_deg += 180.0

        dim_text = label if label is not None else f"{length:.1f}"
        text_w = max(len(dim_text) * 0.72 * text_height, text_height)
        arrow_len = 2.6

        chosen_tx, chosen_ty = 0.0, 0.0
        chosen_box: BBox2D | None = None
        chosen_bar_box: BBox2D | None = None
        chosen_d1 = (0.0, 0.0)
        chosen_d2 = (0.0, 0.0)
        chosen_nx, chosen_ny = nx, ny

        ext_gap = 1.5
        ext_over = 2.2
        margin_lo = 16.0
        margin_x_hi = self.width_mm - 16.0
        margin_y_hi = self.height_mm - 16.0

        def _in_inner_bounds(b: BBox2D) -> bool:
            return (
                b.xmin >= margin_lo
                and b.xmax <= margin_x_hi
                and b.ymin >= margin_lo
                and b.ymax <= margin_y_hi
            )

        def _pt_in_bounds(px: float, py: float) -> bool:
            return margin_lo <= px <= margin_x_hi and margin_lo <= py <= margin_y_hi

        rad = math.radians(angle_deg)
        tx_dir = (math.cos(rad), math.sin(rad))
        up_dir = (-tx_dir[1], tx_dir[0])

        best_fallback: tuple[int, float, tuple[float, float], tuple[float, float], float, float, BBox2D, BBox2D, float, float] | None = None

        for sign_try in (normal_sign, -normal_sign):
            cnx = sign_try * (-uy)
            cny = sign_try * ux
            for k in range(36):
                off = base_offset + k * (2.0 * text_height)
                d1 = (x1 + off * cnx, y1 + off * cny)
                d2 = (x2 + off * cnx, y2 + off * cny)
                e1_end = (d1[0] + ext_over * cnx, d1[1] + ext_over * cny)
                e2_end = (d2[0] + ext_over * cnx, d2[1] + ext_over * cny)
                if not (_pt_in_bounds(*e1_end) and _pt_in_bounds(*e2_end)):
                    continue
                bar_box = _segment_bbox(d1[0], d1[1], d2[0], d2[1], pad=0.6)

                if length >= text_w + 3.0 * arrow_len:
                    mid_x = 0.5 * (d1[0] + d2[0])
                    mid_y = 0.5 * (d1[1] + d2[1])
                    tx = mid_x - 0.5 * text_w * tx_dir[0] + 1.0 * up_dir[0]
                    ty = mid_y - 0.5 * text_w * tx_dir[1] + 1.0 * up_dir[1]
                else:
                    tx = d2[0] + 3.0 * ux - 0.3 * text_height * up_dir[0]
                    ty = d2[1] + 3.0 * uy - 0.3 * text_height * up_dir[1]

                tbox = _text_bbox(tx, ty, dim_text, text_height, angle_deg)
                if not (_in_inner_bounds(tbox) and _in_inner_bounds(bar_box)):
                    continue
                if not self._has_collision(tbox, include_geom=True, margin=1.0) and not self._has_collision(
                    bar_box, include_geom=False, margin=0.8
                ):
                    chosen_tx, chosen_ty = tx, ty
                    chosen_box = tbox
                    chosen_bar_box = bar_box
                    chosen_d1, chosen_d2 = d1, d2
                    chosen_nx, chosen_ny = cnx, cny
                    break

                # Track best in-bounds fallback if all clean slots fail
                tb_hit = int(any(tbox.intersects(r, margin=0.5) for r in self._reserved_boxes))
                dim_hit = int(self._has_collision(tbox, include_geom=False, margin=0.5))
                cand = (tb_hit, dim_hit, float(k), d1, d2, tx, ty, tbox, bar_box, cnx, cny)
                if best_fallback is None or cand[:3] < best_fallback[:3]:
                    best_fallback = cand
            if chosen_box is not None:
                break

        if chosen_box is None or chosen_bar_box is None:
            if best_fallback is not None:
                _, _, _, chosen_d1, chosen_d2, chosen_tx, chosen_ty, chosen_box, chosen_bar_box, chosen_nx, chosen_ny = best_fallback
            else:
                chosen_d1 = (
                    max(margin_lo, min(margin_x_hi, x1 + base_offset * nx)),
                    max(margin_lo, min(margin_y_hi, y1 + base_offset * ny)),
                )
                chosen_d2 = (
                    max(margin_lo, min(margin_x_hi, x2 + base_offset * nx)),
                    max(margin_lo, min(margin_y_hi, y2 + base_offset * ny)),
                )
                chosen_bar_box = _segment_bbox(chosen_d1[0], chosen_d1[1], chosen_d2[0], chosen_d2[1], pad=0.6)
                chosen_tx = max(margin_lo + 2.0, min(margin_x_hi - text_w - 2.0, 0.5 * (chosen_d1[0] + chosen_d2[0]) - 0.5 * text_w))
                chosen_ty = max(margin_lo + 2.0, min(margin_y_hi - 2.0 * text_height, 0.5 * (chosen_d1[1] + chosen_d2[1]) + 1.0))
                chosen_box = _text_bbox(chosen_tx, chosen_ty, dim_text, text_height, angle_deg)

        # Extension lines (1.5 mm gap from geometry, 2.2 mm overshoot past bar)
        self.add_line(
            x1 + ext_gap * chosen_nx,
            y1 + ext_gap * chosen_ny,
            chosen_d1[0] + ext_over * chosen_nx,
            chosen_d1[1] + ext_over * chosen_ny,
            layer=layer,
            register_geom=False,
        )
        self.add_line(
            x2 + ext_gap * chosen_nx,
            y2 + ext_gap * chosen_ny,
            chosen_d2[0] + ext_over * chosen_nx,
            chosen_d2[1] + ext_over * chosen_ny,
            layer=layer,
            register_geom=False,
        )
        # Dimension line & arrows
        self.add_line(chosen_d1[0], chosen_d1[1], chosen_d2[0], chosen_d2[1], layer=layer, register_geom=False)
        self._emit_arrow(chosen_d1, (ux, uy), layer, size=arrow_len)
        self._emit_arrow(chosen_d2, (-ux, -uy), layer, size=arrow_len)
        self._dim_bar_boxes.append(chosen_bar_box)

        return self.add_text(
            chosen_tx,
            chosen_ty,
            dim_text,
            height=text_height,
            layer=layer,
            angle_deg=angle_deg,
            check_overlap=False,
        )

    def add_radial_dimension(
        self,
        center: tuple[float, float],
        radius: float,
        *,
        angle_deg: float = 45.0,
        leader_len: float = 12.0,
        label: str | None = None,
        text_height: float = 3.0,
        layer: str = "DIMENSION",
        is_diameter: bool = False,
    ) -> BBox2D:
        """Place a non-overlapping radial/diameter callout with leader elbow."""
        cx, cy = center
        self._check_finite(cx, cy, radius, angle_deg, leader_len, text_height)
        if radius <= 0.0:
            raise ValueError("radius must be > 0")

        dim_text = label if label is not None else (f"DIA {2.0 * radius:.1f}" if is_diameter else f"R{radius:.1f}")
        text_w = max(len(dim_text) * 0.72 * text_height, text_height)

        angle_offsets = (0.0, 25.0, -25.0, 50.0, -50.0, 75.0, -75.0, 105.0, -105.0, 135.0, -135.0, 160.0, -160.0, 180.0)
        len_steps = (-4.0, 0.0, 7.0, 14.0, 21.0, 28.0)

        def _rad_in_bounds(b: BBox2D, p1: tuple[float, float], p2: tuple[float, float]) -> bool:
            return (
                b.xmin >= 16.0
                and b.xmax <= self.width_mm - 16.0
                and b.ymin >= 16.0
                and b.ymax <= self.height_mm - 16.0
                and 16.0 <= p1[0] <= self.width_mm - 16.0
                and 16.0 <= p1[1] <= self.height_mm - 16.0
                and 16.0 <= p2[0] <= self.width_mm - 16.0
                and 16.0 <= p2[1] <= self.height_mm - 16.0
            )

        chosen: tuple[tuple[float, float], tuple[float, float], float, float, BBox2D] | None = None
        best_rad_fallback: tuple[int, int, tuple[float, float], tuple[float, float], float, float, BBox2D] | None = None
        for extra_l in len_steps:
            eff_len = max(4.0, leader_len + extra_l)
            for d_ang in angle_offsets:
                ang = math.radians(angle_deg + d_ang)
                ux, uy = math.cos(ang), math.sin(ang)
                p_arc = (cx + radius * ux, cy + radius * uy)
                p_elbow = (cx + (radius + eff_len) * ux, cy + (radius + eff_len) * uy)
                horiz_sign = 1.0 if ux >= 0.0 else -1.0
                p_end = (p_elbow[0] + horiz_sign * 7.0, p_elbow[1])
                tx = p_end[0] + 1.5 if horiz_sign > 0.0 else p_end[0] - text_w - 1.5
                ty = p_end[1] - 0.4 * text_height
                tbox = _text_bbox(tx, ty, dim_text, text_height, 0.0)
                if not _rad_in_bounds(tbox, p_elbow, p_end):
                    continue
                if not self._has_collision(tbox, include_geom=True, margin=1.0):
                    chosen = (p_arc, p_elbow, tx, ty, tbox)
                    break
                tb_hit = int(any(tbox.intersects(r, margin=0.5) for r in self._reserved_boxes))
                dim_hit = int(self._has_collision(tbox, include_geom=False, margin=0.5))
                cand = (tb_hit, dim_hit, p_arc, p_elbow, tx, ty, tbox)
                if best_rad_fallback is None or cand[:2] < best_rad_fallback[:2]:
                    best_rad_fallback = cand
            if chosen is not None:
                break

        if chosen is None:
            if best_rad_fallback is not None:
                _, _, p_arc, p_elbow, tx, ty, tbox = best_rad_fallback
                chosen = (p_arc, p_elbow, tx, ty, tbox)
            else:
                ang = math.radians(angle_deg)
                ux, uy = math.cos(ang), math.sin(ang)
                p_arc = (cx + radius * ux, cy + radius * uy)
                p_elbow = (
                    max(18.0, min(self.width_mm - 18.0, cx + (radius + leader_len) * ux)),
                    max(18.0, min(self.height_mm - 18.0, cy + (radius + leader_len) * uy)),
                )
                horiz_sign = 1.0 if ux >= 0.0 else -1.0
                tx = max(18.0, min(self.width_mm - 18.0 - text_w, p_elbow[0] + horiz_sign * 8.5 if horiz_sign > 0.0 else p_elbow[0] - 8.5 - text_w))
                ty = max(18.0, min(self.height_mm - 18.0 - 1.5 * text_height, p_elbow[1] - 0.4 * text_height))
                tbox = _text_bbox(tx, ty, dim_text, text_height, 0.0)
                chosen = (p_arc, p_elbow, tx, ty, tbox)

        p_arc, p_elbow, tx, ty, _ = chosen
        ux = (p_elbow[0] - cx) / max(1e-9, math.hypot(p_elbow[0] - cx, p_elbow[1] - cy))
        uy = (p_elbow[1] - cy) / max(1e-9, math.hypot(p_elbow[0] - cx, p_elbow[1] - cy))
        horiz_sign = 1.0 if ux >= 0.0 else -1.0
        p_end = (p_elbow[0] + horiz_sign * 7.0, p_elbow[1])

        self.add_line(p_arc[0], p_arc[1], p_elbow[0], p_elbow[1], layer=layer, register_geom=False)
        self.add_line(p_elbow[0], p_elbow[1], p_end[0], p_end[1], layer=layer, register_geom=False)
        self._emit_arrow(p_arc, (ux, uy), layer, size=2.4)
        self._dim_bar_boxes.append(_segment_bbox(p_arc[0], p_arc[1], p_elbow[0], p_elbow[1], pad=0.4))
        self._dim_bar_boxes.append(_segment_bbox(p_elbow[0], p_elbow[1], p_end[0], p_end[1], pad=0.4))

        return self.add_text(tx, ty, dim_text, height=text_height, layer=layer, check_overlap=False)

    def add_diameter_dimension(
        self,
        center: tuple[float, float],
        radius: float,
        *,
        angle_deg: float = 45.0,
        leader_len: float = 12.0,
        label: str | None = None,
        text_height: float = 3.0,
        layer: str = "DIMENSION",
    ) -> BBox2D:
        return self.add_radial_dimension(
            center,
            radius,
            angle_deg=angle_deg,
            leader_len=leader_len,
            label=label,
            text_height=text_height,
            layer=layer,
            is_diameter=True,
        )

    def add_r5_title_block(
        self,
        sheet_title: str,
        stage_label: str,
        sheet_num: int,
        total_sheets: int = 4,
    ) -> None:
        """Draw A3 border and R5-compliant preclinical title block in lower right."""
        # Outer A3 border
        self.add_rect(10.0, 10.0, self.width_mm - 20.0, self.height_mm - 20.0, layer="TITLEBLOCK", register_geom=False)
        self.add_rect(15.0, 15.0, self.width_mm - 30.0, self.height_mm - 30.0, layer="TITLEBLOCK", register_geom=False)

        x0, y0, x1, y1 = TITLE_BLOCK_BBOX
        self.add_rect(x0, y0, x1 - x0, y1 - y0, layer="TITLEBLOCK", register_geom=False)
        self.add_line(x0, 77.0, x1, 77.0, layer="TITLEBLOCK", register_geom=False)
        self.add_line(x0, 62.0, x1, 62.0, layer="TITLEBLOCK", register_geom=False)

        self.add_text(x0 + 3.0, 88.5, f"ZOE-GENTLE-STRIDE | {sheet_title}", height=3.2, layer="TITLEBLOCK", check_overlap=False)
        self.add_text(x0 + 3.0, 81.5, f"Stage: {stage_label}", height=2.5, layer="TITLEBLOCK", check_overlap=False)
        self.add_text(
            x0 + 3.0,
            68.0,
            f"Units: mm | Proj: 3rd-Angle Ortho | Sheet {sheet_num} of {total_sheets}",
            height=2.3,
            layer="TITLEBLOCK",
            check_overlap=False,
        )
        self.add_text(
            x0 + 3.0,
            63.5,
            "FDM Tol: Strut +-0.10 | Pinch +-0.15 | Coupler +-0.08 mm",
            height=2.1,
            layer="TITLEBLOCK",
            check_overlap=False,
        )

        notice_lines = format_dxf_notice_lines(max_chars=78)
        y_cur = 57.5
        step = min(3.4, 40.0 / max(1, len(notice_lines)))
        for line in notice_lines:
            self.add_text(x0 + 3.0, y_cur, line, height=1.85, layer="REGULATORY", check_overlap=False)
            y_cur -= step

    def to_dxf_text(self) -> str:
        pairs: list[tuple[int, str]] = [
            # HEADER section
            (0, "SECTION"),
            (2, "HEADER"),
            (9, "$ACADVER"),
            (1, "AC1009"),
            (9, "$INSBASE"),
            (10, "0.0"),
            (20, "0.0"),
            (30, "0.0"),
            (9, "$EXTMIN"),
            (10, "0.0"),
            (20, "0.0"),
            (30, "0.0"),
            (9, "$EXTMAX"),
            (10, f"{self.width_mm:.1f}"),
            (20, f"{self.height_mm:.1f}"),
            (30, "0.0"),
            (0, "ENDSEC"),
            # TABLES section
            (0, "SECTION"),
            (2, "TABLES"),
            (0, "TABLE"),
            (2, "LTYPE"),
            (70, "3"),
            # CONTINUOUS
            (0, "LTYPE"),
            (2, "CONTINUOUS"),
            (70, "0"),
            (3, "Solid line"),
            (72, "65"),
            (73, "0"),
            (40, "0.0"),
            # DASHED
            (0, "LTYPE"),
            (2, "DASHED"),
            (70, "0"),
            (3, "Dashed __ __ __"),
            (72, "65"),
            (73, "2"),
            (40, "6.0"),
            (49, "4.0"),
            (49, "-2.0"),
            # CENTER
            (0, "LTYPE"),
            (2, "CENTER"),
            (70, "0"),
            (3, "Center ____ _ ____"),
            (72, "65"),
            (73, "4"),
            (40, "14.0"),
            (49, "8.0"),
            (49, "-2.0"),
            (49, "2.0"),
            (49, "-2.0"),
            (0, "ENDTAB"),
            # LAYER table
            (0, "TABLE"),
            (2, "LAYER"),
            (70, str(len(REQUIRED_LAYERS))),
        ]
        for lname, color, ltype in REQUIRED_LAYERS:
            pairs.extend(
                [
                    (0, "LAYER"),
                    (2, lname),
                    (70, "0"),
                    (62, str(color)),
                    (6, ltype),
                ]
            )
        pairs.extend(
            [
                (0, "ENDTAB"),
                (0, "ENDSEC"),
                # BLOCKS section
                (0, "SECTION"),
                (2, "BLOCKS"),
                (0, "ENDSEC"),
                # ENTITIES section
                (0, "SECTION"),
                (2, "ENTITIES"),
            ]
        )
        for ent in self._entities:
            pairs.extend(ent)
        pairs.extend([(0, "ENDSEC"), (0, "EOF")])

        lines: list[str] = []
        for code, val in pairs:
            lines.append(str(code))
            lines.append(str(val))
        return "\n".join(lines) + "\n"

    def write_dxf(self, path: Path | str) -> DxfIntegrityReport:
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        text = self.to_dxf_text()
        out_path.write_text(text, encoding="ascii")
        return validate_dxf_text(text)


# ---------------------------------------------------------------------------
# Built-in Raw DXF Integrity Validator
# ---------------------------------------------------------------------------

def validate_dxf_text(dxf_text: str) -> DxfIntegrityReport:
    """Parse raw DXF group-code pairs and verify geometry, overlaps, and R5 compliance."""
    errors: list[str] = []
    is_ascii = dxf_text.isascii()
    if not is_ascii:
        errors.append("DXF contains non-ASCII characters")

    has_path_leak = ("/home/" in dxf_text) or ("\\Users\\" in dxf_text)
    if has_path_leak:
        errors.append("DXF contains forbidden local user path")

    raw_lines = dxf_text.splitlines()
    even_line_count = (len(raw_lines) % 2 == 0) and len(raw_lines) > 0
    if not even_line_count:
        errors.append("DXF line count is not even")

    pairs: list[tuple[int, str]] = []
    for i in range(0, len(raw_lines) - 1, 2):
        try:
            code = int(raw_lines[i].strip())
        except ValueError:
            errors.append(f"Invalid group code at line {i + 1}: {raw_lines[i]!r}")
            code = -1
        pairs.append((code, raw_lines[i + 1].strip()))

    sections_seen: list[str] = []
    layers_seen: set[str] = set()
    in_entities = False
    in_layer_table = False

    entity_count = 0
    invalid_geom = 0
    out_of_bounds_count = 0
    has_non_finite = False
    polyline_depth = 0
    unclosed_polylines = 0
    dim_text_boxes: list[BBox2D] = []
    label_text_boxes: list[BBox2D] = []
    outline_boxes: list[BBox2D] = []
    poly_pts: list[tuple[float, float]] = []
    poly_layer: str = ""

    current_ent: dict[int, list[str]] | None = None
    current_type: str | None = None

    tol = 1e-3

    def _check_box_bounds(b: BBox2D, layer_name: str, desc: str) -> None:
        nonlocal out_of_bounds_count
        if layer_name == "TITLEBLOCK":
            xmin_lim, ymin_lim, xmax_lim, ymax_lim = 10.0, 10.0, A3_WIDTH_MM - 10.0, A3_HEIGHT_MM - 10.0
        else:
            xmin_lim, ymin_lim, xmax_lim, ymax_lim = 15.0, 15.0, A3_WIDTH_MM - 15.0, A3_HEIGHT_MM - 15.0
        if (
            b.xmin < xmin_lim - tol
            or b.xmax > xmax_lim + tol
            or b.ymin < ymin_lim - tol
            or b.ymax > ymax_lim + tol
        ):
            out_of_bounds_count += 1
            errors.append(
                f"Out-of-bounds {desc} on layer {layer_name}: "
                f"({b.xmin:.2f}, {b.ymin:.2f}, {b.xmax:.2f}, {b.ymax:.2f})"
            )

    def flush_entity() -> None:
        nonlocal entity_count, invalid_geom, has_non_finite, polyline_depth, unclosed_polylines, poly_pts, poly_layer
        if current_type is None or current_ent is None:
            return
        entity_count += 1
        layer = current_ent.get(8, [""])[0]
        ent_finite = True
        # Validate numeric fields
        for c_code in (10, 20, 30, 11, 21, 31, 40, 50, 51):
            for v_str in current_ent.get(c_code, ()):
                try:
                    fv = float(v_str)
                    if not math.isfinite(fv):
                        has_non_finite = True
                        invalid_geom += 1
                        ent_finite = False
                except ValueError:
                    invalid_geom += 1
                    ent_finite = False

        if current_type in ("CIRCLE", "ARC"):
            r_vals = current_ent.get(40, [])
            if not r_vals or float(r_vals[0]) <= 0.0:
                invalid_geom += 1
                ent_finite = False

        if current_type == "LINE" and ent_finite:
            try:
                x1 = float(current_ent[10][0])
                y1 = float(current_ent[20][0])
                x2 = float(current_ent[11][0])
                y2 = float(current_ent[21][0])
                lbox = BBox2D(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
                _check_box_bounds(lbox, layer, "LINE")
                if layer == "OUTLINE":
                    outline_boxes.append(lbox)
            except (KeyError, ValueError, IndexError):
                invalid_geom += 1
        elif current_type == "CIRCLE" and ent_finite:
            try:
                cx = float(current_ent[10][0])
                cy = float(current_ent[20][0])
                r = float(current_ent[40][0])
                cbox = BBox2D(cx - r, cy - r, cx + r, cy + r)
                _check_box_bounds(cbox, layer, "CIRCLE")
                if layer == "OUTLINE":
                    outline_boxes.append(cbox)
            except (KeyError, ValueError, IndexError):
                invalid_geom += 1
        elif current_type == "ARC" and ent_finite:
            try:
                cx = float(current_ent[10][0])
                cy = float(current_ent[20][0])
                r = float(current_ent[40][0])
                a0 = float(current_ent.get(50, ["0.0"])[0])
                a1 = float(current_ent.get(51, ["360.0"])[0])
                abox = _arc_bbox(cx, cy, r, a0, a1)
                _check_box_bounds(abox, layer, "ARC")
                if layer == "OUTLINE":
                    outline_boxes.append(abox)
            except (KeyError, ValueError, IndexError):
                invalid_geom += 1
        elif current_type == "POLYLINE":
            polyline_depth += 1
            poly_pts = []
            poly_layer = layer
        elif current_type == "VERTEX" and ent_finite:
            try:
                vx = float(current_ent[10][0])
                vy = float(current_ent[20][0])
                _check_box_bounds(BBox2D(vx, vy, vx, vy), poly_layer or layer, "VERTEX")
                poly_pts.append((vx, vy))
            except (KeyError, ValueError, IndexError):
                invalid_geom += 1
        elif current_type == "SEQEND":
            if polyline_depth <= 0:
                unclosed_polylines += 1
            else:
                polyline_depth -= 1
                if poly_layer == "OUTLINE" and poly_pts:
                    xs = [p[0] for p in poly_pts]
                    ys = [p[1] for p in poly_pts]
                    outline_boxes.append(BBox2D(min(xs), min(ys), max(xs), max(ys)))
                poly_pts = []
                poly_layer = ""

        if current_type == "TEXT" and ent_finite:
            try:
                tx = float(current_ent[10][0])
                ty = float(current_ent[20][0])
                th = float(current_ent[40][0])
                ang = float(current_ent.get(50, ["0.0"])[0])
                txt = current_ent.get(1, [""])[0]
                tbox = _text_bbox(tx, ty, txt, th, ang)
                # All TEXT (even on TITLEBLOCK/REGULATORY) must lie strictly inside inner border
                _check_box_bounds(tbox, "TEXT" if layer in ("TITLEBLOCK", "REGULATORY") else layer, f"TEXT({txt!r})")
                if layer == "DIMENSION":
                    dim_text_boxes.append(tbox)
                elif layer == "TEXT":
                    label_text_boxes.append(tbox)
            except (KeyError, ValueError, IndexError):
                invalid_geom += 1

    for idx, (code, val) in enumerate(pairs):
        if code == 0 and val == "SECTION" and idx + 1 < len(pairs) and pairs[idx + 1][0] == 2:
            sec_name = pairs[idx + 1][1]
            sections_seen.append(sec_name)
            in_entities = sec_name == "ENTITIES"
        elif code == 0 and val == "ENDSEC":
            if in_entities:
                flush_entity()
                current_type = None
                current_ent = None
            in_entities = False
            in_layer_table = False
        elif code == 0 and val == "EOF":
            sections_seen.append("EOF")

        if not in_entities:
            if code == 0 and val == "TABLE" and idx + 1 < len(pairs) and pairs[idx + 1] == (2, "LAYER"):
                in_layer_table = True
            elif in_layer_table and code == 0 and val == "ENDTAB":
                in_layer_table = False
            elif in_layer_table and code == 2 and idx > 0 and pairs[idx - 1] == (0, "LAYER"):
                layers_seen.add(val)
        else:
            if code == 0:
                flush_entity()
                if val not in ("SECTION", "ENDSEC", "EOF"):
                    current_type = val
                    current_ent = {}
                else:
                    current_type = None
                    current_ent = None
            elif current_ent is not None:
                current_ent.setdefault(code, []).append(val)

    unclosed_polylines += polyline_depth
    has_required_sections = all(s in sections_seen for s in ("HEADER", "TABLES", "BLOCKS", "ENTITIES", "EOF"))
    req_layer_names = {l[0] for l in REQUIRED_LAYERS}
    has_required_layers = req_layer_names.issubset(layers_seen)

    overlapping_dimension_count = 0
    overlapping_text_count = 0
    title_box = BBox2D(*TITLE_BLOCK_BBOX)
    for i in range(len(dim_text_boxes)):
        if dim_text_boxes[i].intersects(title_box, margin=0.2):
            overlapping_dimension_count += 1
        for obox in outline_boxes:
            if dim_text_boxes[i].intersects(obox, margin=0.2):
                overlapping_dimension_count += 1
        for j in range(i + 1, len(dim_text_boxes)):
            if dim_text_boxes[i].intersects(dim_text_boxes[j], margin=0.2):
                overlapping_dimension_count += 1

    for i in range(len(label_text_boxes)):
        if label_text_boxes[i].intersects(title_box, margin=0.2):
            overlapping_text_count += 1
        for dbox in dim_text_boxes:
            if label_text_boxes[i].intersects(dbox, margin=0.2):
                overlapping_text_count += 1
        for obox in outline_boxes:
            if label_text_boxes[i].intersects(obox, margin=0.2):
                overlapping_text_count += 1
        for j in range(i + 1, len(label_text_boxes)):
            if label_text_boxes[i].intersects(label_text_boxes[j], margin=0.2):
                overlapping_text_count += 1

    required_tokens = (
        "NON-CLINICAL PROTOTYPE ONLY",
        "pediatric neurologists",
        "orthopedic surgeons",
        "Certified Prosthetist-Orthotists",
        "physical therapists",
        "FDA/IRB",
        "executed=False",
        "clinical_action_authorized=False",
        "medical_device_cleared=False",
        "cure_claim=False",
        "sentience_claimed=False",
        "tokens_used=0",
    )
    has_r5_notice = all(tok in dxf_text for tok in required_tokens)
    if not has_r5_notice:
        errors.append("Missing mandatory R5 regulatory notice or safety flags")
    if overlapping_dimension_count > 0:
        errors.append(f"Detected {overlapping_dimension_count} overlapping dimension text boxes")
    if overlapping_text_count > 0:
        errors.append(f"Detected {overlapping_text_count} overlapping TEXT label boxes")
    if not has_required_sections:
        errors.append("Missing required DXF sections")
    if not has_required_layers:
        errors.append("Missing required DXF layers")

    is_valid = (
        is_ascii
        and even_line_count
        and has_required_sections
        and has_required_layers
        and entity_count > 0
        and overlapping_dimension_count == 0
        and overlapping_text_count == 0
        and out_of_bounds_count == 0
        and invalid_geom == 0
        and unclosed_polylines == 0
        and not has_non_finite
        and not has_path_leak
        and has_r5_notice
    )

    return DxfIntegrityReport(
        is_valid=is_valid,
        is_ascii=is_ascii,
        even_line_count=even_line_count,
        has_required_sections=has_required_sections,
        has_required_layers=has_required_layers,
        entity_count=entity_count,
        dimension_text_count=len(dim_text_boxes),
        overlapping_dimension_count=overlapping_dimension_count,
        invalid_geometry_count=invalid_geom,
        unclosed_polylines=unclosed_polylines,
        has_non_finite=has_non_finite,
        has_path_leak=has_path_leak,
        has_r5_notice=has_r5_notice,
        errors=tuple(errors),
        out_of_bounds_count=out_of_bounds_count,
        overlapping_text_count=overlapping_text_count,
    )


# ---------------------------------------------------------------------------
# 4 Orthographic Blueprint Sheet Generators
# ---------------------------------------------------------------------------

def _build_sheet01_general_assembly(stage_id: str) -> DxfDocument:
    spec = get_stage(stage_id)
    g = derive_stage_geometry(spec)
    doc = DxfDocument()
    doc.add_r5_title_block("GENERAL ASSEMBLY (KAFO)", spec.label, 1, 4)

    # Scale factor to fit full pediatric leg cleanly in A3 height (y in [52, 235])
    scale = 180.0 / (spec.tibial_nom_mm + spec.femoral_nom_mm)
    bx, by = 72.0, 52.0
    knee_y = by + spec.tibial_nom_mm * scale
    top_y = knee_y + 0.65 * spec.femoral_nom_mm * scale
    foot_l = spec.foot_nom_mm * scale
    strut_w = spec.outer_strut_od_mm * scale
    cuff_w = spec.cuff_calf_inner_diam_mm * scale * 0.65

    # Front view (x around bx = 72)
    doc.add_line(bx, by - 4.0, bx, top_y + 6.0, layer="CENTER", register_geom=False)
    doc.add_rect(bx - strut_w * 0.5, by + 10.0, strut_w, (knee_y - by) - 10.0, layer="OUTLINE")
    doc.add_rect(bx - cuff_w * 0.5, by + 0.68 * (knee_y - by), cuff_w, 16.0, layer="OUTLINE")
    doc.add_rect(bx - cuff_w * 0.55, knee_y + 14.0, cuff_w * 1.1, 18.0, layer="OUTLINE")
    doc.add_circle(bx, knee_y, max(3.5, g.r_knuckle * scale), layer="OUTLINE")
    doc.add_rect(bx - 0.5 * spec.blade_width_mm * scale, by, spec.blade_width_mm * scale, 10.0, layer="OUTLINE")

    doc.add_linear_dimension((bx - strut_w * 0.5, by), (bx - strut_w * 0.5, knee_y), normal_sign=1.0, base_offset=22.0, label=f"TIBIAL {spec.tibial_nom_mm:.0f}mm")
    doc.add_linear_dimension((bx - cuff_w * 0.55, knee_y), (bx - cuff_w * 0.55, top_y), normal_sign=1.0, base_offset=20.0, label=f"FEMORAL {spec.femoral_nom_mm:.0f}mm")
    doc.add_text(bx - 22.0, top_y + 12.0, "FRONT VIEW (SCALE FIT)", height=3.2, layer="TEXT")

    # Sagittal side view (x around sx = 142; sx + foot_l <= 211 < 235 TITLE_BLOCK_BBOX)
    sx = 142.0
    doc.add_line(sx, by - 4.0, sx, top_y + 6.0, layer="CENTER", register_geom=False)
    doc.add_polyline([(sx - 3.0, by + 18.0), (sx - 3.0, by + 4.0), (sx + foot_l, by + 2.0), (sx + foot_l, by + 5.0), (sx + 3.0, by + 7.0), (sx + 3.0, by + 18.0)], layer="OUTLINE")
    doc.add_rect(sx - strut_w * 0.5, by + 18.0, strut_w, (knee_y - by) - 18.0, layer="OUTLINE")
    doc.add_rect(sx - strut_w * 0.45, knee_y, strut_w * 0.9, top_y - knee_y, layer="OUTLINE")
    doc.add_circle(sx, knee_y, max(4.0, g.r_guard_out * scale), layer="OUTLINE")

    doc.add_linear_dimension((sx, by + 2.0), (sx + foot_l, by + 2.0), normal_sign=-1.0, base_offset=12.0, label=f"FOOT {spec.foot_nom_mm:.0f}mm")
    doc.add_linear_dimension((sx + foot_l, by), (sx + foot_l, top_y), normal_sign=-1.0, base_offset=12.0, label=f"STACK {spec.tibial_nom_mm + spec.femoral_nom_mm:.0f}mm")
    doc.add_text(sx - 20.0, top_y + 12.0, "SAGITTAL SIDE VIEW", height=3.2, layer="TEXT")

    # Upper-right knee flexion envelope schematic
    kx, ky = 305.0, 195.0
    doc.add_circle(kx, ky, 14.0, layer="OUTLINE")
    doc.add_arc(kx, ky, 32.0, -90.0, 25.0, layer="HIDDEN")
    doc.add_line(kx, ky, kx, ky + 36.0, layer="CENTER", register_geom=False)
    doc.add_line(kx, ky, kx, ky - 36.0, layer="OUTLINE")
    doc.add_line(kx, ky, kx + 32.0 * math.cos(math.radians(25.0)), ky + 32.0 * math.sin(math.radians(25.0)), layer="HIDDEN")
    doc.add_radial_dimension((kx, ky), 32.0, angle_deg=-25.0, leader_len=10.0, label="0-115 DEG STOP")
    doc.add_text(252.0, 255.0, "KNEE 0-115 DEG ENVELOPE", height=3.2, layer="TEXT")
    doc.add_text(252.0, 130.0, f"LINER ALLOWANCE: {spec.liner_allowance_mm:.1f} mm RADIAL", height=2.6, layer="TEXT")
    return doc


def _build_sheet02_telescoping_struts_coupler(stage_id: str) -> DxfDocument:
    spec = get_stage(stage_id)
    g = derive_stage_geometry(spec)
    doc = DxfDocument()
    doc.add_r5_title_block("TELESCOPING STRUTS & COUPLER", spec.label, 2, 4)

    # 1. Outer strut side view (left)
    ox, oy = 65.0, 52.0
    oh = min(165.0, g.l_outer_strut)
    ow = spec.outer_strut_od_mm
    doc.add_rect(ox, oy, ow, oh, layer="OUTLINE")
    doc.add_line(ox + ow * 0.5, oy - 4.0, ox + ow * 0.5, oy + oh + 4.0, layer="CENTER", register_geom=False)
    for idx in range(5):
        cy = oy + 45.0 + idx * 10.0
        if cy < oy + oh - 10.0:
            doc.add_circle(ox + ow * 0.5, cy, spec.pin_diam_mm * 0.5, layer="OUTLINE")
    doc.add_linear_dimension((ox, oy), (ox + ow, oy), normal_sign=-1.0, base_offset=10.0, label=f"OD {ow:.1f}")
    doc.add_linear_dimension((ox, oy), (ox, oy + oh), normal_sign=1.0, base_offset=12.0, label=f"L {g.l_outer_strut:.1f}")
    doc.add_text(ox - 16.0, oy + oh + 10.0, "OUTER STRUT", height=3.2, layer="TEXT")

    # 2. Inner pylon side view (center)
    px, py = 148.0, 52.0
    ph = min(175.0, g.l_inner_pylon)
    pw = spec.inner_pylon_od_mm
    doc.add_rect(px, py, pw, ph, layer="OUTLINE")
    doc.add_line(px + pw * 0.5, py - 4.0, px + pw * 0.5, py + ph + 4.0, layer="CENTER", register_geom=False)
    doc.add_linear_dimension((px, py), (px + pw, py), normal_sign=-1.0, base_offset=10.0, label=f"OD {pw:.1f}")
    doc.add_linear_dimension((px + pw, py), (px + pw, py + ph), normal_sign=-1.0, base_offset=12.0, label=f"L {g.l_inner_pylon:.1f}")
    doc.add_text(px - 14.0, py + ph + 10.0, "INNER PYLON", height=3.2, layer="TEXT")

    # 3. Quick-release coupler cross-section & top view (upper right)
    cx, cy = 305.0, 185.0
    doc.add_circle(cx, cy, g.r_socket_in, layer="OUTLINE")
    doc.add_circle(cx, cy, g.r_socket_in + 4.5, layer="OUTLINE")
    doc.add_circle(cx, cy, g.r_socket_in + 6.7, layer="HIDDEN")
    doc.add_diameter_dimension((cx, cy), g.r_socket_in, angle_deg=35.0, leader_len=14.0, label=f"BORE {2.0*g.r_socket_in:.2f} (+0.20)")
    doc.add_radial_dimension((cx, cy), g.r_socket_in + 6.7, angle_deg=-40.0, leader_len=12.0, label="SERRATED COLLAR")
    doc.add_text(255.0, 248.0, "QUICK-RELEASE COUPLER (2-DEG VERNIER)", height=3.0, layer="TEXT")
    doc.add_text(245.0, 125.0, f"STRUT CLR: {spec.strut_radial_clearance_mm:.2f} mm | PIN PITCH: 10.0 mm", height=2.5, layer="TEXT")
    return doc


def _build_sheet03_knee_hinge_zero_pinch_guard(stage_id: str) -> DxfDocument:
    spec = get_stage(stage_id)
    g = derive_stage_geometry(spec)
    doc = DxfDocument()
    doc.add_r5_title_block("KNEE HINGE & ZERO-PINCH GUARD", spec.label, 3, 4)

    # 1. Upper clevis front view (upper left)
    ux, uy = 95.0, 185.0
    r_k = g.r_knuckle
    doc.add_circle(ux, uy, r_k, layer="OUTLINE")
    doc.add_circle(ux, uy, g.r_pin_bore, layer="OUTLINE")
    doc.add_rect(ux - 0.78 * r_k, uy + g.z_seam, 1.56 * r_k, 22.0, layer="OUTLINE")
    doc.add_diameter_dimension((ux, uy), g.r_pin_bore, angle_deg=-135.0, leader_len=14.0, label=f"PIN DIA {2.0*g.r_pin_bore:.2f}")
    doc.add_radial_dimension((ux, uy), r_k, angle_deg=-45.0, leader_len=12.0, label=f"KNUCKLE R{r_k:.1f}")
    doc.add_text(52.0, 245.0, "UPPER CLEVIS (0-DEG STOP)", height=3.0, layer="TEXT")

    # 2. Lower yoke (lower left)
    yx, yy = 95.0, 88.0
    doc.add_circle(yx, yy, r_k, layer="OUTLINE")
    doc.add_circle(yx, yy, g.r_pin_bore, layer="OUTLINE")
    doc.add_circle(yx, yy - 0.95 * r_k, max(2.5, 0.24 * r_k), layer="HIDDEN")
    doc.add_rect(yx - 0.55 * r_k, yy - (r_k + 22.0), 1.10 * r_k, 22.0, layer="OUTLINE")
    doc.add_linear_dimension((yx - 0.55 * r_k, yy - (r_k + 22.0)), (yx + 0.55 * r_k, yy - (r_k + 22.0)), normal_sign=-1.0, base_offset=10.0, label=f"YOKE W {1.10*r_k:.1f}")
    doc.add_text(52.0, 128.0, "LOWER YOKE & DAMPER", height=3.0, layer="TEXT")

    # 3. Zero-pinch guard assembly section (upper right)
    gx, gy = 305.0, 185.0
    doc.add_arc(gx, gy, g.r_guard_in, -55.0, 10.0, layer="OUTLINE")
    doc.add_arc(gx, gy, g.r_guard_out, -55.0, 10.0, layer="OUTLINE")
    doc.add_circle(gx, gy, r_k, layer="HIDDEN")
    doc.add_circle(gx, gy, g.r_pin_bore, layer="OUTLINE")
    doc.add_radial_dimension((gx, gy), g.r_guard_in, angle_deg=-30.0, leader_len=15.0, label=f"GUARD R{g.r_guard_in:.2f} (GAP {spec.pinch_guard_gap_mm:.2f})")
    doc.add_text(252.0, 245.0, "ZERO-PINCH GUARD (< 1.0 MM GAP)", height=3.0, layer="TEXT")
    doc.add_text(245.0, 128.0, f"AXIAL CLR: {g.hinge_axial_clearance:.2f} mm/SIDE | PINCH GAP: {spec.pinch_guard_gap_mm:.2f} mm", height=2.4, layer="TEXT")
    return doc


def _build_sheet04_leaf_spring_blade_cuffs(stage_id: str) -> DxfDocument:
    spec = get_stage(stage_id)
    g = derive_stage_geometry(spec)
    doc = DxfDocument()
    doc.add_r5_title_block("LEAF-SPRING BLADE & CUFFS", spec.label, 4, 4)

    # 1. Leaf-spring J-blade sagittal view (lower left)
    bx, by = 42.0, 48.0
    shank_h = 0.24 * spec.tibial_nom_mm
    foot_l = spec.foot_nom_mm * 0.62
    t_root = spec.blade_thickness_mm
    doc.add_polyline(
        [
            (bx, by + shank_h),
            (bx, by + 12.0),
            (bx + 10.0, by),
            (bx + foot_l, by + 2.0),
            (bx + foot_l, by + 2.0 + 0.52 * t_root),
            (bx + 14.0, by + t_root),
            (bx + t_root, by + 16.0),
            (bx + t_root, by + shank_h),
        ],
        layer="OUTLINE",
    )
    doc.add_linear_dimension((bx, by), (bx + foot_l, by), normal_sign=-1.0, base_offset=10.0, label=f"FOOT {spec.foot_nom_mm:.0f}mm")
    doc.add_linear_dimension((bx, by), (bx, by + shank_h), normal_sign=1.0, base_offset=12.0, label=f"SHANK {shank_h:.1f}")
    doc.add_text(bx, by + shank_h + 6.0, "CARBON/PETG LEAF-SPRING BLADE", height=3.0, layer="TEXT")

    # 2. Calf cuff cross-section (upper left)
    cx, cy = 115.0, 210.0
    doc.add_arc(cx, cy, g.r_calf_in, -195.0, 15.0, layer="OUTLINE")
    doc.add_arc(cx, cy, g.r_calf_in + 4.5, -195.0, 15.0, layer="OUTLINE")
    doc.add_radial_dimension((cx, cy), g.r_calf_in, angle_deg=-40.0, leader_len=14.0, label=f"CALF IR {g.r_calf_in:.1f}")
    doc.add_text(70.0, max(252.0, cy + g.r_calf_in + 11.0), "CALF CUFF (210-DEG WRAP)", height=3.0, layer="TEXT")

    # 3. Thigh cuff cross-section (upper right)
    tx, ty = 305.0, 198.0
    doc.add_arc(tx, ty, g.r_thigh_in, -195.0, 15.0, layer="OUTLINE")
    doc.add_arc(tx, ty, g.r_thigh_in + 4.5, -195.0, 15.0, layer="OUTLINE")
    doc.add_radial_dimension((tx, ty), g.r_thigh_in, angle_deg=-35.0, leader_len=14.0, label=f"THIGH IR {g.r_thigh_in:.1f}")
    doc.add_text(255.0, max(252.0, ty + g.r_thigh_in + 11.0), "THIGH CUFF (6.0 MM LINER)", height=3.0, layer="TEXT")
    doc.add_text(245.0, 122.0, f"LINER: {spec.liner_allowance_mm:.1f} mm | STRAP SLOTS: 25.0 mm", height=2.5, layer="TEXT")
    return doc


def generate_all_dxf_sheets(
    out_dir: Path | str,
    stage_id: str = "stage2_lower_primary",
) -> dict[str, Any]:
    """Generate and validate all 4 dimensioned R12 DXF sheets for a growth stage."""
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    builders = {
        "sheet01_general_assembly.dxf": _build_sheet01_general_assembly,
        "sheet02_telescoping_struts_coupler.dxf": _build_sheet02_telescoping_struts_coupler,
        "sheet03_knee_hinge_zero_pinch_guard.dxf": _build_sheet03_knee_hinge_zero_pinch_guard,
        "sheet04_leaf_spring_blade_cuffs.dxf": _build_sheet04_leaf_spring_blade_cuffs,
    }

    sheets: dict[str, dict[str, Any]] = {}
    all_valid = True
    for fname, builder in builders.items():
        doc = builder(stage_id)
        fpath = out_path / fname
        report = doc.write_dxf(fpath)
        if not report.is_valid:
            all_valid = False
        sheets[fname] = {
            "path": str(fpath),
            "report": report,
        }

    return {
        "stage_id": stage_id,
        "sheets": sheets,
        "all_valid": all_valid,
    }
