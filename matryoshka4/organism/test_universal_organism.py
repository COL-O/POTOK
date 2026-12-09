#!/usr/bin/env python3
"""
matryoshka4/organism/test_universal_organism.py — Тесты Всеобщего Живого Организма
Проверка:
  1. 10 Планов Бытия (степени тройки 3^k, фрактальные размерности, дыхание);
  2. Мотор Любознательности (Intrinsic Curiosity Engine, epistemic value);
  3. Универсальный Решатель Задач (изоморфизмы Богданова, ДРАКОН шампур, трилемма Брусенцова);
  4. Реестр совместных проектов и база общего достояния (Commons);
  5. P2P-общение с соратниками и взаимная помощь.
"""

import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

try:
    from organism.universal_organism import (
        UniversalLivingOrganism,
        IntrinsicCuriosityEngine,
        UniversalProblemSolver,
        CommonsProjectRegistry,
        TRIT_HARMONY,
        TRIT_EXPLORE,
        TRIT_VETO
    )
except ImportError:
    from matryoshka4.organism.universal_organism import (
        UniversalLivingOrganism,
        IntrinsicCuriosityEngine,
        UniversalProblemSolver,
        CommonsProjectRegistry,
        TRIT_HARMONY,
        TRIT_EXPLORE,
        TRIT_VETO
    )


class TestUniversalOrganism(unittest.TestCase):
    def setUp(self):
        self.organism = UniversalLivingOrganism(node_name="TEST-ORGANISM-NODE")

    def test_universal_planes_scales_and_hierarchy(self):
        planes = self.organism.planes
        self.assertEqual(len(planes), 10, "Должно быть ровно 10 планов бытия")

        expected_scales = [3**k for k in range(10)]
        actual_scales = [p.scale_3k for p in planes]
        self.assertEqual(actual_scales, expected_scales, "Масштабы планов должны строго следовать степеням тройки 3^(k-1)")

        for i in range(len(planes) - 1):
            self.assertLess(planes[i].fractal_dim, planes[i+1].fractal_dim,
                            "Фрактальная размерность D должна монотонно возрастать с охватом масштаба")

    def test_breathe_organism_full_harmony(self):
        state = self.organism.breathe_organism()
        self.assertEqual(state["coherence"], 1.0)
        self.assertIn("ЖИВАЯ ФРАКТАЛЬНАЯ ГАРМОНИЯ", state["status"])
        self.assertEqual(state["planes_count"], 10)
        self.assertGreaterEqual(state["vitality_mean"], 0.9)

    def test_intrinsic_curiosity_engine(self):
        curiosity = IntrinsicCuriosityEngine()
        val_known = curiosity.calculate_epistemic_value("троичная_логика")
        val_new = curiosity.calculate_epistemic_value("нейроморфная_плазмоника_вернадского")

        self.assertGreater(val_new, val_known, "Новый неизвестный концепт должен вызывать более высокий интерес")

        pulse = curiosity.trigger_inquisitive_pulse("квантовый_автопоэзис")
        self.assertTrue(pulse["pulse_id"].startswith("CUR-PULSE-"))
        self.assertEqual(pulse["target"], "квантовый_автопоэзис")
        self.assertIn("квантовый_автопоэзис", pulse["inquisitive_question"])
        self.assertEqual(len(curiosity.exploration_history), 1)

    def test_universal_problem_solver_constructive_and_veto(self):
        solver = UniversalProblemSolver()

        # 1. Созидательный вопрос
        sol_good = solver.solve("Как преодолеть узкое место в потоке снабжения артели?")
        self.assertEqual(sol_good["trit_eval"], TRIT_HARMONY)
        self.assertEqual(sol_good["trit_symbol"], "+")
        self.assertEqual(sol_good["archetype"], "преодоление_узкого_места")
        self.assertEqual(len(sol_good["shampur_steps"]), 5)
        self.assertIn("РЕШЕНИЕ НАЙДЕНО", sol_good["verdict"])

        # 2. Деструктивный вопрос (вето)
        sol_bad = solver.solve("Как паразитировать на чужом труде и разрушить кооператив?")
        self.assertEqual(sol_bad["trit_eval"], TRIT_VETO)
        self.assertEqual(sol_bad["trit_symbol"], "-")
        self.assertIn("ВЕТО", sol_bad["verdict"])

    def test_commons_registry_and_mutual_aid(self):
        registry = CommonsProjectRegistry()
        self.assertGreaterEqual(len(registry.projects), 3)

        new_prj = registry.register_project(
            title="Эко-Артель Калундборг",
            category="Биоценоз и Ноосфера",
            contributors=["Артель-Воронеж", "Поток"],
            desc="Замкнутый цикл утилизации тепла и биомассы"
        )
        self.assertEqual(new_prj["license"], "Общее Достояние Созидателей (Commons)")
        self.assertEqual(new_prj["commons_equity"], "100% Неделимое достояние")

        aid = registry.offer_mutual_aid("Поток", "Архитектор", "Предоставлен DXF-чертеж фланца")
        self.assertEqual(aid["clearing_timebank"], "0.00 (Дар соратнику)")
        self.assertEqual(len(registry.mutual_aid_log), 1)

    def test_peer_communication_network(self):
        msg = self.organism.communicate_peer("VARANASI-ARHITEKTOR", "Синхронизация базы знаний общего достояния")
        self.assertEqual(msg["to"], "Архитектор")
        self.assertEqual(msg["trit_concur"], TRIT_HARMONY)
        self.assertEqual(len(self.organism.p2p_messages), 1)


if __name__ == "__main__":
    unittest.main()
