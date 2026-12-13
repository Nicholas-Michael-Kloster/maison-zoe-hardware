"""Strict Together vs. Separate state isolation, lease registry, and BaseJewelryModule."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

from .constants import (
    GOVERNANCE_FLAGS_TEMPLATE,
    NON_CLINICAL_NOTICE,
    OperatingMode,
    TwistLockState,
    get_governance_flags,
)
from .receipts import sha256_canonical


class IsolationViolationError(PermissionError):
    """Raised on unauthorized cross-boundary access or bus usage in SEPARATE mode."""


class LeaseRevokedError(PermissionError):
    """Raised when a revoked, expired, or mismatched LeaseToken is presented."""


@dataclass(frozen=True)
class LeaseToken:
    token_id: str
    module_id: str
    port_id: str
    session_epoch: int
    issued_seq: int


class LeaseRegistry:
    """Single source of truth for active and revoked bus lease tokens."""

    def __init__(self) -> None:
        self._seq: int = 0
        self._active_by_token: dict[str, LeaseToken] = {}
        self._port_to_token: dict[str, str] = {}
        self._module_to_token: dict[str, str] = {}
        self._revoked_tokens: set[str] = set()

    def issue_lease(self, module_id: str, port_id: str, session_epoch: int) -> LeaseToken:
        self.revoke_for_port(port_id)
        self.revoke_for_module(module_id)
        self._seq += 1
        token_id = f"lease-{port_id}-{module_id}-e{session_epoch}-s{self._seq}"
        token = LeaseToken(
            token_id=token_id,
            module_id=module_id,
            port_id=port_id,
            session_epoch=session_epoch,
            issued_seq=self._seq,
        )
        self._active_by_token[token_id] = token
        self._port_to_token[port_id] = token_id
        self._module_to_token[module_id] = token_id
        return token

    def _revoke_token_id(self, token_id: str | None) -> str | None:
        if not token_id:
            return None
        tok = self._active_by_token.pop(token_id, None)
        if tok is not None:
            if self._port_to_token.get(tok.port_id) == token_id:
                self._port_to_token.pop(tok.port_id, None)
            if self._module_to_token.get(tok.module_id) == token_id:
                self._module_to_token.pop(tok.module_id, None)
        self._revoked_tokens.add(token_id)
        return token_id

    def revoke_for_port(self, port_id: str) -> str | None:
        token_id = self._port_to_token.pop(port_id, None)
        return self._revoke_token_id(token_id)

    def revoke_for_module(self, module_id: str) -> str | None:
        token_id = self._module_to_token.pop(module_id, None)
        return self._revoke_token_id(token_id)

    def has_active_for_port(self, port_id: str) -> bool:
        token_id = self._port_to_token.get(port_id)
        return bool(token_id and token_id in self._active_by_token)

    def is_active(
        self,
        token: LeaseToken | str | None,
        module_id: str | None = None,
        port_id: str | None = None,
        session_epoch: int | None = None,
    ) -> bool:
        if token is None:
            return False
        token_id = token.token_id if isinstance(token, LeaseToken) else str(token)
        if token_id in self._revoked_tokens:
            return False
        active = self._active_by_token.get(token_id)
        if active is None:
            return False
        if isinstance(token, LeaseToken) and token != active:
            return False
        if module_id is not None and active.module_id != module_id:
            return False
        if port_id is not None and active.port_id != port_id:
            return False
        if session_epoch is not None and active.session_epoch != session_epoch:
            return False
        return True

    def require_active(
        self,
        token: LeaseToken | str | None,
        module_id: str,
        port_id: str | None = None,
        session_epoch: int | None = None,
    ) -> LeaseToken:
        if not self.is_active(
            token, module_id=module_id, port_id=port_id, session_epoch=session_epoch
        ):
            raise LeaseRevokedError(
                f"Lease token invalid or revoked for module={module_id!r}, port={port_id!r}"
            )
        token_id = token.token_id if isinstance(token, LeaseToken) else str(token)
        return self._active_by_token[token_id]


class ModuleSandbox:
    """Strictly isolated per-module compartment with deep-copy boundary enforcement."""

    def __init__(
        self,
        module_id: str,
        module_type: str,
        initial_state: dict[str, Any] | None = None,
    ) -> None:
        self.module_id = module_id
        self.module_type = module_type
        self._session_epoch: int = 1
        self._mode: OperatingMode = OperatingMode.SEPARATE
        self._bound_port_id: str | None = None
        self._active_lease_id: str | None = None
        self._private_state: dict[str, Any] = copy.deepcopy(initial_state or {})
        self._scratchpad: list[dict[str, Any]] = []
        self._bus_inbox: list[dict[str, Any]] = []
        self._step_count: int = 0

    @property
    def session_epoch(self) -> int:
        return self._session_epoch

    @property
    def mode(self) -> OperatingMode:
        return self._mode

    @property
    def bound_port_id(self) -> str | None:
        return self._bound_port_id

    @property
    def active_lease_id(self) -> str | None:
        return self._active_lease_id

    @property
    def step_count(self) -> int:
        return self._step_count

    def _assert_self(self, caller_id: str) -> None:
        if caller_id != self.module_id:
            raise IsolationViolationError(
                f"Cross-boundary access denied: {caller_id!r} cannot access sandbox of {self.module_id!r}"
            )

    def read_private(self, caller_id: str) -> dict[str, Any]:
        self._assert_self(caller_id)
        return copy.deepcopy(self._private_state)

    def write_private(self, caller_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        self._assert_self(caller_id)
        if not isinstance(updates, dict):
            raise TypeError("updates must be a dict")
        for k, v in updates.items():
            self._private_state[k] = copy.deepcopy(v)
        return copy.deepcopy(self._private_state)

    def increment_step(self, caller_id: str) -> int:
        self._assert_self(caller_id)
        self._step_count += 1
        return self._step_count

    def append_scratchpad(self, caller_id: str, entry: dict[str, Any]) -> None:
        self._assert_self(caller_id)
        self._scratchpad.append(copy.deepcopy(entry))

    def read_scratchpad(self, caller_id: str) -> list[dict[str, Any]]:
        self._assert_self(caller_id)
        return copy.deepcopy(self._scratchpad)

    def state_hash(self) -> str:
        return sha256_canonical(
            {
                "module_id": self.module_id,
                "module_type": self.module_type,
                "session_epoch": self._session_epoch,
                "mode": self._mode.value,
                "step_count": self._step_count,
                "private_state": self._private_state,
            }
        )

    def public_summary(self) -> dict[str, Any]:
        return {
            "module_id": self.module_id,
            "module_type": self.module_type,
            "mode": self._mode.value,
            "session_epoch": self._session_epoch,
            "step_count": self._step_count,
            "bound_port_id": self._bound_port_id,
            "state_hash": self.state_hash(),
        }

    def bind_together(self, port_id: str, lease_token: LeaseToken) -> None:
        expected_epoch = self._session_epoch + 1
        if lease_token.module_id != self.module_id or lease_token.port_id != port_id:
            raise LeaseRevokedError("LeaseToken module_id/port_id mismatch on bind_together")
        if lease_token.session_epoch != expected_epoch:
            raise LeaseRevokedError(
                f"LeaseToken epoch {lease_token.session_epoch} != expected {expected_epoch}"
            )
        self._session_epoch = expected_epoch
        self._mode = OperatingMode.TOGETHER
        self._bound_port_id = port_id
        self._active_lease_id = lease_token.token_id
        self._bus_inbox.clear()

    def detach_to_separate(self) -> None:
        self._session_epoch += 1
        self._mode = OperatingMode.SEPARATE
        self._bound_port_id = None
        self._active_lease_id = None
        self._bus_inbox.clear()

    def deliver_bus_payload(self, packet_dict: dict[str, Any], registry: LeaseRegistry) -> None:
        if self._mode != OperatingMode.TOGETHER or self._active_lease_id is None:
            raise LeaseRevokedError(
                f"Cannot deliver bus packet to {self.module_id!r} in {self._mode.value} mode"
            )
        registry.require_active(
            self._active_lease_id,
            module_id=self.module_id,
            port_id=self._bound_port_id,
            session_epoch=self._session_epoch,
        )
        self._bus_inbox.append(copy.deepcopy(packet_dict))

    def peek_bus_inbox_count(self) -> int:
        return len(self._bus_inbox)

    def drain_bus_inbox(self, caller_id: str) -> list[dict[str, Any]]:
        self._assert_self(caller_id)
        if self._mode != OperatingMode.TOGETHER or self._active_lease_id is None:
            self._bus_inbox.clear()
            return []
        items = copy.deepcopy(self._bus_inbox)
        self._bus_inbox.clear()
        return items


class BaseJewelryModule:
    """Base class enforcing sandboxed state and Together/Separate lifecycle for all modules."""

    def __init__(
        self,
        *,
        module_id: str,
        module_type: str,
        preferred_port: str | None,
        nominal_power_mw: float,
        nominal_current_ma: float,
        initial_state: dict[str, Any] | None = None,
        cad_part: str = "limb_spine_coupler_ring",
        description: str = "",
        safety_bounds: dict[str, Any] | None = None,
    ) -> None:
        self.module_id = module_id
        self.module_type = module_type
        self.preferred_port = preferred_port
        self.nominal_power_mw = float(nominal_power_mw)
        self.nominal_current_ma = float(nominal_current_ma)
        self.cad_part = cad_part
        self.description = description
        self._safety_bounds = copy.deepcopy(safety_bounds or {})
        self.sandbox = ModuleSandbox(
            module_id=module_id,
            module_type=module_type,
            initial_state=initial_state,
        )
        self._lease_token: LeaseToken | None = None

    @property
    def mode(self) -> OperatingMode:
        return self.sandbox.mode

    @property
    def session_epoch(self) -> int:
        return self.sandbox.session_epoch

    @property
    def lease_token(self) -> LeaseToken | None:
        return self._lease_token

    def prepare_together_epoch(self) -> int:
        return self.sandbox.session_epoch + 1

    def on_twist_lock(self, port_id: str, lease_token: LeaseToken) -> None:
        self.sandbox.bind_together(port_id, lease_token)
        self._lease_token = lease_token

    def on_attach(self, port_id: str, lease_token: LeaseToken) -> None:
        self.on_twist_lock(port_id, lease_token)

    def on_detach(self) -> None:
        self._lease_token = None
        self.sandbox.detach_to_separate()

    def _validate_step_isolation(
        self,
        bus_inputs: Any = None,
        lease_token: LeaseToken | str | None = None,
    ) -> None:
        if self.mode == OperatingMode.SEPARATE:
            if lease_token is not None or bus_inputs is not None:
                raise IsolationViolationError(
                    f"Module {self.module_id!r} in SEPARATE mode rejects bus inputs or lease tokens"
                )
            return

        # OperatingMode.TOGETHER
        if self._lease_token is None:
            raise LeaseRevokedError(f"Module {self.module_id!r} has no active TOGETHER lease")
        if bus_inputs is not None or lease_token is not None:
            if lease_token is None:
                raise LeaseRevokedError(
                    f"Module {self.module_id!r} requires valid lease_token for bus inputs"
                )
            if isinstance(lease_token, LeaseToken):
                matches = lease_token == self._lease_token
            else:
                matches = str(lease_token) == self._lease_token.token_id
            if not matches:
                raise LeaseRevokedError(
                    f"Invalid or revoked lease token for module {self.module_id!r}"
                )

    def get_snapshot(self) -> dict[str, Any]:
        return {
            "module_id": self.module_id,
            "module_type": self.module_type,
            "preferred_port": self.preferred_port,
            "mode": self.mode.value,
            "session_epoch": self.session_epoch,
            "bound_port_id": self.sandbox.bound_port_id,
            "step_count": self.sandbox.step_count,
            "state": self.sandbox.read_private(self.module_id),
            "state_hash": self.sandbox.state_hash(),
            "safety_status": self.safety_status(),
            "governance_flags": get_governance_flags(),
            "non_clinical_notice": NON_CLINICAL_NOTICE,
        }

    def get_descriptor(self) -> dict[str, Any]:
        return {
            "module_id": self.module_id,
            "module_type": self.module_type,
            "preferred_port": self.preferred_port,
            "nominal_power_mw": self.nominal_power_mw,
            "nominal_current_ma": self.nominal_current_ma,
            "cad_part": self.cad_part,
            "description": self.description,
            "safety_bounds": copy.deepcopy(self._safety_bounds),
            "governance_flags": dict(GOVERNANCE_FLAGS_TEMPLATE),
            "non_clinical_notice": NON_CLINICAL_NOTICE,
        }

    def safety_status(self) -> dict[str, Any]:
        return {
            "module_id": self.module_id,
            "safe": True,
            "governance_flags": get_governance_flags(),
        }

    def step(
        self,
        inputs: dict[str, Any] | int | None = None,
        bus_inputs: Any = None,
        *,
        lease_token: LeaseToken | str | None = None,
    ) -> dict[str, Any]:
        raise NotImplementedError("Subclasses must implement step()")


def verify_isolation(hub_controller: Any, modules: Any) -> dict[str, Any]:
    """Verify strict separation invariants across hub ports and module sandboxes."""
    violations: list[str] = []
    mod_list = list(modules)
    state_ids: dict[int, str] = {}

    for mod in mod_list:
        sb = mod.sandbox
        obj_id = id(sb._private_state)
        if obj_id in state_ids:
            violations.append(
                f"Aliased _private_state object between {state_ids[obj_id]} and {mod.module_id}"
            )
        state_ids[obj_id] = mod.module_id

        if sb.mode == OperatingMode.SEPARATE:
            if sb.active_lease_id is not None:
                violations.append(
                    f"Detached module {mod.module_id} still holds active_lease_id={sb.active_lease_id}"
                )
            if sb.bound_port_id is not None:
                violations.append(
                    f"Detached module {mod.module_id} still bound to port {sb.bound_port_id}"
                )
            if sb.peek_bus_inbox_count() != 0:
                violations.append(
                    f"Detached module {mod.module_id} has non-empty _bus_inbox"
                )
            if mod.lease_token is not None:
                violations.append(
                    f"Detached module {mod.module_id} still retains _lease_token reference"
                )

    checked_ports = 0
    for port_id, port in hub_controller.ports.items():
        checked_ports += 1
        if port.twist_state == TwistLockState.DETACHED:
            if port.module_id is not None or port.lease_token_id is not None:
                violations.append(
                    f"DETACHED port {port_id} retains module/lease metadata"
                )
            if port.residual_cache:
                violations.append(
                    f"DETACHED port {port_id} retains non-empty residual_cache"
                )
            if hub_controller.port_queue_depth(port_id) != 0:
                violations.append(
                    f"DETACHED port {port_id} retains queued bus packets"
                )
            if hub_controller.lease_registry.has_active_for_port(port_id):
                violations.append(
                    f"DETACHED port {port_id} still has active lease in LeaseRegistry"
                )

    return {
        "isolation_verified": len(violations) == 0,
        "checked_modules": len(mod_list),
        "checked_ports": checked_ports,
        "violations": violations,
    }
