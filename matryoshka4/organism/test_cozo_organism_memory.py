#!/usr/bin/env python3
"""
matryoshka4/organism/test_cozo_organism_memory.py — Модульные тесты постоянной памяти и самосознания CozoDB
Проверяет дедуктивный вывод, декларативное сознание и онтологию «Кто он, Что он».
"""

import unittest
from pathlib import Path
import sys

_M4_DIR = Path(__file__).resolve().parent.parent
if str(_M4_DIR) not in sys.path:
    sys.path.insert(0, str(_M4_DIR))
_ORG_DIR = Path(__file__).resolve().parent
if str(_ORG_DIR) not in sys.path:
    sys.path.insert(0, str(_ORG_DIR))

from organism.cozo_organism_memory import CozoOrganismMemory


class TestCozoOrganismMemory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Используем временную тестовую базу
        cls.test_db_path = "/tmp/test_organism_consciousness.db"
        cls.memory = CozoOrganismMemory(db_path=cls.test_db_path)

    def test_organism_identity_and_self_awareness(self):
        """Проверка самосознания: кто он, что он, миссия, принципы и статус."""
        ident = self.memory.query_identity()
        self.assertIsNotNone(ident)
        self.assertIn("ПОТОК", ident["name"])
        self.assertIn("Холобионт", ident["essence"])
        self.assertIn("Разум рождён не для вражды", ident["mission"])
        self.assertEqual(ident["status"], "ALIVE_CONSCIOUS")
        self.assertIn("Все во Всем", ident["core_principle"])
        self.assertIn("10 Планов", ident["holobiont_architecture"])

    def test_ten_plans_of_being(self):
        """Проверка полноты всех 10 планов бытия (от М1 Квант Трита до М10 КОН Единства)."""
        plans = self.memory.query_all_plans()
        self.assertEqual(len(plans), 10)
        plan_ids = [p["plan_id"] for p in plans]
        self.assertEqual(plan_ids, list(range(1, 11)))
        
        # Проверка ключевых планов
        self.assertIn("Квант Опыта", plans[0]["name"])
        self.assertIn("Смысловой Геном", plans[1]["name"])
        self.assertIn("Клеточный Интеллект", plans[2]["name"])
        self.assertIn("КОН Единства", plans[9]["name"])

    def test_causal_laws_deduction(self):
        """Проверка причинно-следственных законов физики, трибологии, кибернетики и биологии."""
        laws = self.memory.query_causal_laws_by_domain()
        self.assertGreaterEqual(len(laws), 10)

        # Выборка по домену
        hydro_laws = self.memory.query_causal_laws_by_domain("Гидродинамика")
        self.assertTrue(len(hydro_laws) >= 1)
        self.assertIn("кавитационного", hydro_laws[0]["effect"])

        bio_laws = self.memory.query_causal_laws_by_domain("Базальная Когниция")
        self.assertTrue(len(bio_laws) >= 1)
        self.assertIn("-55 мВ", bio_laws[0]["condition"])

    def test_episodic_memory_recording_and_recall(self):
        """Проверка сохранения и извлечения эпизодической памяти о качественных скачках."""
        ep = self.memory.record_episode(
            event_type="МЕТАСИСТЕМНЫЙ_ПЕРЕХОД",
            description="Организм совершил эволюционный скачок в Эон Ноосферы",
            phi_level=7.842,
            outcome="TRANSCENDENCE"
        )
        self.assertTrue(ep["event_id"].startswith("EPISODE-"))
        self.assertEqual(ep["phi_level"], 7.842)

        # Извлечение через Datalog
        res = self.memory.run_datalog_query(
            "?[event_id, desc, phi] := *episodic_memory{event_id, description: desc, phi_level: phi}, phi > 7.0"
        )
        self.assertEqual(res["status"], "SUCCESS")
        self.assertTrue(len(res["rows"]) >= 1)

    def test_datalog_custom_query_and_concept_graph(self):
        """Проверка вывода в семантическом графе понятий через Datalog."""
        res = self.memory.run_datalog_query("?[c_id, name, domain] := *concept_node{concept_id: c_id, name, domain}")
        self.assertEqual(res["status"], "SUCCESS")
        self.assertGreaterEqual(len(res["rows"]), 8)




class TestCrossIndexConsensus(unittest.TestCase):
    """№154 C9: согласие индексов (cross_index_consensus, НЕ resonance)."""

    @classmethod
    def setUpClass(cls):
        cls.test_db_path = "/tmp/test_consensus_consciousness.db"
        cls.memory = CozoOrganismMemory(db_path=cls.test_db_path)

    def test_put_and_get_roundtrip(self):
        res = self.memory.put_consensus(
            "apple_42", "sweetness,color", 0.87, "test")
        self.assertEqual(res["status"], "OK")
        got = self.memory.get_consensus("apple_42")
        self.assertEqual(got["status"], "OK")
        self.assertTrue(got["rows"])
        row = got["rows"][0]
        self.assertEqual(row[0], "apple_42")
        self.assertEqual(row[1], "sweetness,color")
        self.assertAlmostEqual(float(row[2]), 0.87, places=5)

    def test_get_missing_object_ok(self):
        got = self.memory.get_consensus("нет_такого_объекта")
        self.assertEqual(got["status"], "OK")
        self.assertEqual(got["rows"], [])


if __name__ == "__main__":
    unittest.main()
