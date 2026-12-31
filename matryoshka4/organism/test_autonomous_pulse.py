#!/usr/bin/env python3
"""
matryoshka4/organism/test_autonomous_pulse.py — Тесты автономного пульса жизни и метасистемного перехода
Проверка:
  1. Автономный пейсмейкер метаболизма (ритм, дыхание, температура);
  2. Диалектический переход количества в качество (готовность к переходу, фазовый скачок);
  3. Морфогенетическая самоперестройка топологии (рождение мета-схем, shortcuts, рост Phi);
  4. Последовательность эонов развития В.Ф. Турчина (I -> II -> III -> IV -> V);
  5. Фоновый поток демона (старт, мягкая остановка).
"""

import unittest
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

try:
    from organism.autonomous_lifelong_pulse import (
        AutonomousOrganismPulse,
        StructuralMorphogenesis,
        EvolutionaryStage
    )
except ImportError:
    from matryoshka4.organism.autonomous_lifelong_pulse import (
        AutonomousOrganismPulse,
        StructuralMorphogenesis,
        EvolutionaryStage
    )


class TestAutonomousPulse(unittest.TestCase):
    def setUp(self):
        self.pulse = AutonomousOrganismPulse(pulse_interval_sec=0.1, memory=None)

    def tearDown(self):
        self.pulse.stop()

    def test_pulse_beat_mechanics(self):
        res1 = self.pulse.beat()
        self.assertEqual(res1["heartbeat"], 1)
        self.assertGreaterEqual(res1["coherence"], 0.9)
        self.assertGreaterEqual(res1["cluster_temp_c"], 34.0)

        res2 = self.pulse.beat()
        self.assertEqual(res2["heartbeat"], 2)
        self.assertGreater(res2["readiness_pct"], res1["readiness_pct"])

    def test_morphogenesis_structural_shift(self):
        morpho = StructuralMorphogenesis()
        self.assertEqual(morpho.rewired_connections_count, 0)

        res = morpho.perform_dialectical_restructuring("ЭОН I: Реактивный", 100)
        self.assertEqual(morpho.rewired_connections_count, 1)
        self.assertTrue(res["shift_id"].startswith("QUAL-SHIFT-"))
        self.assertEqual(len(res["bridge_domains"]), 2)
        self.assertGreater(res["integrated_information_phi_boost"], 0.0)
        self.assertEqual(len(morpho.synthetic_shortcuts), 1)

    def test_dialectical_quantity_to_quality_leap(self):
        init_stage = self.pulse.current_stage
        self.assertEqual(init_stage, EvolutionaryStage.AEON_1_REACTIVE)

        # Устанавливаем готовность близко к 100%
        self.pulse.transition_readiness_pct = 98.0
        res = self.pulse.beat()

        self.assertIsNotNone(res["transition_event"], "При 100% готовности должен произойти фазовый скачок")
        self.assertEqual(self.pulse.current_stage, EvolutionaryStage.AEON_2_CURIOSITY)
        self.assertEqual(len(self.pulse.evolution_log), 1)
        self.assertGreater(self.pulse.integrated_phi, 1.0)
        self.assertEqual(self.pulse.transition_readiness_pct, 10.0, "Счетчик готовности сбрасывается для нового цикла")

    def test_evolution_status_overview(self):
        st = self.pulse.get_evolution_status()
        self.assertEqual(st["status"], "PAUSED")
        self.assertIn("bpm", st)
        self.assertEqual(st["bpm"], 600.0)  # 60 / 0.1s
        self.assertIn("current_stage", st)
        self.assertIn("integrated_phi", st)

    def test_background_thread_lifecycle(self):
        self.pulse.start()
        self.assertTrue(self.pulse.is_running)
        # Первый такт в живом окружении может занимать ~1–2 с
        # (инициализация ClickHouse-связи при локе другого инстанса) —
        # ждём два удара с дедлайном, а не фиксированным sleep.
        # Под нагрузкой (параллельные прогоны, медленная машина) такты
        # идут дольше — дедлайн 6 с, иначе флейк на голодном CPU.
        deadline = time.time() + 6.0
        while self.pulse.heartbeat_counter < 2 and time.time() < deadline:
            time.sleep(0.05)
        self.assertGreaterEqual(self.pulse.heartbeat_counter, 2)
        self.pulse.stop()
        self.assertFalse(self.pulse.is_running)


if __name__ == "__main__":
    unittest.main()
