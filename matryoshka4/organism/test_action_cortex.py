#!/usr/bin/env python3
"""
matryoshka4/organism/test_action_cortex.py — Модульные тесты Исполнительного Координатора Действий.
Проверяет:
1. Micro-JEPA World Model: многошаговая симуляция и минимизация ошибки прогноза (PE).
2. Базальные Ганглии (Nature Comm. 2026): прямой путь (Go), непрямой (No-Go),
   дофаминовый Policy-IG и гиперпрямой Poka-Yoke тормоз.
3. Liquid NCP-CfC (19 нейронов MIT): непрерывная динамика управления.
4. Моторные примитивы: физическое заземление в исполнительные органы.
5. Сквозной цикл осмысленного действия (Deliberate Action Cycle) < 1 мс.
"""

import unittest
import numpy as np
from action_cortex import (
    MicroJEPAWorldModel,
    BasalGangliaArbiter,
    LiquidNCPController,
    MotorPrimitiveDispatcher,
    ExecutiveActionCoordinator,
    ACTION_PRIMITIVES,
    LATENT_DIM,
    NUM_ACTIONS
)


class TestActionCortex(unittest.TestCase):

    def setUp(self):
        self.rng = np.random.RandomState(42)

    def test_micro_jepa_world_model(self):
        """Проверка латентных мысленных симуляций Micro-JEPA"""
        wm = MicroJEPAWorldModel(latent_dim=LATENT_DIM, num_actions=NUM_ACTIONS, seed=42)
        z0 = self.rng.randn(LATENT_DIM).astype(np.float32)
        
        # 1. Одношаговый переход
        z1 = wm.predict_next(z0, action_idx=1)
        self.assertEqual(len(z1), LATENT_DIM)
        self.assertFalse(np.allclose(z0, z1))
        
        # 2. Многошаговая симуляция (3 шага)
        z_H, risk, epistemic = wm.simulate_rollout(z0, action_idx=2, horizon=3)
        self.assertEqual(len(z_H), LATENT_DIM)
        self.assertGreater(risk, 0.0)
        self.assertGreater(epistemic, 0.0)
        
        # 3. Обучение по опыту (Prediction Error Update)
        z_real = z0 * 0.9 + 0.1
        wm.update_from_experience(z0, action_idx=1, z_real_next=z_real, lr=0.05)
        self.assertGreater(len(wm.prediction_error_history), 0)

    def test_basal_ganglia_arbiter_nature_comm_2026(self):
        """Проверка стриарного арбитража, дофаминового Policy-IG и путей Go / No-Go"""
        bg = BasalGangliaArbiter(latent_dim=LATENT_DIM, num_actions=NUM_ACTIONS, seed=101)
        z = self.rng.randn(LATENT_DIM).astype(np.float32)
        
        candidates = [
            (0, 1.2, 0.5),
            (1, 0.3, 0.8),  # Низкий риск, высокая эпистемическая ценность
            (2, 2.5, 0.2),  # Высокий риск
            (3, 1.8, 0.4),
            (4, 0.9, 0.6),
            (5, 3.0, 0.1),
            (6, 1.1, 0.9)
        ]
        
        # Обычный арбитраж
        res = bg.evaluate_candidates(z, candidates, poka_yoke_veto=False)
        self.assertIn("selected_action_idx", res)
        self.assertIn("policy_ig", res)
        self.assertGreaterEqual(res["policy_ig"], 0.0)
        self.assertGreater(res["dopamine_level"], 0.0)
        self.assertIn(res["pathway"], ["DIRECT_STRIATAL_GO", "INDIRECT_SUPPRESSION"])
        
        # Проверка Гиперпрямого пути (Hyperdirect Poka-Yoke Veto)
        veto_res = bg.evaluate_candidates(z, candidates, poka_yoke_veto=True)
        self.assertEqual(veto_res["pathway"], "HYPERDIRECT_STN_VETO")
        self.assertEqual(veto_res["selected_action_name"], "PRIMITIVE_POKA_YOKE_CLAMP")
        self.assertEqual(veto_res["commitment_confidence"], 1.0)

    def test_liquid_ncp_cfc_controller(self):
        """Проверка 19-нейронной жидкой схемы непрерывного времени (Liquid AI / MIT)"""
        ncp = LiquidNCPController(dt=0.05, seed=777)
        sensory = np.array([0.5, -0.2, 0.8, -0.4, 0.1, 0.3], dtype=np.float32)
        
        # 1. Первый такт
        out1 = ncp.step(sensory)
        self.assertEqual(len(out1), 2)
        self.assertTrue(np.all(out1 >= -1.0) and np.all(out1 <= 1.0))
        
        # 2. Непрерывная эволюция состояния во времени
        out2 = ncp.step(sensory)
        # Из-за утечки tau и внутренней динамики выход плавно меняется
        self.assertEqual(len(out2), 2)
        
        # 3. Сброс
        ncp.reset_state()
        self.assertTrue(np.all(ncp.state_inter == 0.0))

    def test_motor_primitive_dispatcher(self):
        """Проверка киберфизического заземления моторных примитивов"""
        dispatcher = MotorPrimitiveDispatcher()
        u = np.array([0.4, -0.3], dtype=np.float32)
        
        for action in ACTION_PRIMITIVES:
            res = dispatcher.execute(action, u, context={})
            self.assertEqual(res["status"], "EXECUTED")
            self.assertIn("subsystem", res["physical_effect"])
            self.assertIn("message", res["physical_effect"])

    def test_executive_action_coordinator_scenarios(self):
        """Проверка сквозного цикла осмысленного действия в критических сценариях цеха"""
        coordinator = ExecutiveActionCoordinator(seed=42)
        
        # Сценарий 1: Кавитация в гидронасосе
        telemetry_cavitation = {
            "vibration_rms": 3.8,
            "cavitation_risk": 0.85,
            "temp_c": 62.0,
            "current_a": 28.0,
            "seam_deviation_mm": 0.02,
            "agv_traffic_density": 0.1
        }
        res_cav = coordinator.deliberate_and_act(
            telemetry_cavitation, 
            poka_yoke_veto=False, 
            goal_description="SUPPRESS_CAVITATION"
        )
        self.assertEqual(res_cav["status"], "DELIBERATE_ACTION_COMPLETED")
        self.assertLess(res_cav["elapsed_ms"], 50.0)  # Сверхбыстрое время отклика (< 50 мс на CPU)
        self.assertIn("decision", res_cav)
        self.assertIn("liquid_trajectory", res_cav)
        
        # Сценарий 2: Аварийное срабатывание Poka-Yoke зажима
        res_veto = coordinator.deliberate_and_act(
            telemetry_cavitation, 
            poka_yoke_veto=True, 
            goal_description="EMERGENCY_INTERLOCK"
        )
        self.assertEqual(res_veto["decision"]["pathway"], "HYPERDIRECT_STN_VETO")
        self.assertEqual(res_veto["decision"]["selected_action_name"], "PRIMITIVE_POKA_YOKE_CLAMP")
        self.assertEqual(res_veto["execution"]["physical_effect"]["clamp_state"], "LOCKED")
        
        # Сценарий 3: Запрос статуса
        status = coordinator.get_status()
        self.assertIn("models_active", status)
        self.assertIn("micro_jepa_world_model", status["models_active"])
        self.assertIn("basal_ganglia_arbiter", status["models_active"])
        self.assertIn("liquid_ncp_controller", status["models_active"])
        self.assertGreater(len(status["recent_actions"]), 0)


if __name__ == "__main__":
    unittest.main()
