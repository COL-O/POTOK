#!/usr/bin/env python3
"""Тесты МГУА/GMDH (gmdh_formula, текст 22).

Настоящий рост модели из данных (в отличие от заготовки с фиксированными
весами): слои парных полиномов, внешний критерий на невиденной доле,
остановка по уровню шума, компактная формула-таблица узлов.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask

from gmdh_formula import gmdh_bp, run_all, make_sensor_data, GMDH


class TestGrowth(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = run_all(seed=0)["gmdh"]

    def test_grows_from_data(self):
        """Модель РАСТЁТ из данных: слои, кандидаты, цепочка узлов."""
        g = self.g
        self.assertGreaterEqual(g["layers_grown"], 1)
        self.assertGreaterEqual(g["candidates"], 10)
        self.assertGreaterEqual(g["chain_nodes"], 1)
        self.assertIn("x1", g["formula"])
        self.assertIn("x2", g["formula"])

    def test_formula_compact(self):
        """Формула компактна (таблица узлов, без взрыва вложенности),
        деплой-байты — сотни (заявка текста)."""
        g = self.g
        self.assertLessEqual(g["formula_chars"], 1000)
        self.assertLessEqual(g["deploy_bytes"], 400)
        self.assertGreater(g["deploy_bytes"], 50)

    def test_recovers_true_law(self):
        """Формула приближает истинный закон датчика (MSE ≈ 0)
        и содержит член x1·x2."""
        g = self.g
        self.assertLess(g["mse_vs_true_law"], 0.01)
        self.assertIn("x1·x2", g["formula"])

    def test_beats_baselines(self):
        """Свежие шумные замеры: GMDH ≥5× точнее линейной базы и
        достигает уровня шума."""
        g = self.g
        self.assertTrue(g["beats_linear"])
        self.assertLess(g["mse_test_noisy"],
                        g["mse_linear_baseline"] / 5)
        self.assertLessEqual(g["mse_test_noisy"], g["noise_var"] * 1.3)

    def test_noise_stop_criterion(self):
        """Внешний критерий остановлен на уровне шума (σ²)."""
        g = self.g
        self.assertTrue(g["noise_reached"])
        self.assertLessEqual(g["final_val_mse"], g["noise_var"] * 1.5)

    def test_grow_is_fast(self):
        """Рост — миллисекунды (без эпох градиентного спуска)."""
        self.assertLess(self.g["grow_ms"], 500)

    def test_deterministic(self):
        """Одинаковый seed → одинаковая формула."""
        a = run_all(seed=7)["gmdh"]["formula"]
        b = run_all(seed=7)["gmdh"]["formula"]
        self.assertEqual(a, b)

    def test_not_fixed_stub(self):
        """В отличие от IvakhnenkoGMDHNetwork (фикc. веса) — коэффициенты
        зависят от данных: другие данные → другая формула."""
        x1, x2, y, _ = make_sensor_data(seed=1, n=120, noise=0.1)
        m1 = GMDH(seed=1).fit(x1, x2, y)
        x1b, x2b, yb, _ = make_sensor_data(seed=2, n=120, noise=0.4)
        m2 = GMDH(seed=2).fit(x1b, x2b, yb)
        self.assertNotEqual(m1.formula(), m2.formula())


class TestEndpoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app = Flask(__name__)
        app.register_blueprint(gmdh_bp)
        cls.client = app.test_client()

    def test_get(self):
        resp = self.client.get("/api/nano/gmdh?seed=0")
        self.assertEqual(resp.status_code, 200)
        j = resp.get_json()
        self.assertTrue(j["ok"])
        self.assertIn("GMDH", j["architecture"])
        self.assertTrue(j["gmdh"]["beats_linear"])

    def test_post(self):
        resp = self.client.post("/api/nano/gmdh", json={"seed": 1})
        self.assertEqual(resp.status_code, 200)
        j = resp.get_json()
        self.assertTrue(j["ok"])
        self.assertLess(j["gmdh"]["mse_vs_true_law"], 0.01)


if __name__ == "__main__":
    unittest.main(verbosity=2)
