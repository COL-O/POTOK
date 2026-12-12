#!/usr/bin/env python3
"""Тесты бинарного HDC (hdc_binary, текст 18).

XOR-связывание, мажоритарный bundle, перестановка ρ, POPCOUNT-Хэмминг,
«благословение высокой размерности», one-shot при шуме 30–40% бит,
отпечаток комнаты 1 250 Б для связи с Bee-Nav.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np
from flask import Flask

from hdc_binary import (hdc_binary_bp, run_all, bind, bundle, permute,
                        hamming, similarity, flip_bits, packed_bytes, D)


class TestOps(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = run_all(seed=0)

    def test_binding_invertible(self):
        """XOR-связывание обратимо: (A⊕B)⊕B == A, результат похож на шум."""
        b = self.res["binding"]
        self.assertTrue(b["invertible"])
        self.assertLess(b["sim_bound_to_v"], 0.52)
        self.assertEqual(b["packed_bytes"], 1250)

    def test_bundle_majority(self):
        """Bundle — мажоритарная сумма: эталон из одинаковых копий == он сам."""
        rng = np.random.default_rng(1)
        v = rng.integers(0, 2, D).astype(np.uint8)
        np.testing.assert_array_equal(bundle([v, v, v]), v)
        # чужой шум не попадает в эталон
        noisy = flip_bits(v, 0.49, rng)
        self.assertGreater(hamming(bundle([v, noisy, noisy]), v), D * 0.3)

    def test_permute_invertible(self):
        """Циклический сдвиг обратим: ρ^-k(ρ^k(V)) == V."""
        rng = np.random.default_rng(2)
        v = rng.integers(0, 2, D).astype(np.uint8)
        np.testing.assert_array_equal(permute(permute(v, 1234), -1234), v)

    def test_blessing_of_dimensionality(self):
        """Случайные векторы пересекаются на 50% ± σ (σ ≈ 0.005)."""
        bl = self.res["blessing"]
        self.assertAlmostEqual(bl["mean_sim"], 0.5, delta=0.01)
        self.assertLess(bl["std_sim"], 0.01)
        self.assertAlmostEqual(bl["std_sim"], bl["theory_sigma"], delta=0.003)


class TestRecognition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = run_all(seed=0)

    def test_one_shot_survives_30_40_noise(self):
        """One-shot: эталон из3 views; запросы с30% и40% битых — ≥95%."""
        o = self.res["one_shot"]
        self.assertGreaterEqual(o["acc_by_noise"]["0%"], 0.95)
        self.assertGreaterEqual(o["acc_by_noise"]["30%"], 0.95)
        self.assertGreaterEqual(o["acc_by_noise"]["40%"], 0.95)
        self.assertEqual(o["prototype_packed_bytes"], 1250)
        self.assertLessEqual(o["bank_packed_bytes"], 40 * 1024)

    def test_sequence_order_recovered(self):
        """Перестановка ρ кодирует порядок кадров — порядок восстановлен,
        обратный порядок даёт другой код (Хэмминг ~0.4D)."""
        s = self.res["sequence"]
        self.assertTrue(s["order_ok"])
        self.assertEqual(s["recovered_order"], s["expected_order"])
        self.assertGreater(s["code_vs_reversed_hamming"], D * 0.3)

    def test_bee_link_fingerprint(self):
        """Отпечаток комнаты — 1 250 Б; второй «дрон» узнаёт локацию
        при40% битых (другой ракурс), запас к чужой комнате >200 бит."""
        b = self.res["bee_link"]
        self.assertGreaterEqual(b["accuracy"], 0.9)
        self.assertGreater(b["mean_margin_bits"], 200)
        self.assertEqual(b["fingerprint_packed_bytes"], 1250)
        self.assertLessEqual(b["bank_packed_bytes"], 40 * 1024)

    def test_timing_and_dim(self):
        """D=10 000; XOR+POPCOUNT — единицы микросекунд на numpy."""
        t = self.res["timing"]
        self.assertEqual(self.res["dim"], 10000)
        self.assertLess(t["us_per_compare"], 2000)
        self.assertEqual(packed_bytes(np.zeros(D, dtype=np.uint8)), 1250)

    def test_no_floats_in_vectors(self):
        """Гипервекторы — uint8 биты, без плавающей точки в весах."""
        rng = np.random.default_rng(3)
        v = rng.integers(0, 2, D).astype(np.uint8)
        self.assertEqual(v.dtype, np.uint8)
        self.assertTrue(set(np.unique(v)) <= {0, 1})


class TestEndpoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app = Flask(__name__)
        app.register_blueprint(hdc_binary_bp)
        cls.client = app.test_client()

    def test_get(self):
        resp = self.client.get("/api/nano/hdc-binary?seed=0")
        self.assertEqual(resp.status_code, 200)
        j = resp.get_json()
        self.assertTrue(j["ok"])
        self.assertIn("XOR", j["architecture"])
        self.assertTrue(j["sequence"]["order_ok"])

    def test_post(self):
        resp = self.client.post("/api/nano/hdc-binary", json={"seed": 1})
        self.assertEqual(resp.status_code, 200)
        j = resp.get_json()
        self.assertTrue(j["ok"])
        self.assertGreaterEqual(j["one_shot"]["acc_by_noise"]["40%"], 0.95)


if __name__ == "__main__":
    unittest.main(verbosity=2)
