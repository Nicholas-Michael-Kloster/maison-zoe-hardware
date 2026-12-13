"""Pure Python stdlib AutoCAD R12 (AC1009) .DXF generator for zoe-jewelry-case M2.

Strictly imports ONLY Python stdlib modules (json, math, os, pathlib).
Generates:
  1. cad/dxf/zjc_bayonet_72_3l_standard.dxf (420x297 mm A3 landscape)
  2. cad/dxf/jewelry_case_assembly_2d.dxf (594x420 mm A2 landscape, 1:1 mm)

Framing: Open-Source Educational, Robotics & Preclinical Biomechanics Research Prototype ONLY.
"""

import json
import math
import os
from pathlib import Path


class DxfR12Writer:
    """Minimal pure-stdlib AutoCAD R12 (AC1009) writer."""

    def __init__(self, lim_w: float, lim_h: float) -> None:
        self.lim_w = float(lim_w)
        self.lim_h = float(lim_h)
        self.pairs: list[tuple[int, str]] = []
        self.entities: list[tuple[int, str]] = []

    def _add(self, buf: list[tuple[int, str]], code: int, val: object) -> None:
        if isinstance(val, float):
            text = f"{val:.4f}"
        else:
            text = str(val)
        buf.append((int(code), text))

    def ent_line(
        self, layer: str, x1: float, y1: float, x2: float, y2: float
    ) -> None:
        e = self.entities
        self._add(e, 0, "LINE")
        self._add(e, 8, layer)
        self._add(e, 10, x1)
        self._add(e, 20, y1)
        self._add(e, 30, 0.0)
        self._add(e, 11, x2)
        self._add(e, 21, y2)
        self._add(e, 31, 0.0)

    def ent_circle(self, layer: str, cx: float, cy: float, r: float) -> None:
        e = self.entities
        self._add(e, 0, "CIRCLE")
        self._add(e, 8, layer)
        self._add(e, 10, cx)
        self._add(e, 20, cy)
        self._add(e, 30, 0.0)
        self._add(e, 40, r)

    def ent_arc(
        self,
        layer: str,
        cx: float,
        cy: float,
        r: float,
        start_deg: float,
        end_deg: float,
    ) -> None:
        e = self.entities
        self._add(e, 0, "ARC")
        self._add(e, 8, layer)
        self._add(e, 10, cx)
        self._add(e, 20, cy)
        self._add(e, 30, 0.0)
        self._add(e, 40, r)
        self._add(e, 50, start_deg % 360.0)
        self._add(e, 51, end_deg % 360.0)

    def ent_polyline(
        self, layer: str, pts: list[tuple[float, float]], closed: bool = True
    ) -> None:
        e = self.entities
        self._add(e, 0, "POLYLINE")
        self._add(e, 8, layer)
        self._add(e, 66, 1)
        self._add(e, 10, 0.0)
        self._add(e, 20, 0.0)
        self._add(e, 30, 0.0)
        self._add(e, 70, 1 if closed else 0)
        for px, py in pts:
            self._add(e, 0, "VERTEX")
            self._add(e, 8, layer)
            self._add(e, 10, px)
            self._add(e, 20, py)
            self._add(e, 30, 0.0)
        self._add(e, 0, "SEQEND")
        self._add(e, 8, layer)

    def ent_rect(
        self, layer: str, x: float, y: float, w: float, h: float
    ) -> None:
        self.ent_polyline(
            layer,
            [(x, y), (x + w, y), (x + w, y + h), (x, y + h)],
            closed=True,
        )

    def ent_solid_tri(
        self,
        layer: str,
        p0: tuple[float, float],
        p1: tuple[float, float],
        p2: tuple[float, float],
    ) -> None:
        e = self.entities
        self._add(e, 0, "SOLID")
        self._add(e, 8, layer)
        self._add(e, 10, p0[0])
        self._add(e, 20, p0[1])
        self._add(e, 30, 0.0)
        self._add(e, 11, p1[0])
        self._add(e, 21, p1[1])
        self._add(e, 31, 0.0)
        self._add(e, 12, p2[0])
        self._add(e, 22, p2[1])
        self._add(e, 32, 0.0)
        self._add(e, 13, p2[0])
        self._add(e, 23, p2[1])
        self._add(e, 33, 0.0)

    def ent_text(
        self,
        layer: str,
        x: float,
        y: float,
        height: float,
        text: str,
        rot_deg: float = 0.0,
        centered: bool = False,
    ) -> None:
        e = self.entities
        safe_text = text.encode("ascii", "replace").decode("ascii")
        self._add(e, 0, "TEXT")
        self._add(e, 8, layer)
        self._add(e, 10, x)
        self._add(e, 20, y)
        self._add(e, 30, 0.0)
        self._add(e, 40, height)
        self._add(e, 1, safe_text)
        self._add(e, 50, rot_deg)
        self._add(e, 7, "STANDARD")
        if centered:
            self._add(e, 72, 1)
            self._add(e, 73, 2)
            self._add(e, 11, x)
            self._add(e, 21, y)
            self._add(e, 31, 0.0)

    def add_linear_dim(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        offset: float,
        label: str,
        text_h: float = 2.6,
    ) -> None:
        dx = x2 - x1
        dy = y2 - y1
        length = math.hypot(dx, dy)
        if length < 1e-6:
            return
        tx, ty = dx / length, dy / length
        nx, ny = -ty, tx
        sign = 1.0 if offset >= 0.0 else -1.0

        ox1, oy1 = x1 + nx * offset, y1 + ny * offset
        ox2, oy2 = x2 + nx * offset, y2 + ny * offset
        ext = offset + sign * 2.0
        self.ent_line("DIMENSIONS", x1 + nx * sign * 0.8, y1 + ny * sign * 0.8, x1 + nx * ext, y1 + ny * ext)
        self.ent_line("DIMENSIONS", x2 + nx * sign * 0.8, y2 + ny * sign * 0.8, x2 + nx * ext, y2 + ny * ext)
        self.ent_line("DIMENSIONS", ox1, oy1, ox2, oy2)

        arrow_len = min(2.8, length * 0.25)
        arrow_w = 0.70
        self.ent_solid_tri(
            "DIMENSIONS",
            (ox1, oy1),
            (ox1 + tx * arrow_len + nx * arrow_w, oy1 + ty * arrow_len + ny * arrow_w),
            (ox1 + tx * arrow_len - nx * arrow_w, oy1 + ty * arrow_len - ny * arrow_w),
        )
        self.ent_solid_tri(
            "DIMENSIONS",
            (ox2, oy2),
            (ox2 - tx * arrow_len + nx * arrow_w, oy2 - ty * arrow_len + ny * arrow_w),
            (ox2 - tx * arrow_len - nx * arrow_w, oy2 - ty * arrow_len - ny * arrow_w),
        )

        ang = math.degrees(math.atan2(ty, tx))
        if ang > 90.0 or ang < -90.0:
            ang = (ang + 180.0) % 360.0
        mx = 0.5 * (ox1 + ox2) + nx * (text_h * 0.85)
        my = 0.5 * (oy1 + oy2) + ny * (text_h * 0.85)
        self.ent_text("DIMENSIONS", mx, my, text_h, label, rot_deg=ang, centered=True)

    def add_diametric_callout(
        self,
        cx: float,
        cy: float,
        r: float,
        angle_deg: float,
        leader_len: float,
        label: str,
        text_h: float = 2.6,
    ) -> None:
        rad = math.radians(angle_deg)
        ux, uy = math.cos(rad), math.sin(rad)
        px, py = cx + r * ux, cy + r * uy
        ex, ey = cx + (r + leader_len) * ux, cy + (r + leader_len) * uy
        shelf = 12.0 if ux >= 0.0 else -12.0
        self.ent_line("DIMENSIONS", px, py, ex, ey)
        self.ent_line("DIMENSIONS", ex, ey, ex + shelf, ey)

        nx, ny = -uy, ux
        alen, aw = 2.6, 0.65
        self.ent_solid_tri(
            "DIMENSIONS",
            (px, py),
            (px + ux * alen + nx * aw, py + uy * alen + ny * aw),
            (px + ux * alen - nx * aw, py + uy * alen - ny * aw),
        )
        tx = ex + (2.0 if shelf > 0.0 else shelf + 1.0)
        self.ent_text("DIMENSIONS", tx, ey + 1.2, text_h, label)

    def add_centerlines(self, cx: float, cy: float, half_span: float) -> None:
        self.ent_line("CENTERLINE", cx - half_span, cy, cx + half_span, cy)
        self.ent_line("CENTERLINE", cx, cy - half_span, cx, cy + half_span)

    def build_bytes(self) -> str:
        out: list[tuple[int, str]] = []
        a = self._add

        # HEADER
        a(out, 0, "SECTION")
        a(out, 2, "HEADER")
        a(out, 9, "$ACADVER")
        a(out, 1, "AC1009")
        a(out, 9, "$MEASUREMENT")
        a(out, 70, 1)
        a(out, 9, "$INSUNITS")
        a(out, 70, 4)
        a(out, 9, "$LUNITS")
        a(out, 70, 2)
        a(out, 9, "$LUPREC")
        a(out, 70, 2)
        a(out, 9, "$LIMMIN")
        a(out, 10, 0.0)
        a(out, 20, 0.0)
        a(out, 9, "$LIMMAX")
        a(out, 10, self.lim_w)
        a(out, 20, self.lim_h)
        a(out, 9, "$EXTMIN")
        a(out, 10, 0.0)
        a(out, 20, 0.0)
        a(out, 30, 0.0)
        a(out, 9, "$EXTMAX")
        a(out, 10, self.lim_w)
        a(out, 20, self.lim_h)
        a(out, 30, 0.0)
        a(out, 0, "ENDSEC")

        # TABLES
        a(out, 0, "SECTION")
        a(out, 2, "TABLES")

        # VPORT
        a(out, 0, "TABLE")
        a(out, 2, "VPORT")
        a(out, 70, 1)
        a(out, 0, "VPORT")
        a(out, 2, "*ACTIVE")
        a(out, 70, 0)
        a(out, 10, 0.0)
        a(out, 20, 0.0)
        a(out, 11, 1.0)
        a(out, 21, 1.0)
        a(out, 12, self.lim_w * 0.5)
        a(out, 22, self.lim_h * 0.5)
        a(out, 40, self.lim_h * 1.08)
        a(out, 41, self.lim_w / self.lim_h)
        a(out, 0, "ENDTAB")

        # LTYPE
        a(out, 0, "TABLE")
        a(out, 2, "LTYPE")
        a(out, 70, 3)
        for lt_name, desc, n_dash, total_len, dashes in (
            ("CONTINUOUS", "Solid line", 0, 0.0, ()),
            ("DASHED", "Dashed __ __ __", 2, 6.0, (4.0, -2.0)),
            ("CENTER", "Center ____ _ ____", 4, 12.0, (8.0, -1.5, 1.0, -1.5)),
        ):
            a(out, 0, "LTYPE")
            a(out, 2, lt_name)
            a(out, 70, 0)
            a(out, 3, desc)
            a(out, 72, 65)
            a(out, 73, n_dash)
            a(out, 40, total_len)
            for d in dashes:
                a(out, 49, d)
        a(out, 0, "ENDTAB")

        # LAYER
        layers = (
            ("OUTLINE", 7, "CONTINUOUS"),
            ("BAYONET", 4, "CONTINUOUS"),
            ("BUS_PADS", 2, "CONTINUOUS"),
            ("DIMENSIONS", 3, "CONTINUOUS"),
            ("HIDDEN", 8, "DASHED"),
            ("CENTERLINE", 1, "CENTER"),
            ("TITLE_BLOCK", 5, "CONTINUOUS"),
            ("NOTES_DISCLAIMER", 1, "CONTINUOUS"),
        )
        a(out, 0, "TABLE")
        a(out, 2, "LAYER")
        a(out, 70, len(layers))
        for lname, aci, ltype in layers:
            a(out, 0, "LAYER")
            a(out, 2, lname)
            a(out, 70, 0)
            a(out, 62, aci)
            a(out, 6, ltype)
        a(out, 0, "ENDTAB")

        # STYLE
        a(out, 0, "TABLE")
        a(out, 2, "STYLE")
        a(out, 70, 1)
        a(out, 0, "STYLE")
        a(out, 2, "STANDARD")
        a(out, 70, 0)
        a(out, 40, 0.0)
        a(out, 41, 1.0)
        a(out, 50, 0.0)
        a(out, 71, 0)
        a(out, 42, 2.5)
        a(out, 3, "txt")
        a(out, 4, "")
        a(out, 0, "ENDTAB")
        a(out, 0, "ENDSEC")

        # ENTITIES
        a(out, 0, "SECTION")
        a(out, 2, "ENTITIES")
        out.extend(self.entities)
        a(out, 0, "ENDSEC")
        a(out, 0, "EOF")

        lines: list[str] = []
        for code, val in out:
            lines.append(f"{code:3d}")
            lines.append(val)
        return "\n".join(lines) + "\n"


def _add_title_block_and_r5(
    w: DxfR12Writer,
    sheet_w: float,
    sheet_h: float,
    drawing_title: str,
    drawing_id: str,
    scale_label: str,
    spec: dict,
) -> None:
    w.ent_rect("TITLE_BLOCK", 8.0, 8.0, sheet_w - 16.0, sheet_h - 16.0)
    w.ent_rect("TITLE_BLOCK", 10.0, 10.0, sheet_w - 20.0, 52.0)
    mid_x = sheet_w * 0.56
    w.ent_line("TITLE_BLOCK", mid_x, 10.0, mid_x, 62.0)
    w.ent_line("TITLE_BLOCK", mid_x, 36.0, sheet_w - 10.0, 36.0)

    r5 = spec["r5_safety"]
    flags = r5["safety_flags"]
    flag_str = (
        f"medical_device_cleared={flags['medical_device_cleared']} | "
        f"clinical_action_authorized={flags['clinical_action_authorized']} | "
        f"cure_claim={flags['cure_claim']} | "
        f"sentience_claimed={flags['sentience_claimed']} | "
        f"executed={flags['executed']} | "
        f"tokens_used={flags['tokens_used']}"
    )

    w.ent_text("NOTES_DISCLAIMER", 14.0, 53.0, 3.2, f"R5 SAFETY NOTICE: {r5['framing']}")
    w.ent_text("NOTES_DISCLAIMER", 14.0, 44.5, 2.3, "Any real pediatric prosthetic/orthotic or clinical use requires a licensed CPO,")
    w.ent_text("NOTES_DISCLAIMER", 14.0, 38.5, 2.3, "pediatric neurologist/OT/PT, and FDA/IRB regulatory oversight. Zero clinical claims.")
    w.ent_text("NOTES_DISCLAIMER", 14.0, 29.0, 2.2, flag_str)
    w.ent_text("NOTES_DISCLAIMER", 14.0, 19.0, 2.2, "Bench Power Limit: 5V <= 500 mA PTC polyfuse only. Zero autonomous medical actuation.")

    w.ent_text("TITLE_BLOCK", mid_x + 5.0, 52.0, 3.4, drawing_title)
    w.ent_text("TITLE_BLOCK", mid_x + 5.0, 42.0, 2.6, f"DWG ID: {drawing_id} | STD: {spec['standard']} / {spec['bus_standard']}")
    w.ent_text("TITLE_BLOCK", mid_x + 5.0, 25.0, 2.6, f"UNITS: mm | SCALE: {scale_label} | FDM: 0.40mm Nozzle / 0.20mm Layer")
    w.ent_text("TITLE_BLOCK", mid_x + 5.0, 15.0, 2.4, "ENVELOPE: <= 220 x 220 x 220 mm | PROJECTION: THIRD ANGLE")


def generate_bayonet_standard_dxf(spec: dict, out_path: Path) -> None:
    """Generate cad/dxf/zjc_bayonet_72_3l_standard.dxf on A3 (420x297 mm)."""
    w = DxfR12Writer(420.0, 297.0)
    bay = spec["bayonet_standard"]
    bus = bay["bus_6"]

    # --- VIEW A: Female Socket Plan View (cx=95, cy=182) ---
    ax, ay = 95.0, 182.0
    w.ent_text("TITLE_BLOCK", ax, 258.0, 3.8, "VIEW A: FEMALE SOCKET (TORSO PORT)", centered=True)
    w.add_centerlines(ax, ay, 46.0)
    w.ent_circle("OUTLINE", ax, ay, bay["collar_od_mm"] * 0.5)
    w.ent_circle("HIDDEN", ax, ay, bay["pocket_id_mm"] * 0.5)
    w.ent_circle("BAYONET", ax, ay, bay["throat_id_mm"] * 0.5)
    w.ent_circle("OUTLINE", ax, ay, bay["bore_id_mm"] * 0.5)

    # 3 asymmetric entry slot arcs (46° at 0°, 36° at 120°/240°)
    for lug in bay["lugs"]:
        c = lug["center_deg"]
        hs = lug["female_slot_span_deg"] * 0.5
        w.ent_arc("BAYONET", ax, ay, bay["pocket_id_mm"] * 0.5, c - hs, c + hs)
        for edge in (c - hs, c + hs):
            rad = math.radians(edge)
            w.ent_line(
                "BAYONET",
                ax + (bay["throat_id_mm"] * 0.5) * math.cos(rad),
                ay + (bay["throat_id_mm"] * 0.5) * math.sin(rad),
                ax + (bay["pocket_id_mm"] * 0.5) * math.cos(rad),
                ay + (bay["pocket_id_mm"] * 0.5) * math.sin(rad),
            )
    # 50° CW detent & 72° CW hard stop markers (CW = negative angle in XY)
    w.ent_arc("DIMENSIONS", ax, ay, 34.5, 310.0, 360.0)
    for deg, lbl in ((310.0, "50 DEG CW DETENT"), (268.0, "72 DEG CW STOP")):
        rad = math.radians(deg)
        w.ent_line(
            "DIMENSIONS",
            ax + 29.3 * math.cos(rad),
            ay + 29.3 * math.sin(rad),
            ax + 40.0 * math.cos(rad),
            ay + 40.0 * math.sin(rad),
        )
        w.ent_text("DIMENSIONS", ax + 41.5 * math.cos(rad), ay + 41.5 * math.sin(rad), 2.2, lbl)

    # 6x ZJC-BUS-6 spring pogo pins at R=26.5 mm
    r_bus = bus["pitch_radius_mm"]
    w.ent_circle("CENTERLINE", ax, ay, r_bus)
    for idx, p_deg in enumerate(bus["pogo_angles_deg"]):
        rad = math.radians(p_deg)
        px = ax + r_bus * math.cos(rad)
        py = ay + r_bus * math.sin(rad)
        w.ent_circle("BUS_PADS", px, py, 1.0)
        if idx == 0:
            w.ent_text("BUS_PADS", px + 2.5, py + 1.5, 2.0, "PIN1 GND")
        elif idx == 1:
            w.ent_text("BUS_PADS", px + 2.5, py + 1.5, 2.0, "PIN2 VBUS5V")

    w.add_diametric_callout(ax, ay, 36.0, 215.0, 12.0, "OD 72.00")
    w.add_diametric_callout(ax, ay, 29.3, 150.0, 14.0, "THROAT ID 58.60")
    w.add_diametric_callout(ax, ay, 24.0, 245.0, 16.0, "BORE ID 48.00")

    # --- VIEW B: Male Spigot Plan View (cx=220, cy=182) ---
    bx, by = 220.0, 182.0
    w.ent_text("TITLE_BLOCK", bx, 258.0, 3.8, "VIEW B: MALE SPIGOT (MODULE)", centered=True)
    w.add_centerlines(bx, by, 46.0)
    w.ent_circle("OUTLINE", bx, by, bay["collar_od_mm"] * 0.5)
    w.ent_circle("OUTLINE", bx, by, bay["spigot_od_mm"] * 0.5)
    w.ent_circle("OUTLINE", bx, by, bay["bore_id_mm"] * 0.5)
    w.ent_circle("CENTERLINE", bx, by, r_bus)

    r_lug = bay["lug_od_mm"] * 0.5
    r_spig = bay["spigot_od_mm"] * 0.5
    for idx, lug in enumerate(bay["lugs"]):
        c = lug["center_deg"]
        hs = lug["male_span_deg"] * 0.5
        w.ent_arc("BAYONET", bx, by, r_lug, c - hs, c + hs)
        for edge in (c - hs, c + hs):
            rad = math.radians(edge)
            w.ent_line(
                "BAYONET",
                bx + r_spig * math.cos(rad),
                by + r_spig * math.sin(rad),
                bx + r_lug * math.cos(rad),
                by + r_lug * math.sin(rad),
            )
        w.ent_text(
            "BAYONET",
            bx + (r_lug + 4.0) * math.cos(math.radians(c)),
            by + (r_lug + 4.0) * math.sin(math.radians(c)),
            2.1,
            f"LUG{idx} {int(lug['male_span_deg'])}D",
        )

    for idx, p_deg in enumerate(bus["pad_angles_deg"]):
        span = 16.0 if idx == 0 else (10.0 if idx == 1 else (8.0 if idx == 5 else 12.0))
        w.ent_arc("BUS_PADS", bx, by, r_bus + 1.2, p_deg - span * 0.5, p_deg + span * 0.5)
        w.ent_arc("BUS_PADS", bx, by, r_bus - 1.2, p_deg - span * 0.5, p_deg + span * 0.5)
        if idx == 0:
            rad = math.radians(p_deg)
            w.ent_text("BUS_PADS", bx + (r_bus - 5.5) * math.cos(rad), by + (r_bus - 5.5) * math.sin(rad), 1.8, "PAD1 GND", centered=True)
        elif idx == 1:
            rad = math.radians(p_deg)
            w.ent_text("BUS_PADS", bx + (r_bus - 5.5) * math.cos(rad), by + (r_bus - 5.5) * math.sin(rad), 1.8, "PAD2 VBUS", centered=True)

    w.add_diametric_callout(bx, by, r_lug, 40.0, 12.0, "LUG OD 65.20")
    w.add_diametric_callout(bx, by, r_spig, 315.0, 12.0, "SPIGOT OD 58.00")
    w.add_diametric_callout(bx, by, r_bus, 135.0, 18.0, "ZJC-BUS-6 PCD 53.00")

    # --- VIEW C: Axial Section A-A (x=315..395, y=135..235) ---
    sx, sy = 335.0, 150.0
    scale = 4.5  # 4.5x detail magnification for clarity on 12 mm stack
    w.ent_text("TITLE_BLOCK", 355.0, 258.0, 3.8, "SECTION A-A (4.5x DETAIL)", centered=True)
    # Female upper wall & groove profile (from y=sy downward by depth*scale)
    # Show axial stack: 0..3.6 lip, 3.6..7.8 groove, 7.8..12.0 lower guide
    w.ent_rect("OUTLINE", sx, sy, 48.0, 12.0 * scale)
    # Internal groove step
    w.ent_rect("BAYONET", sx, sy + (12.0 - 7.8) * scale, 16.65, 4.2 * scale)
    # Male lug inside groove (3.6 mm inside 4.2 mm groove)
    w.ent_rect("BUS_PADS", sx + 1.8, sy + (12.0 - 7.6) * scale, 13.0, 3.6 * scale)
    w.ent_text("BUS_PADS", sx + 22.0, sy + (12.0 - 5.8) * scale, 2.3, "3.60 LUG IN 4.20 GROOVE")

    w.add_linear_dim(sx + 52.0, sy, sx + 52.0, sy + 12.0 * scale, -8.0, "12.00 INSERT")
    w.add_linear_dim(sx - 4.0, sy + (12.0 - 7.8) * scale, sx - 4.0, sy + (12.0 - 3.6) * scale, 8.0, "4.20 GROOVE")
    w.add_linear_dim(sx - 4.0, sy + (12.0 - 3.6) * scale, sx - 4.0, sy + 12.0 * scale, 8.0, "3.60 LIP")

    _add_title_block_and_r5(
        w,
        420.0,
        297.0,
        "ZJC-BAY-72-3L BAYONET & ZJC-BUS-6 INTERFACE STANDARD",
        "ZJC-DWG-001",
        "1:1 (SEC A-A 4.5:1)",
        spec,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(w.build_bytes(), encoding="ascii")


def generate_assembly_2d_dxf(spec: dict, out_path: Path) -> None:
    """Generate cad/dxf/jewelry_case_assembly_2d.dxf on A2 (594x420 mm) at true 1:1 mm scale."""
    w = DxfR12Writer(594.0, 420.0)
    tp = spec["tray_packing"]
    tw, td, th = tp["tray_outer_mm"]

    # --- 1. Tray Plan View at (24, 118) ---
    tx, ty = 24.0, 118.0
    w.ent_text("TITLE_BLOCK", tx + tw * 0.5, ty + td + 22.0, 4.2, "JEWELRY-CASE TRAY PLAN (216 x 216 x 108 mm, 5 BAYS)", centered=True)
    w.ent_rect("OUTLINE", tx, ty, tw, td)
    wall = tp["wall_outer_mm"]
    w.ent_rect("OUTLINE", tx + wall, ty + wall, tw - 2.0 * wall, td - 2.0 * wall)

    # Lid locating skirt footprint (209.3x209.3 mm, 0.35 mm perimeter clearance)
    sk_off = (tw - tp["lid_skirt_od_mm"]) * 0.5
    w.ent_rect("HIDDEN", tx + sk_off, ty + sk_off, tp["lid_skirt_od_mm"], tp["lid_skirt_od_mm"])

    for bay in tp["bays"]:
        bx0, bx1 = bay["x_range_mm"]
        by0, by1 = bay["y_range_mm"]
        bw = bx1 - bx0
        bh = by1 - by0
        w.ent_rect("BAYONET", tx + bx0, ty + by0, bw, bh)
        # Nested module hidden footprint
        pw, pd, _ = bay["packed_dims_mm"]
        px = tx + bx0 + (bw - pw) * 0.5
        py = ty + by0 + (bh - pd) * 0.5
        w.ent_rect("HIDDEN", px, py, pw, pd)
        w.ent_text("DIMENSIONS", tx + bx0 + bw * 0.5, ty + by0 + bh * 0.5 + 3.0, 2.4, f"{bay['bay_id']}: {bw:.1f}x{bh:.1f}", centered=True)
        w.ent_text("DIMENSIONS", tx + bx0 + bw * 0.5, ty + by0 + bh * 0.5 - 3.5, 2.1, f"{bay['part_name']} (x{bay['qty']})", centered=True)

    # Rear M3 hinge pockets
    for hx in tp["hinge_x_centers_mm"]:
        w.ent_rect("OUTLINE", tx + hx - 4.0, ty + td - 4.0, 8.0, 4.0)

    w.add_linear_dim(tx, ty, tx + tw, ty, -14.0, "216.00 TRAY W")
    w.add_linear_dim(tx, ty, tx, ty + td, 12.0, "216.00 TRAY D")

    # --- 2. Torso Docking Hub Front View (cx=325, cy=255) ---
    hx, hy = 325.0, 255.0
    w.ent_text("TITLE_BLOCK", hx, 360.0, 4.0, "TORSO DOCKING HUB (104x100x164 mm)", centered=True)
    # Outer body 96x160 mm (X in [-48..48], Z in [-82..78]) -> shift Z by +2 so center at hy
    w.ent_rect("OUTLINE", hx - 48.0, hy - 82.0, 96.0, 160.0)
    w.ent_rect("HIDDEN", hx - 28.0, hy - 70.0, 56.0, 140.0)
    # Bosses: HEAD (+Z=78..82), ARM/LEG (±X=48..52)
    w.ent_rect("BAYONET", hx - 36.0, hy + 78.0, 72.0, 4.0)
    for sx_sign in (-1.0, 1.0):
        bx_boss = hx + (48.0 if sx_sign > 0 else -52.0)
        w.ent_rect("BAYONET", bx_boss, hy + 4.0, 4.0, 72.0)
        w.ent_rect("BAYONET", bx_boss, hy - 76.0, 4.0, 72.0)
    # Front BRAIN (+Y, Z=+16) and rear SPINE (-Y, Z=0) port circles
    w.ent_circle("BAYONET", hx, hy + 16.0, 36.0)
    w.ent_circle("CENTERLINE", hx, hy + 16.0, 26.5)
    w.ent_circle("HIDDEN", hx, hy, 36.0)
    w.ent_text("DIMENSIONS", hx, hy + 16.0, 2.5, "BRAIN +Y (0,50,16)", centered=True)
    w.ent_text("DIMENSIONS", hx, hy - 4.0, 2.3, "SPINE -Y (0,-50,0)", centered=True)
    w.add_linear_dim(hx - 52.0, hy - 82.0, hx + 52.0, hy - 82.0, -14.0, "104.00 HUB W")
    w.add_linear_dim(hx + 52.0, hy - 82.0, hx + 52.0, hy + 82.0, -14.0, "164.00 HUB H")

    # --- 3. Snap-In Modules (Right Column x=495) ---
    mx = 495.0
    # Head Dome (cx=495, cy=305)
    w.ent_text("TITLE_BLOCK", mx, 360.0, 3.8, "MODULES (1:1 SCALE)", centered=True)
    w.ent_rect("OUTLINE", mx - 37.0, 290.0, 74.0, 52.0)
    w.ent_rect("BAYONET", mx - 29.0, 278.0, 58.0, 12.0)
    w.ent_circle("BAYONET", mx - 15.0, 314.0, 7.0)
    w.ent_circle("BAYONET", mx + 15.0, 314.0, 7.0)
    w.ent_text("DIMENSIONS", mx, 269.0, 2.3, "SENSORY HEAD DOME (74x74x64)", centered=True)

    # Brain Puck (cx=495, cy=205)
    w.ent_rect("OUTLINE", mx - 37.0, 198.0, 74.0, 32.0)
    w.ent_rect("BAYONET", mx - 29.0, 186.0, 58.0, 12.0)
    w.ent_text("DIMENSIONS", mx, 177.0, 2.3, "COGNITIVE BRAIN PUCK (74x74x44)", centered=True)

    # Coupler Ring (cx=495, cy=125)
    w.ent_rect("OUTLINE", mx - 36.0, 122.0, 72.0, 12.0)
    w.ent_rect("BAYONET", mx - 29.0, 110.0, 58.0, 12.0)
    w.ent_text("DIMENSIONS", mx, 101.0, 2.3, "LIMB/SPINE COUPLER (72x72x24)", centered=True)

    _add_title_block_and_r5(
        w,
        594.0,
        420.0,
        "ZOE JEWELRY CASE — 2D ASSEMBLY & 5-BAY TRAY LAYOUT",
        "ZJC-DWG-002",
        "1:1 (mm)",
        spec,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(w.build_bytes(), encoding="ascii")


def generate_all_dxfs(spec_or_path: object, out_dir: object) -> list[str]:
    """Generate both AC1009 DXF drawings from cad_spec.json."""
    if isinstance(spec_or_path, (str, Path)):
        spec = json.loads(Path(spec_or_path).read_text(encoding="utf-8"))
    else:
        spec = spec_or_path

    dxf_dir = Path(out_dir)
    dxf_dir.mkdir(parents=True, exist_ok=True)

    p1 = dxf_dir / "zjc_bayonet_72_3l_standard.dxf"
    p2 = dxf_dir / "jewelry_case_assembly_2d.dxf"
    generate_bayonet_standard_dxf(spec, p1)
    generate_assembly_2d_dxf(spec, p2)
    return [p1.name, p2.name]


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    files = generate_all_dxfs(root / "cad" / "cad_spec.json", root / "cad" / "dxf")
    print("Generated DXFs:", files)
