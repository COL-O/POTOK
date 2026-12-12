#!/usr/bin/env python3
"""Тесты KAN-ODE (kan_ode, текст 14): скрытая физика из шумного полёта.

Двухстадийная идентификация: стадия KAN (сплайн → symbolicize →
форма) + PEM (уточнение коэффициентов по траекториям). Истинный
закон dv/dt = T(t) − 0.08·v − 0.14·v², шум датчика σ = 0.03.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask

from kan_ode import (kan_ode_bp, run_demo, make_flights, savgol_deriv,
                     stage_kan, C1_TRUE, C2_TRUE)


class TestIdentification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = run_demo(seed=0)

    def test_recovers_hidden_physics(self):
        """PEM восстанавливает сопротивление: c1 <10%, c2 <5%."""
        r = self.res
        self.assertTrue(r["recovered"], r)
        self.assertLess(r["c1_rel_err"], 0.10,
                        f"c1={r['c1_pem']} vs {r['hidden_c1']}")
        self.assertLess(r["c2_rel_err"], 0.05,
                        f"c2={r['c2_pem']} vs {r['hidden_c2']}")

    def test_stage1_finds_quadratic_form(self):
        """Стадия KAN находит ФОРМУ (квадрат) — даже с грубой
        параметризацией; symbolicize обязан выбрать x^2."""
        s1 = self.res["stage1_kan"]
        self.assertEqual(s1["found"], "quadratic")
        self.assertIn("x^2", s1["formula"])
        # grid extension: сплайн с33 узлами не хуже17
        self.assertLessEqual(self.res["stage1_grid33"]["fit_mae"],
                             s1["fit_mae"] + 1e-9)

    def test_trajectory_prediction(self):
        """RK4 по восстановленной формуле предсказывает полёт точнее
        шума датчика (MAE < σ и < 0.01)."""
        r = self.res
        self.assertLess(r["traj_mae_vs_true"], r["sigma"])
        self.assertLess(r["traj_mae_vs_true"], 0.01)

    def test_nano_gabarity(self):
        """Деплой —2 числа (c1, c2): формула, не сеть."""
        r = run_demo(seed=1)
        self.assertEqual(r["params_deploy"], 2)
        self.assertTrue(r["recovered"], r)
        self.assertLess(r["train_ms"], 30000,
                         "обучение KAN-ODE: ×2 к замеру15 с на4-ядерной машине под нагрузкой")
        self.assertIn("thrust(t)", r["c_code"])


class TestEndpoint(unittest.TestCase):
    def test_endpoint(self):
        app = Flask(__name__)
        app.register_blueprint(kan_ode_bp)
        client = app.test_client()
        r = client.get("/api/nano/kan-ode?seed=0")
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertTrue(d["ok"])
        self.assertEqual(d["architecture"],
                         "KAN-ODE (сплайн на ребре ОДУ)")
        self.assertTrue(d["recovered"])
        r = client.post("/api/nano/kan-ode",
                        json={"seed": 1, "sigma": 0.02})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.get_json()["recovered"])
        r = client.get("/api/nano/kan-ode?sigma=0.5")
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main(verbosity=2)
