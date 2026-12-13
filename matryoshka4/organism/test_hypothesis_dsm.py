#!/usr/bin/env python3
"""Тесты этапа Н3: «Гипотезник» (ДСМ Финна + STDP-посев + мост в abstain)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism.hypothesis_dsm import (  # noqa: E402
    MIN_JACCARD,
    analogues,
    hypothesize,
    offer,
    seed,
    stdp_candidates,
)
from matryoshka4.organism.living_graph import LivingGraph  # noqa: E402

import organism.living_graph as org_lg  # noqa: E402  (синглтон daisy/ДСМ)


def _graph() -> LivingGraph:
    tmp = tempfile.mkdtemp(prefix="dsm_")
    return LivingGraph(str(Path(tmp) / "living.db"))


class TestAnalogues(unittest.TestCase):
    def test_related_text_is_analogue(self):
        g = _graph()
        g.put_node("огонь", {"свет": "яркий"})
        ans = analogues(g, "огонь жар")
        self.assertEqual([a["id"] for a in ans], ["огонь"])
        self.assertGreaterEqual(ans[0]["jaccard"], MIN_JACCARD)

    def test_self_excluded(self):
        g = _graph()
        g.put_node("огонь")
        g.put_node("вода")
        ans = analogues(g, "огонь")
        self.assertNotIn("огонь", [a["id"] for a in ans])

    def test_garbage_no_analogues(self):
        g = _graph()
        g.put_node("огонь")
        self.assertEqual(analogues(g, "абракадабра буримобо"), [])


class TestDsm(unittest.TestCase):
    def test_hypothesis_planted_with_honest_status(self):
        g = _graph()
        g.put_node("огонь")
        g.put_edge("огонь", "НАГРЕВАЕТ", "вода", 1, w=0.8)
        r = hypothesize(g, "огонь жар", plant=True)
        self.assertEqual(r["status"], "hypothesis")
        self.assertIn("Предположение по аналогии с «огонь»", r["phrase"])
        self.assertIn("нет данных", r["phrase"])
        # кандидат высажен честно — статус 0 (неизвестно)
        e = g.get_edge("огонь жар", "НАГРЕВАЕТ", "вода")
        self.assertEqual(e["status"], 0)
        self.assertEqual(r["score"], 0.3)  # 0.2 + 0.1·1 голос

    def test_falsification_kills_hypothesis(self):
        g = _graph()
        g.put_node("мороз стужа")
        g.put_edge("мороз стужа", "НАГРЕВАЕТ", "вода", 1, w=0.7)
        g.put_node("мороз")
        g.put_edge("мороз", "НАГРЕВАЕТ", "вода", -1, w=0.5)  # контрпример
        r = hypothesize(g, "мороз", plant=True)
        self.assertEqual(r["status"], "falsified")
        self.assertEqual(r["counter"]["field"], "НАГРЕВАЕТ")
        # гипотеза НЕ высажена поверх запрета
        e = g.get_edge("мороз", "НАГРЕВАЕТ", "вода")
        self.assertEqual(e["status"], -1)

    def test_no_patterns_when_analogue_bare(self):
        g = _graph()
        g.put_node("пёс собака")  # аналог есть (Ж=0.566), но рёбер +1 нет
        r = hypothesize(g, "пёс")
        self.assertEqual(r["status"], "no_patterns")
        self.assertEqual(r["analogue"][0]["id"], "пёс собака")

    def test_offer_returns_phrase_or_empty(self):
        g = _graph()
        g.put_node("огонь")
        g.put_edge("огонь", "НАГРЕВАЕТ", "вода", 1, w=0.8)
        old = org_lg._DEFAULT
        try:
            org_lg._DEFAULT = g
            self.assertIn("Предположение", offer("огонь жар"))
            self.assertEqual(offer("абракадабра буримобо"), "")
        finally:
            org_lg._DEFAULT = old


class TestStdp(unittest.TestCase):
    def test_candidates_within_window(self):
        seq = [{"t": 0, "concept": "дождь"},
               {"t": 60, "concept": "гроза"},
               {"t": 150, "concept": "ливень"}]
        cands = stdp_candidates(seq)
        pairs = {(c["src"], c["dst"]) for c in cands}
        self.assertIn(("дождь", "гроза"), pairs)
        self.assertIn(("гроза", "ливень"), pairs)
        self.assertIn(("дождь", "ливень"), pairs)
        # хронология: «раньше → сильнее» (dt 60 бьёт dt 150)
        by = {(c["src"], c["dst"]): c["score"] for c in cands}
        self.assertGreater(by[("дождь", "гроза")], by[("дождь", "ливень")])

    def test_window_excludes_far_pairs(self):
        seq = [{"t": 0, "concept": "а"}, {"t": 5000, "concept": "б"}]
        self.assertEqual(stdp_candidates(seq), [])

    def test_plant_writes_status_zero_edges(self):
        g = _graph()
        seq = [{"t": 0, "concept": "дождь"}, {"t": 60, "concept": "гроза"}]
        out = seed(g, seq, plant=True)
        self.assertEqual(out["planted"], 1)
        e = g.get_edge("дождь", "ПРЕДШЕСТВУЕТ", "гроза")
        self.assertEqual(e["status"], 0)
        # посаженное видит spread как unknown (кандидат ДСМ)
        sp = g.spread(["дождь"])
        self.assertTrue(any(u[1] == "ПРЕДШЕСТВУЕТ" for u in sp["unknown"]))

    def test_string_sequence_supported(self):
        cands = stdp_candidates(["а", "б", "в"])
        self.assertTrue(cands)


class TestEndpoint(unittest.TestCase):
    def test_hypothesis_seed_status(self):
        from flask import Flask
        import matryoshka4.organism.hypothesis_dsm as dm

        g = _graph()
        g.put_node("огонь")
        g.put_edge("огонь", "НАГРЕВАЕТ", "вода", 1, w=0.8)
        old = org_lg._DEFAULT
        org_lg._DEFAULT = g
        try:
            app = Flask(__name__)
            app.register_blueprint(dm.dsm_bp)
            c = app.test_client()

            r = c.post("/api/nano/hypothesis",
                       json={"concept": "огонь жар", "plant": True})
            data = r.get_json()
            self.assertEqual(r.status_code, 200)
            self.assertEqual(data["status"], "hypothesis")
            self.assertTrue(data["planted"])

            r = c.post("/api/nano/hypothesis/seed",
                       json={"seq": [{"t": 0, "concept": "дождь"},
                                     {"t": 40, "concept": "гроза"}]})
            self.assertEqual(r.get_json()["planted"], 1)

            r = c.get("/api/nano/hypothesis/status")
            st = r.get_json()
            self.assertIn("Н3", st["concept"])
            self.assertGreaterEqual(st["hypothesis_edges"], 2)
        finally:
            org_lg._DEFAULT = old


class TestDaisyBridge(unittest.TestCase):
    def test_abstain_offers_hypothesis(self):
        from matryoshka4.organism.chamomile import ChamomileStore
        from matryoshka4.organism.daisy_chat import daisy_answer

        empty = ChamomileStore(db_path=tempfile.mktemp(suffix=".db"))
        g = _graph()
        g.put_node("огонь")
        g.put_edge("огонь", "НАГРЕВАЕТ", "вода", 1, w=0.8)
        old = org_lg._DEFAULT
        org_lg._DEFAULT = g
        try:
            r = daisy_answer("огонь жар", use_brain=False, store=empty)
            self.assertEqual(r["daisy"]["decision"], "abstain")
            self.assertIn("молчат", r["answer"])          # прежний контракт
            self.assertIn("Предположение по аналогии", r["answer"])  # Н3
            self.assertIn("hypothesis", r["daisy"])
        finally:
            org_lg._DEFAULT = old

    def test_abstain_without_analogues_unchanged(self):
        from matryoshka4.organism.chamomile import ChamomileStore
        from matryoshka4.organism.daisy_chat import daisy_answer

        empty = ChamomileStore(db_path=tempfile.mktemp(suffix=".db"))
        g = _graph()
        g.put_node("огонь")
        old = org_lg._DEFAULT
        org_lg._DEFAULT = g
        try:
            r = daisy_answer("абракадабра буримобо", use_brain=False, store=empty)
            self.assertEqual(r["daisy"]["decision"], "abstain")
            self.assertNotIn("Предположение", r["answer"])
            self.assertNotIn("hypothesis", r["daisy"])
        finally:
            org_lg._DEFAULT = old


class TestDemo(unittest.TestCase):
    def test_demo_seeds_and_hypothesizes(self):
        """POST /hypothesis/demo: сажает жар/тепло и строит гипотезу."""
        from flask import Flask
        import matryoshka4.organism.hypothesis_dsm as dm

        g = _graph()
        g.put_node("огонь", {"свет": "яркий"})
        old = org_lg._DEFAULT
        org_lg._DEFAULT = g
        try:
            app = Flask(__name__)
            app.register_blueprint(dm.dsm_bp)
            c = app.test_client()

            r = c.post("/api/nano/hypothesis/demo",
                       json={"concept": "огонь", "plant": True})
            data = r.get_json()
            self.assertEqual(r.status_code, 200)
            self.assertEqual(data["seeded"], ["жар", "тепло"])
            self.assertEqual(data["status"], "hypothesis")
            self.assertIn("Предположение", data["phrase"])
            self.assertEqual(data["planted"], True)

            # повторный вызов не ломается (узлы уже сажены)
            r2 = c.post("/api/nano/hypothesis/demo", json={"concept": "жар"})
            self.assertEqual(r2.status_code, 200)
        finally:
            org_lg._DEFAULT = old


if __name__ == "__main__":
    unittest.main()
