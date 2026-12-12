#!/usr/bin/env python3
"""Тесты ускоренного симулятора роя (flock_sim, текст 6)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask

from flock_sim import flock, flock_bp


class TestFlockSim(unittest.TestCase):
    def test_emergence_order_grows(self):
        """Из случайного стая становится строем (законы вшиты и работают)."""
        res = flock(n=80, steps=250, seed=7)
        self.assertEqual(res["n"], 80)
        self.assertGreater(res["order_after"], res["order_before"] + 0.3,
                           "порядок стаи должен вырасти")
        self.assertGreater(res["order_after"], 0.7,
                           "alignment должен дать явный строй")

    def test_cohesion_pulls_together(self):
        """Сплочение сжимает радиус стаи."""
        res = flock(n=80, steps=250, seed=7)
        self.assertLess(res["radius_after"], res["radius_before"],
                        "радиус стаи должен уменьшиться")

    def test_deterministic_with_seed(self):
        a = flock(n=30, steps=50, seed=3)
        b = flock(n=30, steps=50, seed=3)
        self.assertEqual(a["order_after"], b["order_after"])
        self.assertEqual(a["collisions"], b["collisions"])

    def test_separation_limits_collisions(self):
        """Отталкивание не даёт агентам сливаться (столкновений мало)."""
        res = flock(n=60, steps=200, seed=1)
        max_possible = 60 * 200  # если бы все сталкивались каждый шаг
        self.assertLess(res["collisions"], max_possible * 0.05)

    def test_randomize_runs_five(self):
        """Domain randomization: 5 прогонов с джиттером параметров."""
        res = flock(n=40, steps=80, seed=2, randomize=True)
        self.assertTrue(res["randomized"])
        self.assertEqual(res["runs"], 5)
        self.assertGreaterEqual(res["order_after_min"], 0.0)
        self.assertLessEqual(res["order_after_max"], 1.0)
        self.assertEqual(len(res["details"]), 5)

    def test_bounds_validated(self):
        with self.assertRaises(ValueError):
            flock(n=1)
        with self.assertRaises(ValueError):
            flock(steps=0)

    def test_endpoint(self):
        app = Flask(__name__)
        app.register_blueprint(flock_bp)
        client = app.test_client()
        r = client.get("/api/swarm/flock?n=50&steps=120&seed=5")
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertTrue(d["ok"])
        self.assertEqual(d["laws"], ["separation", "alignment", "cohesion"])
        self.assertGreater(d["order_after"], 0.5)
        r = client.post("/api/swarm/flock", json={"n": 1})
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main(verbosity=2)
