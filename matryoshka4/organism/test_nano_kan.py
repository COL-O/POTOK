#!/usr/bin/env python3
"""Тесты нано-KAN (nano_kan, текст 9)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask

from nano_kan import (nano_kan_bp, demo_formula, demo_composition,
                      HatSpline, N_KNOTS)


class TestHatSpline(unittest.TestCase):
    def test_identity_init(self):
        s = HatSpline(-1, 1)
        xs = np.linspace(-1, 1, 21)
        self.assertTrue(np.allclose(s(xs), xs, atol=1e-9))

    def test_fit_recovers_sine(self):
        import numpy as np
        xs = np.linspace(-1, 1, 200)
        ys = np.sin(2 * xs)
        s = HatSpline(-1, 1, n_knots=33)
        s.fit(xs, ys)
        err = float(np.mean(np.abs(s(xs) - ys)))
        self.assertLess(err, 0.01)

    def test_nano_params(self):
        s = HatSpline(-1, 1)
        self.assertEqual(len(s.coef), N_KNOTS)
        self.assertLess(s.size_bytes(), 1000)


import numpy as np  # noqa: E402  (после первого теста — импорт здесь)


class TestDemos(unittest.TestCase):
    def test_formula_found_sqrt(self):
        res = demo_formula(seed=0)
        self.assertTrue(res["found_sqrt"],
                        f"KAN не нашёл √: MAE {res['mae_kan']}")
        self.assertLess(res["mae_kan"], res["mae_linear"] / 5,
                        "KAN должен обходить линейную базу в 5 раз")
        self.assertLess(res["params_kan"], 100)
        self.assertLess(res["model_bytes"], 2000)

    def test_composition_found(self):
        res = demo_composition(seed=0, epochs=30)
        self.assertTrue(res["formula_found"],
                        f"не нашла (x+y)²: MAE {res['mae_kan']}")
        self.assertLess(res["mae_kan"], res["mae_linear"] / 5)
        self.assertLess(res["params_kan"], 200)

    def test_endpoint(self):
        app = Flask(__name__)
        app.register_blueprint(nano_kan_bp)
        client = app.test_client()
        r = client.get("/api/nano/kan?seed=1")
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertTrue(d["ok"])
        self.assertEqual(d["architecture"], "KAN (Kolmogorov-Arnold)")
        self.assertTrue(d["formula"]["found_sqrt"])
        r = client.get("/api/nano/kan?epochs=0")
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main(verbosity=2)
