"""High-level JewelryCaseSystem orchestrator and deterministic web bundle exporter."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from .brain_puck import BrainPuckModule, SISTERS_GRID, route_kloster_stem
from .bus import InterlockError, TorsoHubController
from .constants import (
    BAYONET_COLLAR_OD_MM,
    BAYONET_HARD_STOP_DEG,
    BAYONET_INSERTION_DEPTH_MM,
    BAYONET_LUG_POSITIONS_DEG,
    BAYONET_LUG_SPANS_DEG,
    BAYONET_SPIGOT_OD_MM,
    BAYONET_STANDARD_ID,
    BAYONET_THROAT_ID_MM,
    BAYONET_TWIST_ANGLE_DEG,
    BUS_PINS,
    BUS_STANDARD_ID,
    BUS_VOLTAGE_V,
    CAD_MANIFEST,
    DEFAULT_TAU,
    HUB_THERMAL_LIMIT_C,
    HUB_TOTAL_CURRENT_BUDGET_MA,
    HUB_TOTAL_POWER_BUDGET_MW,
    NON_CLINICAL_NOTICE,
    OFFLINE_ALLOWED_TIERS,
    OperatingMode,
    PORT_PTC_CURRENT_LIMIT_MA,
    PORT_POWER_LIMIT_MW,
    REQUIRED_LEADS,
    STEM_TIERS,
    TIER_COMPLEXITY_WEIGHTS,
    TIER_THINKING,
    TORSO_HUB_PORTS,
    TwistLockState,
    get_governance_flags,
)
from .isolation import LeaseToken, verify_isolation
from .modules import (
    AssistiveStrideLegModule,
    GentleTouchArmModule,
    HeadDomeModule,
    SpinalCPGModule,
    TorsoHubModule,
)
from .receipts import ReceiptLedger


class JewelryCaseSystem:
    """Orchestrates Together Mode docking, Separate Mode isolation, safety audits, and receipts."""

    _DEFAULT_PORT_MAP: tuple[tuple[str, str], ...] = (
        ("head_dome", "HEAD"),
        ("brain_puck", "BRAIN"),
        ("spinal_cpg", "SPINE"),
        ("arm_left", "ARM_L"),
        ("arm_right", "ARM_R"),
        ("leg_left", "LEG_L"),
        ("leg_right", "LEG_R"),
    )

    def __init__(self, tau: float = DEFAULT_TAU) -> None:
        self.tau = float(tau)
        self.hub = TorsoHubController()
        self.ledger = ReceiptLedger()
        self.modules: dict[str, Any] = {
            "torso_hub": TorsoHubModule("torso_hub"),
            "brain_puck": BrainPuckModule("brain_puck"),
            "head_dome": HeadDomeModule("head_dome"),
            "spinal_cpg": SpinalCPGModule("spinal_cpg"),
            "arm_left": GentleTouchArmModule("left", module_id="arm_left"),
            "arm_right": GentleTouchArmModule("right", module_id="arm_right"),
            "leg_left": AssistiveStrideLegModule("left", module_id="leg_left"),
            "leg_right": AssistiveStrideLegModule("right", module_id="leg_right"),
        }
        self._active_mode: OperatingMode = OperatingMode.SEPARATE

    @property
    def active_mode(self) -> OperatingMode:
        return self.hub.operating_mode

    def _get_module(self, module_id: str) -> Any:
        if module_id not in self.modules:
            raise KeyError(f"Unknown module_id: {module_id!r}")
        return self.modules[module_id]

    def insert_module(
        self,
        module_id: str,
        port_id: str,
        *,
        polarity_ok: bool = True,
        lead_continuity: dict[str, bool] | None = None,
    ) -> Any:
        mod = self._get_module(module_id)
        return self.hub.dock(
            mod,
            port_id,
            polarity_ok=polarity_ok,
            lead_continuity=lead_continuity,
        )

    def _sync_torso_hub_distribution(self) -> None:
        allocs = {
            pid: round(port.current_draw_ma * BUS_VOLTAGE_V, 4)
            for pid, port in self.hub.ports.items()
        }
        interlocks = {
            pid: (port.twist_state == TwistLockState.LOCKED and not port.breaker_tripped)
            for pid, port in self.hub.ports.items()
        }
        self.modules["torso_hub"].evaluate_distribution(allocs, interlocks)

    def lock_port(
        self,
        port_id: str,
        twist_angle_deg: float = BAYONET_TWIST_ANGLE_DEG,
        *,
        lead_continuity: dict[str, bool] | None = None,
    ) -> LeaseToken:
        token = self.hub.twist_lock(
            port_id,
            twist_angle_deg=twist_angle_deg,
            lead_continuity=lead_continuity,
        )
        self._sync_torso_hub_distribution()
        self._active_mode = self.hub.operating_mode
        return token

    def dock_module(
        self,
        module_id: str,
        port_id: str,
        twist_angle_deg: float = BAYONET_TWIST_ANGLE_DEG,
        *,
        polarity_ok: bool = True,
    ) -> LeaseToken:
        self.insert_module(module_id, port_id, polarity_ok=polarity_ok)
        try:
            return self.lock_port(port_id, twist_angle_deg=twist_angle_deg)
        except Exception:
            if self.hub.ports[port_id].twist_state != TwistLockState.DETACHED:
                self.hub.detach(port_id)
            raise

    def unlock_port(self, port_id: str) -> None:
        self.hub.unlock(port_id)
        self._sync_torso_hub_distribution()
        self._active_mode = self.hub.operating_mode

    def detach_module(self, port_id: str) -> Any:
        mod = self.hub.detach(port_id)
        self._sync_torso_hub_distribution()
        self._active_mode = self.hub.operating_mode
        return mod

    def dock_all(self) -> dict[str, LeaseToken]:
        tokens: dict[str, LeaseToken] = {}
        for module_id, port_id in self._DEFAULT_PORT_MAP:
            port = self.hub.ports[port_id]
            if port.twist_state == TwistLockState.DETACHED:
                tokens[port_id] = self.dock_module(module_id, port_id)
            elif port.twist_state == TwistLockState.INSERTED:
                tokens[port_id] = self.lock_port(port_id)
            else:
                mod = self.modules[module_id]
                if mod.lease_token is not None:
                    tokens[port_id] = mod.lease_token
        self._sync_torso_hub_distribution()
        self._active_mode = self.hub.operating_mode
        return tokens

    def detach_all(self) -> list[str]:
        detached: list[str] = []
        for port_id, port in self.hub.ports.items():
            if port.twist_state != TwistLockState.DETACHED:
                self.hub.detach(port_id)
                detached.append(port_id)
            elif port.breaker_tripped or not port.polarity_ok:
                self.hub.reset_port_breaker(port_id)
        self._sync_torso_hub_distribution()
        self._active_mode = OperatingMode.SEPARATE
        return detached

    def set_mode(self, mode: OperatingMode | str) -> OperatingMode:
        target = mode if isinstance(mode, OperatingMode) else OperatingMode(str(mode).upper())
        if target == OperatingMode.TOGETHER:
            self.dock_all()
        else:
            self.detach_all()
        return self.active_mode

    def _build_topology_snapshot(self) -> dict[str, Any]:
        hub_topo = self.hub.read_hub_topology(requester_module=None)
        detached_modules = []
        for mod_id, mod in self.modules.items():
            if mod_id == "torso_hub":
                continue
            if mod.mode == OperatingMode.SEPARATE:
                detached_modules.append(
                    {
                        "module_id": mod.module_id,
                        "module_type": mod.module_type,
                        "mode": mod.mode.value,
                        "session_epoch": mod.session_epoch,
                        "state_hash": mod.sandbox.state_hash(),
                    }
                )
        return {
            "hub_id": "torso_hub",
            "bayonet_standard": BAYONET_STANDARD_ID,
            "bayonet_standard_mm": BAYONET_COLLAR_OD_MM,
            "leads": len(REQUIRED_LEADS),
            "operating_mode": self.active_mode.value,
            "docked_ports": hub_topo["docked_ports"],
            "detached_ports": hub_topo["detached_ports"],
            "detached_modules": detached_modules,
            "torso_hub_state_hash": self.modules["torso_hub"].sandbox.state_hash(),
        }

    def run_safety_audit(self) -> dict[str, Any]:
        budget = self.hub.budget_summary()
        iso = verify_isolation(self.hub, self.modules.values())

        interlock_ok = True
        for port in self.hub.ports.values():
            if port.twist_state == TwistLockState.LOCKED:
                if (
                    not port.polarity_ok
                    or port.breaker_tripped
                    or not all(port.lead_continuity.get(lead, False) for lead in REQUIRED_LEADS)
                ):
                    interlock_ok = False
            elif port.breaker_tripped:
                interlock_ok = False

        arm_l = self.modules["arm_left"].safety_status()
        arm_r = self.modules["arm_right"].safety_status()
        arm_force_cap_ok = (
            bool(arm_l["safe_capped"])
            and bool(arm_r["safe_capped"])
            and bool(arm_l["within_1_5_to_3_0_n"])
            and bool(arm_r["within_1_5_to_3_0_n"])
        )

        leg_l = self.modules["leg_left"].safety_status()
        leg_r = self.modules["leg_right"].safety_status()
        stride_energy_bounds_ok = bool(leg_l["within_bounds"]) and bool(leg_r["within_bounds"])

        cpg = self.modules["spinal_cpg"].safety_status()
        spinal_cpg_clamps_ok = bool(cpg["spinal_cpg_clamps_ok"])

        brain = self.modules["brain_puck"].safety_status()
        head = self.modules["head_dome"].safety_status()
        hub_mod = self.modules["torso_hub"].safety_status()

        all_passed = (
            bool(budget["power_budget_ok"])
            and bool(budget["thermal_ok"])
            and interlock_ok
            and arm_force_cap_ok
            and stride_energy_bounds_ok
            and spinal_cpg_clamps_ok
            and bool(iso["isolation_verified"])
            and bool(brain["offline_ok"])
            and bool(head["eq_within_bounds"])
            and bool(head["no_deception_ring_ok"])
            and bool(hub_mod["power_budget_ok"])
        )

        return {
            "power_budget_ok": bool(budget["power_budget_ok"]),
            "thermal_ok": bool(budget["thermal_ok"]),
            "bayonet_interlock_ok": interlock_ok,
            "arm_force_cap_range_n": [1.5, 3.0],
            "arm_force_cap_ok": arm_force_cap_ok,
            "stride_energy_bounds_ok": stride_energy_bounds_ok,
            "spinal_cpg_clamps_ok": spinal_cpg_clamps_ok,
            "isolation_verified": bool(iso["isolation_verified"]),
            "isolation_violations": list(iso["violations"]),
            "budget_summary": budget,
            "all_passed": all_passed,
        }

    def step(
        self,
        prompt: str = "Together mode biomechanics telemetry check",
        *,
        dt_s: float = 0.05,
        arm_force_n: float = 2.0,
        leg_growth_slot: int = 2,
    ) -> dict[str, Any]:
        mode_now = self.active_mode
        brain_mod: BrainPuckModule = self.modules["brain_puck"]
        brain_port = self.hub.ports["BRAIN"]
        if (
            mode_now == OperatingMode.TOGETHER
            and brain_port.twist_state == TwistLockState.LOCKED
            and not brain_port.breaker_tripped
        ):
            stem_decision = brain_mod.evaluate_stem(prompt, offline_only=True, tau=self.tau)
        else:
            stem_decision = route_kloster_stem(
                prompt, offline_only=True, tau=self.tau
            ).to_dict()
        step_snapshots: dict[str, Any] = {}

        if mode_now == OperatingMode.TOGETHER:
            # Update Torso Hub allocation ledger
            self._sync_torso_hub_distribution()

            # Step Spinal CPG first if locked and broadcast rhythm frame to locked limbs
            spine_port = self.hub.ports["SPINE"]
            if spine_port.twist_state == TwistLockState.LOCKED and not spine_port.breaker_tripped:
                cpg_mod: SpinalCPGModule = self.modules["spinal_cpg"]
                cpg_snap = cpg_mod.step(
                    {"frequency_hz": 1.0, "amplitude": 0.6, "dt_s": dt_s},
                    lease_token=cpg_mod.lease_token,
                )
                step_snapshots["spinal_cpg"] = cpg_snap
                channels = cpg_snap["state"]["channels"]
                for limb_port in ("ARM_L", "ARM_R", "LEG_L", "LEG_R"):
                    p = self.hub.ports[limb_port]
                    if p.twist_state == TwistLockState.LOCKED and not p.breaker_tripped:
                        self.hub.send_packet(
                            cpg_mod,
                            cpg_mod.lease_token,
                            limb_port,
                            "cpg_rhythm",
                            {"channels": channels, "dt_s": dt_s},
                        )

            # Step Head Dome if locked and send sensory status packet to Brain Puck if locked
            head_port = self.hub.ports["HEAD"]
            if head_port.twist_state == TwistLockState.LOCKED and not head_port.breaker_tripped:
                head_mod: HeadDomeModule = self.modules["head_dome"]
                head_snap = head_mod.step(
                    {"braille_text": "TOG"},
                    lease_token=head_mod.lease_token,
                )
                step_snapshots["head_dome"] = head_snap
                brain_port = self.hub.ports["BRAIN"]
                if brain_port.twist_state == TwistLockState.LOCKED and not brain_port.breaker_tripped:
                    self.hub.send_packet(
                        head_mod,
                        head_mod.lease_token,
                        "BRAIN",
                        "sensory_braille_status",
                        {
                            "braille_text": head_snap["state"]["last_braille"]["braille_text"],
                            "no_deception_ring": head_snap["state"]["no_deception_ring"],
                        },
                    )

            # Step remaining locked peripheral modules
            for arm_id, port_id in (("arm_left", "ARM_L"), ("arm_right", "ARM_R")):
                p = self.hub.ports[port_id]
                if p.twist_state == TwistLockState.LOCKED and not p.breaker_tripped:
                    arm_mod = self.modules[arm_id]
                    step_snapshots[arm_id] = arm_mod.step(
                        {"requested_force_n": arm_force_n},
                        lease_token=arm_mod.lease_token,
                    )

            for leg_id, port_id in (("leg_left", "LEG_L"), ("leg_right", "LEG_R")):
                p = self.hub.ports[port_id]
                if p.twist_state == TwistLockState.LOCKED and not p.breaker_tripped:
                    leg_mod = self.modules[leg_id]
                    step_snapshots[leg_id] = leg_mod.step(
                        {"detent_index": leg_growth_slot, "compression_mm": 12.0},
                        lease_token=leg_mod.lease_token,
                    )

            brain_port = self.hub.ports["BRAIN"]
            if brain_port.twist_state == TwistLockState.LOCKED and not brain_port.breaker_tripped:
                step_snapshots["brain_puck"] = brain_mod.step(
                    {"prompt": prompt, "tau": self.tau},
                    lease_token=brain_mod.lease_token,
                )

        safety_checks = self.run_safety_audit()
        topology = self._build_topology_snapshot()
        receipt = self.ledger.emit(
            mode=mode_now,
            topology=topology,
            stem_decision=stem_decision,
            safety_checks=safety_checks,
        )
        return {
            "mode": mode_now.value,
            "stem_decision": stem_decision,
            "safety_checks": safety_checks,
            "topology": topology,
            "module_snapshots": step_snapshots,
            "governance_flags": get_governance_flags(),
            "non_clinical_notice": NON_CLINICAL_NOTICE,
            "receipt": receipt,
        }

    def step_separate(
        self,
        module_id: str,
        inputs: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        mod = self._get_module(module_id)
        if mod.mode != OperatingMode.SEPARATE:
            raise InterlockError(
                f"Module {module_id!r} must be detached into SEPARATE mode before step_separate()"
            )
        snap = mod.step(inputs or {})
        stem_decision = (
            snap["state"]["last_stem_decision"]
            if module_id == "brain_puck" and snap["state"].get("last_stem_decision")
            else route_kloster_stem(
                f"Separate mode audit for {module_id}",
                tau=self.tau,
                offline_only=True,
            ).to_dict()
        )
        safety_checks = self.run_safety_audit()
        topology = self._build_topology_snapshot()
        receipt = self.ledger.emit(
            mode=OperatingMode.SEPARATE,
            topology=topology,
            stem_decision=stem_decision,
            safety_checks=safety_checks,
        )
        return {
            "mode": OperatingMode.SEPARATE.value,
            "module_id": module_id,
            "module_snapshot": snap,
            "stem_decision": stem_decision,
            "safety_checks": safety_checks,
            "governance_flags": get_governance_flags(),
            "non_clinical_notice": NON_CLINICAL_NOTICE,
            "receipt": receipt,
        }


def export_web_bundle(
    output_path: str | Path | None = None,
    *,
    tau: float = DEFAULT_TAU,
) -> dict[str, Any]:
    """Build deterministic JSON bundle for assets/zjc_data.json (writes only if output_path given)."""
    sys_together = JewelryCaseSystem(tau=tau)
    sys_together.dock_all()
    together_step = sys_together.step(
        "Together mode full 7-port verification and Klosters A_tau(p) safety audit"
    )

    sys_separate = JewelryCaseSystem(tau=tau)
    separate_step = sys_separate.step_separate(
        "brain_puck",
        {"prompt": "Separate mode isolated Brain Puck Book Club audit", "tau": tau},
    )

    brain: BrainPuckModule = sys_together.modules["brain_puck"]
    dialogue_catalog = brain.get_dialogue_catalog()

    sample_prompts = (
        "Check bayonet twist lock status",
        "Verify 2x4 Braille and 470-940 nm No-Deception optical ring",
        "Audit multi-module ZJC-BAY-72-3L isolation, SHA-256 chain, and preclinical governance",
    )
    sample_decisions = [
        {
            "prompt": p,
            "decision": route_kloster_stem(p, tau=tau, offline_only=True).to_dict(),
        }
        for p in sample_prompts
    ]

    sisters_list = [node.to_dict() for node in SISTERS_GRID]
    ports_list = [
        {
            "port_id": spec.port_id,
            "axis": spec.axis,
            "coords_mm": list(spec.coords_mm),
            "allowed_module_types": list(spec.allowed_module_types),
        }
        for spec in TORSO_HUB_PORTS.values()
    ]
    modules_list = [
        mod.get_descriptor() for mod in sys_together.modules.values()
    ]

    stem_defaults = {
        "tau": float(tau),
        "offline_only": True,
        "tiers": list(STEM_TIERS),
        "offline_allowed_tiers": list(OFFLINE_ALLOWED_TIERS),
        "tier_thinking": dict(TIER_THINKING),
        "tier_complexity_weights": dict(TIER_COMPLEXITY_WEIGHTS),
        "sample_decisions": sample_decisions,
    }

    bundle: dict[str, Any] = {
        "schema_version": "1.0.0",
        "non_clinical_notice": NON_CLINICAL_NOTICE,
        "governance_flags": get_governance_flags(),
        "bayonet_standard": {
            "standard_id": BAYONET_STANDARD_ID,
            "bus_id": BUS_STANDARD_ID,
            "collar_od_mm": BAYONET_COLLAR_OD_MM,
            "spigot_od_mm": BAYONET_SPIGOT_OD_MM,
            "throat_id_mm": BAYONET_THROAT_ID_MM,
            "insertion_depth_mm": BAYONET_INSERTION_DEPTH_MM,
            "twist_angle_deg": BAYONET_TWIST_ANGLE_DEG,
            "hard_stop_deg": BAYONET_HARD_STOP_DEG,
            "lug_positions_deg": list(BAYONET_LUG_POSITIONS_DEG),
            "lug_spans_deg": list(BAYONET_LUG_SPANS_DEG),
            "required_leads": list(REQUIRED_LEADS),
            "pins": copy.deepcopy(list(BUS_PINS)),
            "bus_voltage_v": BUS_VOLTAGE_V,
            "port_ptc_limit_ma": PORT_PTC_CURRENT_LIMIT_MA,
            "port_power_limit_mw": PORT_POWER_LIMIT_MW,
            "hub_total_current_budget_ma": HUB_TOTAL_CURRENT_BUDGET_MA,
            "hub_total_power_budget_mw": HUB_TOTAL_POWER_BUDGET_MW,
            "hub_thermal_limit_c": HUB_THERMAL_LIMIT_C,
        },
        "sisters": sisters_list,
        "sisters_grid": sisters_list,
        "stem_routing": stem_defaults,
        "kloster_stem_defaults": stem_defaults,
        "modules": modules_list,
        "ports": ports_list,
        "dialogue_catalog": dialogue_catalog,
        "cad_manifest": copy.deepcopy(list(CAD_MANIFEST)),
        "sample_receipts": {
            "together": together_step["receipt"],
            "separate": separate_step["receipt"],
        },
    }

    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(bundle, sort_keys=True, indent=2, ensure_ascii=True, allow_nan=False) + "\n",
            encoding="utf-8",
        )

    return bundle
