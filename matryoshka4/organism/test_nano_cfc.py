#!/usr/bin/env python3
"""Тесты CfC в закрытой форме (nano_cfc, текст 15).

Закрытая форма h(t+Δt) = α·h + (1−α)·f, α = e^(−Δt/τ): без солвера
ОДУ, Δt — вход формулы. Сравнение: эталонный RK4 (точность), явный
Эйлер того же шага (на жёсткой задаче расходится), ускорение
против RK4 с подшагами, асинхронные интервалы роя.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask

from nano_cfc import cfc_bp, run_all, CfcCell


class TestClosedForm(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = run_all(seed=0)
        cls.closed = cls.res["closed_form"]
        cls.async_ = cls.res["async"]

    def test_formula_without_solver(self):
        """Формула замкнутой формы + C-код шага для MCU."""
        self.assertIn("exp", self.res["formula"])
        self.assertIn("expf", self.closed["c_code"])
        self.assertIn("tanhf", self.closed["c_code"])

    def test_accurate_vs_rk4(self):
        """Замкнутая форма следует за эталонной ОДУ (mse < 1e-3)."""
        self.assertLess(self.closed["mse_closed_vs_rk4"], 1e-3)

    def test_euler_blows_up_on_stiff(self):
        """Явный Эйлер того же шага расходится (τ < Δt/2) —
        замкнутая форма ограничена экспонентой и жива."""
        self.assertTrue(self.closed["euler_blew_up"],
                        "ожидался взрыв Эйлера на жёсткой задаче")

    def test_speedup(self):
        """Ускорение против RK4 с подшагами — существенное
        (текст обещает 10–100×, берём консервативный порог)."""
        self.assertGreater(self.closed["speedup_vs_rk4_sub10"], 5)
        self.assertGreater(self.closed["speedup_vs_rk4_sub40"], 10)

    def test_async_gaps(self):
        """Асинхронные Δt роя: CfC с истинным Δt ограничена и
        точна; Эйлер со «средним» шагом — взрыв."""
        lo, mean, hi = self.async_["gaps_ms"]
        self.assertLessEqual(lo, 6.0)
        self.assertGreaterEqual(hi, 140.0)
        self.assertTrue(self.async_["bounded"])
        self.assertLess(self.async_["mse_closed_true_dt"], 1e-3)
        self.assertTrue(self.async_["euler_blew_up"])

    def test_nano_gabarity(self):
        """Ячейка32 нейрона — 2624 параметра (~10 КБ f32)."""
        cell = CfcCell(seed=0)
        self.assertEqual(cell.n_params, 2624)
        self.assertEqual(cell.size_bytes_f32(), 2624 * 4)
        self.assertLess(cell.size_bytes_f32(), 12000)


class TestEndpoint(unittest.TestCase):
    def test_endpoint(self):
        app = Flask(__name__)
        app.register_blueprint(cfc_bp)
        client = app.test_client()
        r = client.get("/api/nano/cfc?seed=0")
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertTrue(d["ok"])
        self.assertEqual(d["architecture"],
                         "CfC (Closed-form Continuous-time)")
        self.assertTrue(d["closed_form"]["euler_blew_up"])
        self.assertLess(d["closed_form"]["mse_closed_vs_rk4"], 1e-3)
        r = client.post("/api/nano/cfc", json={"seed": 1})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.get_json()["ok"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
