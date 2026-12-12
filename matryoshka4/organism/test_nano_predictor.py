#!/usr/bin/env python3
"""Тесты нано-предсказателя (nano_predictor, текст 8, nano-подход)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask

from nano_predictor import nano_bp, run_demo, NanoPredictor, N_RESERVOIR


class TestNanoPredictor(unittest.TestCase):
    def test_model_is_nano_size(self):
        """Модель должна весить единицы КБ — не мегабайты."""
        m = NanoPredictor()
        size = m.size_bytes()
        self.assertGreater(size, 0)
        self.assertLess(size, 10_000, "нано-модель — не больше 10 КБ")

    def test_predicts_better_than_inertia(self):
        """Нано-сеть предсказывает движение лучше базы «инерция»."""
        res = run_demo(n=400, seed=0)
        self.assertTrue(res["better_than_inertia"],
                        f"nano MAE {res['mae_nano_steps']} >= "
                        f"инерция {res['mae_inertia_steps']}")
        self.assertLess(res["mae_nano_steps"], res["mae_inertia_steps"])

    def test_training_is_fast(self):
        res = run_demo(n=400, seed=1)
        self.assertLess(res["train_ms"], 2000)
        self.assertGreater(res["infer_us"], 0)

    def test_deterministic(self):
        a = run_demo(n=200, seed=5)
        b = run_demo(n=200, seed=5)
        self.assertEqual(a["mae_nano_steps"], b["mae_nano_steps"])

    def test_endpoint(self):
        app = Flask(__name__)
        app.register_blueprint(nano_bp)
        client = app.test_client()
        r = client.get("/api/nano/predictor?n=300&seed=2")
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertTrue(d["ok"])
        self.assertEqual(d["neurons"], N_RESERVOIR)
        self.assertLess(d["model_bytes"], 10_000)
        r = client.get("/api/nano/predictor?n=5")
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main(verbosity=2)
