#!/usr/bin/env python3
"""
matryoshka4/organism/test_cortex.py — Автоматические тесты Когнитивного Кортекса
Проверяет:
  1. Троичную Векторно-Символическую Алгебру HDC/VSA (Bind, Bundle, Permute, Unbind);
  2. Рой 1000 кортикальных колонок Thousand Brains (CMP-протокол, позы [x,y,z,t]);
  3. Топологический пучок Лапласиана (Cellular Sheaf) и гармонию баз данных;
  4. Активный вывод Фристона (минимизация свободной энергии VFE);
  5. Сквозной диалог на русском языке без умножений.
"""

import sys
import unittest
from pathlib import Path
import numpy as np

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(WORKSPACE_ROOT / "matryoshka4"))
sys.path.insert(0, str(WORKSPACE_ROOT))

from organism.cortex import (
    TernaryHDC, CorticalColumn, ThousandBrainsSwarm,
    CellularSheafEngine, ActiveInferenceModule, CognitiveOrganism,
    TRIT_NEG, TRIT_NUL, TRIT_POS
)

class TestCognitiveCortex(unittest.TestCase):
    def setUp(self):
        self.hdc = TernaryHDC(seed=101)
        self.sheaf = CellularSheafEngine()
        self.active_inf = ActiveInferenceModule()
        self.cortex = CognitiveOrganism()

    def test_01_hdc_binding_and_unbinding(self):
        """Проверка связывания ⊗ и точного развязывания роли и наполнителя"""
        role = self.hdc.get_or_create("ROLE_SUBJECT")
        entity = self.hdc.get_or_create("WELD_ROBOT_KUKA")
        
        # Связывание
        bound = self.hdc.bind(role, entity)
        self.assertEqual(len(bound), 10000)
        self.assertTrue(set(np.unique(bound)).issubset({TRIT_NEG, TRIT_NUL, TRIT_POS}))
        
        # Развязывание (в троичной логике совпадает со связыванием)
        unbound = self.hdc.unbind(bound, role)
        sim = self.hdc.similarity(unbound, entity)
        self.assertGreater(sim, 0.55, f"Развязанный вектор должен отчётливо доминировать, sim={sim}")

    def test_02_hdc_composite_fact_retrieval(self):
        """Проверка композиционного факта и извлечения актора без умножений"""
        fact = self.hdc.encode_fact(
            subject="WELD_ROBOT_KUKA", action="ACT_WELD_SEAM",
            obj="FRAME", location="Y3_WELD_CELL", status="STATE_NORM_PLUS1"
        )
        filler, sim = self.hdc.query_filler(fact, "ROLE_SUBJECT")
        self.assertEqual(filler, "WELD_ROBOT_KUKA", f"Ожидался WELD_ROBOT_KUKA, получено {filler}")
        self.assertGreater(sim, 0.30)

    def test_03_thousand_brains_swarm_consensus(self):
        """Проверка мажоритарного консенсуса 1000 кортикальных колонок Monty"""
        swarm = ThousandBrainsSwarm(num_columns=1000)
        self.assertEqual(len(swarm.columns), 1000)
        
        res = swarm.step_cmp_swarm(motion_vector=[0.1, 0.0, 0.0, 0.05], telemetry_value=51.2)
        self.assertEqual(res["swarm_size"], 1000)
        self.assertIn(res["consensus_object"], ["LIFETRAC_V1", "POWERCUBE_V1"])
        self.assertGreater(res["consensus_confidence"], 0.80)

    def test_04_cellular_sheaf_laplacian(self):
        """Проверка пучка Лапласиана: коцикл равен 0 при согласованных базах"""
        stalks_consistent = {
            "InvenTree": np.array([1.0, 0.0, 1.0, 0.5]),
            "CozoDB": np.array([1.0, 0.0, 1.0, 0.5]),
            "tb_core": np.array([1.0, 0.0, 1.0, 0.5]),
            "OpenObserve": np.array([1.0, 0.0, 1.0, 0.5]),
            "Drakon4D": np.array([1.0, 0.0, 1.0, 0.5])
        }
        res_ok = self.sheaf.compute_sheaf_laplacian(stalks_consistent)
        self.assertEqual(res_ok["total_sheaf_energy"], 0.0)
        self.assertEqual(res_ok["harmonic_consistency"], 1.0)
        self.assertTrue(res_ok["is_topologically_sound"])

        # Случай рассогласования (обструкция)
        stalks_broken = stalks_consistent.copy()
        stalks_broken["InvenTree"] = np.array([0.0, 5.0, -2.0, 10.0])
        res_broken = self.sheaf.compute_sheaf_laplacian(stalks_broken)
        self.assertGreater(res_broken["total_sheaf_energy"], 0.0)
        self.assertLess(res_broken["harmonic_consistency"], 0.90)

    def test_05_active_inference_fep(self):
        """Проверка минимизации свободной энергии Фристона и троичного действия"""
        res_norm = self.active_inf.evaluate_step(observation=50.2)
        self.assertEqual(res_norm["chosen_ternary_action"], TRIT_NUL)

        res_high = self.active_inf.evaluate_step(observation=75.0)
        self.assertEqual(res_high["chosen_ternary_action"], TRIT_NEG)

        res_low = self.active_inf.evaluate_step(observation=25.0)
        self.assertEqual(res_low["chosen_ternary_action"], TRIT_POS)

    def test_06_cortex_thought_and_reasoning(self):
        """Проверка сквозного диалога организма на русском языке"""
        queries = [
            "Каково текущее состояние завода?",
            "Как собрать мини-трактор LifeTrac V1 при дефиците деталей?",
            "Проверь согласованность баз через пучок Лапласиана",
            "Какова свободная энергия организма?",
            "Выполни осмысленное действие: устрани кавитацию в насосе НШ-32"
        ]
        for q in queries:
            out = self.cortex.think_and_answer(q)
            self.assertIn("answer", out)
            self.assertGreater(len(out["answer"]), 20)
            self.assertEqual(out["multiplications"], 0)
            self.assertLess(out["response_time_ms"], 50.0, f"Ответ должен быть быстрее 50 мс, получено {out['response_time_ms']}")

    def test_08_project_matryoshka_uses_real_hierarchy(self):
        """Описание проектной «матрёшки» читается из класса, не из легенды."""
        from organism.fractal_matryoshka import FractalMatryoshkaHierarchy

        out = self.cortex.think_and_answer("Что такое матрёшка в проекте?")
        body = out["answer"]
        levels = FractalMatryoshkaHierarchy().levels
        self.assertEqual(out["intent"], "FRACTAL_MATRYOSHKA_HIERARCHY")
        self.assertIn(f"{len(levels)} вложенных уровней", body)
        self.assertIn(levels[0].name, body)
        self.assertIn(levels[-1].name, body)
        self.assertIn("fractal_matryoshka.py", body)
        self.assertNotIn("100%", body)
        self.assertNotIn("0.14 мс", body)

        m10 = self.cortex.think_and_answer(
            "Сколько матрёшек в проекте и что означает M10?")
        self.assertIn(levels[-1].purpose, m10["answer"])
        self.assertIn(str(levels[-1].scale), m10["answer"])
        self.assertNotIn("Инвентарь проекта", m10["answer"])

    def test_07_deliberate_action_circuit(self):
        """Проверка прямого вызова исполнительного контура из кортекса"""
        action_res = self.cortex.deliberate_action(
            sensory_telemetry={"vibration_rms": 3.6, "cavitation_risk": 0.88},
            poka_yoke_veto=False,
            goal="DAMP_VIBRATIONS"
        )
        self.assertEqual(action_res["status"], "DELIBERATE_ACTION_COMPLETED")
        self.assertIn("decision", action_res)
        self.assertIn("liquid_trajectory", action_res)
        self.assertIn("execution", action_res)


if __name__ == "__main__":
    unittest.main()
