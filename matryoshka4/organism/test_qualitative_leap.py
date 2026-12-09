#!/usr/bin/env python3
"""
matryoshka4/organism/test_qualitative_leap.py — Тесты Движка Качественного Скачка (2024–2026)
Проверка современных механизмов фазового перехода:
  1. Partial Information Decomposition (PID) — Синергия против Избыточности и Гроккинг (Клаув et al. 2024);
  2. Колмогоровский коллапс алгоритмической сложности (ДеМосс et al. 2025, Physica D);
  3. De Novo Структурное Обучение — Active Inference BME/BMR (Фристон et al. 2024-2025);
  4. Самоорганизующаяся критичность (SOC) и Режимы с обострением (С.П. Курдюмов);
  5. Бесуммарно-безмультипликаторные троичные ярлыки (0 умножений, >60% ускорение).
"""

import unittest
import sys
import numpy as np
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

try:
    from organism.qualitative_leap_engine import (
        InformationTheoreticPhaseDetector,
        KolmogorovComplexityTracker,
        BayesianStructureLearning,
        SynergisticShortcutExecutor,
        SelfOrganizedCriticalityController,
        QualitativeLeapEngine,
        qualitative_leap_engine
    )
except ImportError:
    from matryoshka4.organism.qualitative_leap_engine import (
        InformationTheoreticPhaseDetector,
        KolmogorovComplexityTracker,
        BayesianStructureLearning,
        SynergisticShortcutExecutor,
        SelfOrganizedCriticalityController,
        QualitativeLeapEngine,
        qualitative_leap_engine
    )


class TestQualitativeLeapEngine(unittest.TestCase):
    def setUp(self):
        self.engine = QualitativeLeapEngine()

    def test_pid_information_decomposition(self):
        detector = InformationTheoreticPhaseDetector(critical_threshold=1.35)

        # 1. Матрица с высокой избыточностью (копирующие друг друга признаки)
        np.random.seed(42)
        base = np.random.randn(30, 1)
        redundant_data = np.hstack([base + np.random.randn(30, 1) * 0.05 for _ in range(4)])
        res_red = detector.compute_pid(redundant_data)
        self.assertGreater(res_red["redundancy"], 0.7)
        self.assertIn(res_red["phase"], ["MEMORIZATION", "CRITICAL_EMERGENCE"])

        # 2. Матрица с высокой синергией (независимые ортогональные компоненты)
        orthogonal_data = np.random.randn(30, 4)
        res_syn = detector.compute_pid(orthogonal_data)
        self.assertGreater(res_syn["synergy"], 0.7)
        self.assertGreater(res_syn["ratio"], res_red["ratio"])

    def test_kolmogorov_complexity_collapse(self):
        tracker = KolmogorovComplexityTracker()
        pre_rules = self.engine.pre_leap_rules
        post_rules = self.engine.post_leap_invariant_rules

        pre_k = tracker.estimate_complexity(pre_rules)
        post_k = tracker.estimate_complexity(post_rules)

        self.assertGreater(pre_k["raw_length_bytes"], post_k["raw_length_bytes"])
        self.assertGreater(pre_k["rules_count"], post_k["rules_count"])

        collapse_factor = pre_k["raw_length_bytes"] / max(1, post_k["raw_length_bytes"])
        self.assertGreaterEqual(collapse_factor, 5.0, "Колмогоровское сжатие при фазовом скачке должно быть >= 5x")

    def test_bayesian_structure_learning_bme_bmr(self):
        bsl = BayesianStructureLearning()

        # Проверка BME (расширение)
        node = bsl.execute_bme_expansion("Гидродинамика", "Троичное АЛУ", surprise_level=0.88)
        self.assertTrue(node["node_id"].startswith("META-NODE-"))
        self.assertEqual(len(bsl.synthesized_meta_nodes), 1)

        # Проверка BMR (редукция)
        bmr_res = bsl.execute_bmr_reduction(redundant_paths_count=10)
        self.assertTrue(bmr_res["least_action_path_found"])
        self.assertGreaterEqual(bmr_res["description_reduction_pct"], 80.0)

    def test_soc_criticality_and_avalanche(self):
        soc = SelfOrganizedCriticalityController()
        init_kappa = soc.criticality_kappa
        self.assertEqual(init_kappa, 1.0)

        # Адаптация kappa
        soc.update_criticality(incoming_fluctuations=0.8)
        self.assertGreater(soc.criticality_kappa, 1.0)

        soc.update_criticality(incoming_fluctuations=0.2)
        self.assertLess(soc.criticality_kappa, 1.1)

        # Лавина с обострением Курдюмова
        avalanche = soc.trigger_blowup_avalanche(seed_energy=0.95)
        self.assertGreater(avalanche["avalanche_cells_affected"], 0)
        self.assertIn("localized_structure", avalanche)

    def test_synergistic_ternary_shortcuts_execution(self):
        executor = SynergisticShortcutExecutor()

        # Тест сценария 1: Аварийный режим (высокое давление + вибрация + температура)
        pre1 = executor.solve_pre_leap_bruteforce(185.0, 50.0, 70.0)
        post1 = executor.solve_post_leap_shortcut(185.0, 50.0, 70.0)
        self.assertEqual(pre1["action"], post1["action"])
        self.assertEqual(post1["action"], "EMERGENCY_THROTTLE")
        self.assertEqual(post1["multiplications_count"], 0)
        self.assertGreater(pre1["multiplications_count"], 0)

        # Тест сценария 2: Перегрев (только температура превышена)
        pre2 = executor.solve_pre_leap_bruteforce(140.0, 20.0, 75.0)
        post2 = executor.solve_post_leap_shortcut(140.0, 20.0, 75.0)
        self.assertEqual(pre2["action"], post2["action"])
        self.assertEqual(post2["action"], "COOLING_BOOST")

        # Тест сценария 3: Оптимальный режим
        pre3 = executor.solve_pre_leap_bruteforce(150.0, 25.0, 45.0)
        post3 = executor.solve_post_leap_shortcut(150.0, 25.0, 45.0)
        self.assertEqual(pre3["action"], post3["action"])
        self.assertEqual(post3["action"], "OPTIMAL_FLOW")

    def test_full_qualitative_transition_cycle(self):
        leap = self.engine.execute_full_qualitative_transition("Трибология", "Пчелиный рой")
        self.assertEqual(leap["status"], "QUALITATIVE_LEAP_ACCOMPLISHED")
        self.assertTrue(leap["invariant_action_match"])
        self.assertGreater(leap["latency_reduction_pct"], 50.0)
        self.assertEqual(leap["multiplications_eliminated"], 24)
        self.assertIn("PID Grokking (Clauw et al. 2024)", leap["theoretical_foundation"])

    def test_system_phase_evaluation(self):
        eval_res = self.engine.evaluate_system_phase()
        self.assertIn("pid_analysis", eval_res)
        self.assertIn("kolmogorov_collapse_factor", eval_res)
        self.assertIn("soc_criticality_kappa", eval_res)
        self.assertGreater(eval_res["kolmogorov_collapse_factor"], 5.0)


if __name__ == "__main__":
    unittest.main()
