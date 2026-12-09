#!/usr/bin/env python3
"""
matryoshka4/organism/test_evolutionary_engines.py — Модульные тесты Эволюционных Нано-Сотрудников
Проверяет:
  1. Asynchronous Tsetlin Machine — побитовую логику, обучение Type I/II, 100% объяснимость формулами.
  2. WANN / NNiT — решение задач за счет топологии связей с единым весом, выращивание микро-контроллера.
  3. Forward-Forward — послойное обучение без Backpropagation через добротность (Goodness).
  4. Active Inference — минимизацию свободной энергии (VFE) и инстинкт самосохранения Организма.
  5. Modern Dense Hopfield EBM — термодинамическую релаксацию к аттрактору минимума энергии.
  6. Координатор EvolutionaryCadresCoordinator — сквозной такт < 15 мс.
"""

import sys
import unittest
from pathlib import Path
import numpy as np

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(WORKSPACE_ROOT / "matryoshka4"))
sys.path.insert(0, str(WORKSPACE_ROOT))

from organism.evolutionary_engines import (
    AsynchronousTsetlinMachine, WANNTypologyGenerator, ForwardForwardLearner,
    ActiveInferenceHomeostasisAgent, ModernHopfieldEnergyModel,
    EvolutionaryCadresCoordinator, evolutionary_cadres
)

class TestEvolutionaryEngines(unittest.TestCase):
    def test_01_tsetlin_machine(self):
        tm = AsynchronousTsetlinMachine(num_clauses=20, num_features=8)
        self.assertEqual(tm.num_clauses, 20)
        self.assertEqual(tm.num_features, 8)

        # Предикт
        x_in = np.array([True, True, False, True, True, False, True, False])
        res = tm.predict(x_in)
        self.assertIn(res["verdict"], [0, 1])
        self.assertIn("Bitwise Boolean Logic", res["arithmetic"])

        # Обучающий такт
        tm.train_step(x_in, target_y=1)
        rules = tm.explain_rules(top_k=2)
        self.assertGreaterEqual(len(rules), 1)
        self.assertIn("ПРАВИЛО", rules[0])

    def test_02_wann_topology_generator(self):
        wann = WANNTypologyGenerator(num_inputs=4, num_outputs=2)
        init_nodes = len(wann.nodes)

        # Прогон с единым унифицированным весом (WANN)
        out1 = wann.forward_weight_agnostic([0.5, 0.2, -0.4, 0.8], shared_weight=1.0)
        out2 = wann.forward_weight_agnostic([0.5, 0.2, -0.4, 0.8], shared_weight=-1.0)
        self.assertEqual(len(out1), 2)
        self.assertNotEqual(out1, out2)

        # NNiT выращивание контроллера под новый станок
        grow_res = wann.grow_microcontroller_for_machine("CNC_MILL_MACHINE_NEW")
        self.assertEqual(grow_res["status"], "TOPOLOGY_GROWN")
        self.assertGreater(len(wann.nodes), init_nodes)

    def test_03_forward_forward_learner(self):
        ff = ForwardForwardLearner(layer_dims=[6, 12, 12, 6])
        x_pos = np.array([1.0, 0.8, 0.2, 0.9, 0.1, 0.7], dtype=np.float32)
        x_neg = np.array([0.0, 0.1, 0.9, 0.0, 0.8, 0.1], dtype=np.float32)

        # Предикт добротности
        pred_before = ff.predict_goodness(x_pos)
        self.assertIn("total_goodness", pred_before)
        self.assertIn(pred_before["verdict"], ["HEALTHY_DATA", "ANOMALOUS_DATA"])

        # Онлайн-обучение без обратного прохода
        train_res = ff.train_contrastive_pass(x_pos, x_neg)
        self.assertEqual(train_res["status"], "FF_UPDATED_ONLINE")
        self.assertEqual(train_res["layers_trained"], 3)

    def test_04_active_inference_homeostasis(self):
        agent = ActiveInferenceHomeostasisAgent()

        # Тест идеального гомеостаза
        healthy_sensors = {
            "pressure_bar": 50.0,
            "vibration_rms": 1.2,
            "pulse_bpm": 20.0,
            "cpu_temp_c": 45.0,
            "open_services_ratio": 1.0,
            "unresolved_incidents": 0.0
        }
        res_h = agent.evaluate_variational_free_energy(healthy_sensors)
        self.assertTrue(res_h["is_homeostatic"])
        self.assertEqual(res_h["recommended_homeostatic_action"], "MAINTAIN_HOMEOSTASIS")

        # Тест удивления (сбой по давлению и вибрации)
        broken_sensors = {
            "pressure_bar": 120.0, # Аномальное давление
            "vibration_rms": 8.5,  # Сильная вибрация
            "pulse_bpm": 20.0,
            "cpu_temp_c": 45.0,
            "open_services_ratio": 1.0,
            "unresolved_incidents": 0.0
        }
        res_b = agent.evaluate_variational_free_energy(broken_sensors)
        self.assertFalse(res_b["is_homeostatic"])
        self.assertGreater(res_b["variational_free_energy"], res_h["variational_free_energy"])
        self.assertIn(res_b["recommended_homeostatic_action"], ["ADJUST_HYDRAULIC_BYPASS", "SLOW_SPINDLE_FEED_RATE"])

    def test_05_modern_hopfield_ebm(self):
        hopfield = ModernHopfieldEnergyModel(dim=8, beta=3.0)
        # Вектор со смещением к первому аттрактору
        perturbed = [0.9, 0.8, 0.1, 0.0, 0.9, 0.1, 0.8, 0.9]
        res = hopfield.relax_to_equilibrium(perturbed, max_steps=2)
        self.assertEqual(res["status"], "EQUILIBRIUM_REACHED")
        self.assertIn("equilibrium_energy", res)
        self.assertEqual(res["dominant_attractor_index"], 0)

    def test_06_evolutionary_cadres_coordinator(self):
        rep = evolutionary_cadres.get_cadres_report()
        self.assertEqual(rep["status"], "CADRES_ACTIVE")
        self.assertEqual(len(rep["subsystems"]), 5)

        cycle = evolutionary_cadres.execute_symbiotic_cycle()
        self.assertEqual(cycle["status"], "SYMBIOTIC_CYCLE_COMPLETE")
        self.assertLess(cycle["cycle_latency_ms"], 15.0)


if __name__ == "__main__":
    unittest.main()
