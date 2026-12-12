#!/usr/bin/env python3
"""Тесты резервуарных вычислений (reservoir_prc, текст 19).

ESN со спектральным радиусом ρ<1 на хаосе Лоренца, fading memory,
физический RC-резервуар (цифровой близнец схемы перед АЦП),
считыватель линейный vs «KAN-стиль» (полиномиальные базисы).
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask

from reservoir_prc import (reservoir_bp, run_all, EchoStateNetwork,
                           RCReservoir)


class TestEsn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = run_all(seed=0)
        cls.esn = cls.res["esn"]

    def test_beats_persistence(self):
        """ESN предсказывает шаг хаоса Лоренца в≥5 раз точнее «наследия»."""
        e = self.esn
        self.assertTrue(e["beats_persistence"])
        self.assertLess(e["nrmse_linear"], e["nrmse_persistence"] / 5)
        self.assertLess(e["nrmse_linear"], 0.1)

    def test_spectral_radius_scaled(self):
        """ρ отмасштабирован под0.95 (<1 — эхо затухает); до масштаба — иной."""
        e = self.esn
        self.assertAlmostEqual(e["spectral_radius"], 0.95, delta=0.02)
        self.assertLess(e["spectral_radius"], 1.0)
        self.assertNotAlmostEqual(e["rho_raw_before_scale"], 0.95,
                                  delta=0.02)

    def test_kan_readout_helps(self):
        """Считыватель «KAN-стиль» (x, x²) точнее линейного — связка
        резервуар→KAN из текста подтверждена (заявлено «в разы»)."""
        e = self.esn
        self.assertLess(e["nrmse_poly_kan"], e["nrmse_linear"])
        self.assertGreaterEqual(self.res["kan_readout_gain"], 1.3)

    def test_training_is_fast(self):
        """Обучение lstsq — доли/единицы миллисекунд (заявлено ~0.01 с)."""
        self.assertLess(self.esn["train_ms"], 300,
                         "обучение ESN: порог с запасом — на4-ядерной машине под нагрузкой ~117 мс")

    def test_nano_weights(self):
        """Резервуар+считывание — единицы КБ (заявлено2–10 КБ)."""
        total = self.esn["reservoir_bytes"] + self.esn["readout_bytes"]
        self.assertLess(total, 10 * 1024)
        self.assertGreater(total, 500)
        self.assertLess(self.esn["poly_readout_bytes"], 2024)

    def test_echo_fading_memory(self):
        """Fading memory: разные начальные состояния сходятся за100 шагов."""
        echo = self.res["echo"]
        self.assertTrue(echo["converged"])
        self.assertLess(echo["final_distance"], 0.05)


class TestPhysicalRc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = run_all(seed=0)
        cls.rc = cls.res["rc_physical"]

    def test_rc_beats_persistence(self):
        """Цифровой близнец RC-цепочки бьёт «наследие» (физика работает)."""
        r = self.rc
        self.assertTrue(r["beats_persistence"])
        self.assertLess(r["nrmse_linear"], r["nrmse_persistence"] - 0.05)

    def test_rc_scheme_nano(self):
        """Схема:8 разнородных ступеней, состояние32 Б, считывание≤64 Б."""
        r = self.rc
        self.assertEqual(r["stages"], 8)
        self.assertEqual(len(r["alphas"]), 8)
        self.assertEqual(r["state_bytes"], 32)
        self.assertLessEqual(r["readout_bytes"], 64)
        self.assertIn("1N4148", r["scheme"])

    def test_rc_heterogeneous_tau(self):
        """τ ступеней разнородны (геометрический ряд — многочастотная рябь)."""
        r = self.rc
        lo, hi = r["tau_range"]
        self.assertGreater(hi / lo, 50)
        alphas = sorted(r["alphas"])
        self.assertGreater(alphas[-1] / max(alphas[0], 1e-9), 50)

    def test_rc_deterministic(self):
        """Физика необучаема и детерминирована."""
        a = RCReservoir(seed=1)
        b = RCReservoir(seed=1)
        for u in (0.1, 0.9, 0.4, 0.7):
            self.assertEqual(list(a.step(u)), list(b.step(u)))


class TestEndpoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app = Flask(__name__)
        app.register_blueprint(reservoir_bp)
        cls.client = app.test_client()

    def test_get(self):
        resp = self.client.get("/api/nano/reservoir?seed=0")
        self.assertEqual(resp.status_code, 200)
        j = resp.get_json()
        self.assertTrue(j["ok"])
        self.assertIn("Reservoir", j["architecture"])
        self.assertTrue(j["esn"]["beats_persistence"])

    def test_post(self):
        resp = self.client.post("/api/nano/reservoir", json={"seed": 1})
        self.assertEqual(resp.status_code, 200)
        j = resp.get_json()
        self.assertTrue(j["ok"])
        self.assertLess(j["esn"]["nrmse_linear"], 0.1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
