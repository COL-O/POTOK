#!/usr/bin/env python3
"""Тесты системы остаточных классов (rns_system, текст 20).

СОК/RNS Акушского–Юдицкого: остатки по взаимно простым модулям,
сложение/умножение по каналам без переноса, CRT-декод,4-битные
контроллеры, честные биты и время.
"""
import os
import sys
import unittest
from math import gcd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np
from flask import Flask

from rns_system import (rns_bp, run_all, encode, decode, decode_signed,
                        add_rns, mul_rns, MODULI, M, REG_BITS, BIN_BITS)


class TestCarryFree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = run_all(seed=0)

    def test_add_exact_no_carry(self):
        """Сложение в СОК == бинарному;0 переносов между каналами."""
        c = self.res["carry_free"]
        self.assertTrue(c["exact"])
        self.assertEqual(c["rns_carry_ops_between_channels"], 0)
        self.assertEqual(c["channels"], 4)
        self.assertEqual(c["register_bits_per_channel"], 4)

    def test_moduli_coprime(self):
        """Модули взаимно простые попарно, M = их произведение."""
        self.assertEqual(M, 5 * 7 * 8 * 9)
        for i, a in enumerate(MODULI):
            for b in MODULI[i + 1:]:
                self.assertEqual(gcd(a, b), 1, (a, b))
        self.assertLessEqual(max(MODULI), 15)      # 4-битный канал

    def test_crt_sweep_full_range(self):
        """Вся зона [0, M): encode→decode —100% точность."""
        s = self.res["crt_sweep"]
        self.assertTrue(s["exact"])
        self.assertEqual(s["count"], M)

    def test_signed_roundtrip(self):
        """Знаковые числа: decode_signed(encode(x)) == x в [-M/2, M/2)."""
        xs = np.arange(-M // 2 + 1, M // 2)
        np.testing.assert_array_equal(decode_signed(encode(xs)), xs)

    def test_mul_matches_direct(self):
        """Умножение в СОК == бинарному в пределах M."""
        rng = np.random.default_rng(7)
        a = rng.integers(-30, 31, 300)     # |a·b| ≤ 900 < M/2 = 1260
        b = rng.integers(-30, 31, 300)
        got = decode_signed(mul_rns(encode(a), encode(b)))
        np.testing.assert_array_equal(got, a * b)


class TestLayer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = run_all(seed=0)

    def test_layer_exact(self):
        """Целочисленный слой y = W·x + b в СОК — точен против int-эталона."""
        l = self.res["layer"]
        self.assertTrue(l["exact"])
        self.assertLess(l["max_abs_y"], l["dynamic_range_M"] // 2)

    def test_overflow_wraps(self):
        """Переполнение — свёртка по M (честный контроль диапазона)."""
        o = self.res["overflow"]
        self.assertTrue(o["wrap_is_x_mod_M"])
        self.assertEqual(o["M"], M)

    def test_bits_tradeoff(self):
        """Честный запас: СОК хранит16 бит там, где бинарно нужно12 —
        переплатой за параллелизм без переноса."""
        c = self.res["carry_free"]
        self.assertEqual(c["bits_binary_vs_rns"], [BIN_BITS, REG_BITS * 4])
        self.assertGreater(c["bits_binary_vs_rns"][1],
                           c["bits_binary_vs_rns"][0])

    def test_timing_honest(self):
        """Честно: на numpy СОК НЕ быстрее векторизованного int —
        выигрыш в канал-параллельном железе без carry-цепочек."""
        t = self.res["timing"]
        self.assertGreater(t["ms_rns_encode_add_decode"],
                           t["ms_binary_vectorized"])
        self.assertGreater(t["ms_python_serial_loop"], 0)


class TestEndpoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app = Flask(__name__)
        app.register_blueprint(rns_bp)
        cls.client = app.test_client()

    def test_get(self):
        resp = self.client.get("/api/nano/rns?seed=0")
        self.assertEqual(resp.status_code, 200)
        j = resp.get_json()
        self.assertTrue(j["ok"])
        self.assertIn("СОК", j["architecture"])
        self.assertTrue(j["layer"]["exact"])

    def test_post(self):
        resp = self.client.post("/api/nano/rns", json={"seed": 1})
        self.assertEqual(resp.status_code, 200)
        j = resp.get_json()
        self.assertTrue(j["ok"])
        self.assertTrue(j["carry_free"]["exact"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
