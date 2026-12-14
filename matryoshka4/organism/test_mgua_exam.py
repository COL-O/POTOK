#!/usr/bin/env python3
"""Тесты этапа Н5 «Садовник-2»: МГУА-экзамен в «Сне» + клаузы GraphTM."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism.living_graph import LivingGraph  # noqa: E402
from matryoshka4.organism.mgua_exam import (  # noqa: E402
    PRED_NAMES,
    _split,
    edge_samples,
    exam_bp,
    exam_score,
    graph_tm,
    mgua_exam,
)

import matryoshka4.organism.mgua_exam as me  # noqa: E402


def _graph() -> LivingGraph:
    return LivingGraph(str(Path(tempfile.mkdtemp(prefix="n5_")) / "living.db"))


def _edge(g, src, field, dst, status, ev, w, t="до", p="контакт",
          hits=2, last=1_760_000_000.0):
    g.put_edge(src, field, dst, status,
               {"time": t, "place": p, "eval": ev}, w, last)


def _seed_exam_graph() -> LivingGraph:
    """Стабильный узел (6 рёбер, статусы переносятся) + хаотичный
    (чередование ±1 по тем же полям) + floor-ребро на хаотиче."""
    g = _graph()
    g.put_node("стабильный")
    for i in range(3):
        _edge(g, "стабильный", f"F{i}", f"sa{i}", 1, "полезно", 0.8)
        _edge(g, "стабильный", f"F{i}", f"sb{i}", 1, "полезно", 0.8)
    g.put_node("хаотич")
    for i in range(3):
        _edge(g, "хаотич", f"F{i}", f"ha{i}", 1, "полезно", 0.8)
        _edge(g, "хаотич", f"F{i}", f"hb{i}", -1, "опасно", 0.8)
    _edge(g, "хаотич", "ФЛООР", "мёртвый", 1, "полезно", 0.01)
    g.put_node("лист")
    _edge(g, "лист", "G", "куда-то", 0, "неизвестно", 0.5)
    return g


def _set_energy(g, node_id, value):
    rec = g.get_node(node_id)
    import json
    g.client.run(
        "?[id, image, sense, hdc, lex, energy, archetype_id, polarity] <- $data "
        ":put living_node {id, image, sense, hdc, lex, energy, "
        "archetype_id, polarity}",
        {"data": [[node_id, json.dumps(rec["image"]), json.dumps(rec["sense"]),
                   rec["hdc"], json.dumps(rec["lex"]), float(value),
                   rec.get("archetype_id", "") or "",
                   float(rec.get("polarity", 0.0) or 0.0)]]},
    )


class TestSplit(unittest.TestCase):
    def test_deterministic_balanced_disjoint(self):
        items = [{"src": "n", "field": f"F{i}", "dst": f"d{i}"}
                 for i in range(7)]
        a1, b1 = _split(items, key_fn=lambda e: f"{e['src']}|{e['field']}|{e['dst']}")
        a2, b2 = _split(items, key_fn=lambda e: f"{e['src']}|{e['field']}|{e['dst']}")
        self.assertEqual([e["dst"] for e in a1], [e["dst"] for e in a2])
        self.assertEqual([e["dst"] for e in b1], [e["dst"] for e in b2])
        self.assertLessEqual(abs(len(a1) - len(b1)), 1)
        self.assertEqual(len(a1) + len(b1), len(items))
        self.assertFalse({id(e) for e in a1} & {id(e) for e in b1})


class TestExam(unittest.TestCase):
    def test_stable_pass_chaos_fades_floor_removed(self):
        g = _seed_exam_graph()
        _set_energy(g, "хаотич", 1.0)
        out = mgua_exam(g)
        self.assertEqual(out["examined"], 2)          # стабильный + хаотич
        self.assertEqual(out["passed"], 1)
        self.assertEqual(out["faded_nodes"], 1)
        self.assertGreaterEqual(out["faded_edges"], 6)
        self.assertEqual(out["removed_edges"], 1)     # floor-ребро удалено
        self.assertEqual(out["scores"]["стабильный"], 1.0)
        self.assertLess(out["scores"]["хаотич"], 0.5)
        # стабильный не тронут, хаотичный затух вдвое (пол W_FLOOR)
        for i in range(3):
            self.assertAlmostEqual(
                g.get_edge("стабильный", f"F{i}", f"sa{i}")["w"], 0.8)
            self.assertAlmostEqual(
                g.get_edge("хаотич", f"F{i}", f"ha{i}")["w"], 0.4)
        self.assertIsNone(g.get_edge("хаотич", "ФЛООР", "мёртвый"))
        self.assertAlmostEqual(g.get_node("хаотич")["energy"], 0.5)

    def test_min_facts_skipped(self):
        g = _graph()
        g.put_node("малый")
        for i in range(3):                 # 3 < min_facts=4
            _edge(g, "малый", f"F{i}", f"t{i}", 1, "полезно", 0.7)
        out = mgua_exam(g)
        self.assertEqual(out["examined"], 0)
        self.assertEqual(out["skipped_lt_facts"], 4)  # малый +3 листа

    def test_pass_score_zero_never_fades(self):
        g = _seed_exam_graph()
        out = mgua_exam(g, pass_score=0.0)
        self.assertEqual(out["faded_nodes"], 0)
        self.assertEqual(out["removed_edges"], 0)
        self.assertEqual(out["passed"], out["examined"])

    def test_exam_score_deterministic(self):
        g = _seed_exam_graph()
        from matryoshka4.organism.mgua_exam import _incident_edges
        inc = _incident_edges(g)["хаотич"]
        self.assertEqual(exam_score(inc), exam_score(inc))


def _planted_edges(n=60, seed=3):
    """Синтетика: +1 ⟺ eval=полезно И w≥0.6 (правило для GraphTM)."""
    rng = np.random.default_rng(seed)
    edges = []
    for i in range(n):
        pos = i % 2 == 0
        ev = "полезно" if pos else str(rng.choice(["опасно", "нейтрально"]))
        w = 0.8 if pos else float(rng.uniform(0.05, 0.4))
        edges.append({
            "src": f"s{i % 7}", "field": f"F{i % 5}", "dst": f"d{i % 9}",
            "status": 1 if pos else int(rng.choice([0, -1])),
            "scales": {"time": str(rng.choice(["до", "после"])),
                       "place": "контакт" if pos else "—", "eval": ev},
            "w": w, "hits": int(rng.integers(0, 4)),
            "last_used": 1_760_000_000.0 + i * 60,
        })
    return edges


class TestGraphTm(unittest.TestCase):
    def test_planted_rule_learned_honestly(self):
        g = _graph()
        for e in _planted_edges():
            _edge(g, e["src"], e["field"], e["dst"], e["status"],
                  e["scales"]["eval"], e["w"], t=e["scales"]["time"],
                  p=e["scales"]["place"], hits=e["hits"],
                  last=e["last_used"])
        r = graph_tm(g, epochs=60, seed=0, acc_min=0.75)
        self.assertEqual(r["status"], "ok")
        self.assertTrue(r["passed"])
        self.assertGreaterEqual(r["honest_acc"], 0.8)
        self.assertEqual(len(r["fold_accs"]), 2)
        self.assertTrue(r["clauses"])
        joined = " ".join(r["clauses"])
        self.assertIn("оценка=полезно", joined)   # правило держится формулой
        self.assertIn("w≥0.5", joined)
        for c in r["clauses"]:
            self.assertTrue(c.startswith("ЕСЛИ ") and c.endswith(
                " ТО связь проводит (+1)"))

    def test_deterministic(self):
        g = _graph()
        for e in _planted_edges():
            _edge(g, e["src"], e["field"], e["dst"], e["status"],
                  e["scales"]["eval"], e["w"], t=e["scales"]["time"],
                  p=e["scales"]["place"], hits=e["hits"],
                  last=e["last_used"])
        a = graph_tm(g, epochs=30, seed=0)
        b = graph_tm(g, epochs=30, seed=0)
        self.assertEqual(a["honest_acc"], b["honest_acc"])
        self.assertEqual(a["clauses"], b["clauses"])

    def test_single_class_reason(self):
        g = _graph()
        for i in range(12):
            _edge(g, f"a{i % 4}", f"F{i % 3}", f"b{i}", 1, "полезно", 0.8)
        r = graph_tm(g)
        self.assertEqual(r["status"], "single_class")

    def test_few_samples_reason(self):
        g = _graph()
        for i in range(3):
            _edge(g, "x", f"F{i}", f"y{i}", 1, "полезно", 0.8)
        r = graph_tm(g, min_samples=8)
        self.assertEqual(r["status"], "few_samples")
        self.assertEqual(r["samples"], 3)

    def test_samples_shape_and_labels(self):
        g = _graph()
        for e in _planted_edges(n=20):
            _edge(g, e["src"], e["field"], e["dst"], e["status"],
                  e["scales"]["eval"], e["w"], t=e["scales"]["time"],
                  p=e["scales"]["place"], hits=e["hits"],
                  last=e["last_used"])
        X, y, keys = edge_samples(g)
        self.assertEqual(X.shape, (20, len(PRED_NAMES)))
        self.assertEqual(len(keys), 20)
        self.assertEqual(set(int(v) for v in y), {0, 1})
        # бит «оценка=полезно» совпадает со статусом +1 в посеве
        pos = y == 1
        self.assertTrue(bool((X[pos, 8] == 1).all()))
        self.assertTrue(bool((X[~pos, 8] == 0).all()))


class TestEndpoints(unittest.TestCase):
    def setUp(self):
        from flask import Flask
        self.g = _seed_exam_graph()
        self.old = me.get_living_graph
        me.get_living_graph = lambda: self.g
        app = Flask(__name__)
        app.register_blueprint(exam_bp)
        self.c = app.test_client()

    def tearDown(self):
        me.get_living_graph = self.old

    def test_exam_route(self):
        res = self.c.post("/api/nano/sleep/exam", json={})
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["examined"], 2)
        self.assertIn("scores", data)

    def test_graph_tm_route(self):
        res = self.c.post("/api/nano/graph_tm", json={"epochs": 30})
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn(data["status"],
                      ("ok", "few_samples", "single_class",
                       "unstable_folds"))


class TestSleepIntegration(unittest.TestCase):
    def test_cycle_runs_exam_and_clauses(self):
        from matryoshka4.organism.nano_model_store import NanoModelStore
        from matryoshka4.organism.chamomile import ChamomileStore
        from matryoshka4.organism.sleep_consolidator import SleepConsolidator

        st = NanoModelStore(db_path=tempfile.mktemp(suffix=".db"), ring_cap=50)
        ch = ChamomileStore(db_path=tempfile.mktemp(suffix=".db"))
        g = _seed_exam_graph()
        sc = SleepConsolidator(st, chamomile_store=ch, living_graph=g)
        stats = sc.consolidate_cycle(prune=False, time_budget_s=10.0)
        self.assertEqual(stats["phase"], "done")
        self.assertEqual(stats["exam_examined"], 2)
        self.assertEqual(stats["exam_faded_nodes"], 1)
        self.assertIn(stats["clauses_status"],
                      ("ok", "few_samples", "single_class",
                       "unstable_folds"))
        self.assertLess(stats["ms"], 5000)

    def test_cycle_can_skip_exam(self):
        from matryoshka4.organism.nano_model_store import NanoModelStore
        from matryoshka4.organism.chamomile import ChamomileStore
        from matryoshka4.organism.sleep_consolidator import SleepConsolidator

        st = NanoModelStore(db_path=tempfile.mktemp(suffix=".db"), ring_cap=50)
        ch = ChamomileStore(db_path=tempfile.mktemp(suffix=".db"))
        sc = SleepConsolidator(st, chamomile_store=ch,
                               living_graph=_seed_exam_graph())
        stats = sc.consolidate_cycle(prune=False, exam=False, clauses=False)
        self.assertNotIn("exam_examined", stats)
        self.assertNotIn("clauses_status", stats)


if __name__ == "__main__":
    unittest.main()
