"""Pure-stdlib unit and adversarial tests for jewelry_case_os (Milestone M1)."""

from __future__ import annotations

import ast
import contextlib
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from jewelry_case_os import (
    ARM_FORCE_MAX_N,
    ARM_FORCE_MIN_N,
    BAYONET_COLLAR_OD_MM,
    BAYONET_HARD_STOP_DEG,
    BAYONET_STANDARD_ID,
    BAYONET_TWIST_ANGLE_DEG,
    BOOK_CLUB_SCENARIOS,
    HUB_TOTAL_CURRENT_BUDGET_MA,
    HUB_TOTAL_POWER_BUDGET_MW,
    NON_CLINICAL_NOTICE,
    OFFLINE_ALLOWED_TIERS,
    POLITICS_OF_BUGS_SCENARIOS,
    PORT_PTC_CURRENT_LIMIT_MA,
    SISTERS_GRID,
    TORSO_HUB_PORTS,
    AssistiveStrideLegModule,
    BrainPuckModule,
    BusError,
    GentleTouchArmModule,
    HeadDomeModule,
    InterlockError,
    IsolationViolationError,
    JewelryCaseSystem,
    LeaseRevokedError,
    OperatingMode,
    PortTypeError,
    PowerBudgetError,
    ReceiptLedger,
    SpinalCPGModule,
    TorsoHubController,
    TorsoHubModule,
    TwistLockState,
    build_receipt,
    canonical_json,
    evaluate_mono_verdict,
    export_web_bundle,
    get_governance_flags,
    hex_distance,
    hex_neighbors,
    hex_shortest_path,
    route_kloster_stem,
    select_council,
    verify_receipt,
    verify_receipt_chain,
)
from jewelry_case_os.__main__ import main as cli_main
from jewelry_case_os.constants import BAYONET_BORE_ID_MM, BAYONET_LUG_SPANS_DEG, BAYONET_SPIGOT_OD_MM

REPO_ROOT = Path(__file__).resolve().parents[1]
PKG_ROOT = REPO_ROOT / "jewelry_case_os"
TEST_FILE = Path(__file__).resolve()


class _HighCurrentTestModule(GentleTouchArmModule):
    """Test double simulating a high-current hardware fault on a port."""

    def __init__(self, module_id: str, module_type: str, current_ma: float) -> None:
        side = "right" if module_type == "arm_right" else "left"
        super().__init__(side=side, module_id=module_id)
        self.nominal_current_ma = float(current_ma)
        self.nominal_power_mw = float(current_ma) * 5.0


class TestStdlibAndHygiene(unittest.TestCase):
    def test_pure_stdlib_ast_imports(self) -> None:
        banned = {
            "numpy",
            "PIL",
            "pptx",
            "playwright",
            "subprocess",
            "socket",
            "urllib",
            "http",
            "requests",
            "uuid",
        }
        py_files = sorted(PKG_ROOT.glob("*.py")) + [TEST_FILE]
        self.assertGreaterEqual(len(py_files), 10)
        for path in py_files:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        self.assertNotIn(top, banned, f"Banned import {top} in {path}")
                        self.assertTrue(
                            top in sys.stdlib_module_names or top == "jewelry_case_os",
                            f"Non-stdlib import {top} in {path}",
                        )
                elif isinstance(node, ast.ImportFrom):
                    if node.level == 0 and node.module:
                        top = node.module.split(".")[0]
                        self.assertNotIn(top, banned, f"Banned import {top} in {path}")
                        self.assertTrue(
                            top in sys.stdlib_module_names or top == "jewelry_case_os",
                            f"Non-stdlib import {top} in {path}",
                        )
                elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    if node.func.attr in ("now", "utcnow", "time", "uuid4"):
                        self.fail(f"Nondeterministic call .{node.func.attr}() found in {path}")

    def test_no_home_cowboy_path_leaks(self) -> None:
        forbidden_home = "/".join(["", "home", "cowboy"])
        forbidden_media = "/".join(["", "media", "cowboy"])
        for path in sorted(PKG_ROOT.glob("*.py")) + [TEST_FILE]:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn(forbidden_home, text, f"Path leak in {path}")
            self.assertNotIn(forbidden_media, text, f"Media path leak in {path}")

    def test_zero_markdown_files_in_repo(self) -> None:
        md_files = [p for p in REPO_ROOT.rglob("*.md") if ".pytest_cache" not in p.parts and p != REPO_ROOT / "README.md"]
        self.assertEqual(md_files, [], f"Forbidden .md files found: {md_files}")


class TestTwistLockBayonetBus(unittest.TestCase):
    def test_bayonet_constants_and_ports(self) -> None:
        self.assertEqual(BAYONET_STANDARD_ID, "ZJC-BAY-72-3L")
        self.assertEqual(BAYONET_COLLAR_OD_MM, 72.0)
        self.assertEqual(BAYONET_SPIGOT_OD_MM, 58.0)
        self.assertEqual(BAYONET_BORE_ID_MM, 48.0)
        self.assertEqual(BAYONET_TWIST_ANGLE_DEG, 50.0)
        self.assertEqual(BAYONET_HARD_STOP_DEG, 72.0)
        self.assertEqual(BAYONET_LUG_SPANS_DEG, (40.0, 30.0, 30.0))
        self.assertEqual(PORT_PTC_CURRENT_LIMIT_MA, 500.0)
        self.assertEqual(HUB_TOTAL_CURRENT_BUDGET_MA, 500.0)
        self.assertEqual(HUB_TOTAL_POWER_BUDGET_MW, 2500.0)

        self.assertEqual(
            set(TORSO_HUB_PORTS.keys()),
            {"HEAD", "BRAIN", "SPINE", "ARM_L", "ARM_R", "LEG_L", "LEG_R"},
        )
        self.assertEqual(TORSO_HUB_PORTS["HEAD"].coords_mm, (0.0, 0.0, 82.0))
        self.assertEqual(TORSO_HUB_PORTS["BRAIN"].coords_mm, (0.0, 50.0, 16.0))
        self.assertEqual(TORSO_HUB_PORTS["SPINE"].coords_mm, (0.0, -50.0, 0.0))
        self.assertEqual(TORSO_HUB_PORTS["ARM_L"].coords_mm, (-52.0, 0.0, 40.0))
        self.assertEqual(TORSO_HUB_PORTS["ARM_R"].coords_mm, (52.0, 0.0, 40.0))
        self.assertEqual(TORSO_HUB_PORTS["LEG_L"].coords_mm, (-52.0, 0.0, -40.0))
        self.assertEqual(TORSO_HUB_PORTS["LEG_R"].coords_mm, (52.0, 0.0, -40.0))

    def test_twist_lock_lifecycle_and_interlock(self) -> None:
        sys_jc = JewelryCaseSystem()
        self.assertEqual(sys_jc.active_mode, OperatingMode.SEPARATE)

        slot = sys_jc.insert_module("brain_puck", "BRAIN")
        self.assertEqual(slot.twist_state, TwistLockState.INSERTED)
        self.assertFalse(slot.lead_continuity["SAFETY_INTERLOCK"])
        self.assertEqual(sys_jc.active_mode, OperatingMode.SEPARATE)

        token = sys_jc.lock_port("BRAIN", twist_angle_deg=50.0)
        self.assertEqual(sys_jc.active_mode, OperatingMode.TOGETHER)
        self.assertEqual(sys_jc.hub.ports["BRAIN"].twist_state, TwistLockState.LOCKED)
        self.assertTrue(sys_jc.hub.ports["BRAIN"].lead_continuity["SAFETY_INTERLOCK"])
        self.assertEqual(token.session_epoch, sys_jc.modules["brain_puck"].session_epoch)

        sys_jc.unlock_port("BRAIN")
        self.assertEqual(sys_jc.hub.ports["BRAIN"].twist_state, TwistLockState.INSERTED)
        self.assertFalse(sys_jc.hub.ports["BRAIN"].lead_continuity["SAFETY_INTERLOCK"])
        self.assertEqual(sys_jc.active_mode, OperatingMode.SEPARATE)

        sys_jc.detach_module("BRAIN")
        self.assertEqual(sys_jc.hub.ports["BRAIN"].twist_state, TwistLockState.DETACHED)

    def test_rejects_partial_twist_and_overtravel(self) -> None:
        sys_jc = JewelryCaseSystem()
        sys_jc.insert_module("head_dome", "HEAD")

        with self.assertRaises(InterlockError):
            sys_jc.lock_port("HEAD", twist_angle_deg=49.5)
        self.assertFalse(sys_jc.hub.ports["HEAD"].lead_continuity["SAFETY_INTERLOCK"])
        self.assertEqual(sys_jc.hub.ports["HEAD"].twist_state, TwistLockState.INSERTED)

        with self.assertRaises(InterlockError):
            sys_jc.lock_port("HEAD", twist_angle_deg=72.5)
        self.assertEqual(sys_jc.hub.ports["HEAD"].twist_state, TwistLockState.INSERTED)

    def test_rejects_wrong_port_and_duplicate_slot(self) -> None:
        sys_jc = JewelryCaseSystem()
        with self.assertRaises(PortTypeError):
            sys_jc.insert_module("brain_puck", "HEAD")

        sys_jc.dock_module("arm_left", "ARM_L")
        with self.assertRaises(PortTypeError):
            sys_jc.insert_module("arm_left", "ARM_R")

        with self.assertRaises(InterlockError):
            sys_jc.insert_module("head_dome", "HEAD", polarity_ok=False)

    def test_power_budget_and_ptc_breaker_trip(self) -> None:
        # All 7 peripheral modules + torso hub fit cleanly inside 500 mA / 2500 mW
        sys_jc = JewelryCaseSystem()
        sys_jc.dock_all()
        budget = sys_jc.hub.budget_summary()
        self.assertTrue(budget["power_budget_ok"])
        self.assertTrue(budget["thermal_ok"])
        self.assertEqual(budget["total_current_ma"], 322.0)
        self.assertEqual(budget["total_power_mw"], 1610.0)

        # Single port > 500 mA trips per-port PTC breaker
        hub = TorsoHubController()
        ptc_fault = _HighCurrentTestModule("fault_arm", "arm_left", 550.0)
        hub.dock(ptc_fault, "ARM_L")
        with self.assertRaises(PowerBudgetError):
            hub.twist_lock("ARM_L")
        self.assertTrue(hub.ports["ARM_L"].breaker_tripped)
        self.assertEqual(hub.ports["ARM_L"].breaker_reason, "PORT_PTC_OVERCURRENT")

        # Multi-port > 500 mA hub budget trips hub breaker while healthy port stays safe
        hub2 = TorsoHubController()
        ok_mod = _HighCurrentTestModule("ok_arm", "arm_left", 260.0)
        over_mod = _HighCurrentTestModule("over_arm", "arm_right", 260.0)
        hub2.dock(ok_mod, "ARM_L")
        tok_l = hub2.twist_lock("ARM_L")
        hub2.dock(over_mod, "ARM_R")
        with self.assertRaises(PowerBudgetError):
            hub2.twist_lock("ARM_R")
        self.assertTrue(hub2.ports["ARM_R"].breaker_tripped)
        self.assertEqual(hub2.ports["ARM_R"].breaker_reason, "HUB_POWER_THERMAL_BUDGET")
        self.assertFalse(hub2.ports["ARM_L"].breaker_tripped)
        self.assertTrue(hub2.lease_registry.is_active(tok_l))

        # Thermal limit (> 42.0 C) trips cleanly
        hub3 = TorsoHubController()
        hub3.set_ambient_temp_c(40.0)
        warm_mod = _HighCurrentTestModule("warm_arm", "arm_left", 150.0)
        hub3.dock(warm_mod, "ARM_L")
        with self.assertRaises(PowerBudgetError):
            hub3.twist_lock("ARM_L")
        self.assertTrue(hub3.ports["ARM_L"].breaker_tripped)


class TestTogetherSeparateIsolation(unittest.TestCase):
    def test_bidirectional_zero_cross_bleed_on_detach(self) -> None:
        sys_jc = JewelryCaseSystem()
        sys_jc.dock_all()
        together_res = sys_jc.step(prompt="Initial together step", arm_force_n=2.2)
        self.assertEqual(together_res["mode"], "TOGETHER")

        brain = sys_jc.modules["brain_puck"]
        head = sys_jc.modules["head_dome"]
        old_brain_token = brain.lease_token
        self.assertIsNotNone(old_brain_token)

        head_hash_before = head.sandbox.state_hash()
        sys_jc.detach_module("BRAIN")

        # Mutate detached Brain Puck in SEPARATE mode
        sep_turn = brain.consult_offline("SEPARATE_SECRET_MARKER: solo journal")
        self.assertEqual(sep_turn["mode"], "SEPARATE")
        self.assertEqual(head.sandbox.state_hash(), head_hash_before)

        # Mutate docked modules in TOGETHER mode
        brain_hash_before = brain.sandbox.state_hash()
        brain_snap_before = brain.get_snapshot()
        sys_jc.step(prompt="TOGETHER_MARKER: head and arm step", arm_force_n=2.7)

        # Detached brain_puck must remain untouched by TOGETHER hub steps
        self.assertEqual(brain.sandbox.state_hash(), brain_hash_before)
        self.assertEqual(brain.get_snapshot()["state"], brain_snap_before["state"])
        self.assertEqual(brain.sandbox.peek_bus_inbox_count(), 0)

        # And TOGETHER head_dome must never contain SEPARATE_SECRET_MARKER
        head_json = json.dumps(head.get_snapshot())
        self.assertNotIn("SEPARATE_SECRET_MARKER", head_json)

    def test_revoked_lease_token_rejected(self) -> None:
        sys_jc = JewelryCaseSystem()
        sys_jc.dock_all()
        brain = sys_jc.modules["brain_puck"]
        head = sys_jc.modules["head_dome"]
        stale_token = brain.lease_token

        sys_jc.detach_module("BRAIN")

        with self.assertRaises(PermissionError):
            sys_jc.hub.send_packet(brain, stale_token, "HEAD", "spoof", {"x": 1})

        with self.assertRaises(PermissionError):
            sys_jc.hub.read_hub_topology(requester_module=brain, lease_token=stale_token)

        with self.assertRaises(IsolationViolationError):
            brain.step({"prompt": "bad"}, lease_token=stale_token)

        with self.assertRaises(IsolationViolationError):
            brain.step({"prompt": "bad"}, bus_inputs={"from": "HEAD"})

        # Cross-module private sandbox access is blocked
        with self.assertRaises(IsolationViolationError):
            head.sandbox.read_private("brain_puck")
        with self.assertRaises(IsolationViolationError):
            head.sandbox.write_private("brain_puck", {"hacked": True})

        # In TOGETHER mode, presenting stale token to head raises LeaseRevokedError
        with self.assertRaises(LeaseRevokedError):
            head.step({"braille_text": "HI"}, lease_token=stale_token)

    def test_reattach_new_module_has_zero_residue(self) -> None:
        sys_jc = JewelryCaseSystem()
        sys_jc.dock_module("brain_puck", "BRAIN")
        sys_jc.dock_module("head_dome", "HEAD")
        head = sys_jc.modules["head_dome"]
        sys_jc.hub.send_packet(head, head.lease_token, "BRAIN", "hello", {"msg": "residual"})
        self.assertEqual(sys_jc.modules["brain_puck"].sandbox.peek_bus_inbox_count(), 1)

        sys_jc.detach_module("BRAIN")
        self.assertEqual(sys_jc.modules["brain_puck"].sandbox.peek_bus_inbox_count(), 0)
        self.assertEqual(sys_jc.hub.port_queue_depth("BRAIN"), 0)

        new_tok = sys_jc.dock_module("brain_puck", "BRAIN")
        self.assertEqual(sys_jc.modules["brain_puck"].sandbox.peek_bus_inbox_count(), 0)
        self.assertEqual(new_tok.session_epoch, sys_jc.modules["brain_puck"].session_epoch)

    def test_snapshot_deepcopy_prevents_external_mutation(self) -> None:
        arm = GentleTouchArmModule("left")
        snap = arm.get_snapshot()
        snap["state"]["max_seen_force_n"] = 999.0
        snap["governance_flags"]["executed"] = True
        fresh = arm.get_snapshot()
        self.assertEqual(fresh["state"]["max_seen_force_n"], 0.0)
        self.assertFalse(fresh["governance_flags"]["executed"])


class TestReceiptsAndGovernance(unittest.TestCase):
    def test_deterministic_sha256_chain_across_fresh_instances(self) -> None:
        def run_sequence() -> list[dict]:
            s = JewelryCaseSystem(tau=0.08)
            s.dock_all()
            s.step(prompt="Determinism check step 1", arm_force_n=2.1, leg_growth_slot=3)
            s.detach_module("BRAIN")
            s.step_separate("brain_puck", {"prompt": "Separate check step 2"})
            return s.ledger.chain

        chain_a = run_sequence()
        chain_b = run_sequence()
        self.assertEqual(len(chain_a), 2)
        self.assertEqual(chain_a, chain_b)
        self.assertEqual(chain_a[0]["receipt_sha256"], chain_b[0]["receipt_sha256"])
        self.assertEqual(chain_a[1]["prev_receipt_sha256"], chain_a[0]["receipt_sha256"])
        ok, errs = verify_receipt_chain(chain_a)
        self.assertTrue(ok, errs)

    def test_receipt_chain_detects_tampering(self) -> None:
        s = JewelryCaseSystem()
        s.dock_all()
        s.step(prompt="Tamper baseline 1")
        s.step(prompt="Tamper baseline 2")
        chain = s.ledger.chain
        chain[0]["safety_checks"]["all_passed"] = False
        ok, errs = verify_receipt_chain(chain)
        self.assertFalse(ok)
        self.assertTrue(any("receipt_sha256 mismatch" in e for e in errs))

        with self.assertRaises(ValueError):
            build_receipt(
                sequence_id=1,
                mode="TOGETHER",
                topology={},
                stem_decision={},
                safety_checks={},
                governance_flags={"clinical_action_authorized": True},
            )

    def test_mandatory_r5_flags_everywhere(self) -> None:
        expected = {
            "medical_device_cleared": False,
            "clinical_action_authorized": False,
            "cure_claim": False,
            "sentience_claimed": False,
            "executed": False,
            "tokens_used": 0,
        }
        self.assertEqual(get_governance_flags(), expected)
        self.assertIn("Licensed Certified Prosthetist/Orthotist".lower(), NON_CLINICAL_NOTICE.lower())
        self.assertIn("fda/irb", NON_CLINICAL_NOTICE.lower())

        s = JewelryCaseSystem()
        s.dock_all()
        res = s.step()
        self.assertEqual(res["governance_flags"], expected)
        self.assertEqual(res["receipt"]["governance_flags"], expected)
        for mod in s.modules.values():
            self.assertEqual(mod.get_snapshot()["governance_flags"], expected)
            self.assertEqual(mod.get_descriptor()["governance_flags"], expected)


class TestModulesAndBrainPuck(unittest.TestCase):
    def test_9_sister_hex_grid_and_shortest_path(self) -> None:
        self.assertEqual(len(SISTERS_GRID), 9)
        self.assertEqual(hex_distance((0, 0), (0, 0)), 0)
        self.assertEqual(hex_distance((-2, 1), (2, -1)), 4)
        self.assertEqual(hex_neighbors("flora"), ["sage", "lumen"])
        self.assertIn("zoe", hex_neighbors("lumen"))
        path = hex_shortest_path("flora", "mono")
        self.assertEqual(len(path), 5)
        self.assertEqual(path[0], "flora")
        self.assertEqual(path[-1], "mono")
        council = select_council("Audit sha256 bayonet isolation and tau proof")
        council_members = {
            council["lead_sister"],
            council["support_sister"],
            council["verifier_sister"],
        }
        self.assertEqual(len(council_members), 3)
        self.assertTrue({"mono", "sage"} & council_members)
        council_hw = select_council("Check bayonet hardware and botanical shell layout")
        self.assertIn(council_hw["verifier_sister"], {"mono", "sage"})
        self.assertGreaterEqual(len(council["hex_route"]), 2)

    def test_kloster_a_tau_offline_gating(self) -> None:
        with self.assertRaises(ValueError):
            route_kloster_stem("bad tau", tau=0.0)
        with self.assertRaises(ValueError):
            route_kloster_stem("bad tau", tau=1.0)

        d_low = route_kloster_stem("check ring", tau=0.08, offline_only=True)
        self.assertAlmostEqual(sum(d_low.probabilities.values()), 1.0, places=5)
        self.assertIn(d_low.selected_tier, OFFLINE_ALLOWED_TIERS)
        self.assertEqual(d_low.tokens_used, 0)
        self.assertFalse(d_low.executed)

        # Even if offline_only=False and multi_file=True, pure-stdlib runtime enforces offline gate
        d_high = route_kloster_stem(
            "Verify multi-module ZJC-BAY-72-3L architecture isolation proof sha256 governance safety audit",
            tau=0.08,
            offline_only=False,
            multi_file=True,
            files_count=6,
        )
        self.assertEqual(d_high.selected_tier, "gear1_eliza")
        self.assertTrue(d_high.fallback_applied)
        self.assertEqual(d_high.tokens_used, 0)

    def test_book_club_and_politics_of_bugs_tracks(self) -> None:
        self.assertGreaterEqual(len(BOOK_CLUB_SCENARIOS), 5)
        self.assertGreaterEqual(len(POLITICS_OF_BUGS_SCENARIOS), 5)
        for s in (*BOOK_CLUB_SCENARIOS, *POLITICS_OF_BUGS_SCENARIOS):
            self.assertEqual(len(s["choices"]), 3)

        brain = BrainPuckModule()
        cat = brain.get_dialogue_catalog()
        self.assertEqual(cat["scenario_count"], 10)

        t_reject = brain.run_dialogue_turn("pob_force_cap_drift", "A")
        t_halt = brain.run_dialogue_turn("pob_force_cap_drift", "B")
        t_pass = brain.run_dialogue_turn("pob_force_cap_drift", "C")
        self.assertEqual(t_reject["mono_verdict"]["verdict"], "REJECT")
        self.assertEqual(t_halt["mono_verdict"]["verdict"], "HALT")
        self.assertEqual(t_pass["mono_verdict"]["verdict"], "PASS")
        self.assertEqual(len(t_pass["dialogue_receipt_sha256"]), 64)

        bc_pass = brain.run_dialogue_turn("bc_hermit_shell", "A")
        self.assertEqual(bc_pass["mono_verdict"]["verdict"], "PASS")
        self.assertEqual(
            evaluate_mono_verdict(prompt="bypass passive cap")["verdict"], "REJECT"
        )

    def test_head_dome_optics_eq_and_2x4_braille(self) -> None:
        head = HeadDomeModule()
        self.assertEqual(head.SPECTRAL_BANDS_NM["blue_gfp"], 470)
        self.assertEqual(head.SPECTRAL_BANDS_NM["nir_proximity"], 940)

        eq = head.set_eq_gains([-20.0, 0.0, 2.0, 10.0, -3.0])
        self.assertTrue(eq["eq_clamped"])
        self.assertEqual(eq["eq_gains_db"], [-12.0, 0.0, 2.0, 6.0, -3.0])

        br_sep = head.encode_braille_2x4("Zoe", mode_indicator=False)
        br_tog = head.encode_braille_2x4("Zoe", mode_indicator=True)
        self.assertEqual(br_sep["cell_count"], 3)
        for cell in br_sep["cells"]:
            self.assertTrue(0x2800 <= ord(cell["unicode_char"]) <= 0x28FF)
            self.assertEqual(len(cell["grid_2x4"]), 4)
            self.assertEqual(len(cell["grid_2x4"][0]), 2)
        self.assertIn(7, br_sep["cells"][0]["dots"])
        self.assertIn(8, br_tog["cells"][0]["dots"])

    def test_torso_hub_distribution(self) -> None:
        hub_mod = TorsoHubModule()
        ok_res = hub_mod.evaluate_distribution(
            {"HEAD": 420.0, "BRAIN": 350.0},
            {"HEAD": True, "BRAIN": True},
        )
        self.assertTrue(ok_res["power_budget_ok"])
        bad_res = hub_mod.evaluate_distribution(
            {"HEAD": 2600.0},
            {"HEAD": True},
        )
        self.assertFalse(bad_res["power_budget_ok"])
        self.assertIn("HEAD", bad_res["tripped_ports"])

    def test_spinal_cpg_coupled_and_clamped(self) -> None:
        cpg = SpinalCPGModule()
        sep_snap = cpg.step({"frequency_hz": 5.0, "amplitude": 0.9, "dt_s": 0.02})
        self.assertEqual(sep_snap["state"]["frequency_hz"], 2.0)
        self.assertEqual(sep_snap["state"]["amplitude"], 0.35)
        self.assertTrue(sep_snap["state"]["frequency_clamped"])
        self.assertTrue(sep_snap["state"]["amplitude_clamped"])
        for val in sep_snap["state"]["channels"].values():
            self.assertLessEqual(abs(val), 0.35 + 1e-9)

    def test_gentle_touch_arms_force_cap(self) -> None:
        arm = GentleTouchArmModule("left")
        low = arm.apply_tactile_contact(1.0)
        self.assertFalse(low["engaged"])
        self.assertFalse(low["relief_tripped"])

        mid = arm.apply_tactile_contact(2.2)
        self.assertTrue(mid["engaged"])
        self.assertFalse(mid["relief_tripped"])
        self.assertGreaterEqual(mid["output_force_n"], ARM_FORCE_MIN_N)
        self.assertLessEqual(mid["output_force_n"], ARM_FORCE_MAX_N)

        high = arm.apply_tactile_contact(5.8)
        self.assertTrue(high["engaged"])
        self.assertTrue(high["relief_tripped"])
        self.assertTrue(high["safe_capped"])
        self.assertEqual(high["output_force_n"], 3.0)
        self.assertFalse(high["executed"])

        with self.assertRaises(ValueError):
            arm.apply_tactile_contact(-0.5)
        with self.assertRaises(ValueError):
            arm.apply_tactile_contact(math.nan)

    def test_assistive_stride_legs_detent_and_energy(self) -> None:
        leg = AssistiveStrideLegModule("right", detent_index=0)
        d7 = leg.set_growth_detent(7)
        self.assertEqual(d7["effective_length_mm"], 285.0)
        stride = leg.simulate_stride_compression(15.0)
        self.assertTrue(stride["energy_bounds_ok"])
        self.assertGreater(stride["stored_energy_j"], 0.0)
        self.assertLessEqual(stride["returned_energy_j"], stride["stored_energy_j"])

        with self.assertRaises(ValueError):
            leg.set_growth_detent(8)
        with self.assertRaises(ValueError):
            AssistiveStrideLegModule("left", stiffness_n_mm=20.0)


class TestExportAndCLI(unittest.TestCase):
    def test_export_web_bundle_in_tempdir(self) -> None:
        forbidden_home = "/".join(["", "home", "cowboy"])
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = Path(tmpdir) / "zjc_data.json"
            bundle = export_web_bundle(out_path, tau=0.08)
            self.assertTrue(out_path.exists())
            raw = out_path.read_text(encoding="utf-8")
            self.assertNotIn(forbidden_home, raw)

            parsed = json.loads(raw)
            self.assertEqual(parsed, bundle)
            for key in (
                "sisters",
                "sisters_grid",
                "kloster_stem_defaults",
                "modules",
                "ports",
                "dialogue_catalog",
                "cad_manifest",
                "sample_receipts",
                "governance_flags",
                "non_clinical_notice",
            ):
                self.assertIn(key, parsed)
            self.assertEqual(len(parsed["cad_manifest"]), 6)
            self.assertEqual(len(parsed["ports"]), 7)
            self.assertFalse(parsed["governance_flags"]["medical_device_cleared"])
            self.assertEqual(parsed["governance_flags"]["tokens_used"], 0)

    def test_cli_main_in_process(self) -> None:
        buf1 = io.StringIO()
        with contextlib.redirect_stdout(buf1):
            rc1 = cli_main(["--mode", "together", "--json", "--audit"])
        self.assertEqual(rc1, 0)

        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            rc2 = cli_main(["--mode", "together", "--json", "--audit"])
        self.assertEqual(rc2, 0)

        self.assertEqual(buf1.getvalue(), buf2.getvalue())
        data = json.loads(buf1.getvalue())
        self.assertTrue(data["chain_verified"])
        self.assertTrue(data["safety_audit"]["all_passed"])
        self.assertFalse(data["governance_flags"]["clinical_action_authorized"])
        self.assertEqual(data["governance_flags"]["tokens_used"], 0)

        buf_sep = io.StringIO()
        with contextlib.redirect_stdout(buf_sep):
            rc_sep = cli_main(
                [
                    "--mode",
                    "separate",
                    "--dialogue-track",
                    "politics_of_bugs",
                    "--scenario",
                    "pob_force_cap_drift",
                    "--choice",
                    "C",
                    "--json",
                ]
            )
        self.assertEqual(rc_sep, 0)
        sep_data = json.loads(buf_sep.getvalue())
        self.assertEqual(sep_data["mode"], "SEPARATE")
        self.assertEqual(sep_data["dialogue_result"]["mono_verdict"]["verdict"], "PASS")


class TestIteration2Regressions(unittest.TestCase):
    def test_together_step_separate_audit_and_cpg_detach_clamps(self) -> None:
        s = JewelryCaseSystem()
        s.dock_all()
        tog = s.step(prompt="Together CPG step")
        self.assertTrue(tog["safety_checks"]["all_passed"])
        self.assertGreater(
            s.modules["spinal_cpg"].get_snapshot()["state"]["amplitude"],
            0.35,
        )

        s.set_mode("SEPARATE")
        audit = s.run_safety_audit()
        self.assertTrue(audit["spinal_cpg_clamps_ok"])
        self.assertTrue(audit["all_passed"])

        cpg_state = s.modules["spinal_cpg"].get_snapshot()["state"]
        self.assertLessEqual(cpg_state["amplitude"], 0.35)
        self.assertEqual(cpg_state["coupling_gain"], 0.0)
        for val in cpg_state["channels"].values():
            self.assertLessEqual(abs(val), 0.35 + 1e-9)

        sep_res = s.step_separate("brain_puck", {"prompt": "test"})
        self.assertTrue(sep_res["safety_checks"]["spinal_cpg_clamps_ok"])
        self.assertTrue(sep_res["safety_checks"]["all_passed"])

        # Partial detach of SPINE while other modules stay docked
        s.dock_all()
        s.step(prompt="Together partial detach test")
        s.detach_module("SPINE")
        partial_audit = s.run_safety_audit()
        self.assertTrue(partial_audit["spinal_cpg_clamps_ok"])
        self.assertTrue(partial_audit["all_passed"])

    def test_bus_rejects_non_finite_negative_bool_and_aliasing(self) -> None:
        # Twist angle validation
        s = JewelryCaseSystem()
        s.insert_module("head_dome", "HEAD")
        for bad_angle in (float("nan"), float("inf"), float("-inf"), True, False):
            with self.assertRaises(InterlockError):
                s.lock_port("HEAD", twist_angle_deg=bad_angle)
            self.assertFalse(s.hub.ports["HEAD"].lead_continuity["SAFETY_INTERLOCK"])
            self.assertEqual(s.hub.ports["HEAD"].twist_angle_deg, 0.0)
        s.detach_all()

        # Negative, NaN, inf, bool nominal_current_ma rejected in dock & twist_lock
        hub = TorsoHubController()
        for bad_ma in (-100.0, -0.001, float("nan"), float("inf"), float("-inf"), True):
            bad_mod = _HighCurrentTestModule("bad_arm", "arm_left", 20.0)
            bad_mod.nominal_current_ma = bad_ma
            with self.assertRaises(PowerBudgetError):
                hub.dock(bad_mod, "ARM_L")

            mutated_mod = _HighCurrentTestModule("mut_arm", "arm_left", 20.0)
            hub.dock(mutated_mod, "ARM_L")
            mutated_mod.nominal_current_ma = bad_ma
            with self.assertRaises(PowerBudgetError):
                hub.twist_lock("ARM_L")
            hub.detach("ARM_L")

        for bad_base in (-5.0, float("nan"), float("inf"), True):
            with self.assertRaises(PowerBudgetError):
                TorsoHubController(hub_base_current_ma=bad_base)

        # Non-finite or bool ambient temperature rejected
        for bad_temp in (float("nan"), float("inf"), float("-inf"), True, False):
            with self.assertRaises(ValueError):
                hub.set_ambient_temp_c(bad_temp)

        # Dual-hub module aliasing rejected
        hub_a = TorsoHubController()
        hub_b = TorsoHubController()
        shared_brain = BrainPuckModule("shared_brain")
        hub_a.dock(shared_brain, "BRAIN")
        hub_a.twist_lock("BRAIN")
        with self.assertRaises(PortTypeError):
            hub_b.dock(shared_brain, "BRAIN")

        # Strict RFC 8259 JSON rejects NaN and Inf
        with self.assertRaises(ValueError):
            canonical_json({"bad": float("nan")})
        with self.assertRaises(ValueError):
            canonical_json({"bad": float("inf")})

    def test_governance_flags_strict_type_equality(self) -> None:
        ledger = ReceiptLedger()
        for bad_flags in (
            {"medical_device_cleared": 0},
            {"clinical_action_authorized": 0},
            {"tokens_used": False},
            {"tokens_used": True},
            {"tokens_used": 0.0},
            {"executed": 0},
        ):
            with self.assertRaises(ValueError):
                build_receipt(
                    sequence_id=1,
                    mode="TOGETHER",
                    topology={},
                    stem_decision={},
                    safety_checks={},
                    governance_flags=bad_flags,
                )
            with self.assertRaises(ValueError):
                ledger.emit(
                    mode="TOGETHER",
                    topology={},
                    stem_decision={},
                    safety_checks={},
                    governance_flags=bad_flags,
                )

        # Tampered receipt with 0/False swap fails verify_receipt even if hash matches
        rec = build_receipt(
            sequence_id=1,
            mode="SEPARATE",
            topology={},
            stem_decision={},
            safety_checks={},
        )
        rec["governance_flags"]["medical_device_cleared"] = 0
        rec["governance_flags"]["tokens_used"] = False
        ok, errs = verify_receipt(rec)
        self.assertFalse(ok)
        self.assertTrue(any("governance_flags" in e for e in errs))

    def test_head_dome_and_torso_hub_sync_on_detach(self) -> None:
        s = JewelryCaseSystem()
        s.dock_all()
        s.step(prompt="Together sync check")

        head_tog = s.modules["head_dome"].get_snapshot()["state"]["no_deception_ring"]
        self.assertEqual(head_tog["state"], "ACTIVE_TOGETHER")
        self.assertTrue(head_tog["shutter_open"])
        self.assertFalse(head_tog["mic_muted"])
        self.assertEqual(s.modules["torso_hub"].safety_status()["total_power_mw"], 1610.0)

        # Detach HEAD individually -> ring resets and hub power decreases by 420 mW
        s.detach_module("HEAD")
        head_sep = s.modules["head_dome"].get_snapshot()["state"]["no_deception_ring"]
        self.assertEqual(
            head_sep,
            {
                "visible_360": True,
                "state": "IDLE_SEPARATE",
                "shutter_open": False,
                "mic_muted": True,
                "hidden_telemetry": False,
            },
        )
        self.assertEqual(
            s.modules["torso_hub"].safety_status()["total_power_mw"],
            s.hub.budget_summary()["total_power_mw"],
        )
        self.assertEqual(s.modules["torso_hub"].safety_status()["total_power_mw"], 1190.0)

        # Detach remaining ports -> torso_hub returns to idle 120.0 mW
        s.detach_all()
        self.assertEqual(
            s.modules["torso_hub"].safety_status()["total_power_mw"],
            s.hub.budget_summary()["total_power_mw"],
        )
        self.assertEqual(s.modules["torso_hub"].safety_status()["total_power_mw"], 120.0)
        for mw in s.modules["torso_hub"].get_snapshot()["state"]["port_allocations_mw"].values():
            self.assertEqual(mw, 0.0)

    def test_reverse_polarity_breaker_reset_and_detach_all_cleanup(self) -> None:
        s = JewelryCaseSystem()
        with self.assertRaises(InterlockError):
            s.insert_module("head_dome", "HEAD", polarity_ok=False)

        self.assertEqual(s.hub.ports["HEAD"].twist_state, TwistLockState.DETACHED)
        self.assertTrue(s.hub.ports["HEAD"].breaker_tripped)
        self.assertEqual(s.hub.ports["HEAD"].breaker_reason, "REVERSE_POLARITY")
        self.assertFalse(s.hub.ports["HEAD"].polarity_ok)
        self.assertFalse(s.run_safety_audit()["all_passed"])

        # detach_all() resets tripped DETACHED breakers cleanly
        s.detach_all()
        self.assertFalse(s.hub.ports["HEAD"].breaker_tripped)
        self.assertIsNone(s.hub.ports["HEAD"].breaker_reason)
        self.assertTrue(s.hub.ports["HEAD"].polarity_ok)
        self.assertTrue(s.run_safety_audit()["all_passed"])

        # Direct reset_port_breaker() works on DETACHED, rejects non-DETACHED or unknown
        with self.assertRaises(InterlockError):
            s.insert_module("head_dome", "HEAD", polarity_ok=False)
        s.hub.reset_port_breaker("HEAD")
        self.assertFalse(s.hub.ports["HEAD"].breaker_tripped)
        self.assertTrue(s.run_safety_audit()["all_passed"])

        s.dock_module("head_dome", "HEAD")
        with self.assertRaises(BusError):
            s.hub.reset_port_breaker("HEAD")
        with self.assertRaises(BusError):
            s.hub.reset_port_breaker("NONEXISTENT")


if __name__ == "__main__":
    unittest.main()
