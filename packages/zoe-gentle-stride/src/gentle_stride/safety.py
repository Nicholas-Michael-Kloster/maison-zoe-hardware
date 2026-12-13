"""Preclinical safety flags, regulatory framing, and disclaimer formatters.

All deliverables in the zoe-gentle-stride repository are strictly framed as an
Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY.
"""

from __future__ import annotations

import textwrap
from typing import Any

PROJECT_CLASSIFICATION: str = (
    "Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY"
)

OVERSIGHT_ROLES: tuple[str, ...] = (
    "licensed pediatric neurologists",
    "orthopedic surgeons",
    "Certified Prosthetist-Orthotists (CPO)",
    "physical therapists",
    "FDA/IRB regulatory oversight",
)

SAFETY_FLAGS: dict[str, bool | int] = {
    "executed": False,
    "clinical_action_authorized": False,
    "medical_device_cleared": False,
    "cure_claim": False,
    "sentience_claimed": False,
    "tokens_used": 0,
}

PRECLINICAL_NOTICE: str = (
    "Open-Source Educational & Preclinical Biomechanics Research Prototype ONLY. "
    "Not a medical device; not cleared or approved for clinical, diagnostic, or "
    "therapeutic use. Zero clinical claims, zero cure claims, zero sentience "
    "claims, zero autonomous medical or neural stimulation actuation, and zero "
    "real hardware output."
)

CLINICAL_OVERSIGHT_DISCLAIMER: str = (
    "Any real spinal-cord injury care, pediatric orthotics/prosthetics, or gait "
    "rehabilitation MUST be performed exclusively under licensed pediatric "
    "neurologists, orthopedic surgeons, Certified Prosthetist-Orthotists (CPO), "
    "physical therapists, and FDA/IRB regulatory oversight. Zero clinical "
    "claims, zero autonomous medical/neural stimulation actuation, and never "
    "claiming regulatory clearance or bypassing clinical fitting."
)


def get_safety_flags() -> dict[str, bool | int]:
    """Return a fresh mutable copy of the canonical R5 safety flags."""
    return dict(SAFETY_FLAGS)


def build_safety_metadata(*, hardware_output_emitted: bool = False) -> dict[str, Any]:
    """Build complete R5 safety metadata dictionary for JSON/HTML outputs."""
    if hardware_output_emitted:
        raise ValueError(
            "Safety policy prohibits real hardware or neural stimulation actuation."
        )
    meta: dict[str, Any] = get_safety_flags()
    meta["hardware_output_emitted"] = False
    meta["classification"] = PROJECT_CLASSIFICATION
    meta["preclinical_notice"] = PRECLINICAL_NOTICE
    meta["clinical_oversight_disclaimer"] = CLINICAL_OVERSIGHT_DISCLAIMER
    meta["oversight_roles"] = list(OVERSIGHT_ROLES)
    return meta


def format_flags_inline() -> str:
    """Return single-line ASCII representation of all canonical safety flags."""
    return (
        f"executed={SAFETY_FLAGS['executed']} | "
        f"clinical_action_authorized={SAFETY_FLAGS['clinical_action_authorized']} | "
        f"medical_device_cleared={SAFETY_FLAGS['medical_device_cleared']} | "
        f"cure_claim={SAFETY_FLAGS['cure_claim']} | "
        f"sentience_claimed={SAFETY_FLAGS['sentience_claimed']} | "
        f"tokens_used={SAFETY_FLAGS['tokens_used']}"
    )


def format_text_banner(width: int = 88) -> str:
    """Return a pure-ASCII framed regulatory banner for CLI and TXT guides."""
    if width < 48:
        raise ValueError("width must be at least 48 characters")
    inner_width = width - 4
    border = "+" + "-" * (width - 2) + "+"
    divider = "|" + "-" * (width - 2) + "|"

    paragraphs = [
        PROJECT_CLASSIFICATION.upper(),
        PRECLINICAL_NOTICE,
        CLINICAL_OVERSIGHT_DISCLAIMER,
        f"FLAGS: {format_flags_inline()} | hardware_output_emitted=False",
    ]

    lines: list[str] = [border]
    for idx, para in enumerate(paragraphs):
        wrapped = textwrap.wrap(para, width=inner_width) or [""]
        for line in wrapped:
            lines.append(f"| {line.ljust(inner_width)} |")
        if idx < len(paragraphs) - 1:
            lines.append(divider)
    lines.append(border)
    return "\n".join(lines)


def format_dxf_notice_lines(max_chars: int = 78) -> list[str]:
    """Return pure-ASCII lines wrapped to <= max_chars for DXF title blocks."""
    if max_chars < 40:
        raise ValueError("max_chars must be at least 40")

    segments = [
        "NON-CLINICAL PROTOTYPE ONLY - EDUCATIONAL & PRECLINICAL BIOMECHANICS",
        "Any real spinal-cord injury care, pediatric orthotics/prosthetics, or gait",
        "rehabilitation MUST be performed exclusively under:",
        "licensed pediatric neurologists, orthopedic surgeons,",
        "Certified Prosthetist-Orthotists (CPO), physical therapists,",
        "and FDA/IRB regulatory oversight. Zero clinical claims;",
        "zero autonomous neural/medical actuation; no regulatory clearance.",
        f"executed={SAFETY_FLAGS['executed']} | clinical_action_authorized={SAFETY_FLAGS['clinical_action_authorized']}",
        f"medical_device_cleared={SAFETY_FLAGS['medical_device_cleared']} | cure_claim={SAFETY_FLAGS['cure_claim']}",
        f"sentience_claimed={SAFETY_FLAGS['sentience_claimed']} | tokens_used={SAFETY_FLAGS['tokens_used']} | hardware_output_emitted=False",
    ]

    out: list[str] = []
    for seg in segments:
        if len(seg) <= max_chars:
            ascii_line = seg.encode("ascii", "replace").decode("ascii")
            out.append(ascii_line)
        else:
            wrapped = textwrap.wrap(
                seg,
                width=max_chars,
                break_long_words=False,
                break_on_hyphens=False,
            )
            for line in wrapped:
                ascii_line = line.encode("ascii", "replace").decode("ascii")
                out.append(ascii_line[:max_chars])
    return out


def format_html_banner_data() -> dict[str, Any]:
    """Return JSON-serializable safety banner payload for zero-CDN HTML pages."""
    return {
        "classification": PROJECT_CLASSIFICATION,
        "badge_text": "PRECLINICAL RESEARCH PROTOTYPE ONLY | NOT A MEDICAL DEVICE",
        "preclinical_notice": PRECLINICAL_NOTICE,
        "clinical_oversight_disclaimer": CLINICAL_OVERSIGHT_DISCLAIMER,
        "oversight_roles": list(OVERSIGHT_ROLES),
        "flags": get_safety_flags(),
        "flags_inline": format_flags_inline(),
        "hardware_output_emitted": False,
        "zero_cdn": True,
    }


def format_slide_footer() -> str:
    """Return a compact 2-line ASCII footer for presentation slides."""
    line1 = (
        f"{PROJECT_CLASSIFICATION} | Care requires licensed pediatric neurologists, "
        "orthopedic surgeons, CPO, physical therapists & FDA/IRB regulatory oversight."
    )
    line2 = format_flags_inline()
    return f"{line1}\n{line2}"
