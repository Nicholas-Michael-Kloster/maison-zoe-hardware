"""zoe-gentle-stride: Open-Source Educational & Preclinical Pediatric Orthosis Suite.

Pure Python stdlib package providing R5 preclinical regulatory metadata,
pediatric anthropometry & structural load calculations, RK4 spinal-cord CPG
gait-bridge simulation, closed-manifold binary STL CAD kernel, parametric
orthosis subassemblies, and AutoCAD R12 DXF blueprint generation.
"""

from __future__ import annotations

from typing import Any

from .anthropometry import (
    GROWTH_STAGES,
    GrowthStageSpec,
    compute_structural_loads,
    get_stage,
    interpolate_stage,
)
from .safety import (
    CLINICAL_OVERSIGHT_DISCLAIMER,
    PRECLINICAL_NOTICE,
    PROJECT_CLASSIFICATION,
    SAFETY_FLAGS,
    build_safety_metadata,
    format_dxf_notice_lines,
    format_html_banner_data,
    format_slide_footer,
    format_text_banner,
    get_safety_flags,
)


def run_simulation(*args: Any, **kwargs: Any) -> dict[str, Any]:
    """Lazily delegate to gentle_stride.cpg_sim.run_simulation."""
    from .cpg_sim import run_simulation as _run_simulation

    return _run_simulation(*args, **kwargs)

__version__ = "1.0.0"

__all__ = [
    "__version__",
    "SAFETY_FLAGS",
    "PROJECT_CLASSIFICATION",
    "PRECLINICAL_NOTICE",
    "CLINICAL_OVERSIGHT_DISCLAIMER",
    "get_safety_flags",
    "build_safety_metadata",
    "format_text_banner",
    "format_dxf_notice_lines",
    "format_html_banner_data",
    "format_slide_footer",
    "GrowthStageSpec",
    "GROWTH_STAGES",
    "get_stage",
    "interpolate_stage",
    "compute_structural_loads",
    "run_simulation",
]
