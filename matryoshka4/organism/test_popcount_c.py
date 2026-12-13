#!/usr/bin/env python3
"""Тесты очереди: POPCOUNT-C (упакованный XOR+POPCOUNT, numpy-фолбэк)."""

from __future__ import annotations

import shutil
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism.popcount_c import (  # noqa: E402
    C_SRC,
    hamming,
    hamming_c,
    hamming_np,
    impl,
    parity,
    popcount_bp,
)


def _data(rows=256, words=8, seed=0):
    rng = np.random.default_rng(seed)
    db = rng.integers(0, 2**63, size=(rows, words), dtype=np.uint64)
    return db[rows // 3], db


HAS_GCC = shutil.which("gcc") is not None


class TestHamming(unittest.TestCase):
    def test_known_value(self):
        q = np.array([0b1010], dtype=np.uint64)
        db = np.array([[0b0101], [0b1111], [0b1010]], dtype=np.uint64)
        got = hamming_np(q, db)
        self.assertEqual(list(got), [4, 2, 0])
        self.assertEqual(list(hamming(q, db, use="numpy")), [4, 2, 0])

    @unittest.skipUnless(HAS_GCC, "нет gcc")
    def test_c_parity_random(self):
        if impl() != "c":
            self.skipTest("POPCOUNT-C не собрался — фолбэк numpy")
        q, db = _data()
        self.assertTrue(np.array_equal(hamming_c(q, db), hamming_np(q, db)))
        self.assertTrue(parity(q, db))

    @unittest.skipUnless(HAS_GCC, "нет gcc")
    def test_auto_matches_numpy(self):
        if impl() != "c":
            self.skipTest("POPCOUNT-C не собрался — фолбэк numpy")
        q, db = _data(rows=1000, words=13, seed=7)
        self.assertTrue(np.array_equal(hamming(q, db), hamming(q, db,
                                                                use="numpy")))

    def test_fallback_path(self):
        q, db = _data(rows=64, seed=3)
        out = hamming(q, db, use="numpy")
        self.assertEqual(out.shape, (64,))
        self.assertEqual(out.dtype, np.uint32)


class TestStatus(unittest.TestCase):
    def test_impl_valid(self):
        self.assertIn(impl(), ("c", "numpy"))
        self.assertIn("POPCOUNT", C_SRC)
        self.assertIn("pc_hamming", C_SRC)


class TestEndpoints(unittest.TestCase):
    def setUp(self):
        from flask import Flask
        app = Flask(__name__)
        app.register_blueprint(popcount_bp)
        self.c = app.test_client()

    def test_status(self):
        res = self.c.get("/api/nano/popcount/status")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn(data["impl"], ("c", "numpy"))
        self.assertIn("gcc", data)

    def test_benchmark_parity(self):
        res = self.c.post("/api/nano/popcount/benchmark",
                          json={"rows": 2000, "words": 8, "seed": 1})
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["parity"])
        self.assertGreater(data["np_ms"], 0)
        self.assertEqual(data["bits"], 512)
        if data["impl"] == "c":
            self.assertIsNotNone(data["c_ms"])
            self.assertGreater(data["speedup"], 0)


if __name__ == "__main__":
    unittest.main()
