#!/usr/bin/env python3
"""Тесты «холодного улья»: хранилище паспортов + bit-sampling LSH (CozoDB)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism.nano_model_store import (  # noqa: E402
    N_BANDS,
    NanoModelStore,
    store_bp,
)


def _pas(seed: int, n: int = 64) -> bytes:
    return np.random.default_rng(seed).integers(0, 256, size=n, dtype=np.uint8).tobytes()


def _flip(pas: bytes, nbytes: int = 1) -> bytes:
    b = bytearray(pas)
    for i in range(nbytes):
        b[i] ^= 0b00000111
    return bytes(b)


class TestStoreBasics(unittest.TestCase):
    def setUp(self):
        self.st = NanoModelStore(db_path=tempfile.mktemp(suffix=".db"), ring_cap=100)

    def test_register_flush_count(self):
        mids = [self.st.register("X", _pas(i), b"w") for i in range(5)]
        self.assertEqual(self.st.stats()["buffered_pending"], 5)
        self.st.flush()
        s = self.st.stats()
        self.assertEqual(s["models_in_db"], 5)
        self.assertEqual(s["by_arch"], {"X": 5})
        self.assertEqual(self.st.count(), 5)
        self.assertEqual(len(mids), 5)

    def test_touch_does_not_double_count(self):
        mid = self.st.register("X", _pas(1), b"w")
        self.st.flush()
        self.st.touch(mid)
        self.st.flush()
        self.assertEqual(self.st.stats()["models_in_db"], 1)
        rec = self.st.get(mid)
        self.assertEqual(rec["usage_count"], 1)

    def test_auto_flush_by_ring_cap(self):
        st = NanoModelStore(db_path=tempfile.mktemp(suffix=".db"), ring_cap=10)
        for i in range(10):
            st.register("X", _pas(i), b"w")
        # ring_cap=10 → авто-flush при десятой
        self.assertEqual(st.stats()["buffered_pending"], 0)
        self.assertEqual(st.stats()["models_in_db"], 10)

    def test_delete_and_counts(self):
        mids = [self.st.register("X", _pas(i), b"w") for i in range(6)]
        self.st.flush()
        n = self.st.delete(mids[:2])
        self.assertEqual(n, 2)
        self.assertEqual(self.st.stats()["models_in_db"], 4)
        self.assertEqual(self.st.delete(["MM-НЕТ"]), 0)


class TestLshFunnel(unittest.TestCase):
    def setUp(self):
        self.st = NanoModelStore(db_path=tempfile.mktemp(suffix=".db"), ring_cap=1000)

    def test_top_k_finds_near_duplicate(self):
        target = _pas(42)
        for i in range(2000):
            self.st.register("LUT_KAN", _pas(1000 + i), b"w" * 40, confidence=0.6)
        self.st.register("LUT_KAN", target, b"w" * 40, confidence=0.6)
        self.st.flush()
        hits = self.st.top_k(_flip(target, nbytes=3), k=5)  # ~12 бит из 512
        self.assertTrue(hits, "near-duplicate не найден")
        self.assertGreater(hits[0]["jaccard"], 0.9)
        self.assertEqual(hits[0]["arch_type"], "LUT_KAN")

    def test_random_query_returns_nothing(self):
        for i in range(500):
            self.st.register("X", _pas(i), b"w", confidence=0.6)
        self.st.flush()
        hits = self.st.top_k(_pas(9999), k=5, min_jaccard=0.75)
        self.assertEqual(hits, [])

    def test_confidence_filter(self):
        target = _pas(7)
        self.st.register("X", target, b"w", confidence=0.3)
        self.st.flush()
        self.assertEqual(self.st.top_k(target, min_confidence=0.5), [])
        self.assertEqual(len(self.st.top_k(target, min_confidence=0.1)), 1)

    def test_all_bands_written(self):
        mid = self.st.register("X", _pas(3), b"w")
        self.st.flush()
        r = self.st.client.run(
            "?[band] := *lsh_bands{band, sig_hash, model_id, hit}, "
            "model_id == $m",
            {"m": mid},
        )
        self.assertEqual(len(r["rows"]), N_BANDS)

    def test_seek_not_scan(self):
        """Корзины — seek: на5 тыс. строк результат16, не «всё подряд»."""
        for i in range(1000):
            self.st.register("X", _pas(i), b"w", confidence=0.6)
        self.st.flush()
        cands = self.st._lsh_candidates(_pas(555))
        # случайная пара: кандидатов единицы, а не сотни
        self.assertLess(len(cands), 30)

    def test_pending_visible_before_flush(self):
        target = _pas(11)
        self.st.register("X", target, b"w", confidence=0.6)  # не флашим
        hits = self.st.top_k(target, k=3)
        self.assertEqual(len(hits), 1)


class TestFreezeAndEndpoints(unittest.TestCase):
    def setUp(self):
        self.st = NanoModelStore(db_path=tempfile.mktemp(suffix=".db"))
        from flask import Flask

        app = Flask(__name__)
        app.register_blueprint(store_bp)
        self.client = app.test_client()

    def test_freeze(self):
        mid = self.st.register("X", _pas(1), b"w")
        self.st.flush()
        self.assertTrue(self.st.freeze(mid))
        self.assertTrue(self.st.get(mid)["frozen"])
        self.assertFalse(self.st.freeze("MM-НЕТ"))

    def test_stats_endpoint_shape(self):
        import matryoshka4.organism.nano_model_store as mod

        old = mod._store
        mod._store = self.st
        try:
            res = self.client.get("/api/nano/store/stats")
            self.assertEqual(res.status_code, 200)
            data = res.get_json()
            for key in ("models_in_db", "buffered_pending", "by_arch", "lsh"):
                self.assertIn(key, data)
        finally:
            mod._store = old


if __name__ == "__main__":
    unittest.main()
