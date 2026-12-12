#!/usr/bin/env python3
"""Тесты нано-хоминга (bee_nav, текст 10)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask

from bee_nav import (bee_bp, TinyHomingNet, make_landmarks,
                     make_training_set, homing_run, run_demo)


class TestBeeNav(unittest.TestCase):
    def test_net_is_nano(self):
        """Сеть класса Bee-Nav: сотни параметров, КБ-веса."""
        net = TinyHomingNet()
        self.assertLess(net.n_params, 1200)
        self.assertLess(net.size_bytes_f32(), 5000)

    def test_net_learns_home_vector(self):
        """Сеть обучается по шумной одометрии и попадает в вектор домой."""
        lm = make_landmarks(0)
        X, Y = make_training_set(lm, seed=0)
        net = TinyHomingNet(seed=0)
        net.train(X, Y, epochs=600, lr=0.02)
        res = run_demo(seed=0)
        # MAE вектора должен быть мал против типовой длины (до 70)
        self.assertLess(res["vector_mae_units"], 5.0)

    def test_homing_beats_odometry_only(self):
        """С сетью домой точнее, чем голой одометрией (дрейф врёт)."""
        res = run_demo(seed=0)
        med_net = sorted(res["homing_errors_with_net"])[2]
        med_odo = sorted(res["homing_errors_odometry_only"])[2]
        self.assertLess(med_net, med_odo,
                        f"сети {res['homing_errors_with_net']} "
                        f"не лучше одометрии {res['homing_errors_odometry_only']}")
        self.assertGreaterEqual(res["success_net_le_2"], 4)

    def test_speed_regulation(self):
        """Природная регулировка: у дома шаг меньше, чем в начале захвата."""
        res = run_demo(seed=0)
        sr = res["speed_regulation"]
        if sr["min_step"] is not None and sr["max_step"] is not None:
            self.assertLess(sr["min_step"], sr["max_step"])

    def test_int8_quantization_keeps_quality(self):
        """int8-веса: модель ~1.2 КБ (была 3.6 КБ), хоминг не хуже 4/5."""
        res = run_demo(seed=0)
        q = res["quantized"]
        self.assertLess(q["bytes_int8"], 1500)
        self.assertLess(q["max_output_diff"], 0.02)
        self.assertGreaterEqual(q["success_le_2"], 4,
                                f"int8 хоминг провалился: {q['homing_errors']}")

    def test_endpoint(self):
        app = Flask(__name__)
        app.register_blueprint(bee_bp)
        client = app.test_client()
        r = client.get("/api/nav/bee?seed=1")
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertTrue(d["ok"])
        self.assertEqual(d["runs"], 5)
        self.assertLess(d["weights_bytes_f32"], 5000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
