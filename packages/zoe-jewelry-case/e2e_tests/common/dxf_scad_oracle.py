"""Pure-stdlib AC1009 .DXF and OpenSCAD .SCAD structural validation oracle."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

from e2e_tests.common.contract_adapter import E2EContractError

FLOAT_GROUP_CODES = {10, 20, 30, 11, 21, 31, 12, 22, 32, 40, 41, 42, 50, 51}
SCAD_ASSIGN_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*([-+]?\d+(?:\.\d+)?)\s*;", re.MULTILINE)


def parse_dxf(path: Path) -> dict[str, Any]:
    """Parse an AC1009 ASCII .DXF file and validate sections, layers, coords, and EOF."""
    if not path.is_file():
        raise E2EContractError("MISSING_ARTIFACT", f"DXF file not found: {path.name}")
    raw = path.read_text(encoding="utf-8", errors="strict")
    lines = raw.splitlines()
    if len(lines) < 4 or len(lines) % 2 != 0:
        raise E2EContractError(
            "VALIDATION_ERROR",
            f"DXF {path.name} does not consist of paired (group_code, value) lines (lines={len(lines)})",
        )

    pairs: list[tuple[int, str]] = []
    for i in range(0, len(lines), 2):
        code_str = lines[i].strip()
        val_str = lines[i + 1].strip()
        try:
            code = int(code_str)
        except ValueError as exc:
            raise E2EContractError(
                "VALIDATION_ERROR",
                f"DXF {path.name} invalid group code at line {i + 1}: {code_str!r}",
            ) from exc
        pairs.append((code, val_str))

    if pairs[-1] != (0, "EOF"):
        raise E2EContractError("VALIDATION_ERROR", f"DXF {path.name} missing trailing (0, 'EOF')")

    sections: list[str] = []
    header_vars: dict[str, list[tuple[int, str]]] = {}
    defined_layers: set[str] = {"0"}
    entities: list[dict[str, Any]] = []
    texts: list[str] = []

    current_section: str | None = None
    current_header_var: str | None = None
    in_layer_table = False
    current_layer_rec: dict[int, str] | None = None
    current_entity: dict[str, Any] | None = None

    idx = 0
    while idx < len(pairs):
        code, val = pairs[idx]
        if code == 0 and val == "SECTION":
            if idx + 1 >= len(pairs) or pairs[idx + 1][0] != 2:
                raise E2EContractError("VALIDATION_ERROR", f"DXF {path.name} SECTION missing group 2 name")
            current_section = pairs[idx + 1][1]
            sections.append(current_section)
            idx += 2
            continue
        if code == 0 and val == "ENDSEC":
            if current_entity is not None:
                entities.append(current_entity)
                current_entity = None
            current_section = None
            current_header_var = None
            in_layer_table = False
            current_layer_rec = None
            idx += 1
            continue

        if current_section == "HEADER":
            if code == 9:
                current_header_var = val
                header_vars.setdefault(current_header_var, [])
            elif current_header_var is not None:
                header_vars[current_header_var].append((code, val))
        elif current_section == "TABLES":
            if code == 0 and val == "TABLE":
                if idx + 1 < len(pairs) and pairs[idx + 1] == (2, "LAYER"):
                    in_layer_table = True
            elif code == 0 and val == "ENDTAB":
                in_layer_table = False
                current_layer_rec = None
            elif in_layer_table:
                if code == 0 and val == "LAYER":
                    current_layer_rec = {}
                elif current_layer_rec is not None:
                    current_layer_rec[code] = val
                    if code == 2:
                        defined_layers.add(val)
        elif current_section == "ENTITIES":
            if code == 0:
                if current_entity is not None:
                    entities.append(current_entity)
                if val != "EOF":
                    current_entity = {"type": val, "layer": "0", "coords": [], "text": ""}
                else:
                    current_entity = None
            elif current_entity is not None:
                if code == 8:
                    current_entity["layer"] = val
                elif code == 1:
                    current_entity["text"] = val
                    texts.append(val)
                elif code in FLOAT_GROUP_CODES:
                    try:
                        fval = float(val)
                    except ValueError as exc:
                        raise E2EContractError(
                            "VALIDATION_ERROR",
                            f"DXF {path.name} non-numeric coord code {code}: {val!r}",
                        ) from exc
                    if not math.isfinite(fval):
                        raise E2EContractError(
                            "VALIDATION_ERROR",
                            f"DXF {path.name} non-finite coord code {code}: {val!r}",
                        )
                    current_entity["coords"].append((code, fval))
        idx += 1

    undefined_layers = {
        ent["layer"] for ent in entities if ent["layer"] not in defined_layers
    }

    acadver = None
    if "$ACADVER" in header_vars:
        for c, v in header_vars["$ACADVER"]:
            if c == 1:
                acadver = v
    insunits = None
    if "$INSUNITS" in header_vars:
        for c, v in header_vars["$INSUNITS"]:
            if c == 70:
                try:
                    insunits = int(v)
                except ValueError as exc:
                    raise E2EContractError(
                        "VALIDATION_ERROR",
                        f"DXF {path.name} invalid $INSUNITS value: {v!r}",
                    ) from exc
    measurement = None
    if "$MEASUREMENT" in header_vars:
        for c, v in header_vars["$MEASUREMENT"]:
            if c == 70:
                try:
                    measurement = int(v)
                except ValueError as exc:
                    raise E2EContractError(
                        "VALIDATION_ERROR",
                        f"DXF {path.name} invalid $MEASUREMENT value: {v!r}",
                    ) from exc

    return {
        "path": path.name,
        "sections": sections,
        "acadver": acadver,
        "insunits": insunits,
        "measurement": measurement,
        "defined_layers": sorted(defined_layers),
        "entity_count": len(entities),
        "undefined_layers": sorted(undefined_layers),
        "texts": texts,
    }


def _strip_scad_comments_and_strings(text: str) -> str:
    """Remove // comments, /* */ comments, and "..." literals for delimiter matching."""
    out: list[str] = []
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
                out.append(ch)
            i += 1
            continue
        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
            else:
                i += 1
            continue
        if in_string:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue
        if ch == "/" and nxt == "/":
            in_line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue
        if ch == '"':
            in_string = True
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def validate_scad(path: Path, expected_include: str | None = "zjc_params.scad") -> dict[str, Any]:
    """Validate OpenSCAD syntax balance, include directive, parameters, and R5 disclaimer."""
    if not path.is_file():
        raise E2EContractError("MISSING_ARTIFACT", f"SCAD file not found: {path.name}")
    raw = path.read_text(encoding="utf-8", errors="strict")
    cleaned = _strip_scad_comments_and_strings(raw)

    pairs = {"{": "}", "(": ")", "[": "]"}
    closing = set(pairs.values())
    stack: list[str] = []
    balanced = True
    for ch in cleaned:
        if ch in pairs:
            stack.append(pairs[ch])
        elif ch in closing:
            if not stack or stack.pop() != ch:
                balanced = False
                break
    if stack:
        balanced = False

    has_include = True
    if expected_include:
        inc_re = re.compile(rf"\b(?:include|use)\s*<{re.escape(expected_include)}>")
        has_include = inc_re.search(cleaned) is not None

    params = {m.group(1): float(m.group(2)) for m in SCAD_ASSIGN_RE.finditer(raw)}
    has_csg = any(
        kw in cleaned
        for kw in ("module ", "cylinder", "cube", "sphere", "difference", "union", "linear_extrude")
    )
    lower = raw.lower()
    has_r5_notice = (
        "research prototype" in lower
        or "medical_device_cleared" in lower
        or "not a medical device" in lower
        or "educational" in lower
    )

    return {
        "path": path.name,
        "balanced": balanced,
        "has_include": has_include,
        "has_csg": has_csg,
        "has_r5_notice": has_r5_notice,
        "params": params,
        "raw": raw,
    }
