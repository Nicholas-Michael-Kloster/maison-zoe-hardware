"""PPTX slide/geometry/text oracle + LibreOffice/pdftoppm/PIL visual inspection."""

from __future__ import annotations

import subprocess
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from e2e_tests.common.contract_adapter import E2EContractError
from e2e_tests.common.toolchain import (
    ensure_extra_site_packages,
    resolve_libreoffice,
    resolve_pdftoppm,
)


def _boxes_overlap_significantly(
    a: tuple[int, int, int, int],
    b: tuple[int, int, int, int],
    min_ratio: float = 0.15,
) -> bool:
    """Return True if two (left, top, width, height) EMU boxes overlap substantially."""
    ax1, ay1, aw, ah = a
    bx1, by1, bw, bh = b
    ax2, ay2 = ax1 + aw, ay1 + ah
    bx2, by2 = bx1 + bw, by1 + bh
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    if ix2 <= ix1 or iy2 <= iy1:
        return False
    inter = (ix2 - ix1) * (iy2 - iy1)
    area_a = max(1, aw * ah)
    area_b = max(1, bw * bh)
    smaller = min(area_a, area_b)
    # 914400 EMU = 1 inch; require > 0.05 in^2 absolute overlap and >= min_ratio of smaller box
    emu_sq_threshold = int(0.05 * 914400 * 914400)
    return inter > emu_sq_threshold and (inter / smaller) >= min_ratio


def inspect_pptx(path: Path) -> dict[str, Any]:
    """Validate PPTX ZIP structure, slide count, text, media, bounds, and overlap."""
    if not path.is_file():
        raise E2EContractError("MISSING_ARTIFACT", f"PPTX file not found: {path.name}")

    ensure_extra_site_packages()
    try:
        from pptx import Presentation
        from pptx.enum.dml import MSO_FILL
        from pptx.enum.shapes import MSO_SHAPE_TYPE
    except Exception as exc:
        raise E2EContractError("IMPORT_ERROR", f"python-pptx unavailable: {exc}") from exc

    media_entries: list[str] = []
    xml_texts: list[str] = []
    try:
        with zipfile.ZipFile(path, "r") as zf:
            for info in zf.infolist():
                if info.filename.startswith("ppt/media/"):
                    media_entries.append(info.filename)
                if info.filename.endswith(".xml") or info.filename.endswith(".rels"):
                    xml_texts.append(zf.read(info.filename).decode("utf-8", errors="replace"))
    except zipfile.BadZipFile as exc:
        raise E2EContractError("VALIDATION_ERROR", f"Invalid PPTX ZIP {path.name}: {exc}") from exc

    prs = Presentation(str(path))
    slide_w = int(prs.slide_width)
    slide_h = int(prs.slide_height)
    slide_area = max(1, slide_w * slide_h)
    slides_info: list[dict[str, Any]] = []
    all_text_parts: list[str] = []
    off_slide_issues: list[str] = []
    overlap_issues: list[str] = []

    tol_emu = 91440  # ~0.1 inch margin tolerance
    opaque_fills = {
        MSO_FILL.SOLID,
        MSO_FILL.GRADIENT,
        MSO_FILL.PATTERNED,
        MSO_FILL.PICTURE,
    }
    for s_idx, slide in enumerate(prs.slides, start=1):
        slide_texts: list[str] = []
        text_boxes: list[tuple[int, str, tuple[int, int, int, int]]] = []
        non_text_shapes: list[tuple[int, str, tuple[int, int, int, int], bool]] = []
        for z_idx, shape in enumerate(slide.shapes):
            box = (int(shape.left), int(shape.top), int(shape.width), int(shape.height))
            shape_text = ""
            if shape.has_text_frame:
                shape_text = "\n".join(
                    p.text.strip() for p in shape.text_frame.paragraphs if p.text.strip()
                )
            elif shape.has_table:
                rows_txt: list[str] = []
                for row in shape.table.rows:
                    rows_txt.append(" | ".join(cell.text.strip() for cell in row.cells))
                shape_text = "\n".join(rows_txt)

            if shape_text.strip():
                slide_texts.append(shape_text)
                all_text_parts.append(shape_text)
                text_boxes.append((z_idx, shape_text[:40], box))
                if (
                    box[0] < -tol_emu
                    or box[1] < -tol_emu
                    or box[0] + box[2] > slide_w + tol_emu
                    or box[1] + box[3] > slide_h + tol_emu
                ):
                    off_slide_issues.append(f"slide {s_idx}: '{shape_text[:28]}' bounds={box}")
            else:
                shape_area = max(0, box[2]) * max(0, box[3])
                if shape_area <= 0 or shape_area >= 0.85 * slide_area:
                    continue
                is_pic = shape.shape_type == MSO_SHAPE_TYPE.PICTURE
                is_opaque = False
                if not is_pic and shape.shape_type != MSO_SHAPE_TYPE.LINE and hasattr(shape, "fill"):
                    try:
                        ftype = shape.fill.type
                    except Exception:
                        ftype = None
                    if shape.shape_type in (MSO_SHAPE_TYPE.AUTO_SHAPE, MSO_SHAPE_TYPE.FREEFORM):
                        is_opaque = ftype != MSO_FILL.BACKGROUND
                    else:
                        is_opaque = ftype in opaque_fills
                if is_pic or is_opaque:
                    lbl = (getattr(shape, "name", "") or ("picture" if is_pic else "shape"))[:40]
                    non_text_shapes.append((z_idx, lbl, box, is_pic))

        for i in range(len(text_boxes)):
            for j in range(i + 1, len(text_boxes)):
                _, lbl_a, box_a = text_boxes[i]
                _, lbl_b, box_b = text_boxes[j]
                if _boxes_overlap_significantly(box_a, box_b):
                    overlap_issues.append(f"slide {s_idx}: '{lbl_a}' overlaps '{lbl_b}'")

        for nt_z, nt_lbl, nt_box, is_pic in non_text_shapes:
            for tb_z, tb_lbl, tb_box in text_boxes:
                if (is_pic or nt_z > tb_z) and _boxes_overlap_significantly(nt_box, tb_box):
                    overlap_issues.append(
                        f"slide {s_idx}: non-text '{nt_lbl}' overlaps '{tb_lbl}'"
                    )

        slides_info.append(
            {
                "slide_index": s_idx,
                "text": "\n".join(slide_texts),
                "shape_count": len(slide.shapes),
                "text_shape_count": len(text_boxes),
            }
        )

    return {
        "path": path.name,
        "file_size": path.stat().st_size,
        "slide_count": len(prs.slides),
        "slide_width_emu": slide_w,
        "slide_height_emu": slide_h,
        "slides": slides_info,
        "full_text": "\n".join(all_text_parts),
        "media_entries": media_entries,
        "raw_xml_joined": "\n".join(xml_texts),
        "off_slide_issues": off_slide_issues,
        "overlap_issues": overlap_issues,
    }


def render_pptx_to_pngs(pptx_path: Path, out_dir: Path, dpi: int = 150) -> list[Path]:
    """Convert .pptx -> .pdf via LibreOffice and rasterize slides via pdftoppm."""
    if not pptx_path.is_file():
        raise E2EContractError("MISSING_ARTIFACT", f"PPTX file not found: {pptx_path.name}")
    lo_bin = resolve_libreoffice()
    pdftoppm_bin = resolve_pdftoppm()
    if not lo_bin or not pdftoppm_bin:
        raise E2EContractError(
            "IMPORT_ERROR",
            f"LibreOffice ({lo_bin}) or pdftoppm ({pdftoppm_bin}) unavailable",
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    proc_lo = subprocess.run(
        [lo_bin, "--headless", "--convert-to", "pdf", str(pptx_path), "--outdir", str(out_dir)],
        capture_output=True,
        text=True,
        timeout=90,
    )
    if proc_lo.returncode != 0:
        raise E2EContractError(
            "VALIDATION_ERROR",
            f"LibreOffice conversion failed (rc={proc_lo.returncode}): {proc_lo.stderr}",
        )

    pdf_path = out_dir / f"{pptx_path.stem}.pdf"
    if not pdf_path.is_file():
        pdfs = list(out_dir.glob("*.pdf"))
        if not pdfs:
            raise E2EContractError("VALIDATION_ERROR", "LibreOffice produced no PDF file")
        pdf_path = pdfs[0]

    prefix = out_dir / "slide"
    proc_ppm = subprocess.run(
        [pdftoppm_bin, "-png", "-r", str(dpi), str(pdf_path), str(prefix)],
        capture_output=True,
        text=True,
        timeout=90,
    )
    if proc_ppm.returncode != 0:
        raise E2EContractError(
            "VALIDATION_ERROR",
            f"pdftoppm failed (rc={proc_ppm.returncode}): {proc_ppm.stderr}",
        )

    pngs = sorted(out_dir.glob("slide-*.png"))
    if not pngs:
        raise E2EContractError("VALIDATION_ERROR", "pdftoppm produced zero PNG slides")
    return pngs


def inspect_png(png_path: Path) -> dict[str, Any]:
    """Inspect PNG dimensions, DPI metadata, and RGB pixel variance."""
    if not png_path.is_file():
        raise E2EContractError("MISSING_ARTIFACT", f"PNG not found: {png_path.name}")
    with Image.open(png_path) as img:
        dpi = img.info.get("dpi")
        rgb = img.convert("RGB")
        w, h = rgb.size
        arr = np.asarray(rgb, dtype=np.float32)
    stddev = float(np.std(arr))
    return {
        "path": png_path.name,
        "width": int(w),
        "height": int(h),
        "dpi": dpi,
        "rgb_stddev": stddev,
        "non_blank": stddev > 5.0,
    }
