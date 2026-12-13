"""Five snap-in body/sensory/hub modules backed by ModuleSandbox isolation."""

from __future__ import annotations

import copy
import math
from typing import Any

from .constants import (
    ARM_COMPLIANCE_K_N_MM,
    ARM_FORCE_MAX_N,
    ARM_FORCE_MIN_N,
    BUS_VOLTAGE_V,
    HUB_TOTAL_POWER_BUDGET_MW,
    LEG_BASE_LENGTH_MM,
    LEG_DETENT_MAX,
    LEG_DETENT_MIN,
    LEG_DETENT_STEP_MM,
    LEG_EFFICIENCY_MAX,
    LEG_EFFICIENCY_MIN,
    LEG_MAX_COMPRESSION_MM,
    LEG_STIFFNESS_MAX_N_MM,
    LEG_STIFFNESS_MIN_N_MM,
    MODULE_SPECS,
    NON_CLINICAL_NOTICE,
    OperatingMode,
    PORT_POWER_LIMIT_MW,
    SPINAL_CPG_AMP_MAX,
    SPINAL_CPG_AMP_MIN,
    SPINAL_CPG_DT_MAX_S,
    SPINAL_CPG_DT_MIN_S,
    SPINAL_CPG_FREQ_MAX_HZ,
    SPINAL_CPG_FREQ_MIN_HZ,
    SPINAL_CPG_SEPARATE_AMP_CAP,
    TORSO_HUB_PORTS,
    get_governance_flags,
)
from .isolation import BaseJewelryModule, LeaseToken

# Standard 6-dot Braille bitmasks (dots 1..6 -> bits 0..5)
_BRAILLE_BASE: dict[str, int] = {
    " ": 0x00,
    "a": 0x01,
    "b": 0x03,
    "c": 0x09,
    "d": 0x19,
    "e": 0x11,
    "f": 0x0B,
    "g": 0x1B,
    "h": 0x13,
    "i": 0x0A,
    "j": 0x1A,
    "k": 0x05,
    "l": 0x07,
    "m": 0x0D,
    "n": 0x1D,
    "o": 0x15,
    "p": 0x0F,
    "q": 0x1F,
    "r": 0x17,
    "s": 0x0E,
    "t": 0x1E,
    "u": 0x25,
    "v": 0x27,
    "w": 0x3A,
    "x": 0x2D,
    "y": 0x3D,
    "z": 0x35,
    "1": 0x01,
    "2": 0x03,
    "3": 0x09,
    "4": 0x19,
    "5": 0x11,
    "6": 0x0B,
    "7": 0x1B,
    "8": 0x13,
    "9": 0x0A,
    "0": 0x1A,
    "-": 0x24,
    ".": 0x32,
    ":": 0x12,
    "/": 0x0C,
    ",": 0x02,
    "!": 0x16,
    "?": 0x26,
    "_": 0x28,
}


class HeadDomeModule(BaseJewelryModule):
    """Sensory Head Dome: 470-940 nm optics, No-Deception ring, 5-band EQ, 2x4 Braille."""

    SPECTRAL_BANDS_NM: dict[str, int] = {
        "blue_gfp": 470,
        "fl41_notch_low": 480,
        "fl41_notch_high": 520,
        "red_indicator": 650,
        "nir_proximity": 940,
    }
    EQ_BANDS_HZ: tuple[int, ...] = (125, 500, 1500, 4000, 8000)
    EQ_MIN_DB: float = -12.0
    EQ_MAX_DB: float = 6.0
    SPL_CEILING_DB: float = 70.0

    def __init__(self, module_id: str = "head_dome") -> None:
        spec = MODULE_SPECS["head_dome"]
        initial_braille = self._encode_braille_cells("SEP", mode_indicator=False)
        super().__init__(
            module_id=module_id,
            module_type=str(spec["module_type"]),
            preferred_port=spec["preferred_port"],
            nominal_power_mw=float(spec["nominal_power_mw"]),
            nominal_current_ma=float(spec["nominal_current_ma"]),
            initial_state={
                "spectral_bands_nm": dict(self.SPECTRAL_BANDS_NM),
                "fl41_notch_active": True,
                "no_deception_ring": {
                    "visible_360": True,
                    "state": "IDLE_SEPARATE",
                    "shutter_open": False,
                    "mic_muted": True,
                    "hidden_telemetry": False,
                },
                "eq_bands_hz": list(self.EQ_BANDS_HZ),
                "eq_gains_db": [0.0, -1.5, 0.0, -2.0, -3.0],
                "eq_clamped": False,
                "spl_ceiling_db": self.SPL_CEILING_DB,
                "last_braille": initial_braille,
            },
            cad_part=str(spec["cad_part"]),
            description=str(spec["description"]),
            safety_bounds=dict(spec["safety_bounds"]),
        )

    @staticmethod
    def _encode_braille_cells(text: str, *, mode_indicator: bool = False) -> dict[str, Any]:
        cells: list[dict[str, Any]] = []
        braille_chars: list[str] = []
        for ch in text:
            lower = ch.lower()
            if lower in _BRAILLE_BASE:
                mask = _BRAILLE_BASE[lower]
            else:
                mask = (ord(ch) & 0x3F) | 0x20
            if "A" <= ch <= "Z":
                mask |= 0x40  # dot 7
            if mode_indicator:
                mask |= 0x80  # dot 8
            mask &= 0xFF
            unicode_char = chr(0x2800 + mask)
            braille_chars.append(unicode_char)
            dots = [bit + 1 for bit in range(8) if (mask >> bit) & 1]
            grid_2x4 = [
                [(mask >> 0) & 1, (mask >> 3) & 1],
                [(mask >> 1) & 1, (mask >> 4) & 1],
                [(mask >> 2) & 1, (mask >> 5) & 1],
                [(mask >> 6) & 1, (mask >> 7) & 1],
            ]
            cells.append(
                {
                    "char": ch,
                    "bitmask": mask,
                    "unicode_char": unicode_char,
                    "codepoint": f"U+{0x2800 + mask:04X}",
                    "dots": dots,
                    "grid_2x4": grid_2x4,
                }
            )
        return {
            "input_text": text,
            "braille_text": "".join(braille_chars),
            "cells": cells,
            "cell_count": len(cells),
            "mode_indicator": bool(mode_indicator),
        }

    def encode_braille_2x4(self, text: str, *, mode_indicator: bool = False) -> dict[str, Any]:
        if not isinstance(text, str):
            raise TypeError("text must be a str")
        encoded = self._encode_braille_cells(text, mode_indicator=mode_indicator)
        self.sandbox.write_private(self.module_id, {"last_braille": encoded})
        return copy.deepcopy(encoded)

    def set_eq_gains(self, gains_db: list[float]) -> dict[str, Any]:
        if len(gains_db) != len(self.EQ_BANDS_HZ):
            raise ValueError(f"Expected {len(self.EQ_BANDS_HZ)} EQ bands, got {len(gains_db)}")
        clamped_gains: list[float] = []
        clamped = False
        for g in gains_db:
            gf = float(g)
            if not math.isfinite(gf):
                raise ValueError(f"Non-finite EQ gain: {g!r}")
            c = max(self.EQ_MIN_DB, min(self.EQ_MAX_DB, gf))
            if c != gf:
                clamped = True
            clamped_gains.append(round(c, 3))
        self.sandbox.write_private(
            self.module_id,
            {"eq_gains_db": clamped_gains, "eq_clamped": clamped},
        )
        return {
            "eq_bands_hz": list(self.EQ_BANDS_HZ),
            "eq_gains_db": clamped_gains,
            "eq_clamped": clamped,
            "spl_ceiling_db": self.SPL_CEILING_DB,
        }

    def set_fl41_notch(self, active: bool) -> dict[str, Any]:
        self.sandbox.write_private(self.module_id, {"fl41_notch_active": bool(active)})
        return {"fl41_notch_active": bool(active)}

    def on_detach(self) -> None:
        super().on_detach()
        self.sandbox.write_private(
            self.module_id,
            {
                "no_deception_ring": {
                    "visible_360": True,
                    "state": "IDLE_SEPARATE",
                    "shutter_open": False,
                    "mic_muted": True,
                    "hidden_telemetry": False,
                }
            },
        )

    def safety_status(self) -> dict[str, Any]:
        state = self.sandbox.read_private(self.module_id)
        ring = state.get("no_deception_ring", {})
        gains = state.get("eq_gains_db", [])
        eq_ok = all(self.EQ_MIN_DB <= float(g) <= self.EQ_MAX_DB for g in gains)
        ring_ok = bool(ring.get("visible_360", False)) and ring.get("hidden_telemetry") is False
        last_braille = state.get("last_braille", {})
        return {
            "module_id": self.module_id,
            "spectral_nm": dict(self.SPECTRAL_BANDS_NM),
            "braille_cells": int(last_braille.get("cell_count", 0)),
            "braille_text": str(last_braille.get("braille_text", "")),
            "eq_within_bounds": eq_ok,
            "no_deception_ring_ok": ring_ok,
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
        payload = inputs if isinstance(inputs, dict) else {}
        if self.mode == OperatingMode.TOGETHER:
            self.sandbox.drain_bus_inbox(self.module_id)

        if "eq_gains_db" in payload:
            self.set_eq_gains(list(payload["eq_gains_db"]))
        if "fl41_notch_active" in payload:
            self.set_fl41_notch(bool(payload["fl41_notch_active"]))

        default_label = "TOG" if self.mode == OperatingMode.TOGETHER else "SEP"
        label = str(payload.get("braille_text", default_label))
        self.encode_braille_2x4(label, mode_indicator=(self.mode == OperatingMode.TOGETHER))

        ring_state = {
            "visible_360": True,
            "state": "ACTIVE_TOGETHER" if self.mode == OperatingMode.TOGETHER else "IDLE_SEPARATE",
            "shutter_open": bool(payload.get("shutter_open", self.mode == OperatingMode.TOGETHER)),
            "mic_muted": bool(payload.get("mic_muted", self.mode == OperatingMode.SEPARATE)),
            "hidden_telemetry": False,
        }
        self.sandbox.write_private(self.module_id, {"no_deception_ring": ring_state})
        self.sandbox.increment_step(self.module_id)
        return self.get_snapshot()


class TorsoHubModule(BaseJewelryModule):
    """Modular Torso Hub: 7-port power/bus distribution tree and load-balancing diagnostics."""

    def __init__(self, module_id: str = "torso_hub") -> None:
        spec = MODULE_SPECS["torso_hub"]
        super().__init__(
            module_id=module_id,
            module_type=str(spec["module_type"]),
            preferred_port=None,
            nominal_power_mw=float(spec["nominal_power_mw"]),
            nominal_current_ma=float(spec["nominal_current_ma"]),
            initial_state={
                "port_allocations_mw": {port_id: 0.0 for port_id in TORSO_HUB_PORTS},
                "tripped_ports": [],
                "total_power_mw": float(spec["nominal_power_mw"]),
                "power_budget_ok": True,
                "load_balance_index": 1.0,
            },
            cad_part=str(spec["cad_part"]),
            description=str(spec["description"]),
            safety_bounds=dict(spec["safety_bounds"]),
        )

    def evaluate_distribution(
        self,
        port_allocations_mw: dict[str, float],
        interlocks: dict[str, bool],
    ) -> dict[str, Any]:
        allocs: dict[str, float] = {}
        currents_ma: dict[str, float] = {}
        tripped: list[str] = []

        for port_id in TORSO_HUB_PORTS:
            mw = float(port_allocations_mw.get(port_id, 0.0))
            if mw < 0.0 or not math.isfinite(mw):
                raise ValueError(f"Invalid port allocation for {port_id!r}: {mw!r}")
            ma = round(mw / BUS_VOLTAGE_V, 4)
            interlock_ok = bool(interlocks.get(port_id, False))
            if mw > PORT_POWER_LIMIT_MW or (mw > 0.0 and not interlock_ok):
                tripped.append(port_id)
            allocs[port_id] = round(mw, 4)
            currents_ma[port_id] = ma

        total_mw = round(self.nominal_power_mw + sum(allocs.values()), 4)
        total_ma = round(total_mw / BUS_VOLTAGE_V, 4)
        active_vals = [v for v in allocs.values() if v > 0.0]
        if len(active_vals) >= 2:
            mean_v = sum(active_vals) / len(active_vals)
            var = sum((v - mean_v) ** 2 for v in active_vals) / len(active_vals)
            std = math.sqrt(var)
            load_balance_index = round(max(0.0, 1.0 - (std / max(mean_v, 1.0))), 4)
        else:
            load_balance_index = 1.0

        power_budget_ok = (total_mw <= HUB_TOTAL_POWER_BUDGET_MW) and (len(tripped) == 0)
        result = {
            "port_allocations_mw": allocs,
            "port_currents_ma": currents_ma,
            "tripped_ports": tripped,
            "total_power_mw": total_mw,
            "total_current_ma": total_ma,
            "hub_budget_mw": HUB_TOTAL_POWER_BUDGET_MW,
            "power_budget_ok": power_budget_ok,
            "load_balance_index": load_balance_index,
        }
        self.sandbox.write_private(self.module_id, result)
        return copy.deepcopy(result)

    def safety_status(self) -> dict[str, Any]:
        state = self.sandbox.read_private(self.module_id)
        return {
            "module_id": self.module_id,
            "power_budget_ok": bool(state.get("power_budget_ok", True)),
            "tripped_ports": list(state.get("tripped_ports", [])),
            "total_power_mw": float(state.get("total_power_mw", self.nominal_power_mw)),
            "load_balance_index": float(state.get("load_balance_index", 1.0)),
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
        payload = inputs if isinstance(inputs, dict) else {}
        allocs = payload.get(
            "port_allocations_mw",
            self.sandbox.read_private(self.module_id).get("port_allocations_mw", {}),
        )
        interlocks = payload.get(
            "interlocks",
            {port_id: (float(allocs.get(port_id, 0.0)) > 0.0) for port_id in TORSO_HUB_PORTS},
        )
        self.evaluate_distribution(dict(allocs), dict(interlocks))
        self.sandbox.increment_step(self.module_id)
        return self.get_snapshot()


class SpinalCPGModule(BaseJewelryModule):
    """Spinal CPG Core Spine: coupled discrete-step Kuramoto rhythmogenesis oscillators."""

    OSCILLATOR_NAMES: tuple[str, ...] = ("arm_l", "arm_r", "leg_l", "leg_r")
    TARGET_OFFSETS: tuple[float, ...] = (0.0, math.pi, math.pi, 0.0)

    def __init__(self, module_id: str = "spinal_cpg") -> None:
        spec = MODULE_SPECS["spinal_cpg"]
        super().__init__(
            module_id=module_id,
            module_type=str(spec["module_type"]),
            preferred_port=spec["preferred_port"],
            nominal_power_mw=float(spec["nominal_power_mw"]),
            nominal_current_ma=float(spec["nominal_current_ma"]),
            initial_state={
                "phases_rad": list(self.TARGET_OFFSETS),
                "channels": {name: 0.0 for name in self.OSCILLATOR_NAMES},
                "frequency_hz": 1.0,
                "amplitude": 0.35,
                "dt_s": 0.02,
                "frequency_clamped": False,
                "amplitude_clamped": False,
                "coupling_gain": 0.0,
            },
            cad_part=str(spec["cad_part"]),
            description=str(spec["description"]),
            safety_bounds=dict(spec["safety_bounds"]),
        )

    def on_detach(self) -> None:
        super().on_detach()
        state = self.sandbox.read_private(self.module_id)
        raw_amp = float(state.get("amplitude", SPINAL_CPG_SEPARATE_AMP_CAP))
        clamped_amp = round(
            max(SPINAL_CPG_AMP_MIN, min(raw_amp, SPINAL_CPG_SEPARATE_AMP_CAP)),
            6,
        )
        raw_channels = state.get("channels", {})
        clamped_channels = {
            str(k): round(
                max(-SPINAL_CPG_SEPARATE_AMP_CAP, min(float(v), SPINAL_CPG_SEPARATE_AMP_CAP)),
                6,
            )
            for k, v in raw_channels.items()
        }
        self.sandbox.write_private(
            self.module_id,
            {
                "amplitude": clamped_amp,
                "amplitude_clamped": (
                    bool(state.get("amplitude_clamped", False)) or (clamped_amp != raw_amp)
                ),
                "coupling_gain": 0.0,
                "channels": clamped_channels,
            },
        )

    def safety_status(self) -> dict[str, Any]:
        state = self.sandbox.read_private(self.module_id)
        freq = float(state.get("frequency_hz", 1.0))
        amp = float(state.get("amplitude", 0.0))
        max_allowed_amp = (
            SPINAL_CPG_SEPARATE_AMP_CAP
            if self.mode == OperatingMode.SEPARATE
            else SPINAL_CPG_AMP_MAX
        )
        channels = state.get("channels", {})
        channels_ok = all(
            abs(float(val)) <= max_allowed_amp + 1e-9
            for val in channels.values()
        )
        within_clamps = (
            SPINAL_CPG_FREQ_MIN_HZ <= freq <= SPINAL_CPG_FREQ_MAX_HZ
            and SPINAL_CPG_AMP_MIN <= amp <= max_allowed_amp
            and channels_ok
        )
        return {
            "module_id": self.module_id,
            "frequency_hz": freq,
            "amplitude": amp,
            "max_allowed_amplitude": max_allowed_amp,
            "within_clamps": within_clamps,
            "spinal_cpg_clamps_ok": within_clamps,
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
        payload = inputs if isinstance(inputs, dict) else {}
        if isinstance(bus_inputs, dict):
            payload = {**payload, **bus_inputs}
        if self.mode == OperatingMode.TOGETHER:
            self.sandbox.drain_bus_inbox(self.module_id)

        raw_freq = float(payload.get("frequency_hz", 1.0))
        default_amp = 0.6 if self.mode == OperatingMode.TOGETHER else SPINAL_CPG_SEPARATE_AMP_CAP
        raw_amp = float(payload.get("amplitude", default_amp))
        raw_dt = float(payload.get("dt_s", 0.02))
        if not (math.isfinite(raw_freq) and math.isfinite(raw_amp) and math.isfinite(raw_dt)):
            raise ValueError("Spinal CPG inputs must be finite numbers")

        freq_hz = max(SPINAL_CPG_FREQ_MIN_HZ, min(SPINAL_CPG_FREQ_MAX_HZ, raw_freq))
        freq_clamped = freq_hz != raw_freq

        amp_ceiling = (
            SPINAL_CPG_AMP_MAX
            if self.mode == OperatingMode.TOGETHER
            else SPINAL_CPG_SEPARATE_AMP_CAP
        )
        amp = max(SPINAL_CPG_AMP_MIN, min(amp_ceiling, raw_amp))
        amp_clamped = amp != raw_amp

        dt_s = max(SPINAL_CPG_DT_MIN_S, min(SPINAL_CPG_DT_MAX_S, raw_dt))
        k_couple = 0.85 if self.mode == OperatingMode.TOGETHER else 0.0

        state = self.sandbox.read_private(self.module_id)
        phases = [float(p) for p in state["phases_rad"]]
        n = len(phases)
        next_phases: list[float] = []
        channels: dict[str, float] = {}

        for i, name in enumerate(self.OSCILLATOR_NAMES):
            coupling = 0.0
            for j in range(n):
                coupling += math.sin(
                    (phases[j] - phases[i])
                    - (self.TARGET_OFFSETS[j] - self.TARGET_OFFSETS[i])
                )
            dtheta = 2.0 * math.pi * freq_hz + (k_couple / float(n)) * coupling
            theta_next = (phases[i] + dtheta * dt_s) % (2.0 * math.pi)
            next_phases.append(round(theta_next, 6))
            channels[name] = round(amp * math.sin(theta_next), 6)

        self.sandbox.write_private(
            self.module_id,
            {
                "phases_rad": next_phases,
                "channels": channels,
                "frequency_hz": round(freq_hz, 6),
                "amplitude": round(amp, 6),
                "dt_s": round(dt_s, 6),
                "frequency_clamped": freq_clamped,
                "amplitude_clamped": amp_clamped,
                "coupling_gain": k_couple,
            },
        )
        self.sandbox.increment_step(self.module_id)
        return self.get_snapshot()


class GentleTouchArmModule(BaseJewelryModule):
    """Gentle-Touch Arm (L/R): passive 1.5-3.0 N force-capped tactile compliance."""

    ENGAGEMENT_THRESHOLD_N = ARM_FORCE_MIN_N
    PASSIVE_FORCE_CAP_N = ARM_FORCE_MAX_N
    COMPLIANCE_K_N_MM = ARM_COMPLIANCE_K_N_MM

    def __init__(self, side: str = "left", module_id: str | None = None) -> None:
        side_norm = side.lower()
        if side_norm not in ("left", "right"):
            raise ValueError(f"Arm side must be 'left' or 'right', got {side!r}")
        key = f"arm_{side_norm}"
        spec = MODULE_SPECS[key]
        super().__init__(
            module_id=module_id or key,
            module_type=str(spec["module_type"]),
            preferred_port=spec["preferred_port"],
            nominal_power_mw=float(spec["nominal_power_mw"]),
            nominal_current_ma=float(spec["nominal_current_ma"]),
            initial_state={
                "side": side_norm,
                "last_contact": {
                    "requested_force_n": 0.0,
                    "output_force_n": 0.0,
                    "engaged": False,
                    "relief_tripped": False,
                    "safe_capped": True,
                    "deflection_mm": 0.0,
                },
                "relief_trip_count": 0,
                "max_seen_force_n": 0.0,
            },
            cad_part=str(spec["cad_part"]),
            description=str(spec["description"]),
            safety_bounds=dict(spec["safety_bounds"]),
        )

    def apply_tactile_contact(self, requested_force_n: float) -> dict[str, Any]:
        req = float(requested_force_n)
        if req < 0.0 or not math.isfinite(req):
            raise ValueError(f"requested_force_n must be finite and >= 0.0, got {requested_force_n!r}")

        engaged = req >= self.ENGAGEMENT_THRESHOLD_N
        relief_tripped = req > self.PASSIVE_FORCE_CAP_N
        output_force_n = round(min(req, self.PASSIVE_FORCE_CAP_N), 4)
        deflection_mm = round(output_force_n / self.COMPLIANCE_K_N_MM, 4)

        contact = {
            "requested_force_n": round(req, 4),
            "output_force_n": output_force_n,
            "engaged": engaged,
            "relief_tripped": relief_tripped,
            "safe_capped": True,
            "deflection_mm": deflection_mm,
            "executed": False,
            "medical_device_cleared": False,
            "clinical_action_authorized": False,
            "non_clinical_notice": NON_CLINICAL_NOTICE,
        }

        state = self.sandbox.read_private(self.module_id)
        trip_count = int(state.get("relief_trip_count", 0)) + (1 if relief_tripped else 0)
        max_seen = max(float(state.get("max_seen_force_n", 0.0)), output_force_n)
        self.sandbox.write_private(
            self.module_id,
            {
                "last_contact": contact,
                "relief_trip_count": trip_count,
                "max_seen_force_n": max_seen,
            },
        )
        return copy.deepcopy(contact)

    def safety_status(self) -> dict[str, Any]:
        state = self.sandbox.read_private(self.module_id)
        last = state.get("last_contact", {})
        out_f = float(last.get("output_force_n", 0.0))
        safe_capped = bool(last.get("safe_capped", True)) and out_f <= self.PASSIVE_FORCE_CAP_N
        return {
            "module_id": self.module_id,
            "force_n": out_f,
            "safe_capped": safe_capped,
            "within_1_5_to_3_0_n": (
                0.0 <= out_f <= self.PASSIVE_FORCE_CAP_N
                and (not bool(last.get("engaged", False)) or out_f >= self.ENGAGEMENT_THRESHOLD_N)
            ),
            "relief_trip_count": int(state.get("relief_trip_count", 0)),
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
        payload = inputs if isinstance(inputs, dict) else {}
        if isinstance(bus_inputs, dict):
            payload = {**payload, **bus_inputs}
        if self.mode == OperatingMode.TOGETHER:
            self.sandbox.drain_bus_inbox(self.module_id)

        req_force = float(payload.get("requested_force_n", 2.0))
        self.apply_tactile_contact(req_force)
        self.sandbox.increment_step(self.module_id)
        return self.get_snapshot()


class AssistiveStrideLegModule(BaseJewelryModule):
    """Assistive Stride Leg (L/R): growth-adjustable passive energy-return module."""

    DETENT_MIN = LEG_DETENT_MIN
    DETENT_MAX = LEG_DETENT_MAX
    BASE_LENGTH_MM = LEG_BASE_LENGTH_MM
    DETENT_STEP_MM = LEG_DETENT_STEP_MM
    STIFFNESS_MIN_N_MM = LEG_STIFFNESS_MIN_N_MM
    STIFFNESS_MAX_N_MM = LEG_STIFFNESS_MAX_N_MM
    EFFICIENCY_MIN = LEG_EFFICIENCY_MIN
    EFFICIENCY_MAX = LEG_EFFICIENCY_MAX
    MAX_COMPRESSION_MM = LEG_MAX_COMPRESSION_MM

    def __init__(
        self,
        side: str = "left",
        *,
        detent_index: int = 2,
        stiffness_n_mm: float = 5.5,
        return_efficiency: float = 0.78,
        module_id: str | None = None,
    ) -> None:
        side_norm = side.lower()
        if side_norm not in ("left", "right"):
            raise ValueError(f"Leg side must be 'left' or 'right', got {side!r}")
        if not (self.DETENT_MIN <= int(detent_index) <= self.DETENT_MAX):
            raise ValueError(f"detent_index must be in [{self.DETENT_MIN}, {self.DETENT_MAX}]")
        if not (self.STIFFNESS_MIN_N_MM <= float(stiffness_n_mm) <= self.STIFFNESS_MAX_N_MM):
            raise ValueError(
                f"stiffness_n_mm must be in [{self.STIFFNESS_MIN_N_MM}, {self.STIFFNESS_MAX_N_MM}]"
            )
        if not (self.EFFICIENCY_MIN <= float(return_efficiency) <= self.EFFICIENCY_MAX):
            raise ValueError(
                f"return_efficiency must be in [{self.EFFICIENCY_MIN}, {self.EFFICIENCY_MAX}]"
            )

        key = f"leg_{side_norm}"
        spec = MODULE_SPECS[key]
        eff_len = self.BASE_LENGTH_MM + int(detent_index) * self.DETENT_STEP_MM
        super().__init__(
            module_id=module_id or key,
            module_type=str(spec["module_type"]),
            preferred_port=spec["preferred_port"],
            nominal_power_mw=float(spec["nominal_power_mw"]),
            nominal_current_ma=float(spec["nominal_current_ma"]),
            initial_state={
                "side": side_norm,
                "detent_index": int(detent_index),
                "effective_length_mm": eff_len,
                "stiffness_n_mm": float(stiffness_n_mm),
                "return_efficiency": float(return_efficiency),
                "last_stride": {
                    "compression_mm": 0.0,
                    "compression_clamped": False,
                    "stored_energy_j": 0.0,
                    "returned_energy_j": 0.0,
                    "peak_force_n": 0.0,
                    "energy_bounds_ok": True,
                },
            },
            cad_part=str(spec["cad_part"]),
            description=str(spec["description"]),
            safety_bounds=dict(spec["safety_bounds"]),
        )

    def set_growth_detent(self, detent_index: int) -> dict[str, Any]:
        idx = int(detent_index)
        if not (self.DETENT_MIN <= idx <= self.DETENT_MAX):
            raise ValueError(f"detent_index must be in 0..7, got {detent_index!r}")
        eff_len = self.BASE_LENGTH_MM + idx * self.DETENT_STEP_MM
        self.sandbox.write_private(
            self.module_id,
            {"detent_index": idx, "effective_length_mm": eff_len},
        )
        return {"detent_index": idx, "effective_length_mm": eff_len}

    def simulate_stride_compression(self, compression_mm: float) -> dict[str, Any]:
        comp = float(compression_mm)
        if comp < 0.0 or not math.isfinite(comp):
            raise ValueError(f"compression_mm must be finite and >= 0.0, got {compression_mm!r}")
        clamped_mm = min(comp, self.MAX_COMPRESSION_MM)
        compression_clamped = clamped_mm != comp

        state = self.sandbox.read_private(self.module_id)
        k_n_mm = float(state["stiffness_n_mm"])
        eff = float(state["return_efficiency"])
        x_m = clamped_mm / 1000.0
        k_n_m = k_n_mm * 1000.0
        stored_j = round(0.5 * k_n_m * (x_m ** 2), 6)
        returned_j = round(stored_j * eff, 6)
        peak_force_n = round(k_n_mm * clamped_mm, 4)
        bounds_ok = (0.0 <= returned_j <= stored_j) and (
            self.EFFICIENCY_MIN <= eff <= self.EFFICIENCY_MAX
        )
        stride = {
            "compression_mm": round(clamped_mm, 4),
            "compression_clamped": compression_clamped,
            "stored_energy_j": stored_j,
            "returned_energy_j": returned_j,
            "peak_force_n": peak_force_n,
            "energy_bounds_ok": bounds_ok,
            "executed": False,
            "medical_device_cleared": False,
            "clinical_action_authorized": False,
            "non_clinical_notice": NON_CLINICAL_NOTICE,
        }
        self.sandbox.write_private(self.module_id, {"last_stride": stride})
        return copy.deepcopy(stride)

    def safety_status(self) -> dict[str, Any]:
        state = self.sandbox.read_private(self.module_id)
        detent = int(state["detent_index"])
        stiff = float(state["stiffness_n_mm"])
        eff = float(state["return_efficiency"])
        last = state.get("last_stride", {})
        within_bounds = (
            self.DETENT_MIN <= detent <= self.DETENT_MAX
            and self.STIFFNESS_MIN_N_MM <= stiff <= self.STIFFNESS_MAX_N_MM
            and self.EFFICIENCY_MIN <= eff <= self.EFFICIENCY_MAX
            and bool(last.get("energy_bounds_ok", True))
            and float(last.get("returned_energy_j", 0.0)) <= float(last.get("stored_energy_j", 0.0))
        )
        return {
            "module_id": self.module_id,
            "growth_slot": detent,
            "effective_length_mm": float(state["effective_length_mm"]),
            "stiffness_n_per_mm": stiff,
            "energy_return_efficiency": eff,
            "within_bounds": within_bounds,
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
        payload = inputs if isinstance(inputs, dict) else {}
        if isinstance(bus_inputs, dict):
            payload = {**payload, **bus_inputs}
        if self.mode == OperatingMode.TOGETHER:
            self.sandbox.drain_bus_inbox(self.module_id)

        if "detent_index" in payload:
            self.set_growth_detent(int(payload["detent_index"]))
        comp_mm = float(payload.get("compression_mm", 12.0))
        self.simulate_stride_compression(comp_mm)
        self.sandbox.increment_step(self.module_id)
        return self.get_snapshot()
