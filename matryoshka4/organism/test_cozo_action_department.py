#!/usr/bin/env python3
"""Проверки отдела CozoDB + Д-РА-КОН.

Все базы создаются во временном каталоге. Тесты не обращаются к живому
consciousness.db, не запускают сервер и не исполняют физические команды.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
for path in (str(ROOT), str(ROOT / "matryoshka4")):
    if path not in sys.path:
        sys.path.insert(0, path)

from matryoshka4.organism.action_cortex import ExecutiveActionCoordinator
from matryoshka4.organism.cozo_organism_memory import CozoActionDepartment


class TestCozoActionDepartment(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cozo_action_department_")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.db_path = str(Path(self.tmp) / "department.db")
        self.department = CozoActionDepartment(db_path=self.db_path)

    def test_ready_variants_are_seeded_and_persistent(self):
        status = self.department.get_status()
        self.assertEqual(status["status"], "ACTIVE_SAFE")
        self.assertFalse(status["physical_execution"])
        self.assertGreaterEqual(status["actions_count"], 7)
        self.assertGreaterEqual(status["ready_variants_count"], 14)
        self.assertEqual(status["runs_count"], 0)

        variant = self.department.get_variant(
            "VAR-PRIMITIVE_IDLE_OBSERVE-SIMULATION")
        self.assertTrue(variant["ready"])
        self.assertEqual(variant["execution_mode"], "SIMULATION")

        # Новый клиент видит ту же запись, а не только in-memory список.
        other = CozoActionDepartment(db_path=self.db_path)
        self.assertEqual(
            other.get_variant(variant["variant_id"])["expected_effect"],
            variant["expected_effect"])

    def test_record_ready_variant_allows_zero_trit_and_rejects_physical(self):
        payload = {
            "variant_id": "VAR-TEST-DRY_RUN",
            "action_id": "PRIMITIVE_IDLE_OBSERVE",
            "execution_mode": "DRY_RUN",
            "trit": 0,
            "ready": True,
            "expected_effect": "только подготовка команды",
            "provenance": "unit-test",
        }
        recorded = self.department.record_ready_variant(payload)
        self.assertEqual(recorded["status"], "RECORDED")
        self.assertEqual(recorded["variant"]["trit"], 0)
        self.assertFalse(recorded["physical_execution"])

        other = CozoActionDepartment(db_path=self.db_path)
        self.assertEqual(
            other.get_variant("VAR-TEST-DRY_RUN")["provenance"], "unit-test")

        rejected = dict(payload, variant_id="VAR-TEST-PHYSICAL",
                        execution_mode="PHYSICAL")
        result = self.department.record_ready_variant(rejected)
        self.assertEqual(result["status"], "ERROR")
        self.assertFalse(result["physical_execution"])
        self.assertEqual(
            self.department.record_ready_variant(dict(payload, ready=False))["status"],
            "ERROR")
        self.assertEqual(
            self.department.record_ready_variant(
                dict(payload, variant_id="VAR-TEST-UNKNOWN", scheme_id="unknown"))["status"],
            "ERROR")
        self.assertEqual(
            self.department.record_ready_variant(
                dict(payload, variant_id="VAR-TEST-FALSE-PHYSICAL",
                     physical_execution=True))["status"],
            "ERROR")

    def test_plan_uses_action_candidates_and_strict_rakon(self):
        before = self.department.get_status()["runs_count"]
        planned = self.department.plan(
            goal="проверить действие", telemetry={"vibration_rms": 1.2})
        self.assertEqual(planned["status"], "ACTION_PLANNED")
        self.assertFalse(planned["physical_execution"])
        self.assertEqual(len(planned["candidates"]), 7)
        self.assertTrue(all(c["variant"] is not None
                            for c in planned["candidates"]))
        self.assertEqual(planned["rakon_transition"]["status"], "OK")
        self.assertIn(planned["rakon_transition"]["next_step"], (3, 4, 5))
        self.assertEqual(self.department.get_status()["runs_count"], before)

        unknown = self.department.plan(scheme_id="not_a_scheme")
        self.assertEqual(unknown["status"], "ERROR")
        self.assertNotEqual(unknown.get("scheme_id"), "lifetrac_assembly")

    def test_simulation_dry_run_and_read_write_audit_runs(self):
        simulation = self.department.execute_variant(
            "VAR-PRIMITIVE_IDLE_OBSERVE-SIMULATION")
        self.assertEqual(simulation["status"], "SIMULATED")
        self.assertFalse(simulation["physical_execution"])
        run = self.department.get_run(simulation["run_id"])
        self.assertEqual(run["mode"], "SIMULATION")
        self.assertFalse(run["physical_execution"])
        self.assertEqual(run["observed"]["prediction"]["action"],
                         "PRIMITIVE_IDLE_OBSERVE")

        dry_run = self.department.execute_variant(
            "VAR-PRIMITIVE_IDLE_OBSERVE-DRY_RUN", context={"goal": "test"})
        self.assertEqual(dry_run["status"], "DRY_RUN")
        self.assertTrue(dry_run["observed"]["prepared"])
        self.assertFalse(dry_run["physical_execution"])

        read = self.department.execute_variant("VAR-COZO_READ_VARIANTS-READ")
        self.assertEqual(read["status"], "EXECUTED")
        self.assertEqual(read["effect_scope"], "cozo_read")
        self.assertTrue(read["observed"]["variants"])

        validate = self.department.execute_variant(
            "VAR-DRAKON_VALIDATE_SCHEME-READ")
        self.assertEqual(validate["status"], "EXECUTED")
        self.assertTrue(validate["observed"]["valid"])

        rejected = self.department.execute_variant(
            "VAR-PRIMITIVE_IDLE_OBSERVE-SIMULATION", mode="PHYSICAL")
        self.assertEqual(rejected["status"], "ERROR")
        self.assertFalse(rejected["physical_execution"])

    def test_answer_verification_requires_structured_action_evidence(self):
        execution = self.department.execute_variant(
            "VAR-PRIMITIVE_IDLE_OBSERVE-SIMULATION")
        run_id = execution["run_id"]
        self.assertEqual(
            self.department.verify_answer("просто текст", run_id)["status"],
            "UNVERIFIED")

        claim = {
            "action_id": "PRIMITIVE_IDLE_OBSERVE",
            "variant_id": "VAR-PRIMITIVE_IDLE_OBSERVE-SIMULATION",
            "expected_observation": {
                "mode": "SIMULATION",
                "prediction": {"action": "PRIMITIVE_IDLE_OBSERVE"},
            },
        }
        checked = self.department.verify_answer(claim, run_id)
        self.assertEqual(checked["status"], "CONSISTENT_WITH_ACTION_RUN")
        self.assertFalse(checked["physical_verification"])
        self.assertTrue(checked["ids_match"])
        self.assertTrue(checked["observation_match"])

        mismatch = self.department.verify_answer(
            dict(claim, expected_observation={"mode": "DRY_RUN"}), run_id)
        self.assertEqual(mismatch["status"], "MISMATCH")
        self.assertEqual(
            self.department.verify_answer(claim, "RUN-NOT-FOUND")["status"],
            "UNVERIFIED")

    def test_rakon_unknown_and_missing_inputs_are_not_default_success(self):
        engine = self.department._get_rakon_engine()
        unknown = engine.execute_drakon_step("not_a_scheme", 1)
        self.assertEqual(unknown["status"], "ERROR")
        self.assertNotEqual(unknown.get("scheme_id"), "lifetrac_assembly")
        missing = engine.execute_drakon_step("lifetrac_assembly", 4, {})
        self.assertEqual(missing["status"], "ERROR")
        self.assertFalse(missing["physical_execution"])

        dialogue = engine.process_dialogue_request("qxv_unknown_token")
        self.assertEqual(dialogue["status"], "HONEST_ZERO")
        self.assertIsNone(dialogue["selected_scheme_id"])
        with self.assertRaises(KeyError):
            engine.render_drakon_svg("not_a_scheme")

    def test_dialogue_loop_connects_plan_execution_and_verification(self):
        prompt = "Нужен отдел Cozo и готовый variant выполнения"
        planned = self.department.dialogue_action_loop(prompt)
        self.assertEqual(planned["status"], "ACTION_PLANNED")
        self.assertEqual(planned["selected_scheme_id"], "cozo_action_department")
        self.assertEqual(planned["action_plan"]["status"], "ACTION_PLANNED")
        self.assertNotIn("action_run", planned)
        self.assertFalse(planned["physical_execution"])

        executed = self.department.dialogue_action_loop(prompt, execute=True)
        self.assertEqual(executed["status"], "SIMULATED")
        run = executed["action_run"]
        self.assertFalse(run["physical_execution"])
        claim = {
            "action_id": run["action_id"],
            "variant_id": run["variant_id"],
            "expected_observation": run["observed"],
        }
        checked = self.department.dialogue_action_loop(
            prompt, answer=claim, run_id=run["run_id"])
        self.assertEqual(checked["status"], "CONSISTENT_WITH_ACTION_RUN")
        self.assertFalse(checked["answer_verification"]["physical_verification"])

        plain = self.department.dialogue_action_loop(
            prompt, answer="просто words", run_id=run["run_id"])
        self.assertEqual(plain["status"], "UNVERIFIED")

    def test_ordinary_drakon_dialogue_api_uses_action_verification(self):
        from flask import Flask
        import organism.drakon4d_runtime as runtime

        original_factory = runtime._get_cozo_action_department
        runtime._get_cozo_action_department = lambda: self.department
        self.addCleanup(setattr, runtime, "_get_cozo_action_department", original_factory)
        app = Flask(__name__)
        app.register_blueprint(runtime.drakon4d_bp)
        client = app.test_client()
        prompt = "Нужен отдел Cozo и готовый вариант выполнения"

        response = client.post(
            "/api/cozo/shvedova/drakon-dialogue",
            json={"prompt": prompt, "execute": True})
        self.assertEqual(response.status_code, 200)
        executed = response.get_json()
        self.assertEqual(executed["status"], "SIMULATED")
        run = executed["action_run"]
        claim = {
            "action_id": run["action_id"],
            "variant_id": run["variant_id"],
            "expected_observation": run["observed"],
        }
        response = client.post(
            "/api/cozo/shvedova/drakon-dialogue",
            json={"prompt": prompt, "answer": claim, "run_id": run["run_id"]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"],
                         "CONSISTENT_WITH_ACTION_RUN")

        response = client.post(
            "/api/cozo/shvedova/drakon-dialogue",
            json={"prompt": prompt, "answer": "words only",
                  "run_id": run["run_id"]})
        self.assertEqual(response.get_json()["status"], "UNVERIFIED")

    def test_plan_only_never_calls_motor_dispatcher(self):
        coordinator = ExecutiveActionCoordinator(seed=7)
        before = len(coordinator.world_model.prediction_error_history)

        def forbidden(*args, **kwargs):
            raise AssertionError("motor dispatcher must not be called in plan_only")

        coordinator.dispatcher.execute = forbidden
        result = coordinator.deliberate_and_act({}, plan_only=True)
        self.assertEqual(result["status"], "ACTION_PLANNED")
        self.assertEqual(result["execution"]["status"], "NOT_EXECUTED")
        self.assertFalse(result["physical_execution"])
        self.assertEqual(len(coordinator.world_model.prediction_error_history), before)


if __name__ == "__main__":
    unittest.main()
