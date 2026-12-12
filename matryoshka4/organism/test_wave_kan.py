#!/usr/bin/env python3
"""Тесты волнового KAN (wave_kan, текст 16).

Fourier-KAN: ряд Фурье на ребре, обучение lstsq, оценка
рекуррентно по Чебышеву (2 вызова trig вместо 2K).
LUT-KAN: таблица int8[256] вместо вычисления нелинейности,
целочисленная сумма рёбер, общий скейл слоя.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np
from flask import Flask

from wave_kan import (wave_kan_bp, run_all, FourierEdge, build_lut,
                      lut_eval, demo_fourier)


class TestFourierEdge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = run_all(seed=0)
        cls.four = cls.res["fourier"]

    def test_recovers_signal(self):
        """Fourier-KAN восстанавливает «интерференционный» сигнал
        из шумных замеров и обходит базы."""
        f = self.four
        self.assertLess(f["mae_fourier"], 0.02)
        self.assertLess(f["mae_fourier"], f["mae_linear"] / 10)
        self.assertLess(f["mae_fourier"], f["mae_poly6"] / 5)

    def test_recurrence_matches_direct(self):
        """Рекуррент Чебышева == прямым np.cos/np.sin (машина)."""
        f = self.four
        self.assertLess(f["recurrence_maxdiff"], 1e-12)
        self.assertEqual(f["trig_calls_direct"], 2 * f["K"])
        self.assertEqual(f["trig_calls_recurrence"], 2)
        self.assertLess(f["ms_recurrence_20k"], f["ms_direct_20k"] * 1.5)

    def test_nano_weights(self):
        """K=6 → 13 параметров = 104 Б, train — доли мс."""
        f = self.four
        self.assertEqual(f["params"], 13)
        self.assertEqual(f["weights_bytes"], 104)
        self.assertLess(f["train_ms"], 50)
        self.assertIn("Chebyshev", self.res["formula"])

    def test_c_code(self):
        """C-код рекуррентного ряда и LUT-слоя присутствуют."""
        self.assertIn("cosf", self.four["c_code_recurrence"])


class TestLutKan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = run_all(seed=0)
        cls.lut = cls.res["lut"]

    def test_lut_accuracy(self):
        """Ошибка квантования LUT[256] ограничена (max < 0.1)."""
        self.assertLess(self.lut["max_err"], 0.1)
        self.assertLess(self.lut["mae"], 0.03)

    def test_lut_bytes(self):
        """Две таблицы int8[256] = 512 Б — нано-габарит."""
        self.assertEqual(self.lut["table_bytes"], 512)
        self.assertEqual(self.lut["levels"], 256)

    def test_lut_faster_than_float(self):
        """Чтение из LUT быстрее float-оценки рядов."""
        self.assertLess(self.lut["ms_lut_20k"],
                        self.lut["ms_float_20k"] * 0.75)

    def test_shared_scale_layer(self):
        """Сумма int8-таблиц с ОБЩИМ скейлом слоя — честный
        целочисленный путь (регресс к багу разных скейлов)."""
        edge_a = FourierEdge(4, -np.pi, np.pi)
        edge_b = FourierEdge(4, -np.pi, np.pi)
        xs = np.linspace(-np.pi, np.pi, 400)
        edge_a.fit(xs, np.sin(2 * xs))
        edge_b.fit(xs, 0.5 * np.cos(5 * xs))
        # общий скейл
        vals_a = edge_a.eval_recurrence(np.linspace(-np.pi, np.pi, 256))
        vals_b = edge_b.eval_recurrence(np.linspace(-np.pi, np.pi, 256))
        scale = max(np.abs(vals_a).max(), np.abs(vals_b).max()) / 127.0
        ta, _ = build_lut(edge_a, scale=scale)
        tb, _ = build_lut(edge_b, scale=scale)
        x = np.linspace(-np.pi, np.pi, 500)
        idx = np.clip(np.round((x + np.pi) / (2 * np.pi) * 255),
                      0, 255).astype(np.int64)
        y_int = (ta[idx].astype(np.int16)
                 + tb[idx].astype(np.int16)) * scale
        y_ref = edge_a.eval_recurrence(x) + edge_b.eval_recurrence(x)
        self.assertLess(float(np.max(np.abs(y_int - y_ref))), 0.1)


class TestEndpoint(unittest.TestCase):
    def test_endpoint(self):
        app = Flask(__name__)
        app.register_blueprint(wave_kan_bp)
        client = app.test_client()
        r = client.get("/api/nano/wave-kan?seed=0")
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertTrue(d["ok"])
        self.assertEqual(d["architecture"], "Wave-KAN (Fourier + LUT)")
        self.assertLess(d["fourier"]["mae_fourier"], 0.02)
        r = client.post("/api/nano/wave-kan", json={"seed": 1})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.get_json()["ok"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
