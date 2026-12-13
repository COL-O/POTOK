#!/usr/bin/env python3
"""Тесты этапа Н2: «Стилист» (лекс.функции, NCA-4 такта, pymorphy3, щит)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism.living_graph import LivingGraph  # noqa: E402
from matryoshka4.organism.style_synth import (  # noqa: E402
    apply_lf,
    grow,
    inflect,
    synthesize,
)


def _graph() -> LivingGraph:
    tmp = tempfile.mkdtemp(prefix="style_")
    return LivingGraph(str(Path(tmp) / "living.db"))


def _demo_graph() -> LivingGraph:
    """Огонь → вода (+1), огонь → криптонит (0), огонь → лёд (−1)."""
    g = _graph()
    g.put_edge("огонь", "НАГРЕВАЕТ", "вода", 1, w=0.8)
    g.put_edge("огонь", "СВЯЗАН_С", "криптонит", 0, w=0.5)
    g.put_edge("огонь", "ЗАМОРАЖИВАЕТ", "лёд", -1, w=0.5)
    return g


class TestLexFunc(unittest.TestCase):
    def test_magn_upgrades_above_gate(self):
        r = apply_lf("нагрев", "Magn", 0.92)
        self.assertEqual(r["word"], "перегрев")
        self.assertTrue(r["applied"])

    def test_magn_gate_blocks_below(self):
        r = apply_lf("нагрев", "Magn", 0.5)
        self.assertEqual(r["word"], "нагрев")
        self.assertFalse(r["applied"])

    def test_oper1_lookup(self):
        self.assertEqual(apply_lf("внимание", "Oper1")["word"], "обратить")
        self.assertEqual(apply_lf("помощь", "Oper1")["word"], "оказать")

    def test_unknown_word_passthrough(self):
        r = apply_lf("криптонит", "Magn", 0.99)
        self.assertEqual(r["word"], "криптонит")
        self.assertFalse(r["applied"])


class TestMorphology(unittest.TestCase):
    def test_inflect_accusative(self):
        self.assertEqual(inflect("вода", "accs"), "воду")

    def test_inflect_dative(self):
        self.assertEqual(inflect("бурление", "datv"), "бурлению")

    def test_unknown_returns_as_is(self):
        self.assertEqual(inflect("криптонит", "accs"), "криптонит")


class TestNcaGrow(unittest.TestCase):
    def test_positive_edge_grows_verb(self):
        g = _demo_graph()
        out = grow(["огонь", "вода"], graph=g)
        self.assertEqual(out["phrase"], "огонь греет воду.")
        self.assertTrue(any("НАГРЕВАЕТ" in s for s in out["steps"]))

    def test_urgent_marks_exclamation(self):
        g = _demo_graph()
        out = grow(["огонь", "вода"], graph=g, urgent=True)
        self.assertTrue(out["phrase"].endswith("!"))

    def test_unknown_edge_falls_to_default(self):
        g = _demo_graph()
        out = grow(["огонь", "криптонит"], graph=g)
        self.assertEqual(out["phrase"], "огонь и криптонит.")
        self.assertEqual(out["unknown_pairs"], [["огонь", "криптонит"]])

    def test_barrier_blocks_pair(self):
        g = _demo_graph()
        out = grow(["огонь", "лёд"], graph=g)
        self.assertIsNone(out["phrase"])
        self.assertEqual(out["blocked"]["field"], "ЗАМОРАЖИВАЕТ")

    def test_two_pairs_joined(self):
        g = _graph()
        g.put_edge("огонь", "НАГРЕВАЕТ", "вода", 1, w=0.8)
        g.put_edge("вода", "ИСПАРЯЕТСЯ_В", "пар", 1, w=0.7)
        out = grow(["огонь", "вода", "пар"], graph=g)
        self.assertEqual(out["phrase"], "огонь греет воду и вода испаряется в пар.")

    def test_too_few_seeds(self):
        out = grow(["огонь"])
        self.assertIsNone(out["phrase"])


class TestSynthesize(unittest.TestCase):
    def test_magn_applied_when_intensity_high(self):
        g = _graph()
        g.put_edge("нагрев", "ВЕДЁТ_К", "кипение", 1, w=0.6)  # ребро концептов
        out = synthesize(["нагрев", "кипение"], graph=g, intensity=0.92)
        self.assertEqual(out["lf_applied"][0]["word"], "перегрев")
        # рёбра по концептам, речь — Magn-формы
        self.assertEqual(out["phrase"], "перегрев ведёт к бурлению.")

    def test_magn_skipped_when_low_intensity(self):
        g = _demo_graph()
        out = synthesize(["огонь", "вода"], graph=g, intensity=0.3)
        self.assertFalse(out["lf_applied"][0]["applied"])
        self.assertIn("огонь греет воду", out["phrase"])


class TestEndpoint(unittest.TestCase):
    def test_synth_and_status(self):
        from flask import Flask
        import matryoshka4.organism.style_synth as sm
        import matryoshka4.organism.living_graph as lg

        lg._DEFAULT = _demo_graph()
        sm._MORPH = None  # чистый морфолог
        app = Flask(__name__)
        app.register_blueprint(sm.style_bp)
        c = app.test_client()

        r = c.post("/api/nano/style/synth",
                   json={"seeds": ["огонь", "вода"], "urgent": True})
        data = r.get_json()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(data["phrase"], "огонь греет воду!")
        self.assertLess(data["ms"], 500)

        r = c.post("/api/nano/style/lexfunc",
                   json={"word": "дождь", "op": "Magn", "intensity": 0.9})
        self.assertEqual(r.get_json()["word"], "ливень")

        r = c.get("/api/nano/style/status")
        st = r.get_json()
        self.assertIn("Н2", st["concept"])
        self.assertGreaterEqual(st["lf_magn"], 5)


if __name__ == "__main__":
    unittest.main()
