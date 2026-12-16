#!/usr/bin/env python3
"""Тесты «ночного сна»: кластеризация близнецов, слияние, обрезка."""

from __future__ import annotations

import json
import sys
import tempfile
import time
import unittest
from unittest import mock
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism.sleep_consolidator import (  # noqa: E402
    SleepConsolidator,
    _union_find_pairs,
    sleep_bp,
)


def _pas(seed: int) -> bytes:
    return np.random.default_rng(seed).integers(0, 256, size=64, dtype=np.uint8).tobytes()


def _twin(pas: bytes, nbytes: int = 2) -> bytes:
    b = bytearray(pas)
    for i in range(nbytes):
        b[i] ^= 0b00000111
    return bytes(b)


class TestUnionFind(unittest.TestCase):
    def test_pairs_form_clusters(self):
        clusters = _union_find_pairs([("a", "b"), ("b", "c"), ("d", "e")])
        self.assertEqual(len(clusters), 2)
        sizes = sorted(len(v) for v in clusters.values())
        self.assertEqual(sizes, [2, 3])

    def test_single_pair(self):
        clusters = _union_find_pairs([("x", "y")])
        self.assertEqual(len(clusters), 1)
        self.assertEqual(list(clusters.values()), [["x", "y"]])


class TestMergers(unittest.TestCase):
    def test_tsetlin_and(self):
        a = bytes([1, 1, 1, 0, 1])
        b = bytes([1, 1, 0, 0, 1])
        out = SleepConsolidator.merge_weights(
            "TSETLIN",
            [{"weights_blob": a}, {"weights_blob": b}],
        )
        self.assertEqual(out, bytes([1, 1, 0, 0, 1]))

    def test_mgu_term_intersection_mean(self):
        t1 = json.dumps({"terms": [[2.0, "x"], [4.0, "y"], [9.0, "z"]]}).encode()
        t2 = json.dumps({"terms": [[4.0, "x"], [6.0, "y"]]}).encode()
        out = SleepConsolidator.merge_weights(
            "MGU",
            [{"weights_blob": t1}, {"weights_blob": t2}],
        )
        data = json.loads(out.decode())
        terms = {k: v for v, k in data["terms"]}
        self.assertEqual(set(terms), {"x", "y"})       # z отсеян
        self.assertAlmostEqual(terms["x"], 3.0)         # среднее
        self.assertAlmostEqual(terms["y"], 5.0)

    def test_passport_majority(self):
        p1 = np.packbits(np.array([1, 1, 1, 0] * 16, dtype=np.uint8)).tobytes()
        p2 = np.packbits(np.array([1, 1, 0, 0] * 16, dtype=np.uint8)).tobytes()
        p3 = np.packbits(np.array([1, 0, 1, 0] * 16, dtype=np.uint8)).tobytes()
        out = SleepConsolidator.merge_passports([p1, p2, p3])
        bits = np.unpackbits(np.frombuffer(out, dtype=np.uint8))
        # 2 из3 голосуют за бит1 на позициях0,1; позиция2: 2 из3 → тоже1
        self.assertEqual(bits[0], 1)
        self.assertEqual(bits[1], 1)


class TestConsolidation(unittest.TestCase):
    def setUp(self):
        from matryoshka4.organism.nano_model_store import NanoModelStore
        from matryoshka4.organism.chamomile import ChamomileStore
        from matryoshka4.organism.living_graph import LivingGraph

        self.st = NanoModelStore(db_path=tempfile.mktemp(suffix=".db"), ring_cap=100)
        # цикл «сна» трогает и Ромашки — изолируем от реальной базы
        self.ch = ChamomileStore(db_path=tempfile.mktemp(suffix=".db"))
        # Н5: экзамен МГУА и клаузы GraphTM работают с живым графом —
        # тоже изолируем (иначе тесты пишут в рабочий living.db)
        self.lg = LivingGraph(str(Path(tempfile.mktemp(suffix=".db"))))
        self.sc = SleepConsolidator(self.st, chamomile_store=self.ch,
                                    living_graph=self.lg)

    def test_twins_merge_into_one(self):
        base = _pas(5)
        self.st.register("TSETLIN", base, bytes([1] * 50), confidence=0.7)
        self.st.register("TSETLIN", _twin(base), bytes([1] * 50), confidence=0.6)
        self.st.register("TSETLIN", _pas(77), bytes([1] * 50), confidence=0.9)
        self.st.flush()
        stats = self.sc.consolidate_cycle(prune=False)
        self.assertEqual(stats["twin_pairs"], 1)
        self.assertEqual(stats["merged_models"], 1)
        self.assertEqual(self.st.count(), 2)  # близнец слит, чужой не тронут

    def test_different_arch_not_merged(self):
        base = _pas(9)
        self.st.register("TSETLIN", base, bytes([1] * 50), confidence=0.7)
        self.st.register("LUT_KAN", _twin(base), b"{}", confidence=0.7)
        self.st.flush()
        stats = self.sc.consolidate_cycle(prune=False)
        self.assertEqual(stats["twin_pairs"], 0)
        self.assertEqual(self.st.count(), 2)

    def test_prune_old_low_conf_and_protect_frozen(self):
        old = time.time() - 40 * 86400
        # жертва: conf 0.2,40 дней назад
        victim = self.st.register("X", _pas(1), b"w", confidence=0.2)
        self.st.flush()
        self.st.client.run(
            "?[model_id, arch_type, hdc_passport, weights_blob, usage_count, "
            "confidence, last_used, frozen] <- $data :put nano_models "
            "{model_id, arch_type, hdc_passport, weights_blob, usage_count, "
            "confidence, last_used, frozen}",
            {"data": [[victim, "X", _pas(1), b"w", 0, 0.2, old, False]]},
        )
        # frozen: conf 0.1, старая, но замороженная
        frozen = self.st.register("X", _pas(2), b"w", confidence=0.1, frozen=True)
        self.st.flush()
        self.st.client.run(
            "?[model_id, arch_type, hdc_passport, weights_blob, usage_count, confidence, last_used, frozen] <- $data :put nano_models "
            "{model_id, arch_type, hdc_passport, weights_blob, usage_count, "
            "confidence, last_used, frozen}",
            {"data": [[frozen, "X", _pas(2), b"w", 0, 0.1, old, True]]},
        )
        # свежая низкоуверенная — не трогаем (не старая)
        self.st.register("X", _pas(3), b"w", confidence=0.2)
        self.st.flush()
        victims = self.sc.prune(min_confidence=0.4, max_age_days=30)
        self.assertEqual(victims, [victim])
        self.assertIsNotNone(self.st.get(frozen))  # ключевое знание живо
        self.assertEqual(self.st.count(), 2)

    def test_cycle_bounded_and_fast(self):
        for i in range(50):
            self.st.register("LUT_KAN", _pas(200 + i), b"{}", confidence=0.6)
        self.st.flush()
        stats = self.sc.consolidate_cycle(time_budget_s=0.5)
        self.assertEqual(stats["phase"], "done")
        self.assertLess(stats["ms"], 2000)

    def test_should_sleep_thresholds(self):
        """Пороги сна: простой ≥15 мин И загрузка CPU ниже порога.

        Loadavg мокается: тест проверяет правило, а не текущую загрузку машины
        (на рабочем ноутбуке loadavg почти всегда выше 10%).
        """
        with mock.patch("os.getloadavg", return_value=(0.05, 0.05, 0.05)):
            self.assertFalse(self.sc.should_sleep(idle_for_s=60)["should_sleep"])
            self.assertTrue(self.sc.should_sleep(
                idle_for_s=1000, max_load_frac=1.0)["should_sleep"])
        # загруженная машина не спит, даже если простой долгий
        with mock.patch("os.getloadavg", return_value=(99.0, 99.0, 99.0)):
            self.assertFalse(self.sc.should_sleep(
                idle_for_s=1000, max_load_frac=0.10)["should_sleep"])

    def test_endpoint_run(self):
        from flask import Flask
        import matryoshka4.organism.sleep_consolidator as mod

        base = _pas(5)
        self.st.register("TSETLIN", base, bytes([1] * 50), confidence=0.7)
        self.st.register("TSETLIN", _twin(base), bytes([1] * 50), confidence=0.6)
        self.st.flush()
        old_store, old_con = mod.get_store, mod.get_consolidator
        mod.get_store = lambda: self.st
        mod.get_consolidator = lambda: self.sc
        try:
            app = Flask(__name__)
            app.register_blueprint(sleep_bp)
            c = app.test_client()
            res = c.post("/api/nano/sleep/run", json={"prune": False})
            self.assertEqual(res.status_code, 200)
            data = res.get_json()
            self.assertEqual(data["phase"], "done")
            self.assertEqual(data["twin_pairs"], 1)
            res2 = c.get("/api/nano/sleep/status")
            self.assertEqual(res2.status_code, 200)
            self.assertIn("should_sleep", res2.get_json())
        finally:
            mod.get_store, mod.get_consolidator = old_store, old_con


if __name__ == "__main__":
    unittest.main()
