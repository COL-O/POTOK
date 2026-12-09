#!/usr/bin/env python3
"""
test_self_healing.py — Модульные тесты Штаба Самопомощи и Иммунного Исцеления Организма.
"""

import sys
import unittest
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(WORKSPACE_ROOT / "matryoshka4"))

from organism.self_healing import SelfHealingEngine, DEPARTMENTS

class TestSelfHealing(unittest.TestCase):
    def setUp(self):
        self.engine = SelfHealingEngine()

    def test_department_routing(self):
        # COL-A routing
        self.assertEqual(self.engine.route_to_department("cola"), "dept_cola")
        self.assertEqual(self.engine.route_to_department("", "ошибка нотариата в реестре"), "dept_cola")
        self.assertEqual(self.engine.route_to_department("", "клиринг сардекс"), "dept_cola")

        # IOTA-SDK routing
        self.assertEqual(self.engine.route_to_department("iota"), "dept_iota")
        self.assertEqual(self.engine.route_to_department("", "сбой отпочковывания станка"), "dept_iota")

        # tb-core routing
        self.assertEqual(self.engine.route_to_department("tb-core"), "dept_tb")
        self.assertEqual(self.engine.route_to_department("", "паспорт catena aas не найден"), "dept_tb")

        # Organism routing
        self.assertEqual(self.engine.route_to_department("organism"), "dept_organism")
        self.assertEqual(self.engine.route_to_department("", "отказ CozoDB Datalog"), "dept_organism")

        # Network / Ports routing
        self.assertEqual(self.engine.route_to_department("", "порт 8080 caddy не отвечает"), "dept_network")

    def test_register_error_and_diagnose(self):
        inc = self.engine.register_error(
            module="cola",
            error_message="Connection refused: 127.0.0.1:9067",
            error_code=502,
            url="http://127.0.0.1:9067/api/v1/cola/status"
        )
        self.assertTrue(inc.incident_id.startswith("INC-"))
        self.assertEqual(inc.department, "dept_cola")
        self.assertEqual(inc.auto_heal_action, "restart_cola")
        self.assertIn("COL-A", inc.diagnosis)

    def test_github_draft_generation(self):
        inc = self.engine.register_error(
            module="iota",
            error_message="Failed to sync budding delta DLT-01",
            error_code=500
        )
        draft = self.engine.generate_issue_draft(inc)
        self.assertIn("[IOTA]", draft["title"])
        self.assertIn("Описание проблемы", draft["body"])
        self.assertIn(inc.incident_id, draft["body"])

    def test_assistant_ask(self):
        res = self.engine.ask_assistant("почему упал узел реестра cola?")
        self.assertEqual(res["status"], "OK")
        self.assertEqual(res["department"]["id"], "dept_cola")
        self.assertEqual(res["recommended_action"], "restart_cola")

    def test_port_check(self):
        # Порт :9067 должен быть открыт (cola-node работает)
        is_open = self.engine.check_port(9067)
        self.assertTrue(is_open, "Порт 9067 узла COL-A должен слушать")

    def test_autonomous_immediate_heal(self):
        # Организм не ожидает пользователя: регистрирует ошибку и сразу исцеляет!
        inc = self.engine.register_error(
            module="core_storage",
            error_message="database locked contention on sqlite",
            immediate_heal=True
        )
        self.assertEqual(inc.status, "AUTONOMOUSLY_HEALED")
        self.assertTrue(inc.recovery_verified)
        self.assertGreaterEqual(self.engine.autonomous_healed_count, 1)

    def test_watchdog_proactive_cycle(self):
        # Проактивный цикл иммунного дозора по топологии DAG
        report = self.engine.watchdog_cycle()
        self.assertEqual(report["status"], "OK")
        self.assertIn("anomalies_count", report)
        self.assertIn("healed_count", report)

if __name__ == "__main__":
    unittest.main()
