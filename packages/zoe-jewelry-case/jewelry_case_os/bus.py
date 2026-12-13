"""Universal 72 mm 3-Lead Biomimetic Hermit-Shell Twist-Lock Bus & Torso Hub Controller."""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field
from typing import Any

from .constants import (
    AMBIENT_TEMP_C,
    BAYONET_HARD_STOP_DEG,
    BAYONET_TWIST_ANGLE_DEG,
    BUS_VOLTAGE_V,
    BusLead,
    HUB_THERMAL_LIMIT_C,
    HUB_TOTAL_CURRENT_BUDGET_MA,
    HUB_TOTAL_POWER_BUDGET_MW,
    MODULE_SPECS,
    OperatingMode,
    PORT_PTC_CURRENT_LIMIT_MA,
    PORT_POWER_LIMIT_MW,
    PortSpec,
    REQUIRED_LEADS,
    THERMAL_SLOPE_C_PER_MW,
    TORSO_HUB_PORTS,
    TwistLockState,
)
from .isolation import (
    IsolationViolationError,
    LeaseRegistry,
    LeaseToken,
)
from .receipts import canonical_json


class BusError(RuntimeError):
    """Base error for ZJC-BAY-72-3L / ZJC-BUS-6 hardware bus checks."""


class PortTypeError(BusError):
    """Raised when a module is inserted into an incompatible or already-occupied port."""


class InterlockError(BusError):
    """Raised when twist-lock angle, polarity, or 3-lead safety interlock fails."""


class PowerBudgetError(BusError):
    """Raised when per-port PTC polyfuse or hub power/thermal budget is exceeded."""


@dataclass(frozen=True)
class BusPacket:
    packet_id: str
    sequence_id: int
    source_module_id: str
    source_port_id: str
    target_module_id: str
    target_port_id: str
    topic: str
    payload_json: str
    lease_token_id: str
    mode: OperatingMode

    @property
    def payload(self) -> dict[str, Any]:
        import json

        return json.loads(self.payload_json)

    def to_dict(self) -> dict[str, Any]:
        return {
            "packet_id": self.packet_id,
            "sequence_id": self.sequence_id,
            "source_module_id": self.source_module_id,
            "source_port_id": self.source_port_id,
            "target_module_id": self.target_module_id,
            "target_port_id": self.target_port_id,
            "topic": self.topic,
            "payload": self.payload,
            "lease_token_id": self.lease_token_id,
            "mode": self.mode.value,
        }


@dataclass
class PortSlotState:
    spec: PortSpec
    twist_state: TwistLockState = TwistLockState.DETACHED
    twist_angle_deg: float = 0.0
    module_id: str | None = None
    module_type: str | None = None
    lease_token_id: str | None = None
    lead_continuity: dict[str, bool] = field(
        default_factory=lambda: {lead: False for lead in REQUIRED_LEADS}
    )
    polarity_ok: bool = True
    current_draw_ma: float = 0.0
    breaker_tripped: bool = False
    breaker_reason: str | None = None
    residual_cache: dict[str, Any] = field(default_factory=dict)


class TorsoHubController:
    """7-port ZJC-BAY-72-3L / ZJC-BUS-6 hot-swap bus and power/thermal arbiter."""

    @staticmethod
    def _validate_current_ma(value: Any, context: str) -> float:
        if isinstance(value, bool):
            raise PowerBudgetError(f"Invalid boolean current_ma for {context}: {value!r}")
        try:
            ma = float(value)
        except (TypeError, ValueError) as exc:
            raise PowerBudgetError(f"Invalid current_ma for {context}: {value!r}") from exc
        if not math.isfinite(ma) or ma < 0.0:
            raise PowerBudgetError(
                f"Current draw must be finite and >= 0.0 mA for {context}, got {value!r}"
            )
        return ma

    def __init__(self, hub_base_current_ma: float | None = None) -> None:
        raw_base = (
            hub_base_current_ma
            if hub_base_current_ma is not None
            else MODULE_SPECS["torso_hub"]["nominal_current_ma"]
        )
        self._hub_base_current_ma = self._validate_current_ma(raw_base, "torso_hub")
        self._ports: dict[str, PortSlotState] = {
            port_id: PortSlotState(spec=spec) for port_id, spec in TORSO_HUB_PORTS.items()
        }
        self._docked_modules: dict[str, Any] = {}
        self._lease_registry = LeaseRegistry()
        self._packet_seq: int = 0
        self._packet_log: list[BusPacket] = []
        self._port_queues: dict[str, list[BusPacket]] = {
            port_id: [] for port_id in TORSO_HUB_PORTS
        }
        self._ambient_temp_c: float = AMBIENT_TEMP_C

    @property
    def ports(self) -> dict[str, PortSlotState]:
        return self._ports

    @property
    def lease_registry(self) -> LeaseRegistry:
        return self._lease_registry

    @property
    def operating_mode(self) -> OperatingMode:
        for port in self._ports.values():
            if port.twist_state == TwistLockState.LOCKED and not port.breaker_tripped:
                return OperatingMode.TOGETHER
        return OperatingMode.SEPARATE

    def port_queue_depth(self, port_id: str) -> int:
        return len(self._port_queues.get(port_id, ()))

    def _wipe_port_cache(self, port_id: str) -> None:
        self._port_queues[port_id].clear()
        self._ports[port_id].residual_cache.clear()

    def total_current_ma(self) -> float:
        ports_ma = sum(
            port.current_draw_ma
            for port in self._ports.values()
            if port.twist_state == TwistLockState.LOCKED and not port.breaker_tripped
        )
        return round(self._hub_base_current_ma + ports_ma, 4)

    def total_power_mw(self) -> float:
        return round(self.total_current_ma() * BUS_VOLTAGE_V, 4)

    def estimated_temp_c(self, extra_power_mw: float = 0.0) -> float:
        if isinstance(extra_power_mw, bool):
            raise ValueError(f"extra_power_mw cannot be bool: {extra_power_mw!r}")
        extra = float(extra_power_mw)
        if not math.isfinite(extra):
            raise ValueError(f"extra_power_mw must be finite, got {extra_power_mw!r}")
        total_mw = self.total_power_mw() + extra
        return round(self._ambient_temp_c + total_mw * THERMAL_SLOPE_C_PER_MW, 4)

    def set_ambient_temp_c(self, temp_c: float) -> None:
        if isinstance(temp_c, bool):
            raise ValueError(f"ambient_temp_c cannot be bool: {temp_c!r}")
        val = float(temp_c)
        if not math.isfinite(val):
            raise ValueError(f"ambient_temp_c must be finite, got {temp_c!r}")
        self._ambient_temp_c = val

    def dock(
        self,
        module: Any,
        port_id: str,
        *,
        polarity_ok: bool = True,
        lead_continuity: dict[str, bool] | None = None,
    ) -> PortSlotState:
        if port_id not in self._ports:
            raise BusError(f"Unknown Torso Hub port: {port_id!r}")
        port = self._ports[port_id]
        if port.twist_state != TwistLockState.DETACHED:
            raise PortTypeError(f"Port {port_id!r} is already occupied ({port.twist_state.value})")
        for other_id, other_port in self._ports.items():
            if other_port.module_id == module.module_id:
                raise PortTypeError(
                    f"Module {module.module_id!r} is already docked at port {other_id!r}"
                )
        if module.mode != OperatingMode.SEPARATE:
            raise PortTypeError(
                f"Module {module.module_id!r} is already docked in {module.mode.value} mode"
            )
        if module.module_type not in port.spec.allowed_module_types:
            raise PortTypeError(
                f"Module type {module.module_type!r} not allowed on port {port_id!r} "
                f"(expected {port.spec.allowed_module_types})"
            )

        self._validate_current_ma(module.nominal_current_ma, f"module {module.module_id!r}")
        self._wipe_port_cache(port_id)

        if not polarity_ok:
            port.polarity_ok = False
            port.breaker_tripped = True
            port.breaker_reason = "REVERSE_POLARITY"
            raise InterlockError(f"Reverse polarity detected on ZJC-BUS-6 port {port_id!r}")

        leads = {
            BusLead.PWR_RAIL.value: True,
            BusLead.BUS_DATA.value: True,
            BusLead.SAFETY_INTERLOCK.value: False,
        }
        if lead_continuity is not None:
            for k, v in lead_continuity.items():
                leads[str(k)] = bool(v)
            leads[BusLead.SAFETY_INTERLOCK.value] = False

        port.twist_state = TwistLockState.INSERTED
        port.twist_angle_deg = 0.0
        port.module_id = module.module_id
        port.module_type = module.module_type
        port.lease_token_id = None
        port.lead_continuity = leads
        port.polarity_ok = True
        port.current_draw_ma = 0.0
        port.breaker_tripped = False
        port.breaker_reason = None
        self._docked_modules[port_id] = module
        return copy.deepcopy(port)

    def twist_lock(
        self,
        port_id: str,
        twist_angle_deg: float = BAYONET_TWIST_ANGLE_DEG,
        *,
        lead_continuity: dict[str, bool] | None = None,
    ) -> LeaseToken:
        if port_id not in self._ports:
            raise BusError(f"Unknown Torso Hub port: {port_id!r}")
        port = self._ports[port_id]
        if port.twist_state != TwistLockState.INSERTED:
            raise InterlockError(
                f"Port {port_id!r} must be INSERTED before twist_lock (got {port.twist_state.value})"
            )
        module = self._docked_modules.get(port_id)
        if module is None:
            raise BusError(f"No module instance registered for inserted port {port_id!r}")
        if module.mode != OperatingMode.SEPARATE:
            raise PortTypeError(
                f"Module {module.module_id!r} is already locked in {module.mode.value} mode"
            )

        if isinstance(twist_angle_deg, bool):
            port.lead_continuity[BusLead.SAFETY_INTERLOCK.value] = False
            raise InterlockError(f"Boolean twist_angle_deg rejected: {twist_angle_deg!r}")
        try:
            angle = float(twist_angle_deg)
        except (TypeError, ValueError) as exc:
            port.lead_continuity[BusLead.SAFETY_INTERLOCK.value] = False
            raise InterlockError(f"Invalid twist_angle_deg: {twist_angle_deg!r}") from exc
        if not math.isfinite(angle):
            port.lead_continuity[BusLead.SAFETY_INTERLOCK.value] = False
            raise InterlockError(f"Non-finite twist_angle_deg rejected: {twist_angle_deg!r}")
        if angle < BAYONET_TWIST_ANGLE_DEG or angle > BAYONET_HARD_STOP_DEG:
            port.twist_angle_deg = angle
            port.lead_continuity[BusLead.SAFETY_INTERLOCK.value] = False
            raise InterlockError(
                f"Twist angle {angle} deg outside ZJC-BAY-72-3L lock window "
                f"[{BAYONET_TWIST_ANGLE_DEG}, {BAYONET_HARD_STOP_DEG}] deg"
            )

        if lead_continuity is not None:
            for k, v in lead_continuity.items():
                port.lead_continuity[str(k)] = bool(v)
        else:
            port.lead_continuity[BusLead.SAFETY_INTERLOCK.value] = True

        if not port.polarity_ok:
            raise InterlockError(f"Port {port_id!r} failed polarity check")

        missing_leads = [
            lead for lead in REQUIRED_LEADS if not port.lead_continuity.get(lead, False)
        ]
        if missing_leads:
            port.lead_continuity[BusLead.SAFETY_INTERLOCK.value] = False
            raise InterlockError(
                f"Port {port_id!r} missing 3-lead continuity: {missing_leads}"
            )

        mod_ma = self._validate_current_ma(module.nominal_current_ma, f"module {module.module_id!r}")
        mod_mw = round(mod_ma * BUS_VOLTAGE_V, 4)

        if mod_ma > PORT_PTC_CURRENT_LIMIT_MA or mod_mw > PORT_POWER_LIMIT_MW:
            port.breaker_tripped = True
            port.breaker_reason = "PORT_PTC_OVERCURRENT"
            port.lead_continuity[BusLead.PWR_RAIL.value] = False
            port.lead_continuity[BusLead.SAFETY_INTERLOCK.value] = False
            raise PowerBudgetError(
                f"Port {port_id!r} PTC tripped: {mod_ma} mA > {PORT_PTC_CURRENT_LIMIT_MA} mA"
            )

        projected_ma = round(self.total_current_ma() + mod_ma, 4)
        projected_mw = round(projected_ma * BUS_VOLTAGE_V, 4)
        projected_temp_c = self.estimated_temp_c(extra_power_mw=mod_mw)
        if (
            projected_ma > HUB_TOTAL_CURRENT_BUDGET_MA
            or projected_mw > HUB_TOTAL_POWER_BUDGET_MW
            or projected_temp_c > HUB_THERMAL_LIMIT_C
        ):
            port.breaker_tripped = True
            port.breaker_reason = "HUB_POWER_THERMAL_BUDGET"
            port.lead_continuity[BusLead.PWR_RAIL.value] = False
            port.lead_continuity[BusLead.SAFETY_INTERLOCK.value] = False
            raise PowerBudgetError(
                f"Hub budget/thermal exceeded on port {port_id!r}: "
                f"{projected_ma} mA / {projected_mw} mW / {projected_temp_c} C"
            )

        epoch = module.prepare_together_epoch()
        lease_token = self._lease_registry.issue_lease(module.module_id, port_id, epoch)
        module.on_twist_lock(port_id, lease_token)

        port.twist_state = TwistLockState.LOCKED
        port.twist_angle_deg = angle
        port.lease_token_id = lease_token.token_id
        port.current_draw_ma = mod_ma
        port.breaker_tripped = False
        port.breaker_reason = None
        return lease_token

    def unlock(self, port_id: str) -> None:
        if port_id not in self._ports:
            raise BusError(f"Unknown Torso Hub port: {port_id!r}")
        port = self._ports[port_id]
        if port.twist_state != TwistLockState.LOCKED:
            raise InterlockError(f"Port {port_id!r} is not LOCKED")

        self._lease_registry.revoke_for_port(port_id)
        self._wipe_port_cache(port_id)
        module = self._docked_modules.get(port_id)
        if module is not None:
            module.on_detach()

        port.twist_state = TwistLockState.INSERTED
        port.twist_angle_deg = 0.0
        port.lease_token_id = None
        port.lead_continuity[BusLead.SAFETY_INTERLOCK.value] = False
        port.current_draw_ma = 0.0

    def detach(self, port_id: str) -> Any:
        if port_id not in self._ports:
            raise BusError(f"Unknown Torso Hub port: {port_id!r}")
        port = self._ports[port_id]
        if port.twist_state == TwistLockState.DETACHED:
            raise BusError(f"Port {port_id!r} is already DETACHED")

        self._lease_registry.revoke_for_port(port_id)
        module = self._docked_modules.pop(port_id, None)
        if module is not None:
            module.on_detach()

        self._wipe_port_cache(port_id)
        port.twist_state = TwistLockState.DETACHED
        port.twist_angle_deg = 0.0
        port.module_id = None
        port.module_type = None
        port.lease_token_id = None
        port.lead_continuity = {lead: False for lead in REQUIRED_LEADS}
        port.polarity_ok = True
        port.current_draw_ma = 0.0
        port.breaker_tripped = False
        port.breaker_reason = None
        return module

    def trip_fault_breaker(self, port_id: str, reason: str = "FAULT_INJECTED") -> None:
        if port_id not in self._ports:
            raise BusError(f"Unknown Torso Hub port: {port_id!r}")
        port = self._ports[port_id]
        self._lease_registry.revoke_for_port(port_id)
        self._wipe_port_cache(port_id)
        module = self._docked_modules.get(port_id)
        if module is not None:
            module.on_detach()
        port.breaker_tripped = True
        port.breaker_reason = reason
        port.lease_token_id = None
        port.current_draw_ma = 0.0
        port.lead_continuity[BusLead.PWR_RAIL.value] = False
        port.lead_continuity[BusLead.SAFETY_INTERLOCK.value] = False
        if port.twist_state == TwistLockState.LOCKED:
            port.twist_state = TwistLockState.INSERTED
            port.twist_angle_deg = 0.0

    def reset_port_breaker(self, port_id: str) -> None:
        if port_id not in self._ports:
            raise BusError(f"Unknown Torso Hub port: {port_id!r}")
        port = self._ports[port_id]
        if port.twist_state != TwistLockState.DETACHED:
            raise BusError(
                f"Port {port_id!r} must be DETACHED before reset_port_breaker() "
                f"(got {port.twist_state.value})"
            )
        port.breaker_tripped = False
        port.breaker_reason = None
        port.polarity_ok = True

    def send_packet(
        self,
        source_module: Any,
        lease_token: LeaseToken,
        target_port_id: str,
        topic: str,
        payload: dict[str, Any],
    ) -> BusPacket:
        active = self._lease_registry.require_active(
            lease_token,
            module_id=source_module.module_id,
            session_epoch=source_module.sandbox.session_epoch,
        )
        if self.operating_mode != OperatingMode.TOGETHER:
            raise IsolationViolationError("Bus packet transmission requires TOGETHER mode")
        if target_port_id not in self._ports:
            raise BusError(f"Unknown target port: {target_port_id!r}")

        target_port = self._ports[target_port_id]
        if (
            target_port.twist_state != TwistLockState.LOCKED
            or target_port.breaker_tripped
            or not all(target_port.lead_continuity.get(lead, False) for lead in REQUIRED_LEADS)
        ):
            raise InterlockError(f"Target port {target_port_id!r} is not LOCKED and healthy")

        target_module = self._docked_modules.get(target_port_id)
        if target_module is None:
            raise BusError(f"No module docked at target port {target_port_id!r}")

        self._packet_seq += 1
        packet = BusPacket(
            packet_id=f"pkt-{self._packet_seq:06d}",
            sequence_id=self._packet_seq,
            source_module_id=source_module.module_id,
            source_port_id=active.port_id,
            target_module_id=target_module.module_id,
            target_port_id=target_port_id,
            topic=str(topic),
            payload_json=canonical_json(payload),
            lease_token_id=active.token_id,
            mode=OperatingMode.TOGETHER,
        )
        target_module.sandbox.deliver_bus_payload(packet.to_dict(), self._lease_registry)
        self._packet_log.append(packet)
        return packet

    def read_hub_topology(
        self,
        requester_module: Any = None,
        lease_token: LeaseToken | None = None,
    ) -> dict[str, Any]:
        if requester_module is not None:
            self._lease_registry.require_active(
                lease_token,
                module_id=requester_module.module_id,
                session_epoch=requester_module.sandbox.session_epoch,
            )

        docked_ports = []
        detached_ports = []
        for port_id, port in self._ports.items():
            entry = {
                "port_id": port_id,
                "axis": port.spec.axis,
                "coords_mm": list(port.spec.coords_mm),
                "twist_state": port.twist_state.value,
                "twist_angle_deg": port.twist_angle_deg,
                "module_id": port.module_id,
                "module_type": port.module_type,
                "breaker_tripped": port.breaker_tripped,
                "breaker_reason": port.breaker_reason,
                "current_draw_ma": port.current_draw_ma,
                "lead_continuity": dict(port.lead_continuity),
            }
            if port.twist_state == TwistLockState.DETACHED:
                detached_ports.append(entry)
            else:
                mod = self._docked_modules.get(port_id)
                if mod is not None:
                    entry["state_hash"] = mod.sandbox.state_hash()
                docked_ports.append(entry)

        return {
            "operating_mode": self.operating_mode.value,
            "docked_ports": docked_ports,
            "detached_ports": detached_ports,
            "budget": self.budget_summary(),
        }

    def budget_summary(self) -> dict[str, Any]:
        total_ma = self.total_current_ma()
        total_mw = self.total_power_mw()
        temp_c = self.estimated_temp_c()
        locked_ports = [
            pid
            for pid, p in self._ports.items()
            if p.twist_state == TwistLockState.LOCKED and not p.breaker_tripped
        ]
        tripped_ports = [
            pid for pid, p in self._ports.items() if p.breaker_tripped
        ]
        power_budget_ok = (
            total_ma <= HUB_TOTAL_CURRENT_BUDGET_MA
            and total_mw <= HUB_TOTAL_POWER_BUDGET_MW
            and len(tripped_ports) == 0
        )
        thermal_ok = temp_c <= HUB_THERMAL_LIMIT_C
        return {
            "bus_voltage_v": BUS_VOLTAGE_V,
            "hub_base_current_ma": self._hub_base_current_ma,
            "total_current_ma": total_ma,
            "max_current_ma": HUB_TOTAL_CURRENT_BUDGET_MA,
            "total_power_mw": total_mw,
            "max_power_mw": HUB_TOTAL_POWER_BUDGET_MW,
            "port_ptc_limit_ma": PORT_PTC_CURRENT_LIMIT_MA,
            "estimated_temp_c": temp_c,
            "thermal_limit_c": HUB_THERMAL_LIMIT_C,
            "power_budget_ok": power_budget_ok,
            "thermal_ok": thermal_ok,
            "locked_ports": locked_ports,
            "tripped_ports": tripped_ports,
        }


TwistLockBus = TorsoHubController
