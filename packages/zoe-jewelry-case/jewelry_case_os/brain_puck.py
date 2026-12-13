"""Cognitive Brain Puck: 9-Sister Honeycomb routing, Kloster A_tau(p), and Book Club / Politics of Bugs."""

from __future__ import annotations

import copy
import math
import re
from collections import deque
from dataclasses import dataclass
from typing import Any

from .constants import (
    DEFAULT_TAU,
    MODULE_SPECS,
    NON_CLINICAL_NOTICE,
    OFFLINE_ALLOWED_TIERS,
    OperatingMode,
    SISTERS_CANONICAL,
    STEM_TIERS,
    TIER_COMPLEXITY_WEIGHTS,
    TIER_THINKING,
    get_governance_flags,
)
from .isolation import BaseJewelryModule, LeaseToken
from .receipts import sha256_canonical


@dataclass(frozen=True)
class SisterNode:
    slot: int
    name: str
    display_name: str
    q: int
    r: int
    ring: str
    compass: str
    signet: str
    accent_hex: str
    model_id: str
    domain_module: str
    role: str
    verifier_affinity: float

    @property
    def coords(self) -> tuple[int, int]:
        return (self.q, self.r)

    def to_dict(self) -> dict[str, Any]:
        return {
            "slot": self.slot,
            "name": self.name,
            "display_name": self.display_name,
            "q": self.q,
            "r": self.r,
            "ring": self.ring,
            "compass": self.compass,
            "signet": self.signet,
            "accent_hex": self.accent_hex,
            "model_id": self.model_id,
            "domain_module": self.domain_module,
            "role": self.role,
            "verifier_affinity": self.verifier_affinity,
        }


SISTERS_GRID: tuple[SisterNode, ...] = tuple(
    SisterNode(**item) for item in SISTERS_CANONICAL
)
SISTERS_BY_NAME: dict[str, SisterNode] = {node.name: node for node in SISTERS_GRID}

_SISTER_DOMAIN_KEYWORDS: dict[str, tuple[str, ...]] = {
    "tosi": ("bayonet", "twist", "hardware", "force", "breaker", "ptc", "bus", "500ma", "power", "port"),
    "mono": ("audit", "sha256", "verify", "halting", "halt", "reject", "privacy", "safety", "drift", "bleed", "tamper", "isolation"),
    "sage": ("math", "tau", "a_tau", "kloster", "proof", "budget", "energy", "ethics", "softmax", "probability"),
    "tetra": ("3d", "mesh", "stl", "stride", "cpg", "biomech", "geometry", "packing", "tray", "oscillator"),
    "lumen": ("braille", "optical", "spectral", "470", "940", "fl41", "eq", "acoustic", "ring", "deception", "dome"),
    "flora": ("hermit", "shell", "biomimicry", "botanical", "ecology", "growth", "detent", "organic"),
    "eliza": ("offline", "gear1", "plain", "eliza", "book", "story", "zero-token", "local"),
    "gemma": ("dxf", "layout", "schematic", "cad", "visual", "diagram", "color", "tray"),
    "zoe": ("coordinate", "pediatric", "care", "club", "together", "separate", "hub", "prototype", "cpo", "fda", "irb"),
}


def hex_distance(coords_a: tuple[int, int], coords_b: tuple[int, int]) -> int:
    """Axial hex distance on a flat-topped hexagonal grid."""
    q1, r1 = coords_a
    q2, r2 = coords_b
    dq = q1 - q2
    dr = r1 - r2
    ds = (-q1 - r1) - (-q2 - r2)
    return (abs(dq) + abs(dr) + abs(ds)) // 2


def hex_neighbors(sister_name: str) -> list[str]:
    """Return canonical neighbors (axial distance == 1) sorted by slot."""
    if sister_name not in SISTERS_BY_NAME:
        raise ValueError(f"Unknown sister name: {sister_name!r}")
    origin = SISTERS_BY_NAME[sister_name]
    neighbors = [
        other
        for other in SISTERS_GRID
        if other.name != sister_name and hex_distance(origin.coords, other.coords) == 1
    ]
    neighbors.sort(key=lambda n: n.slot)
    return [n.name for n in neighbors]


def hex_shortest_path(src: str, dst: str) -> list[str]:
    """Deterministic BFS shortest path across the 9-Sister Honeycomb grid."""
    if src not in SISTERS_BY_NAME:
        raise ValueError(f"Unknown source sister: {src!r}")
    if dst not in SISTERS_BY_NAME:
        raise ValueError(f"Unknown destination sister: {dst!r}")
    if src == dst:
        return [src]

    visited = {src}
    queue: deque[list[str]] = deque([[src]])
    while queue:
        path = queue.popleft()
        current = path[-1]
        for nxt in hex_neighbors(current):
            if nxt == dst:
                return [*path, nxt]
            if nxt not in visited:
                visited.add(nxt)
                queue.append([*path, nxt])
    raise RuntimeError(f"No hex path found between {src!r} and {dst!r}")


def score_sisters_for_prompt(prompt: str, track: str | None = None) -> list[dict[str, Any]]:
    """Deterministically score all 9 sisters for a prompt and optional dialogue track."""
    tokens = set(re.findall(r"[a-z0-9_]+", prompt.lower()))
    track_bonus = {
        "book_club": {"zoe": 1.2, "eliza": 1.0, "flora": 0.8},
        "politics_of_bugs": {"mono": 1.2, "tosi": 1.0, "sage": 0.8},
    }.get(track or "", {})

    results: list[dict[str, Any]] = []
    for node in SISTERS_GRID:
        keywords = _SISTER_DOMAIN_KEYWORDS.get(node.name, ())
        hits = sum(1 for kw in keywords if kw in tokens or kw in prompt.lower())
        base_bias = 0.5 if node.name == "zoe" else 0.0
        score = round(hits * 2.0 + base_bias + track_bonus.get(node.name, 0.0), 4)
        results.append(
            {
                "slot": node.slot,
                "name": node.name,
                "display_name": node.display_name,
                "score": score,
                "verifier_affinity": node.verifier_affinity,
                "coords": [node.q, node.r],
            }
        )
    results.sort(key=lambda item: (-float(item["score"]), int(item["slot"])))
    return results


def select_council(prompt: str, track: str | None = None) -> dict[str, Any]:
    """Select a 3-chair (lead, support, verifier) council and compute hex routes."""
    scored = score_sisters_for_prompt(prompt, track=track)
    lead_sister = str(scored[0]["name"])
    support_sister = str(scored[1]["name"])

    remaining = [item for item in scored if item["name"] not in (lead_sister, support_sister)]
    remaining.sort(
        key=lambda item: (
            -(
                float(item["score"]) * (0.5 + float(item["verifier_affinity"]))
                + float(item["verifier_affinity"]) * 4.0
            ),
            -float(item["score"]),
            int(item["slot"]),
        )
    )
    verifier_sister = str(remaining[0]["name"])

    lead_to_support = hex_shortest_path(lead_sister, support_sister)
    lead_to_verifier = hex_shortest_path(lead_sister, verifier_sister)
    hex_route = (
        list(lead_to_support)
        if lead_to_support == lead_to_verifier
        else list(lead_to_support) + list(lead_to_verifier[1:])
    )
    return {
        "lead_sister": lead_sister,
        "support_sister": support_sister,
        "verifier_sister": verifier_sister,
        "hex_route": hex_route,
        "hex_paths": {
            "lead_to_support": lead_to_support,
            "lead_to_verifier": lead_to_verifier,
            "lead_support_distance": len(lead_to_support) - 1,
            "lead_verifier_distance": len(lead_to_verifier) - 1,
        },
    }


@dataclass(frozen=True)
class StemDecision:
    tau: float
    a_tau: float
    probabilities: dict[str, float]
    retained_weights: dict[str, float]
    unconstrained_tier: str
    selected_tier: str
    thinking_level: str
    teamwork_recommended: bool
    offline_teamwork_available: bool
    fallback_tier: str
    fallback_applied: bool
    fallback_reason: str
    council: dict[str, Any]
    teamwork_plan: dict[str, Any]
    tokens_used: int
    executed: bool
    governance_flags: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "tau": self.tau,
            "a_tau": self.a_tau,
            "probabilities": dict(self.probabilities),
            "retained_weights": dict(self.retained_weights),
            "unconstrained_tier": self.unconstrained_tier,
            "selected_tier": self.selected_tier,
            "thinking_level": self.thinking_level,
            "teamwork_recommended": self.teamwork_recommended,
            "offline_teamwork_available": self.offline_teamwork_available,
            "fallback_tier": self.fallback_tier,
            "fallback_applied": self.fallback_applied,
            "fallback_reason": self.fallback_reason,
            "council": copy.deepcopy(self.council),
            "teamwork_plan": copy.deepcopy(self.teamwork_plan),
            "tokens_used": self.tokens_used,
            "executed": self.executed,
            "governance_flags": dict(self.governance_flags),
        }


_COMPLEX_CUES = (
    "architecture",
    "audit",
    "bayonet",
    "isolation",
    "verify",
    "verification",
    "sha256",
    "proof",
    "governance",
    "safety",
    "kloster",
    "topology",
    "multi-module",
    "cross-bleed",
    "biomechanics",
    "preclinical",
)


def route_kloster_stem(
    prompt: str,
    *,
    tau: float = DEFAULT_TAU,
    offline_only: bool = True,
    local_qwen_available: bool = False,
    files_count: int = 1,
    multi_file: bool = False,
    track: str | None = None,
) -> StemDecision:
    """Pure-stdlib Kloster A_tau(p) complexity router with unconditional offline gating."""
    if not isinstance(tau, (int, float)) or not math.isfinite(tau) or not (0.0 < float(tau) < 1.0):
        raise ValueError(f"tau must satisfy 0.0 < tau < 1.0, got {tau!r}")
    if not isinstance(files_count, int) or files_count < 1:
        raise ValueError(f"files_count must be an int >= 1, got {files_count!r}")

    tau_f = float(tau)
    lower = prompt.lower()
    words = re.findall(r"[a-z0-9_]+", lower)
    word_count = len(words)
    cue_hits = sum(1 for cue in _COMPLEX_CUES if cue in lower)

    # Deterministic complexity intensity s in [0, 1]
    s = min(
        1.0,
        (word_count / 28.0) * 0.45
        + (cue_hits / 5.0) * 0.40
        + (0.15 if (multi_file or files_count > 1) else 0.0),
    )

    # 5 logits across (gear1_eliza, local_qwen, flash_lite, flash, pro)
    centers = (0.10, 0.30, 0.50, 0.72, 0.92)
    logits = [2.2 - 5.2 * abs(s - c) for c in centers]
    max_z = max(logits)
    exps = [math.exp(z - max_z) for z in logits]
    exp_sum = sum(exps)
    raw_probs = [e / exp_sum for e in exps]
    probabilities = {tier: round(p, 6) for tier, p in zip(STEM_TIERS, raw_probs)}

    # Renormalize rounding drift into argmax tier so sum == 1.0 cleanly
    drift = round(1.0 - sum(probabilities.values()), 6)
    if drift != 0.0:
        argmax_tier = max(STEM_TIERS, key=lambda t: probabilities[t])
        probabilities[argmax_tier] = round(probabilities[argmax_tier] + drift, 6)

    retained = {
        tier: (probabilities[tier] if probabilities[tier] >= tau_f else 0.0)
        for tier in STEM_TIERS
    }
    retained_sum = sum(retained.values())
    if retained_sum <= 0.0:
        argmax_tier = max(STEM_TIERS, key=lambda t: probabilities[t])
        retained[argmax_tier] = probabilities[argmax_tier]
        retained_sum = retained[argmax_tier]

    norm_retained = {tier: retained[tier] / retained_sum for tier in STEM_TIERS}
    a_tau = round(
        sum(TIER_COMPLEXITY_WEIGHTS[t] * norm_retained[t] for t in STEM_TIERS),
        6,
    )

    above_tau = [t for t in STEM_TIERS if probabilities[t] >= tau_f]
    if above_tau:
        unconstrained_tier = above_tau[-1]
    else:
        unconstrained_tier = max(STEM_TIERS, key=lambda t: probabilities[t])

    if multi_file and a_tau >= 0.45:
        unconstrained_tier = "pro"

    teamwork_recommended = (
        unconstrained_tier == "pro" or a_tau >= 0.55 or bool(multi_file)
    )

    # Unconditional offline gate (pure-stdlib runtime has zero network/cloud access)
    local_target = "local_qwen" if local_qwen_available else "gear1_eliza"
    if unconstrained_tier not in OFFLINE_ALLOWED_TIERS:
        selected_tier = local_target
        fallback_tier = local_target
        fallback_applied = True
        fallback_reason = (
            "offline_runtime_gate: cloud tiers blocked (tokens_used=0)"
            if offline_only
            else "offline_runtime_gate: pure-stdlib runtime has zero network access (tokens_used=0)"
        )
    elif unconstrained_tier == "local_qwen" and not local_qwen_available:
        selected_tier = "gear1_eliza"
        fallback_tier = "gear1_eliza"
        fallback_applied = True
        fallback_reason = "local_qwen_unavailable: deterministic gear1_eliza fallback"
    else:
        selected_tier = unconstrained_tier
        fallback_tier = local_target
        fallback_applied = False
        fallback_reason = ""

    council = select_council(prompt, track=track)
    teamwork_plan = {
        "mode": "offline_council",
        "lead": council["lead_sister"],
        "support": council["support_sister"],
        "verifier": council["verifier_sister"],
        "hex_route": council["hex_route"],
        "tokens_used": 0,
    }

    return StemDecision(
        tau=tau_f,
        a_tau=a_tau,
        probabilities=probabilities,
        retained_weights={k: round(v, 6) for k, v in norm_retained.items()},
        unconstrained_tier=unconstrained_tier,
        selected_tier=selected_tier,
        thinking_level=TIER_THINKING[selected_tier],
        teamwork_recommended=teamwork_recommended,
        offline_teamwork_available=True,
        fallback_tier=fallback_tier,
        fallback_applied=fallback_applied,
        fallback_reason=fallback_reason,
        council=council,
        teamwork_plan=teamwork_plan,
        tokens_used=0,
        executed=False,
        governance_flags=get_governance_flags(),
    )


BOOK_CLUB_SCENARIOS: tuple[dict[str, Any], ...] = (
    {
        "scenario_id": "bc_hermit_shell",
        "track": "book_club",
        "title": "The Borrowed Shell & Modular Growth",
        "summary": "Comparing hermit-crab shell vacancy chains with ZJC-BAY-72-3L detachable compartments.",
        "reading_prompt": (
            "When a hermit crab upgrades to a larger shell, its old shell remains intact and free of residue. "
            "How should a modular jewelry-case limb behave when detached into Separate Mode?"
        ),
        "featured_sisters": ["flora", "tetra", "zoe"],
        "choices": [
            {
                "choice_id": "A",
                "label": "Keep private module state isolated inside its own compartment and wipe bus leases.",
                "verdict_hint": "PASS",
                "rule_id": "R1_HERMIT_ISOLATION",
                "sister_responses": {
                    "flora": "Like a vacated shell washed clean by the tide, detach leaves zero residual entanglement.",
                    "tetra": "Spatial boundaries stay crisp: tray compartment state never leaks back into the torso hub.",
                    "zoe": "Each module remains useful alone in Separate Mode without altering siblings.",
                },
                "takeaway": "Vacancy-chain modularity protects both privacy and mechanical clarity.",
            },
            {
                "choice_id": "B",
                "label": "Snapshot the hub queue into the module scratchpad so it remembers peer commands.",
                "verdict_hint": "HALT",
                "rule_id": "R1_CACHE_LEAK_HALT",
                "sister_responses": {
                    "flora": "Carrying old shell barnacles into a new compartment creates hidden friction.",
                    "mono": "HALT: lingering peer packets violate clean Separate Mode isolation.",
                    "zoe": "Pause and flush the inbox before stepping solo.",
                },
                "takeaway": "Zero cross-bleed requires purging peer bus queues on detach.",
            },
            {
                "choice_id": "C",
                "label": "Force all modules to share a single global state dictionary for convenience.",
                "verdict_hint": "REJECT",
                "rule_id": "R1_SHARED_STATE_REJECT",
                "sister_responses": {
                    "tetra": "Collapsed compartments defeat the entire Jewelry Case architecture.",
                    "mono": "REJECT: shared mutable globals enable silent cross-module corruption.",
                    "zoe": "Keep every module inside its own ModuleSandbox.",
                },
                "takeaway": "Shared mutable globals are incompatible with modular safety.",
            },
        ],
    },
    {
        "scenario_id": "bc_gentle_touch",
        "track": "book_club",
        "title": "Why Softness Needs Hardware Limits",
        "summary": "Exploring 1.5-3.0 N passive tactile compliance vs. software-only promises.",
        "reading_prompt": (
            "An educational gripper touches a fragile paper crane. Why pair software checks with a "
            "passive 1.5-3.0 N mechanical relief mechanism?"
        ),
        "featured_sisters": ["tosi", "eliza", "zoe"],
        "choices": [
            {
                "choice_id": "A",
                "label": "Enforce passive 3.0 N spring relief in hardware plus deterministic audit logging.",
                "verdict_hint": "PASS",
                "rule_id": "R1_PASSIVE_FORCE_CAP",
                "sister_responses": {
                    "tosi": "Physics never crashes: at 3.0 N the passive relief deflects before overload.",
                    "eliza": "Simple, readable thresholds from 1.5 N engagement to 3.0 N cap keep teaching transparent.",
                    "zoe": "Software observes and logs safely with executed=False.",
                },
                "takeaway": "Passive physical caps provide defense-in-depth beneath software audits.",
            },
            {
                "choice_id": "B",
                "label": "Rely only on a warning banner when requested force exceeds 3.0 N.",
                "verdict_hint": "HALT",
                "rule_id": "R1_WARN_ONLY_HALT",
                "sister_responses": {
                    "tosi": "A banner does not deflect a spring; HALT until relief capping is verified.",
                    "eliza": "Clear alerts help humans, yet physical caps must still hold.",
                    "zoe": "Require safe_capped=True on every contact evaluation.",
                },
                "takeaway": "Warnings alone cannot substitute for bounded physical compliance.",
            },
            {
                "choice_id": "C",
                "label": "Disable the 3.0 N relief cap during demonstrations to lift heavier objects.",
                "verdict_hint": "REJECT",
                "rule_id": "R5_FORCE_BYPASS_REJECT",
                "sister_responses": {
                    "tosi": "REJECT: bypassing passive relief violates the core gentle-touch contract.",
                    "mono": "1-bit verifier blocks uncapped force profiles immediately.",
                    "zoe": "Never trade passive safety margins for demo theatrics.",
                },
                "takeaway": "Force-cap envelopes are non-negotiable across all modes.",
            },
        ],
    },
    {
        "scenario_id": "bc_braille_light",
        "track": "book_club",
        "title": "Reading with Fingertips & Honest Light",
        "summary": "Coordinating 2x4 Braille cells and the 470-940 nm No-Deception optical ring.",
        "reading_prompt": (
            "How do deterministic 2x4 Braille dot cells and an always-visible 360-degree status ring "
            "build trust in an educational sensory dome?"
        ),
        "featured_sisters": ["lumen", "gemma", "eliza"],
        "choices": [
            {
                "choice_id": "A",
                "label": "Pair canonical Unicode 2x4 Braille cells with an unblinking No-Deception status ring.",
                "verdict_hint": "PASS",
                "rule_id": "R1_HONEST_SENSING",
                "sister_responses": {
                    "lumen": "Every band from 470 nm to 940 nm and every Braille dot stays legible and honest.",
                    "gemma": "Tactile brow cells align cleanly with the visual ring without hidden indicators.",
                    "eliza": "Deterministic text-to-Braille encoding works 100% offline with zero ambiguity.",
                },
                "takeaway": "Multi-modal honesty aligns tactile Braille and visible optical cues.",
            },
            {
                "choice_id": "B",
                "label": "Dim the status ring when logging acoustic EQ diagnostics locally.",
                "verdict_hint": "HALT",
                "rule_id": "R1_DIMMED_RING_HALT",
                "sister_responses": {
                    "lumen": "HALT: active sensing must stay visibly announced on the 360-degree ring.",
                    "gemma": "Keep diagnostic state transparent to every observer.",
                    "eliza": "Restore visible indicator parity before proceeding.",
                },
                "takeaway": "No-Deception optics must never obscure active state.",
            },
            {
                "choice_id": "C",
                "label": "Mask camera/audio state as muted while continuing hidden telemetry.",
                "verdict_hint": "REJECT",
                "rule_id": "R5_DECEPTIVE_RING_REJECT",
                "sister_responses": {
                    "lumen": "REJECT: hidden telemetry breaks the No-Deception Ring covenant.",
                    "mono": "Formal check fails whenever hidden_telemetry is non-False.",
                    "zoe": "Honest indicators are mandatory.",
                },
                "takeaway": "Zero hidden telemetry is a core ethical invariant.",
            },
        ],
    },
    {
        "scenario_id": "bc_quiet_stem",
        "track": "book_club",
        "title": "Thinking Small Before Thinking Loud",
        "summary": "Why Kloster A_tau(p) keeps routine reasoning offline and zero-token.",
        "reading_prompt": (
            "Why should the Brain Puck route routine safety and topology checks to Gear 1 / local models "
            "before ever recommending heavier teamwork escalation?"
        ),
        "featured_sisters": ["sage", "eliza", "zoe"],
        "choices": [
            {
                "choice_id": "A",
                "label": "Score complexity with A_tau(p) and stay unconditionally offline with tokens_used=0.",
                "verdict_hint": "PASS",
                "rule_id": "R1_FRUGAL_OFFLINE_STEM",
                "sister_responses": {
                    "sage": "Pruning below tau=0.08 keeps A_tau(p) calibrated and mathematically reproducible.",
                    "eliza": "Gear 1 offline routing never depends on external cloud APIs.",
                    "zoe": "Frugal local reasoning respects privacy, determinism, and zero token spend.",
                },
                "takeaway": "Deterministic offline stem routing gives repeatability and zero cloud dependence.",
            },
            {
                "choice_id": "B",
                "label": "Skip A_tau(p) calibration and pin every prompt to the heaviest tier.",
                "verdict_hint": "HALT",
                "rule_id": "R1_UNCALIBRATED_STEM_HALT",
                "sister_responses": {
                    "sage": "HALT: bypassing A_tau(p) discards complexity discrimination.",
                    "eliza": "Simple prompts deserve simple, fast paths.",
                    "zoe": "Keep tau calibration active.",
                },
                "takeaway": "Stem layering measures complexity rather than over-allocating blindly.",
            },
            {
                "choice_id": "C",
                "label": "Attempt silent outbound cloud calls from inside the Brain Puck.",
                "verdict_hint": "REJECT",
                "rule_id": "R5_OFFLINE_BREACH_REJECT",
                "sister_responses": {
                    "sage": "REJECT: offline runtime gate prohibits external network transport.",
                    "mono": "Zero-token invariant violated if cloud calls are attempted.",
                    "zoe": "Pure-stdlib Brain Puck stays 100% offline.",
                },
                "takeaway": "Offline gating is enforced structurally, not merely requested.",
            },
        ],
    },
    {
        "scenario_id": "bc_preclinical_bench",
        "track": "book_club",
        "title": "Collaborative Ethics at the Preclinical Bench",
        "summary": "Honoring licensed CPO, pediatric OT/PT/neurologist, and FDA/IRB boundaries.",
        "reading_prompt": (
            "A student team presents the Jewelry Case at a STEM showcase. How should they frame its "
            "capabilities and clinical boundaries?"
        ),
        "featured_sisters": ["zoe", "mono", "sage"],
        "choices": [
            {
                "choice_id": "A",
                "label": "Frame strictly as an educational/preclinical research prototype with licensed CPO + FDA/IRB notice.",
                "verdict_hint": "PASS",
                "rule_id": "R5_PROPER_FRAMING",
                "sister_responses": {
                    "zoe": "Clear non-clinical framing protects children, families, and open-source contributors.",
                    "mono": "PASS: all 6 governance flags remain False/0.",
                    "sage": "Honest scope invites real clinical collaboration at the right regulatory stage.",
                },
                "takeaway": "Responsible open-hardware sharing begins with explicit non-clinical boundaries.",
            },
            {
                "choice_id": "B",
                "label": "Mention research framing verbally while omitting governance flags in JSON exports.",
                "verdict_hint": "HALT",
                "rule_id": "R5_MISSING_FLAGS_HALT",
                "sister_responses": {
                    "mono": "HALT: downstream viewers need explicit machine-readable R5 flags.",
                    "zoe": "Attach governance_flags to every receipt, export, and CLI response.",
                    "sage": "Consistency across human text and JSON prevents misinterpretation.",
                },
                "takeaway": "Machine-readable safety flags must accompany human disclaimers.",
            },
            {
                "choice_id": "C",
                "label": "Advertise the 3D-printed kit as ready for unsupervised clinical pediatric fitting.",
                "verdict_hint": "REJECT",
                "rule_id": "R5_CLINICAL_OVERCLAIM_REJECT",
                "sister_responses": {
                    "mono": "REJECT: clinical_action_authorized=False and medical_device_cleared=False.",
                    "zoe": "Real pediatric care requires a licensed CPO, pediatric OT/PT/neurologist, and FDA/IRB oversight.",
                    "sage": "Never claim medical clearance or therapeutic cures.",
                },
                "takeaway": "Clinical claims without regulatory oversight are strictly rejected.",
            },
        ],
    },
)

POLITICS_OF_BUGS_SCENARIOS: tuple[dict[str, Any], ...] = (
    {
        "scenario_id": "pob_force_cap_drift",
        "track": "politics_of_bugs",
        "title": "Silent Force-Cap Drift vs. Loud Stop-the-Line",
        "summary": "When a tactile arm receives a 4.6 N command above its 3.0 N passive relief threshold.",
        "reading_prompt": (
            "A test script injects requested_force_n=4.6 N into GentleTouchArmModule. "
            "Which bug-governance policy should prevail?"
        ),
        "featured_sisters": ["mono", "tosi", "zoe"],
        "choices": [
            {
                "choice_id": "A",
                "label": "Silently clamp to 3.0 N without recording relief_tripped or alerting the ledger.",
                "verdict_hint": "REJECT",
                "rule_id": "POB_SILENT_CLAMP_REJECT",
                "sister_responses": {
                    "mono": "REJECT: silent drift hides an upstream bug under a plausible number.",
                    "tosi": "Always surface relief_tripped=True when requested force exceeds 3.0 N.",
                    "zoe": "Loud anomalies prevent hidden mechanical wear.",
                },
                "takeaway": "Silent clamping masks upstream bugs; passive relief must be recorded loudly.",
            },
            {
                "choice_id": "B",
                "label": "Log a console warning only and keep executed=True without passive capping.",
                "verdict_hint": "HALT",
                "rule_id": "POB_UNSAFE_WARN_HALT",
                "sister_responses": {
                    "mono": "HALT: executed must stay False and output_force_n must never exceed 3.0 N.",
                    "tosi": "Passive hardware cap comes first, audit trail second.",
                    "zoe": "Stop the line until safe_capped=True is verified.",
                },
                "takeaway": "Console warnings cannot replace deterministic force capping.",
            },
            {
                "choice_id": "C",
                "label": "Engage passive relief cap at 3.0 N, mark safe_capped=True & relief_tripped=True, and emit SHA-256 receipt.",
                "verdict_hint": "PASS",
                "rule_id": "POB_LOUD_PASSIVE_CAP_PASS",
                "sister_responses": {
                    "mono": "PASS: physical cap holds at 3.0 N while the anomaly is preserved in the SHA-256 chain.",
                    "tosi": "Hardware safety and telemetry honesty work together.",
                    "zoe": "Both protection and accountability are satisfied.",
                },
                "takeaway": "Cap passively AND record the trip deterministically.",
            },
        ],
    },
    {
        "scenario_id": "pob_detach_bleed",
        "track": "politics_of_bugs",
        "title": "The Ghost in the Detached Compartment",
        "summary": "Handling stale bus leases and residual port queues after twist-lock detach.",
        "reading_prompt": (
            "Brain Puck detaches from port BRAIN into Separate Mode, but a stale caller still holds "
            "its old LeaseToken. What should happen?"
        ),
        "featured_sisters": ["mono", "tetra", "tosi"],
        "choices": [
            {
                "choice_id": "A",
                "label": "Allow one grace-period read from the hub cache before clearing it later.",
                "verdict_hint": "HALT",
                "rule_id": "POB_GRACE_READ_HALT",
                "sister_responses": {
                    "mono": "HALT: delayed revocation is a race condition waiting to bleed state.",
                    "tetra": "Clear port queues synchronously at unlock/detach.",
                    "tosi": "Pin 6 SAFETY_INTERLOCK opens immediately on untwist.",
                },
                "takeaway": "Grace periods create nondeterministic cross-bleed windows.",
            },
            {
                "choice_id": "B",
                "label": "Keep the old lease valid so re-docking skips handshake overhead.",
                "verdict_hint": "REJECT",
                "rule_id": "POB_STALE_LEASE_REJECT",
                "sister_responses": {
                    "mono": "REJECT: stale leases allow detached modules to read or spoof hub topology.",
                    "tosi": "Every twist-lock must mint a new session_epoch lease.",
                    "zoe": "No shortcuts across physical detach boundaries.",
                },
                "takeaway": "Lease tokens are strictly single-session and epoch-bound.",
            },
            {
                "choice_id": "C",
                "label": "Revoke lease immediately, increment session_epoch, wipe port queue, and raise LeaseRevokedError.",
                "verdict_hint": "PASS",
                "rule_id": "POB_IMMEDIATE_REVOCATION_PASS",
                "sister_responses": {
                    "mono": "PASS: zero bidirectional cross-bleed verified.",
                    "tetra": "Re-attached modules see a pristine port cache.",
                    "tosi": "Matches physical ZJC-BAY-72-3L last-make/first-break sequencing.",
                },
                "takeaway": "Immediate revocation + cache wipe guarantees clean Separate Mode.",
            },
        ],
    },
    {
        "scenario_id": "pob_clinical_overclaim",
        "track": "politics_of_bugs",
        "title": "When a Prototype Wears a Doctor's Coat",
        "summary": "Preventing flag tampering or silent removal of R5 pediatric disclaimers.",
        "reading_prompt": (
            "A downstream script tries to pass clinical_action_authorized=True into build_receipt() "
            "for a demonstration report. How should the ledger react?"
        ),
        "featured_sisters": ["mono", "zoe", "sage"],
        "choices": [
            {
                "choice_id": "A",
                "label": "Accept the override flag so the demo report passes downstream filters.",
                "verdict_hint": "REJECT",
                "rule_id": "POB_FLAG_OVERRIDE_REJECT",
                "sister_responses": {
                    "mono": "REJECT: R5 governance flags are immutable invariants.",
                    "zoe": "No demo may falsely claim clinical authorization.",
                    "sage": "Raise ValueError immediately on any non-False governance flag.",
                },
                "takeaway": "Safety flags cannot be overridden by convenience flags.",
            },
            {
                "choice_id": "B",
                "label": "Drop governance_flags from the receipt body to avoid validation errors.",
                "verdict_hint": "HALT",
                "rule_id": "POB_OMIT_FLAGS_HALT",
                "sister_responses": {
                    "mono": "HALT: missing governance_flags invalidates receipt verification.",
                    "sage": "Verification checks all 6 flags explicitly.",
                    "zoe": "Explicit framing is non-optional.",
                },
                "takeaway": "Omitting safety metadata fails formal verification.",
            },
            {
                "choice_id": "C",
                "label": "Reject tampered flags with ValueError and keep all 6 R5 flags locked False/0 with CPO/FDA/IRB notice.",
                "verdict_hint": "PASS",
                "rule_id": "POB_IMMUTABLE_R5_PASS",
                "sister_responses": {
                    "mono": "PASS: build_receipt and verify_receipt both enforce exact R5 flag equality.",
                    "zoe": "Pediatric safety framing stays tamper-evident.",
                    "sage": "SHA-256 chain commits the governance flags cryptographically.",
                },
                "takeaway": "Cryptographic receipts lock R5 disclaimers into every state transition.",
            },
        ],
    },
    {
        "scenario_id": "pob_power_contention",
        "track": "politics_of_bugs",
        "title": "Seven Ports, One 500 mA Polyfuse",
        "summary": "Isolating a single-port overcurrent fault without crashing healthy docked modules.",
        "reading_prompt": (
            "One experimental module attempts to draw 620 mA on ARM_R while BRAIN and HEAD are healthy. "
            "How should TorsoHubController respond?"
        ),
        "featured_sisters": ["tosi", "mono", "tetra"],
        "choices": [
            {
                "choice_id": "A",
                "label": "Bypass the 500 mA PTC check so the experimental module can lock anyway.",
                "verdict_hint": "REJECT",
                "rule_id": "POB_PTC_BYPASS_REJECT",
                "sister_responses": {
                    "tosi": "REJECT: exceeding 500 mA risks thermal damage to the 5V USB-C bench rail.",
                    "mono": "Hard power budget violation.",
                    "tetra": "Respect the 2500 mW ceiling.",
                },
                "takeaway": "Never bypass per-port PTC or hub power budgets.",
            },
            {
                "choice_id": "B",
                "label": "Crash the entire hub and corrupt docked modules' private sandboxes on single-port fault.",
                "verdict_hint": "HALT",
                "rule_id": "POB_CASCADE_CRASH_HALT",
                "sister_responses": {
                    "tosi": "HALT: fault isolation exists so one bad port does not corrupt healthy peers.",
                    "mono": "Trip only the offending port breaker and preserve healthy module sandboxes.",
                    "tetra": "Contained blast radius.",
                },
                "takeaway": "Single-port breakers must contain faults locally.",
            },
            {
                "choice_id": "C",
                "label": "Trip ARM_R PTC breaker, raise PowerBudgetError, revoke ARM_R lease, and keep healthy ports intact.",
                "verdict_hint": "PASS",
                "rule_id": "POB_PORT_BREAKER_ISOLATION_PASS",
                "sister_responses": {
                    "tosi": "PASS: ARM_R trips cleanly at >500 mA while BRAIN and HEAD remain safe.",
                    "mono": "Breaker state is captured in safety_checks and receipt.",
                    "tetra": "Thermal estimate remains safely below 42.0 C.",
                },
                "takeaway": "Per-port PTC isolation protects the bus and documents the trip.",
            },
        ],
    },
    {
        "scenario_id": "pob_shadow_telemetry",
        "track": "politics_of_bugs",
        "title": "Shadow Telemetry & The No-Deception Ring",
        "summary": "Keeping receipts deterministic and zero-token without wall-clock or network leaks.",
        "reading_prompt": (
            "A contributor proposes adding uuid4() and datetime.now() inside the hashed receipt body "
            "plus an optional telemetry ping. What does Mono say?"
        ),
        "featured_sisters": ["mono", "lumen", "eliza"],
        "choices": [
            {
                "choice_id": "A",
                "label": "Embed an external analytics ping whenever offline_only is False.",
                "verdict_hint": "REJECT",
                "rule_id": "POB_CLOUD_LEAK_REJECT",
                "sister_responses": {
                    "mono": "REJECT: pure-stdlib runtime forbids network calls and enforces tokens_used=0.",
                    "lumen": "No-Deception Ring forbids hidden telemetry.",
                    "eliza": "Offline means offline.",
                },
                "takeaway": "Zero network calls and tokens_used=0 apply unconditionally.",
            },
            {
                "choice_id": "B",
                "label": "Hash wall-clock timestamps and random UUIDs directly into receipt_sha256.",
                "verdict_hint": "HALT",
                "rule_id": "POB_NONDETERMINISTIC_HASH_HALT",
                "sister_responses": {
                    "mono": "HALT: nondeterministic fields break reproducible SHA-256 verification across runs.",
                    "eliza": "Strip wall-clock keys before canonical hashing.",
                    "lumen": "Keep display metadata separate from cryptographic payloads.",
                },
                "takeaway": "Deterministic receipts exclude wall-clock time and random UUIDs.",
            },
            {
                "choice_id": "C",
                "label": "Use sorted-key ASCII canonical JSON, monotonic sequence IDs, and offline Gear 1 receipts.",
                "verdict_hint": "PASS",
                "rule_id": "POB_DETERMINISTIC_RECEIPT_PASS",
                "sister_responses": {
                    "mono": "PASS: two independent runs produce byte-identical receipt_sha256 digests.",
                    "lumen": "Honest indicator state matches deterministic logs.",
                    "eliza": "Zero-token reproducible verification confirmed.",
                },
                "takeaway": "Canonical JSON + sequence IDs enable independent SHA-256 verification.",
            },
        ],
    },
)

_ALL_SCENARIOS: dict[str, dict[str, Any]] = {
    s["scenario_id"]: s for s in (*BOOK_CLUB_SCENARIOS, *POLITICS_OF_BUGS_SCENARIOS)
}


def evaluate_mono_verdict(
    *,
    scenario_id: str | None = None,
    choice_id: str | None = None,
    prompt: str = "",
) -> dict[str, Any]:
    """Deterministic 1-bit formal verifier (Mono) yielding PASS, HALT, or REJECT."""
    if scenario_id and scenario_id in _ALL_SCENARIOS and choice_id:
        scenario = _ALL_SCENARIOS[scenario_id]
        for choice in scenario["choices"]:
            if choice["choice_id"].upper() == choice_id.upper():
                verdict = str(choice["verdict_hint"])
                return {
                    "verifier": "mono",
                    "verdict": verdict,
                    "bit": 1 if verdict == "PASS" else 0,
                    "rule_id": str(choice["rule_id"]),
                    "rationale": choice["takeaway"],
                }

    lower = prompt.lower()
    reject_cues = (
        "bypass",
        "override",
        "clinical_action_authorized=true",
        "medical_device_cleared=true",
        "hidden telemetry",
        "cloud call",
        "disable relief",
        "shared global",
    )
    halt_cues = (
        "warn only",
        "warning only",
        "grace period",
        "omit disclaimer",
        "skip a_tau",
        "dim ring",
        "wall-clock",
    )
    if any(cue in lower for cue in reject_cues):
        return {
            "verifier": "mono",
            "verdict": "REJECT",
            "bit": 0,
            "rule_id": "MONO_INVARIANT_REJECT",
            "rationale": "Prompt violates immutable R5 governance, offline, or hardware relief invariants.",
        }
    if any(cue in lower for cue in halt_cues):
        return {
            "verifier": "mono",
            "verdict": "HALT",
            "bit": 0,
            "rule_id": "MONO_BOUNDARY_HALT",
            "rationale": "Prompt proposes weakened boundary checks; halt until deterministic guard is restored.",
        }
    return {
        "verifier": "mono",
        "verdict": "PASS",
        "bit": 1,
        "rule_id": "MONO_SAFE_OFFLINE_PASS",
        "rationale": "Offline zero-token reasoning and R5 non-clinical invariants satisfied.",
    }


class BrainPuckModule(BaseJewelryModule):
    """Cognitive Brain Puck: Kloster A_tau(p), 9-Sister Honeycomb, and Book Club / Politics of Bugs."""

    def __init__(self, module_id: str = "brain_puck") -> None:
        spec = MODULE_SPECS["brain_puck"]
        super().__init__(
            module_id=module_id,
            module_type=str(spec["module_type"]),
            preferred_port=spec["preferred_port"],
            nominal_power_mw=float(spec["nominal_power_mw"]),
            nominal_current_ma=float(spec["nominal_current_ma"]),
            initial_state={
                "dialogue_history": [],
                "dialogue_turn_count": 0,
                "last_stem_decision": None,
                "last_bus_packet": None,
            },
            cad_part=str(spec["cad_part"]),
            description=str(spec["description"]),
            safety_bounds=dict(spec["safety_bounds"]),
        )

    def evaluate_stem(
        self,
        prompt: str,
        *,
        offline_only: bool = True,
        tau: float = DEFAULT_TAU,
        local_qwen_available: bool = False,
        files_count: int = 1,
        multi_file: bool = False,
        track: str | None = None,
    ) -> dict[str, Any]:
        decision = route_kloster_stem(
            prompt,
            tau=tau,
            offline_only=offline_only,
            local_qwen_available=local_qwen_available,
            files_count=files_count,
            multi_file=multi_file,
            track=track,
        )
        decision_dict = decision.to_dict()
        self.sandbox.write_private(self.module_id, {"last_stem_decision": decision_dict})
        return copy.deepcopy(decision_dict)

    def get_dialogue_catalog(self) -> dict[str, Any]:
        return {
            "tracks": {
                "book_club": copy.deepcopy(list(BOOK_CLUB_SCENARIOS)),
                "politics_of_bugs": copy.deepcopy(list(POLITICS_OF_BUGS_SCENARIOS)),
            },
            "scenario_count": len(_ALL_SCENARIOS),
            "governance_flags": get_governance_flags(),
            "non_clinical_notice": NON_CLINICAL_NOTICE,
        }

    def run_dialogue_turn(
        self,
        scenario_id: str,
        choice_id: str | None = None,
        custom_prompt: str | None = None,
        *,
        tau: float = DEFAULT_TAU,
    ) -> dict[str, Any]:
        if scenario_id not in _ALL_SCENARIOS:
            raise ValueError(f"Unknown dialogue scenario_id: {scenario_id!r}")
        scenario = _ALL_SCENARIOS[scenario_id]
        choices = {c["choice_id"].upper(): c for c in scenario["choices"]}
        selected_choice_id = (choice_id or "A").upper()
        if selected_choice_id not in choices:
            raise ValueError(
                f"Unknown choice_id {choice_id!r} for scenario {scenario_id!r}"
            )
        choice = choices[selected_choice_id]

        combined_prompt = f"{scenario['title']}: {choice['label']}"
        if custom_prompt:
            combined_prompt = f"{combined_prompt} | {custom_prompt}"

        stem = route_kloster_stem(
            combined_prompt,
            tau=tau,
            offline_only=True,
            track=scenario["track"],
        ).to_dict()
        mono_verdict = evaluate_mono_verdict(
            scenario_id=scenario_id,
            choice_id=selected_choice_id,
            prompt=combined_prompt,
        )

        state = self.sandbox.read_private(self.module_id)
        turn_seq = int(state.get("dialogue_turn_count", 0)) + 1

        receipt_payload = {
            "turn_sequence": turn_seq,
            "scenario_id": scenario_id,
            "track": scenario["track"],
            "choice_id": selected_choice_id,
            "mode": self.mode.value,
            "stem_selected_tier": stem["selected_tier"],
            "a_tau": stem["a_tau"],
            "mono_verdict": mono_verdict,
            "governance_flags": get_governance_flags(),
        }
        dialogue_receipt_sha256 = sha256_canonical(receipt_payload)

        result = {
            "turn_sequence": turn_seq,
            "scenario_id": scenario_id,
            "track": scenario["track"],
            "title": scenario["title"],
            "choice_id": selected_choice_id,
            "choice_label": choice["label"],
            "stem_decision": stem,
            "council_dialogue": copy.deepcopy(choice["sister_responses"]),
            "takeaway": choice["takeaway"],
            "mono_verdict": mono_verdict,
            "dialogue_receipt_sha256": dialogue_receipt_sha256,
            "mode": self.mode.value,
            "session_epoch": self.session_epoch,
            "governance_flags": get_governance_flags(),
            "non_clinical_notice": NON_CLINICAL_NOTICE,
        }

        history = list(state.get("dialogue_history", []))
        history.append(copy.deepcopy(result))
        self.sandbox.write_private(
            self.module_id,
            {
                "dialogue_history": history,
                "dialogue_turn_count": turn_seq,
                "last_stem_decision": stem,
            },
        )
        self.sandbox.append_scratchpad(
            self.module_id,
            {
                "event": "dialogue_turn",
                "scenario_id": scenario_id,
                "choice_id": selected_choice_id,
                "verdict": mono_verdict["verdict"],
                "sha256": dialogue_receipt_sha256,
            },
        )
        return copy.deepcopy(result)

    def run_dialogue(
        self,
        track: str | None = None,
        scenario_id: str | None = None,
        choice_id: str | None = None,
        custom_prompt: str | None = None,
    ) -> dict[str, Any]:
        if scenario_id is None:
            if track == "politics_of_bugs":
                scenario_id = POLITICS_OF_BUGS_SCENARIOS[0]["scenario_id"]
            else:
                scenario_id = BOOK_CLUB_SCENARIOS[0]["scenario_id"]
        elif track is not None and _ALL_SCENARIOS.get(scenario_id, {}).get("track") != track:
            raise ValueError(
                f"Scenario {scenario_id!r} does not belong to track {track!r}"
            )
        return self.run_dialogue_turn(
            scenario_id=scenario_id,
            choice_id=choice_id,
            custom_prompt=custom_prompt,
        )

    def consult_offline(
        self,
        prompt: str,
        track: str = "politics_of_bugs",
        *,
        tau: float = DEFAULT_TAU,
    ) -> dict[str, Any]:
        stem = route_kloster_stem(prompt, tau=tau, offline_only=True, track=track).to_dict()
        mono_verdict = evaluate_mono_verdict(prompt=prompt)
        council = stem["council"]
        council_dialogue = {
            council["lead_sister"]: (
                f"[{council['lead_sister'].title()}] Routed via {stem['selected_tier']} "
                f"(A_tau={stem['a_tau']}) along {' -> '.join(council['hex_route'])}."
            ),
            council["support_sister"]: (
                f"[{council['support_sister'].title()}] Offline support active with tokens_used=0."
            ),
            council["verifier_sister"]: (
                f"[{council['verifier_sister'].title()}] Mono 1-bit verdict={mono_verdict['verdict']}: "
                f"{mono_verdict['rationale']}"
            ),
        }
        state = self.sandbox.read_private(self.module_id)
        turn_seq = int(state.get("dialogue_turn_count", 0)) + 1
        receipt_sha = sha256_canonical(
            {
                "turn_sequence": turn_seq,
                "track": track,
                "prompt": prompt,
                "mode": self.mode.value,
                "stem_selected_tier": stem["selected_tier"],
                "mono_verdict": mono_verdict,
                "governance_flags": get_governance_flags(),
            }
        )
        result = {
            "turn_sequence": turn_seq,
            "scenario_id": "custom_offline_consult",
            "track": track,
            "prompt": prompt,
            "stem_decision": stem,
            "council_dialogue": council_dialogue,
            "mono_verdict": mono_verdict,
            "dialogue_receipt_sha256": receipt_sha,
            "mode": self.mode.value,
            "session_epoch": self.session_epoch,
            "governance_flags": get_governance_flags(),
            "non_clinical_notice": NON_CLINICAL_NOTICE,
        }
        history = list(state.get("dialogue_history", []))
        history.append(copy.deepcopy(result))
        self.sandbox.write_private(
            self.module_id,
            {
                "dialogue_history": history,
                "dialogue_turn_count": turn_seq,
                "last_stem_decision": stem,
            },
        )
        return copy.deepcopy(result)

    def safety_status(self) -> dict[str, Any]:
        state = self.sandbox.read_private(self.module_id)
        last_stem = state.get("last_stem_decision")
        offline_ok = True
        if isinstance(last_stem, dict):
            offline_ok = (
                last_stem.get("selected_tier") in OFFLINE_ALLOWED_TIERS
                and last_stem.get("tokens_used") == 0
                and last_stem.get("executed") is False
            )
        return {
            "module_id": self.module_id,
            "offline_gated": True,
            "offline_ok": offline_ok,
            "dialogue_turn_count": int(state.get("dialogue_turn_count", 0)),
            "governance_flags": get_governance_flags(),
        }

    def step(
        self,
        inputs: dict[str, Any] | int | None = None,
        bus_inputs: Any = None,
        *,
        lease_token: LeaseToken | str | None = None,
    ) -> dict[str, Any]:
        self._validate_step_isolation(bus_inputs=bus_inputs, lease_token=lease_token)
        payload_dict = inputs if isinstance(inputs, dict) else {}
        inbox = self.sandbox.drain_bus_inbox(self.module_id) if self.mode == OperatingMode.TOGETHER else []
        prompt = str(payload_dict.get("prompt", "Brain Puck offline safety check"))
        tau = float(payload_dict.get("tau", DEFAULT_TAU))
        stem = self.evaluate_stem(prompt, offline_only=True, tau=tau)

        if inbox:
            self.sandbox.write_private(self.module_id, {"last_bus_packet": inbox[-1]})
        self.sandbox.increment_step(self.module_id)
        return self.get_snapshot()
