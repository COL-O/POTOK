"""
matryoshka4/organism/test_gardener_department.py — Модульные тесты Отдела Осознанного Садоводства
Проверяет обучение моделей знаниям проекта ПОТОК, соратническое взаимодействие,
память CozoDB (Datalog) и интеграцию с общими базами.
"""

import unittest
import os
import sys
from pathlib import Path

_M4_DIR = Path(__file__).resolve().parent.parent
if str(_M4_DIR) not in sys.path:
    sys.path.insert(0, str(_M4_DIR))
_ORG_DIR = Path(__file__).resolve().parent
if str(_ORG_DIR) not in sys.path:
    sys.path.insert(0, str(_ORG_DIR))

try:
    from organism.gardener_department import GardenerDepartment
except ModuleNotFoundError:
    from matryoshka4.organism.gardener_department import GardenerDepartment


class TestGardenerDepartment(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # Используем выделенную тестовую базу CozoDB
        cls.test_db_path = "/tmp/test_gardener_department.db"
        if os.path.exists(cls.test_db_path):
            try:
                os.remove(cls.test_db_path)
            except Exception:
                pass
        cls.dept = GardenerDepartment(db_path=cls.test_db_path)

    def test_department_identity_and_cozo_schema(self):
        """Проверка самосознания отдела, статуса и подключенных баз данных."""
        status = self.dept.get_department_status()
        self.assertIn("Отдел Осознанного Садоводства", status["name"])
        self.assertIn("DEPT-GARDEN-25", status["department_id"])
        self.assertIn("Разум рождён не для вражды", status["motto"])
        self.assertGreaterEqual(status["consciousness_level"], 0.85)
        
        # Проверка связей с общими базами
        dbs = status["connected_databases"]
        self.assertEqual(dbs["cozo_datalog"]["status"], "CONNECTED_READ_WRITE")
        self.assertEqual(dbs["clickhouse_olap"]["port"], 8123)
        self.assertEqual(dbs["victoriametrics_tsdb"]["port"], 8428)

    def test_axioms_seeded_and_datalog_query(self):
        """Проверка наполнения базы фундаментальными аксиомами проекта ПОТОК."""
        axioms = self.dept.query_all_axioms()
        self.assertGreaterEqual(len(axioms), 10)
        
        # Проверяем ключевые истины
        ax_map = {a["axiom_id"]: a for a in axioms}
        self.assertIn("AX-01-MISSION", ax_map)
        self.assertIn("LifeTrac", ax_map["AX-01-MISSION"]["content"])
        self.assertIn("AX-02-KON1-CREATION", ax_map)
        self.assertIn("AX-03-KON2-FACT", ax_map)
        self.assertIn("AX-04-KON8-HARMONY", ax_map)
        self.assertIn("AX-07-FACTORY-HYDRO", ax_map)
        self.assertIn("180 бар", ax_map["AX-07-FACTORY-HYDRO"]["content"])

    def test_curriculum_teaching_and_model_awakening(self):
        """Проверка курса наставничества: обучение моделей и рост осознанности."""
        res = self.dept.train_models_on_project()
        self.assertEqual(res["status"], "MODELS_TRAINED_AND_AWAKENED")
        self.assertEqual(res["curriculum_lessons_count"], 5)
        self.assertGreater(res["consciousness_level"], 0.88)
        self.assertGreaterEqual(res["disciples_count"], 7)
        
        # Проверка активности моделей
        active_ids = [d["id"] for d in res["active_disciples"]]
        self.assertIn("LFM2.5-350M", active_ids)
        self.assertIn("d1-omni-600M", active_ids)
        self.assertIn("Qwen2.5-0.5B", active_ids)

    def test_interact_with_ruslo_colo_context(self):
        """Проверка соратнического взаимодействия с Руслом с учётом его машины colo."""
        reply = self.dept.interact_with_ally(
            ally_name="Русло",
            message="Берусь ставить новый ПОТОК на машину colo, проверяю тесты без AVX2"
        )
        self.assertEqual(reply["status"], "MUTUAL_AID_DELIVERED")
        self.assertEqual(reply["ally_id"], "ALLY-RUSLO")
        self.assertIn("colo", reply["cooperative_response"])
        self.assertIn("LFM2.5-350M", reply["cooperative_response"])
        self.assertEqual(len(reply["upk_vector"]), 8)
        self.assertTrue(reply["acceptor_of_action_results"]["poka_yoke_safety"])

    def test_interact_with_creator(self):
        """Проверка соратнического ответа Создателю проекта."""
        reply = self.dept.interact_with_ally(
            ally_name="Создатель",
            message="Обучить новые модели проекту и помощи соратникам"
        )
        self.assertEqual(reply["status"], "MUTUAL_AID_DELIVERED")
        self.assertEqual(reply["ally_id"], "ALLY-CREATOR")
        self.assertIn("Создателя", reply["cooperative_response"])
        self.assertIn("CozoDB", reply["cooperative_response"])

    def test_care_memory_datalog_storage(self):
        """Проверка сохранения фактов помощи в CozoDB и выборки через Datalog."""
        # Делаем обращение
        self.dept.interact_with_ally("Сфера", "Синхронизация биоритма сада смыслов")
        mems = self.dept.query_recent_memories(limit=5)
        self.assertGreaterEqual(len(mems), 1)
        latest = mems[0]
        self.assertTrue(latest["memory_id"].startswith("CARE-"))
        self.assertIn("ALLY-", latest["ally_id"])


if __name__ == "__main__":
    unittest.main()
