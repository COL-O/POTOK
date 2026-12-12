#!/usr/bin/env python3
"""Тесты воронки MRL-срезов (64/256/512) поверх «холодного улья»."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism.mrl_slices import (  # noqa: E402
    PASSPORT_BYTES,
    MrlIndex,
    hamming_packed,
    mrl_bp,
)


def _pas(seed: int) -> bytes:
    return np.random.default_rng(seed).integers(
        0, 256, size=64, dtype=np.uint8).tobytes()


def _flip(pas: bytes, nbits: int) -> bytes:
    b = bytearray(pas)
    for i in range(nbits // 8 + 1):
        b[i] ^= 0b00000001
    return bytes(b)


class TestHamming(unittest.TestCase):
    def test_known_distance(self):
        a = np.zeros((2, 8), dtype=np.uint8)
        b = np.zeros((2, 8), dtype=np.uint8)
        a[0, 0] = 0b0000_1111
        b[0, 0] = 0b0000_0011   # разница в2 битах
        a[1, 1] = 0xFF
        b[1, 1] = 0x00          # разница в8 битах
        np.testing.assert_array_equal(hamming_packed(a, b), [2, 8])

    def test_identical_zero(self):
        a = np.random.default_rng(1).integers(0, 256, (5, 16), dtype=np.uint8)
        np.testing.assert_array_equal(hamming_packed(a, a.copy()),
                                      np.zeros(5, dtype=np.int32))


class TestFunnel(unittest.TestCase):
    def setUp(self):
        from matryoshka4.organism.nano_model_store import NanoModelStore
        self.st = NanoModelStore(db_path=tempfile.mktemp(suffix=".db"),
                                 ring_cap=1000)
        self.idx = MrlIndex().bind(self.st)

    def test_rebuild_and_counts(self):
        target = _pas(42)
        for i in range(500):
            self.st.register("X", _pas(1000 + i), b"w", confidence=0.6)
        self.st.register("X", target, b"w", confidence=0.6)
        self.st.flush()
        n = self.idx.rebuild()
        self.assertEqual(n, 501)
        self.assertEqual(self.idx.n, 501)

    def test_finds_near_duplicate_with_funnel_report(self):
        target = _pas(7)
        for i in range(500):
            self.st.register("X", _pas(2000 + i), b"w", confidence=0.6)
        target_mid = self.st.register("X", target, b"w", confidence=0.6)
        self.st.flush()
        self.idx.rebuild()
        out = self.idx.search(_flip(target, nbits=16))  # Ж ≈ 0.97
        rep = out["report"]
        self.assertTrue(out["hits"], "пограничный близнец не найден")
        self.assertEqual(out["hits"][0]["model_id"], target_mid)
        # монотонность воронки
        self.assertLessEqual(rep["n_l1"], max(rep["n_total"], 128))
        self.assertLessEqual(rep["n_l2"], max(rep["n_l1"], 32))
        self.assertEqual(rep["n_final"], len(out["hits"]))
        self.assertIn("→", rep["funnel"])

    def test_top1_is_the_target(self):
        target = _pas(9)
        for i in range(300):
            self.st.register("X", _pas(3000 + i), b"w", confidence=0.6)
        target_mid = self.st.register("X", target, b"w", confidence=0.6)
        self.st.flush()
        self.idx.rebuild()
        out = self.idx.search(_flip(target, nbits=8))
        self.assertTrue(out["hits"])
        self.assertEqual(out["hits"][0]["model_id"], target_mid)
        self.assertGreater(out["hits"][0]["jaccard"], 0.9)

    def test_random_query_empty(self):
        for i in range(300):
            self.st.register("X", _pas(4000 + i), b"w", confidence=0.6)
        self.st.flush()
        self.idx.rebuild()
        out = self.idx.search(_pas(99999))
        self.assertEqual(out["hits"], [])
        self.assertEqual(out["report"]["n_final"], 0)

    def test_auto_sync_after_new_models(self):
        self.idx.rebuild()
        before = self.idx.n
        self.st.register("X", _pas(555), b"w", confidence=0.6)
        self.st.flush()
        out = self.idx.search(_pas(555))   # sync внутри search
        self.assertEqual(self.idx.n, before + 1)
        self.assertTrue(out["hits"])

    def test_confidence_filter(self):
        target = _pas(3)
        self.st.register("X", target, b"w", confidence=0.3)
        self.st.flush()
        self.idx.rebuild()
        out = self.idx.search(target, min_confidence=0.5)
        self.assertEqual(out["hits"], [])
        out2 = self.idx.search(target, min_confidence=0.1)
        self.assertEqual(len(out2["hits"]), 1)

    def test_wrong_passport_length(self):
        self.idx.rebuild()
        with self.assertRaises(ValueError):
            self.idx.search(b"\x00" * 10)

    def test_parity_with_lsh_path(self):
        """Оба пути (срезы и LSH) должны найти одну и ту же цель."""
        target = _pas(11)
        for i in range(800):
            self.st.register("X", _pas(6000 + i), b"w" * 30, confidence=0.6)
        self.st.register("X", target, b"w" * 30, confidence=0.6)
        self.st.flush()
        self.idx.rebuild()
        q = _flip(target, nbits=16)
        mrl = self.idx.search(q, k=3)
        lsh = self.st.top_k(q, k=3)
        self.assertTrue(mrl["hits"] and lsh)
        self.assertEqual(mrl["hits"][0]["model_id"], lsh[0]["model_id"])


class TestBenchmarkEndpoint(unittest.TestCase):
    def test_benchmark_shape(self):
        from flask import Flask

        app = Flask(__name__)
        app.register_blueprint(mrl_bp)
        c = app.test_client()
        res = c.get("/api/nano/mrl/benchmark?n=800")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["n"], 800)
        self.assertIn("funnel", data["mrl"])
        self.assertIn("ms_best_of_5", data["mrl"])
        self.assertIn("ms_best_of_5", data["lsh"])
        self.assertTrue(data["parity_top1"], "верхушки путей разошлись")
        self.assertGreater(data["mrl"]["n_total"], 0)


if __name__ == "__main__":
    unittest.main()
