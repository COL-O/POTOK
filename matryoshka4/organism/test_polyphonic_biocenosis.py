"""
matryoshka4/organism/test_polyphonic_biocenosis.py — Модульные тесты Холобионта-Миллионника (1 030 000+ Соратников).
Проверяет жидкие нейросети замкнутой формы CfC, МГУА Ивахненко, Бонгарда «Кора»,
Адаптивный Резонанс Гроссберга, синергии Бернштейна и детектор Бехтеревой.
"""

import unittest
from pathlib import Path
import sys
import numpy as np

_M4_DIR = Path(__file__).resolve().parent.parent
if str(_M4_DIR) not in sys.path:
    sys.path.insert(0, str(_M4_DIR))
_ORG_DIR = Path(__file__).resolve().parent
if str(_ORG_DIR) not in sys.path:
    sys.path.insert(0, str(_ORG_DIR))

try:
    from organism.polyphonic_biocenosis import (
        PolyphonicBiocenosis,
        LiquidCfCNetwork,
        IvakhnenkoGMDHNetwork,
        BongardPatternClassifier,
        GrossbergAdaptiveResonanceNetwork,
        BernsteinMultilevelCoordinator,
        BekhterevaErrorDetector
    )
except ModuleNotFoundError:
    from matryoshka4.organism.polyphonic_biocenosis import (
        PolyphonicBiocenosis,
        LiquidCfCNetwork,
        IvakhnenkoGMDHNetwork,
        BongardPatternClassifier,
        GrossbergAdaptiveResonanceNetwork,
        BernsteinMultilevelCoordinator,
        BekhterevaErrorDetector
    )


class TestPolyphonicBiocenosis(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.biocenosis = PolyphonicBiocenosis()

    def test_01_census_million_allies(self):
        """Проверка переписи Холобионта (1 725 000 соратников по 12 видам)."""
        census = self.biocenosis.get_census()
        self.assertEqual(census["status"], "POLYPHONIC_BIOCENOSIS_ACTIVE")
        self.assertGreaterEqual(census["total_allies_count"], 1725000)
        self.assertLess(census["total_memory_mb"], 30.0)
        
        breakdown = census["architectures_breakdown"]
        self.assertEqual(len(breakdown), 12)
        
        arch_names = [a["name"] for a in breakdown]
        self.assertTrue(any("Liquid" in n for n in arch_names))
        self.assertTrue(any("МГУА" in n for n in arch_names))
        self.assertTrue(any("Бонгард" in n for n in arch_names))
        self.assertTrue(any("Гроссберг" in n for n in arch_names))
        self.assertTrue(any("Бернштейн" in n for n in arch_names))
        self.assertTrue(any("Бехтерев" in n for n in arch_names))

        bernstein_entry = next(a for a in breakdown if "Бернштейн" in a["name"])
        self.assertEqual(bernstein_entry["count"], 400000)
        bekhtereva_entry = next(a for a in breakdown if "Бехтерев" in a["name"])
        self.assertEqual(bekhtereva_entry["count"], 400000)

    def test_02_liquid_cfc_continuous_time(self):
        """Проверка шага жидкой нейросети CfC замкнутой формы во времени dx/dt."""
        cfc = LiquidCfCNetwork(num_neurons=150000)
        res = cfc.step_continuous(delta_t=0.05)
        self.assertEqual(res["status"], "LIQUID_CFC_STEP_OK")
        self.assertEqual(res["active_liquid_neurons"], 150000)
        self.assertGreater(res["temporal_gating_mean"], 0.0)
        self.assertLess(res["latency_ms"], 25.0)

    def test_03_ivakhnenko_gmdh_polynomials(self):
        """Проверка самоорганизующихся полиномов МГУА (А.Г. Ивахненко, 1968)."""
        gmdh = IvakhnenkoGMDHNetwork(num_polynomial_nodes=100000)
        pred, mse = gmdh.predict_polynomial(1.0, 0.5)
        self.assertIsInstance(pred, float)
        self.assertLess(mse, 0.01)
        
        # Проверка векторного прогона
        batch_inputs = np.array([[1.0, 0.5], [0.8, 0.3], [1.2, 0.7]], dtype=np.float32)
        batch_res = gmdh.batch_gmdh_eval(batch_inputs)
        self.assertEqual(len(batch_res), 3)

    def test_04_bongard_kora_pattern_recognition(self):
        """Проверка конъюнктивного инвариантного узнавания Бонгарда (1967)."""
        bongard = BongardPatternClassifier(num_classifiers=75000)
        pattern = np.array([1, 0, 1, 1, 0, 1, 0, 0], dtype=np.int8)
        res = bongard.classify_feature_vector(pattern)
        self.assertIn("BONGARD", res["status"])
        self.assertGreaterEqual(res["matched_rules_count"], 0)
        self.assertLess(res["latency_us"], 25000.0)

    def test_05_grossberg_adaptive_resonance_no_forgetting(self):
        """Проверка теории адаптивного резонанса (Fuzzy ART): 0 катастрофического забывания."""
        art = GrossbergAdaptiveResonanceNetwork(num_nodes=75000, vigilance=0.8)
        vec1 = np.array([0.9, 0.8, 0.1, 0.2, 0.95, 0.05, 0.3, 0.4])
        res1 = art.resonate_and_learn(vec1)
        self.assertTrue(res1["catastrophic_forgetting_prevented"])
        
        # Повтор того же вектора должен дать резонанс
        res2 = art.resonate_and_learn(vec1)
        self.assertEqual(res2["status"], "RESONANCE_RECOGNIZED")

    def test_06_bernstein_multilevel_motor_synergies(self):
        """Проверка 5 уровней построения активности Бернштейна (A..E) — 400 000 координаторов."""
        bernstein = BernsteinMultilevelCoordinator(num_coordinators=400000)
        self.assertEqual(bernstein.num_coordinators, 400000)
        self.assertEqual(bernstein.active_synergies_count, 80000)
        # Уровень A: тонус гидролиний 180 бар
        res_a = bernstein.evaluate_motion_synergy("A", {"pressure_bar": 180.0})
        self.assertEqual(res_a["level"], "A")
        self.assertFalse(res_a["sensory_correction_applied"])

        # Уровень C: пространственное поле сварки KUKA
        res_c = bernstein.evaluate_motion_synergy("C", {"tolerance_mm": 0.3})
        self.assertEqual(res_c["level"], "C")
        self.assertFalse(res_c["sensory_correction_applied"])

    def test_07_bekhtereva_error_detector(self):
        """Проверка матричного детектора ошибок подсознания Бехтеревой — 400 000 компараторов."""
        det = BekhterevaErrorDetector(num_comparators=400000)
        self.assertEqual(det.num_comparators, 400000)
        # Нормальный паттерн
        has_err, rate = det.inspect_pattern(np.array([1, 1, 1, 1, 0, 0, 1, 0]))
        self.assertFalse(has_err)
        self.assertLessEqual(rate, 0.1)

        # Аварийный паттерн (все биты перевёрнуты)
        has_err_bad, rate_bad = det.inspect_pattern(np.array([0, 0, 0, 0, 1, 1, 0, 1]))
        self.assertTrue(has_err_bad)
        self.assertGreater(rate_bad, 0.5)

    def test_08_polyphonic_biocenosis_pulse(self):
        """Проверка сквозного полифонического такта Холобионта (1 725 000 соратников)."""
        pulse = self.biocenosis.run_polyphonic_pulse({"pressure_bar": 180.0, "temperature_c": 45.0})
        self.assertEqual(pulse["status"], "POLYPHONIC_PULSE_HARMONIOUS")
        self.assertGreaterEqual(pulse["total_biocenosis_models"], 1725000)
        self.assertTrue(pulse["poka_yoke_safety"])
        self.assertLess(pulse["overall_latency_ms"], 40.0)
        self.assertIn("liquid_cfc", pulse["wings_state"])
        self.assertIn("gmdh_ivakhnenko_predicted", pulse["wings_state"])

    def test_09_organism_wide_service_without_hardware_spare_parts(self):
        """
        Проверка, что модельки полностью обслуживают жизнедеятельность Самого Организма,
        а не простаивают в ожидании запчастей, станков или соматики.
        """
        # Пульс вызывается БЕЗ каких-либо внешних производственных параметров
        pure_organism_pulse = self.biocenosis.run_polyphonic_pulse({})
        self.assertEqual(pure_organism_pulse["status"], "POLYPHONIC_PULSE_HARMONIOUS")
        self.assertTrue(pure_organism_pulse["poka_yoke_safety"])
        self.assertIn("organism_focus", pure_organism_pulse)
        self.assertIn("organism_state", pure_organism_pulse)
        self.assertGreater(pure_organism_pulse["organism_state"]["bioelectric_coherence"], 0.8)
        self.assertGreater(pure_organism_pulse["organism_state"]["resilience_predicted_gmdh"], 0.0)



if __name__ == "__main__":
    unittest.main()
