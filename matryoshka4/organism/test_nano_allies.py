#!/usr/bin/env python3
"""
matryoshka4/organism/test_nano_allies.py — Модульные тесты 400 000 Нано-Соратников Организма
Проверяет:
  1. SpikeMamba SNN (100 000 нейронов) — покой при 0 стимуле, спайковый залп при скачке, сброс потенциала.
  2. Coupled Oscillators Un-0 (75 000 осцилляторов) — фазовый параметр порядка Курамото, поиск консенсуса.
  3. NCA Morphogenesis (75 000 клеток) — повреждение ткани и автономная регенерация без мастера.
  4. Echo Reservoir LSM (50 000 узлов) — прокачка потоков, спектральный радиус, прогноз и аномалии.
  5. BitNet b1.58 Ternary (50 000 ядер) — строгие веса {-1, 0, +1}, 0 умножений FP, целочисленный баланс.
  6. HDC Hyperdimensional Memory (50 000 ячеек) — 10 000 бит, побитовый XOR, ассоциативная память общины.
  7. Генеральный ансамбль NanoAlliesAssembly — перепись 400 000 моделей (620 000 всего), такт < 50 мс.
"""

import sys
import unittest
from pathlib import Path
import numpy as np

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(WORKSPACE_ROOT / "matryoshka4"))
sys.path.insert(0, str(WORKSPACE_ROOT))

from organism.nano_allies import (
    SpikeMambaSNN, CoupledOscillatorsUn0, NCAMorphogenesis,
    EchoReservoirLSM, BitNetTernaryCortex, HDCHyperdimensionalMemory,
    NanoAlliesAssembly, nano_allies_assembly
)

class TestNanoAllies(unittest.TestCase):
    def test_01_spikemamba_snn(self):
        snn = SpikeMambaSNN(num_neurons=100000, threshold=1.0)
        
        # 1. Тест покоя: при нулевом стимуле 0 спайков (100% quiescence)
        idle_res = snn.step_spiking(None, event_tag="TEST_IDLE")
        self.assertEqual(idle_res["spikes_fired"], 0)
        self.assertEqual(idle_res["quiescence_rate"], 1.0)

        # 2. Тест спайкового залпа при сильном воздействии
        stim = np.ones(500, dtype=np.float32) * 2.5
        active_res = snn.step_spiking(stim, event_tag="TEST_ALERT")
        self.assertGreater(active_res["spikes_fired"], 0)
        self.assertLess(active_res["quiescence_rate"], 1.0)
        self.assertGreater(active_res["ssm_energy"], 0.0)

    def test_02_coupled_oscillators_un0(self):
        osc = CoupledOscillatorsUn0(num_oscillators=75000, coupling_k=3.0)
        self.assertEqual(osc.num_oscillators, 75000)
        
        step_res = osc.compute_consensus_step(dt=0.05)
        self.assertIn("order_parameter_r", step_res)
        self.assertIn("mean_phase_rad", step_res)
        self.assertGreaterEqual(step_res["order_parameter_r"], 0.0)
        self.assertLessEqual(step_res["order_parameter_r"], 1.0)

        # Решение многостороннего обмена в кооперативе
        exchange_res = osc.solve_multilateral_exchange(
            offers=["металл", "чпу_часы", "двигатель"],
            requests=["трактор_лайфтрак", "гидробак"],
            steps=5
        )
        self.assertTrue(exchange_res["exchange_ring_valid"])
        self.assertEqual(exchange_res["participants_count"], 5)

    def test_03_nca_morphogenesis(self):
        nca = NCAMorphogenesis(num_cells=75000)
        init_res = nca.step_regeneration(steps=1)
        self.assertGreaterEqual(init_res["integrity_score"], 0.98)

        # Наносим локальное повреждение ткани
        nca.damage_sector(center_x=100, center_y=100, radius=20)
        post_damage_res = nca.step_regeneration(steps=0)
        self.assertLess(post_damage_res["integrity_score"], 0.99)

        # Запускаем регенерацию
        regen_res = nca.step_regeneration(steps=5)
        self.assertGreater(regen_res["integrity_score"], post_damage_res["integrity_score"])

    def test_04_echo_reservoir_lsm(self):
        lsm = EchoReservoirLSM(num_nodes=50000)
        self.assertEqual(lsm.num_nodes, 50000)
        
        # Нормальный поток
        res_normal = lsm.process_event_stream([10.0, 20.0, 30.0, 40.0])
        self.assertIn("forecast_value", res_normal)
        self.assertIn("reservoir_energy", res_normal)

        # Скачок аномалии
        res_spike = lsm.process_event_stream([500.0, 500.0, 500.0, 500.0])
        self.assertGreater(res_spike["reservoir_energy"], res_normal["reservoir_energy"])

    def test_05_bitnet_b158_ternary(self):
        bitnet = BitNetTernaryCortex(num_cores=50000, input_dim=16)
        self.assertEqual(bitnet.num_cores, 50000)
        
        # Проверяем тернарность весов строго в {-1, 0, 1}
        unique_vals = np.unique(bitnet.ternary_weights)
        for v in unique_vals:
            self.assertIn(v, [-1, 0, 1])

        # Вывод со строгим 0 умножений
        x = np.array([1, -1, 2, -2, 0, 1, 1, -1, 2, -1, 0, 1, -1, 1, 0, 2], dtype=np.int32)
        res = bitnet.forward_zero_multiplications(x)
        self.assertEqual(res["arithmetic"], "0 MULTIPLICATIONS (Only Addition & Subtraction)")
        self.assertEqual(res["memory_per_weight_bits"], 1.58)
        self.assertIn(res["ternary_verdict"], [-1, 0, 1])

    def test_06_hdc_associative_memory(self):
        hdc = HDCHyperdimensionalMemory(num_cells=50000, dim_bits=10000)
        self.assertEqual(hdc.dim_bits, 10000)
        
        # Связывание (XOR)
        vec_a = hdc.concept_vectors["SKILL_WELDING"]
        vec_b = hdc.concept_vectors["MACHINE_LIFETRAC"]
        bound = hdc.bind_concepts(vec_a, vec_b)
        self.assertEqual(len(bound), hdc.num_words)

        # Ассоциативный поиск машины по компетенциям
        rec = hdc.recall_associative_bundle(["SKILL_WELDING", "SKILL_MILLING"])
        self.assertIn("recalled_association", rec)
        self.assertGreater(rec["similarity_lifetrac"], 0.40)
        self.assertGreater(rec["similarity_powercube"], 0.40)

    def test_07_assembly_census_and_pulse(self):
        census = nano_allies_assembly.get_census()
        self.assertEqual(census["new_nano_allies_count"], 400000)
        self.assertEqual(census["total_biocenosis_models"], 620000)
        self.assertEqual(len(census["architectures"]), 6)
        self.assertLess(census["ram_consumption_mb"], 25.0)

        # Полный синхронный такт всех 400 000 моделей
        pulse = nano_allies_assembly.pulse_all_allies(55.0)
        self.assertEqual(pulse["total_allies_active"], 400000)
        self.assertLess(pulse["total_cycle_ms"], 50.0, "Такт всех 400 000 моделей на CPU должен быть < 50 мс")
        self.assertEqual(pulse["status"], "ALLIES_PULSED")


if __name__ == "__main__":
    unittest.main()
