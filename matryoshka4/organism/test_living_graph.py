#!/usr/bin/env python3
"""Тесты этапа Н1: «Живой узел» (веполь, шкалы, троичность, проводимость)."""

from __future__ import annotations

import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism.living_graph import (  # noqa: E402
    DAY,
    W_CAP,
    W_FLOOR,
    LivingGraph,
)


def _graph() -> LivingGraph:
    tmp = tempfile.mkdtemp(prefix="living_")
    return LivingGraph(str(Path(tmp) / "living.db"))


class TestNode(unittest.TestCase):
    def test_auto_hdc_64_bytes(self):
        g = _graph()
        n = g.put_node("огонь", {"температура": "высокая"}, {"цель": "тепло"})
        self.assertEqual(n["hdc_bits"], 512)
        rec = g.get_node("огонь")
        self.assertEqual(rec["image"], {"температура": "высокая"})
        self.assertEqual(rec["sense"], {"цель": "тепло"})
        self.assertEqual(len(rec["hdc"]), 64)

    def test_roundtrip_lex_and_energy(self):
        g = _graph()
        g.put_node("вода", lex={"слово": "вода", "род": "жен"})
        rec = g.get_node("вода")
        self.assertEqual(rec["lex"]["род"], "жен")
        self.assertEqual(rec["energy"], 0.0)

    def test_empty_id_rejected(self):
        g = _graph()
        with self.assertRaises(ValueError):
            g.put_node("")


class TestVepol(unittest.TestCase):
    def test_field_is_mandatory(self):
        g = _graph()
        g.put_node("а")
        g.put_node("б")
        with self.assertRaises(ValueError):
            g.put_edge("а", "", "б")

    def test_scales_roundtrip(self):
        g = _graph()
        g.put_edge("а", "НАГРЕВАЕТ", "б", 1,
                   {"time": "до", "place": "контакт", "eval": "полезно"}, 0.8)
        e = g.get_edge("а", "НАГРЕВАЕТ", "б")
        self.assertEqual(e["scales"], {"time": "до", "place": "контакт",
                                       "eval": "полезно"})
        self.assertAlmostEqual(e["w"], 0.8)

    def test_w_clamped_to_bounds(self):
        g = _graph()
        g.put_edge("а", "Поле", "б", 1, w=5.0)
        self.assertEqual(g.get_edge("а", "Поле", "б")["w"], W_CAP)
        g.put_edge("в", "Поле", "г", 1, w=0.0)
        self.assertEqual(g.get_edge("в", "Поле", "г")["w"], W_FLOOR)


class TestTernary(unittest.TestCase):
    def test_status_validated(self):
        g = _graph()
        with self.assertRaises(ValueError):
            g.put_edge("а", "Поле", "б", status=2)
        with self.assertRaises(ValueError):
            g.put_edge("а", "Поле", "б", status=-2)

    def test_all_three_statuses_stored(self):
        g = _graph()
        g.put_edge("а", "ДА", "б", 1)
        g.put_edge("а", "НЕИЗВ", "б", 0)
        g.put_edge("а", "ЗАПРЕТ", "б", -1)
        st = g.stats()["status_hist"]
        self.assertEqual(st, {"+1": 1, "0": 1, "-1": 1})


class TestNanowires(unittest.TestCase):
    def test_activate_bumps_and_clamps(self):
        g = _graph()
        g.put_edge("а", "Поле", "б", 1, w=0.98)
        w1 = g.activate("а", "Поле", "б")
        self.assertAlmostEqual(w1, 1.0)  # 0.98 + 0.05 → кап
        e = g.get_edge("а", "Поле", "б")
        self.assertEqual(e["hits"], 1)
        self.assertGreaterEqual(e["last_used"], time.time() - 60)

    def test_activate_missing_edge_raises(self):
        g = _graph()
        with self.assertRaises(KeyError):
            g.activate("нет", "Поле", "тут")

    def test_decay_only_unused_with_floor(self):
        g = _graph()
        now = time.time()
        g.put_edge("свежее", "Поле", "б", 1, w=0.5, now=now)
        g.put_edge("старое", "Поле", "б", 1, w=0.5, now=now - 10 * DAY)
        g.put_edge("дряхлое", "Поле", "б", 1, w=0.011, now=now - 100 * DAY)
        out = g.decay(now=now)
        self.assertEqual(out["checked"], 3)
        self.assertEqual(out["decayed"], 2)
        self.assertAlmostEqual(g.get_edge("свежее", "Поле", "б")["w"], 0.5)
        self.assertAlmostEqual(g.get_edge("старое", "Поле", "б")["w"], 0.49)
        self.assertEqual(g.get_edge("дряхлое", "Поле", "б")["w"], W_FLOOR)


class TestSpread(unittest.TestCase):
    def _chain(self) -> LivingGraph:
        g = _graph()
        g.put_edge("а", "Поле1", "б", 1, w=0.8)
        g.put_edge("б", "Поле2", "в", 1, w=0.7)
        return g

    def test_positive_chain_lights_up(self):
        g = self._chain()
        out = g.spread(["а"], top_k=10)
        ids = [d["id"] for d in out["lit"]]
        self.assertEqual(ids[0], "а")
        self.assertIn("б", ids)
        self.assertIn("в", ids)
        # затухание E·w·0.7: б < а, в < б
        e = {d["id"]: d["energy"] for d in out["lit"]}
        self.assertAlmostEqual(e["б"], 0.8 * 0.7, places=4)
        self.assertAlmostEqual(e["в"], 0.8 * 0.7 * 0.7 * 0.7, places=4)

    def test_unknown_and_barrier_not_lit(self):
        g = _graph()
        g.put_edge("а", "СВЯЗАН_С", "х", 0)     # неизвестно → ДСМ
        g.put_edge("а", "ЗАПРЕЩАЕТ", "у", -1)   # барьер
        g.put_edge("а", "ВЕДЁТ_К", "б", 1, w=0.9)
        out = g.spread(["а"], top_k=10)
        ids = [d["id"] for d in out["lit"]]
        self.assertIn("б", ids)
        self.assertNotIn("х", ids)
        self.assertNotIn("у", ids)
        self.assertEqual(out["unknown"][0][3], 0)
        self.assertEqual(out["barriers"][0][3], -1)

    def test_top_k_cap(self):
        g = _graph()
        for i in range(20):
            g.put_edge("а", f"Поле{i}", f"цель{i}", 1, w=0.9)
        out = g.spread(["а"], top_k=5)
        self.assertEqual(len(out["lit"]), 5)

    def test_no_seeds_note(self):
        g = _graph()
        out = g.spread([])
        self.assertEqual(out["lit"], [])
        self.assertIn("нет семян", out["note"])

    def test_loop_terminates(self):
        g = _graph()
        g.put_edge("а", "Поле", "б", 1, w=0.9)
        g.put_edge("б", "Поле", "а", 1, w=0.9)
        out = g.spread(["а"], steps=4)
        self.assertEqual(len(out["lit"]), 2)


class TestEndpoint(unittest.TestCase):
    def test_demo_and_status(self):
        from flask import Flask
        from matryoshka4.organism.living_graph import living_bp
        import matryoshka4.organism.living_graph as lg

        lg._DEFAULT = _graph()  # изолируем от пользовательской БД
        app = Flask(__name__)
        app.register_blueprint(living_bp)
        c = app.test_client()

        r = c.post("/api/nano/living/demo")
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        ids = [d["id"] for d in data["lit"]]
        self.assertIn("огонь", ids)
        self.assertIn("вода", ids)
        self.assertIn("пар", ids)
        self.assertNotIn("криптонит", ids)  # статус 0 не светится
        self.assertTrue(data["barriers"])   # «замораживает» — барьер
        self.assertTrue(data["unknown"])    # «криптонит» — кандидат ДСМ

        r = c.get("/api/nano/living/status")
        st = r.get_json()
        self.assertEqual(st["nodes"], 4)
        self.assertEqual(st["edges"], 5)
        self.assertIn("Н1", st["concept"])

        # веполь без поля — 400
        r = c.post("/api/nano/living/edge",
                   json={"src": "а", "field": "", "dst": "б"})
        self.assertEqual(r.status_code, 400)

        # активация +0.05
        r = c.post("/api/nano/living/activate",
                   json={"src": "огонь", "field": "НАГРЕВАЕТ", "dst": "вода"})
        self.assertEqual(r.status_code, 200)
        self.assertAlmostEqual(r.get_json()["w"], 0.85, places=4)


if __name__ == "__main__":
    unittest.main()
