#!/usr/bin/env python3
"""
test_self_healing.py — Модульные тесты Штаба Самопомощи, Иммунного Исцеления и Реестра Справочников.
"""

import sys
import unittest
import tempfile
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(WORKSPACE_ROOT / "matryoshka4"))

from organism.self_healing import SelfHealingEngine, KnowledgeSourcesManager, DEPARTMENTS

class TestSelfHealing(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_sources_path = Path(self.tmp_dir.name) / "test_sources.json"
        self.sources_mgr = KnowledgeSourcesManager(config_path=self.tmp_sources_path)
        self.engine = SelfHealingEngine(sources_manager=self.sources_mgr)

    def tearDown(self):
        self.tmp_dir.cleanup()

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

    def test_default_knowledge_sources_and_repo(self):
        # Проверка репозитория по умолчанию: COL-O/POTOK
        self.assertEqual(self.sources_mgr.get_default_repo(), "COL-O/POTOK")
        self.assertEqual(self.engine.repo, "COL-O/POTOK")

        sources = self.sources_mgr.get_sources()
        self.assertGreaterEqual(len(sources), 5)

        targets = [s["target"] for s in sources]
        self.assertIn("COL-O/POTOK", targets)
        self.assertIn("iota-uz/iota-sdk", targets)
        self.assertIn("inventree/InvenTree", targets)
        self.assertIn("docs/matryoshka4", targets)

    def test_add_update_delete_knowledge_source(self):
        # 1. Добавление нового кастомного репозитория/справочника
        new_source = self.sources_mgr.add_source({
            "name": "Custom CNC Hardware Repository",
            "type": "github_repo",
            "target": "my-artel/cnc-plasma",
            "description": "Спецификации и G-код для плазмореза",
            "tags": ["cnc", "plasma", "hardware"],
            "enabled": True
        })
        self.assertTrue(new_source["id"].startswith("src_"))
        self.assertEqual(new_source["target"], "my-artel/cnc-plasma")

        # 2. Обновление источника
        updated = self.sources_mgr.update_source(new_source["id"], {
            "description": "Обновленное описание G-код и лазерного раскроя",
            "enabled": False
        })
        self.assertIsNotNone(updated)
        self.assertFalse(updated["enabled"])
        self.assertEqual(updated["description"], "Обновленное описание G-код и лазерного раскроя")

        # 3. Удаление источника
        del_ok = self.sources_mgr.delete_source(new_source["id"])
        self.assertTrue(del_ok)
        all_ids = [s["id"] for s in self.sources_mgr.get_sources()]
        self.assertNotIn(new_source["id"], all_ids)

    def test_set_default_repo(self):
        # Смена репозитория по умолчанию
        self.sources_mgr.set_default_repo("iota-uz/iota-sdk")
        self.assertEqual(self.sources_mgr.get_default_repo(), "iota-uz/iota-sdk")
        self.assertEqual(self.engine.repo, "iota-uz/iota-sdk")

        # Возврат к COL-O/POTOK
        self.sources_mgr.set_default_repo("COL-O/POTOK")
        self.assertEqual(self.sources_mgr.get_default_repo(), "COL-O/POTOK")

    def test_search_sources_local_and_web(self):
        # Поиск по локальной монографии
        results = self.sources_mgr.search_all_sources("нотариат реестр", source_id="src_local_docs")
        self.assertTrue(len(results) > 0, "Локальный поиск должен найти монографию по нотариату или реестру")
        self.assertEqual(results[0]["source_type"], "local_doc")
        self.assertIn("docs/matryoshka4", results[0]["target"])

        # Поиск по OSE Wiki
        ose_results = self.sources_mgr.search_all_sources("lifetrac tractor", source_id="src_ose_wiki")
        self.assertTrue(len(ose_results) > 0)
        self.assertEqual(ose_results[0]["source_type"], "web_doc")

if __name__ == "__main__":
    unittest.main()
