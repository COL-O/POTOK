#!/usr/bin/env python3
"""
matryoshka4/organism/test_nano_guilds.py — Автоматические тесты Нано-Гильдий Организма
"""

import sys
import unittest
from pathlib import Path
import numpy as np

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(WORKSPACE_ROOT / "matryoshka4"))
sys.path.insert(0, str(WORKSPACE_ROOT))

from organism.nano_guilds import (
    MorletWaveletNet, DendriticNeuron, NextGenReservoir,
    TernaryBAM, AstrocyteRegulator, ELMFastAdaptor, NanoSwarmRegistry,
    TRIT_NEG, TRIT_NUL, TRIT_POS
)

class TestNanoGuilds(unittest.TestCase):
    def test_01_wavelet_net(self):
        wnn = MorletWaveletNet()
        # Чистый гармонический сигнал
        sig_clean = [50.0 + 2.0 * np.sin(i * 0.1) for i in range(30)]
        res_clean = wnn.analyze_vibration(sig_clean)
        self.assertFalse(res_clean["is_critical"])
        self.assertIn("НОРМАЛЬНЫЙ", res_clean["diagnosis"])

        # Аномальный сигнал высокой амплитуды и частоты (кавитация)
        sig_anom = [50.0 + 50.0 * np.sin(i * 0.5) for i in range(30)]
        res_anom = wnn.analyze_vibration(sig_anom)
        self.assertGreater(res_anom["energy"], res_clean["energy"])

    def test_02_dendritic_neuron(self):
        dend = DendriticNeuron(num_branches=4, inputs_per_branch=3, seed=42)
        x = np.array([1, 1, 1, 1, 1, 1], dtype=np.int8)
        res = dend.evaluate(x)
        self.assertIn(res["ternary_verdict"], [TRIT_NEG, TRIT_NUL, TRIT_POS])
        self.assertEqual(len(res["branch_activations"]), 4)

    def test_03_nextgen_reservoir(self):
        ng_rc = NextGenReservoir(delays=3)
        train_seq = [float(i * 2.0) for i in range(20)]
        ng_rc.calibrate(train_seq)
        pred = ng_rc.predict_next([36.0, 38.0, 40.0])
        # Ожидаем линейное продолжение около 42.0
        self.assertAlmostEqual(pred, 42.0, delta=2.5)

    def test_04_ternary_bam(self):
        bam = TernaryBAM(dim_x=8, dim_y=4)
        x = np.array([1, 1, -1, -1, 1, 0, -1, 1], dtype=np.int8)
        y = np.array([1, -1, 1, 0], dtype=np.int8)
        bam.learn_pair(x, y)
        
        # Прямой ассоциативный вывод
        recalled_y = bam.recall_y_from_x(x)
        self.assertEqual(len(recalled_y), 4)
        self.assertTrue(np.all(recalled_y[:3] == y[:3]))

    def test_05_astrocyte_glia(self):
        astro = AstrocyteRegulator(num_astrocytes=100)
        p1 = astro.pulse_metabolism(shopfloor_activity=20.0)
        p2 = astro.pulse_metabolism(shopfloor_activity=90.0)
        self.assertGreaterEqual(p2["mean_calcium_level"], p1["mean_calcium_level"])
        self.assertGreater(p1["cpu_time_quantum_us"], 0)

    def test_06_elm_fast_adaptor(self):
        elm = ELMFastAdaptor(input_dim=4, hidden_dim=16, seed=42)
        X = np.array([[1.0, 2.0, 3.0, 4.0], [2.0, 3.0, 4.0, 5.0], [3.0, 4.0, 5.0, 6.0]], dtype=np.float32)
        Y = np.array([[10.0], [15.0], [20.0]], dtype=np.float32)
        elm.fit_single_pass(X, Y)
        pred = elm.predict(np.array([2.0, 3.0, 4.0, 5.0], dtype=np.float32))
        self.assertAlmostEqual(pred, 15.0, delta=1.0)

    def test_07_nanoswarm_registry_census(self):
        reg = NanoSwarmRegistry()
        census = reg.get_census()
        self.assertEqual(census["total_active_nano_models"], 220000)
        self.assertEqual(len(census["guilds_breakdown"]), 7)
        pulse = reg.pulse_all_guilds(50.0)
        self.assertLess(pulse["pulse_time_ms"], 15.0)


if __name__ == "__main__":
    unittest.main()
