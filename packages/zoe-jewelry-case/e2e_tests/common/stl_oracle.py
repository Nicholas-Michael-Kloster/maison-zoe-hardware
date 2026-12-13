"""Binary .STL parser and topological watertightness oracle."""

from __future__ import annotations

import struct
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from e2e_tests.common.contract_adapter import E2EContractError

STL_TRI_DTYPE = np.dtype(
    [
        ("normal", "<f4", (3,)),
        ("v", "<f4", (3, 3)),
        ("attr", "<u2"),
    ]
)


def parse_binary_stl(path: Path) -> dict[str, Any]:
    """Parse a binary .STL file and validate 84 + 50*N size invariant."""
    if not path.is_file():
        raise E2EContractError("MISSING_ARTIFACT", f"STL file not found: {path.name}")
    data = path.read_bytes()
    if len(data) < 84:
        raise E2EContractError(
            "VALIDATION_ERROR", f"STL {path.name} truncated ({len(data)} bytes < 84)"
        )
    header = data[:80]
    tri_count = struct.unpack("<I", data[80:84])[0]
    expected_size = 84 + 50 * tri_count
    size_match = len(data) == expected_size
    if not size_match:
        return {
            "path": path.name,
            "header": header,
            "starts_with_solid": header.startswith(b"solid "),
            "tri_count": tri_count,
            "file_size": len(data),
            "expected_size": expected_size,
            "size_match": False,
            "triangles": np.empty((0, 3, 3), dtype=np.float64),
            "finite": False,
        }
    records = np.frombuffer(data[84:], dtype=STL_TRI_DTYPE)
    verts = records["v"].astype(np.float64)
    finite = bool(np.all(np.isfinite(verts)))
    return {
        "path": path.name,
        "header": header,
        "starts_with_solid": header.startswith(b"solid "),
        "tri_count": int(tri_count),
        "file_size": len(data),
        "expected_size": expected_size,
        "size_match": True,
        "triangles": verts,
        "finite": finite,
    }


def analyze_stl_topology(
    path: Path,
    quant_decimals: int = 5,
    bed_limit_mm: float = 220.0,
) -> dict[str, Any]:
    """Verify watertightness, winding consistency, triangle areas, volume, and print envelope."""
    parsed = parse_binary_stl(path)
    tris = parsed["triangles"]
    tri_count = parsed["tri_count"]
    if not parsed["size_match"] or not parsed["finite"] or tri_count == 0:
        return {
            **{k: v for k, v in parsed.items() if k != "triangles"},
            "open_edges": -1,
            "non_manifold_edges": -1,
            "winding_mismatch_edges": -1,
            "degenerate_triangles": -1,
            "min_area_mm2": 0.0,
            "signed_volume_mm3": 0.0,
            "bbox_min": (0.0, 0.0, 0.0),
            "bbox_max": (0.0, 0.0, 0.0),
            "bbox_size": (0.0, 0.0, 0.0),
            "fits_220mm": False,
            "watertight_ok": False,
        }

    v0 = tris[:, 0, :]
    v1 = tris[:, 1, :]
    v2 = tris[:, 2, :]
    cross = np.cross(v1 - v0, v2 - v0)
    areas = 0.5 * np.linalg.norm(cross, axis=1)
    min_area = float(np.min(areas))
    degenerate_area = int(np.sum(areas <= 1e-8))

    signed_volume = float(np.sum(np.einsum("ij,ij->i", v0, np.cross(v1, v2))) / 6.0)

    bbox_min = tuple(float(x) for x in np.min(tris.reshape(-1, 3), axis=0))
    bbox_max = tuple(float(x) for x in np.max(tris.reshape(-1, 3), axis=0))
    bbox_size = tuple(bbox_max[i] - bbox_min[i] for i in range(3))
    fits_bed = all(dim <= bed_limit_mm + 1e-4 for dim in bbox_size)

    q_tris = np.round(tris, quant_decimals)
    vert_map: dict[tuple[float, float, float], int] = {}
    tri_indices: list[tuple[int, int, int]] = []
    degenerate_idx = 0

    for tri in q_tris:
        idxs: list[int] = []
        for p in tri:
            key = (float(p[0]), float(p[1]), float(p[2]))
            vid = vert_map.get(key)
            if vid is None:
                vid = len(vert_map)
                vert_map[key] = vid
            idxs.append(vid)
        a, b, c = idxs
        if a == b or b == c or c == a:
            degenerate_idx += 1
        tri_indices.append((a, b, c))

    undirected_counts: Counter[tuple[int, int]] = Counter()
    directed_counts: Counter[tuple[int, int]] = Counter()
    for a, b, c in tri_indices:
        for u, v in ((a, b), (b, c), (c, a)):
            directed_counts[(u, v)] += 1
            undir = (u, v) if u < v else (v, u)
            undirected_counts[undir] += 1

    open_edges = sum(1 for cnt in undirected_counts.values() if cnt == 1)
    over_shared = sum(1 for cnt in undirected_counts.values() if cnt > 2)
    winding_mismatch = sum(
        1 for (u, v), cnt in directed_counts.items() if cnt > 1 and undirected_counts[(u, v) if u < v else (v, u)] == 2
    )
    non_manifold_edges = over_shared + winding_mismatch
    degenerate_total = max(degenerate_area, degenerate_idx)

    watertight_ok = bool(
        parsed["size_match"]
        and parsed["finite"]
        and not parsed["starts_with_solid"]
        and tri_count > 0
        and open_edges == 0
        and non_manifold_edges == 0
        and degenerate_total == 0
        and signed_volume > 0.0
    )

    return {
        "path": parsed["path"],
        "header": parsed["header"],
        "starts_with_solid": parsed["starts_with_solid"],
        "tri_count": tri_count,
        "file_size": parsed["file_size"],
        "expected_size": parsed["expected_size"],
        "size_match": parsed["size_match"],
        "finite": parsed["finite"],
        "open_edges": open_edges,
        "non_manifold_edges": non_manifold_edges,
        "winding_mismatch_edges": winding_mismatch,
        "degenerate_triangles": degenerate_total,
        "min_area_mm2": min_area,
        "signed_volume_mm3": signed_volume,
        "bbox_min": bbox_min,
        "bbox_max": bbox_max,
        "bbox_size": bbox_size,
        "fits_220mm": fits_bed,
        "watertight_ok": watertight_ok,
    }


def write_synthetic_binary_stl(
    path: Path,
    triangles: np.ndarray,
    header_bytes: bytes = b"ZJC_SYNTHETIC_BINARY_STL",
) -> Path:
    """Write a binary .STL file from an (N, 3, 3) float array for self-check testing."""
    tris = np.asarray(triangles, dtype=np.float32)
    n = tris.shape[0]
    hdr = header_bytes[:80].ljust(80, b"\x00")
    records = np.zeros(n, dtype=STL_TRI_DTYPE)
    for i in range(n):
        v0, v1, v2 = tris[i].astype(np.float64)
        normal = np.cross(v1 - v0, v2 - v0)
        norm = np.linalg.norm(normal)
        if norm > 0:
            normal = normal / norm
        records[i]["normal"] = normal.astype(np.float32)
        records[i]["v"] = tris[i]
        records[i]["attr"] = 0
    path.write_bytes(hdr + struct.pack("<I", n) + records.tobytes())
    return path
