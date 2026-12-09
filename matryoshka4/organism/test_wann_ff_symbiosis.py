#!/usr/bin/env python3
"""
matryoshka4/organism/test_wann_ff_symbiosis.py — Модульные тесты WANN (Инстинкт) + Forward-Forward (Опыт) + Silero Harmonizer
Проверяет:
  1. WANNInstinctGraph (42 узла) — топологию связей, инвариантность к весам W in {1.0, -1.0}.
  2. ForwardForwardExperienceNetwork — послойную добротность (Goodness), онлайн-обучение SCFF в ОЗУ.
  3. WANNForwardForwardSymbiosis — сквозную обработку транзакций баз (CozoDB, ClickHouse, InvenTree, COL-A).
  4. SileroFieldHarmonizer — прослушивание гармонии 5 баз, сонификацию поля (432 Гц) и речевой отчёт.
"""

import sys
import unittest
from pathlib import Path
import numpy as np

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(WORKSPACE_ROOT / "matryoshka4"))
sys.path.insert(0, str(WORKSPACE_ROOT))

from organism.wann_ff_symbiosis import (
    WANNInstinctGraph, ForwardForwardExperienceNetwork,
    WANNForwardForwardSymbiosis, wann_ff_symbiosis
)
from models.silero_field_harmonizer.field_harmonizer_engine import silero_field_harmonizer

class TestWANNFFSymbiosis(unittest.TestCase):
    def test_01_wann_instinct_graph(self):
        graph = WANNInstinctGraph()
        self.assertEqual(graph.num_inputs, 6)
        self.assertEqual(graph.num_outputs, 4)
        self.assertEqual(len(graph.nodes), 42) # 6 in + 4 out + 32 hidden

        # Тест при W = +1.0
        x_in = [1.0, 1.0, 1.0, 1.0, 1.0, 1.0]
        res_pos = graph.evaluate_instinct(x_in, shared_weight=1.0)
        self.assertGreater(res_pos["col_a_credit"], 0.5)
        self.assertGreater(res_pos["immune_health"], 0.5)

        # Тест при W = -1.0 (инверсия знака)
        res_neg = graph.evaluate_instinct(x_in, shared_weight=-1.0)
        self.assertNotEqual(res_pos["col_a_credit"], res_neg["col_a_credit"])

    def test_02_forward_forward_experience(self):
        ff_net = ForwardForwardExperienceNetwork()
        x_sample = np.array([0.9, 0.4, 0.8, 0.95, 1.2, 0.99], dtype=np.float32)

        # Прямой проход опыта
        exp_res = ff_net.forward_experience(x_sample)
        self.assertIn("total_goodness", exp_res)
        self.assertIn("experience_confidence", exp_res)
        self.assertLess(exp_res["latency_ms"], 10.0)

        # Онлайн-обучение SCFF
        x_pos = np.ones(6, dtype=np.float32) * 1.5
        x_neg = np.zeros(6, dtype=np.float32)
        ff_net.train_online(x_pos, x_neg)

    def test_03_symbiosis_transaction(self):
        # Штатная задача: закрыта, вклад 2.0, склад в порядке
        tx = {
            "task_closed": True,
            "partner_contribution": 2.0,
            "stock_ok": True,
            "catena_verified": True,
            "cozo_lock_free": True,
            "ltc_sync": 1.0
        }
        res = wann_ff_symbiosis.process_database_transaction(tx)
        self.assertEqual(res["status"], "SYMBIOSIS_EVALUATED")
        self.assertEqual(res["final_decisions"]["parts_reservation"], "CONFIRMED")
        self.assertEqual(res["final_decisions"]["immune_system_state"], "HEALTHY")
        self.assertLess(res["cycle_latency_ms"], 5.0)

    def test_04_silero_field_harmonizer(self):
        listen_res = silero_field_harmonizer.listen_databases_and_field()
        self.assertEqual(listen_res["status"], "HARMONY_ACTIVE")
        self.assertGreaterEqual(listen_res["field_harmony_score"], 0.5)
        self.assertEqual(listen_res["schumann_carrier_hz"], 7.83)
        self.assertEqual(listen_res["solfeggio_resonance_hz"], 432.0)
        self.assertEqual(len(listen_res["bases_health"]), 5)

        # Сонификация поля (WAV 432 Гц)
        wav_sonify = silero_field_harmonizer.sonify_field_stream(duration_sec=0.5)
        self.assertEqual(wav_sonify[:4], b"RIFF")
        self.assertEqual(wav_sonify[8:12], b"WAVE")
        self.assertGreater(len(wav_sonify), 1000)

        # Речевой аудиоотчет Silero
        wav_speech = silero_field_harmonizer.generate_harmony_speech(speaker="baya", emotion="calm")
        self.assertEqual(wav_speech[:4], b"RIFF")
        self.assertGreater(len(wav_speech), 1000)


if __name__ == "__main__":
    unittest.main()
