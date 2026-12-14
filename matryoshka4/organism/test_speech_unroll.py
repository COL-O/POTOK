#!/usr/bin/env python3
"""Тесты speech_unroll (ОТВЕТ-4, шаг 5): послойная развёртка кристалла
→ живая русская фраза (Z5 → природный мост → LF Мельчука + морфология)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism.book_to_holo import grow_book  # noqa: E402
from matryoshka4.organism.holo_universe import HoloUniverse  # noqa: E402
from matryoshka4.organism.speech_unroll import (  # noqa: E402
    image_levels, pick_bridge, pick_invariant, unroll_speech,
)


def _fresh() -> HoloUniverse:
    tmp = tempfile.mkdtemp(prefix="unroll_")
    return HoloUniverse(str(Path(tmp) / "living.db"))


def _row(parent, node, prop, z=4):
    return {"parent_id": parent, "node_id": node, "prop_name": prop,
            "dx": 0.0, "dy": 0.0, "dz": 0.0, "scale_factor": 1.0,
            "box_extent": 1.0, "level_z": z, "status": 1,
            "source_book": "test", "phase_angle": 0.0}


class TestPickers(unittest.TestCase):
    """Чистые выборщики: приоритет этажей (B4) без базы."""

    def test_invariant_priority_z5(self):
        levels = {5: [("долг", 2)], 4: [("мочь", 9)]}
        w, z, how = pick_invariant(levels)
        self.assertEqual((w, z, how), ("долг", 5, "Z5"))

    def test_invariant_fallback_marker_and_floor(self):
        # нет Z5-этажа → маркер Z5 («свобода» на Z4)
        levels = {4: [("свобода", 1), ("присяжный", 5)]}
        w, z, how = pick_invariant(levels)
        self.assertEqual(w, "свобода")
        self.assertEqual(how, "маркер Z5")
        # нет ни этажа, ни маркеров → высший доступный
        w, z, how = pick_invariant({4: [("присяжный", 1)]})
        self.assertEqual((w, z), ("присяжный", 4))
        self.assertIn("Z5 слоя нет", how)

    def test_invariant_pos_rank_noun_first(self):
        levels = {4: [("думать", 9), ("присяжный", 1)]}
        w, _z, _how = pick_invariant(levels)
        self.assertEqual(w, "присяжный")

    def test_bridge_nature_chain(self):
        # Z1..2 существительное приоритетнее Z3
        levels = {1: [("свет", 1)], 3: [("коза", 9)]}
        w, z, how = pick_bridge(levels)
        self.assertEqual((w, z, how), ("свет", 1, "Z1..2"))
        # нет Z1..2 → Z3 (живая природа)
        w, z, how = pick_bridge({3: [("коза", 1)]})
        self.assertEqual((w, z, how), ("коза", 3, "Z3 (природа)"))
        # только прилагательные → существительное с другого этажа
        w, _z, how = pick_bridge({4: [("присяжный", 1), ("новый", 9)]})
        self.assertEqual(w, "присяжный")
        self.assertEqual(how, "любое существительное")
        # ничего нет → None
        self.assertEqual(pick_bridge({4: [("думать", 1)]})[0], None)

    def test_bridge_excludes_invariant(self):
        w, _z, _h = pick_bridge({5: [("долг", 1)], 4: [("мочь", 1)]},
                                exclude="долг")
        self.assertEqual(w, "мочь")


class TestUnroll(unittest.TestCase):
    def setUp(self):
        self.u = _fresh()
        self.u.ensure_schema()

    def tearDown(self):
        try:
            self.u.client.close()
        except Exception:
            pass

    def test_full_stack_z5_then_nature_bridge(self):
        self.u.put_lattice_batch([
            _row("ROOT", "node_роща", "роща", z=2),
            _row("node_роща", "prop_долг", "долг", z=5),
            _row("node_роща", "prop_корень", "корень", z=2),
        ])
        out = unroll_speech(self.u, "роща")
        self.assertEqual(out["invariant"], "долг")
        self.assertEqual(out["invariant_floor"], 5)
        self.assertEqual(out["bridge"], "корень")
        self.assertEqual(out["phrase"], "Роща — долг через корень.")
        # порядок чтения слоёв как в письме: Z5 → мост → LF
        self.assertIn("Z5", out["steps"][0])
        self.assertIn("Z1..2", out["steps"][1])

    def test_oper1_frame(self):
        self.u.put_lattice_batch([
            _row("ROOT", "node_тест", "тест", z=4),
            _row("node_тест", "prop_помощь", "помощь", z=5),
            _row("node_тест", "prop_община", "община", z=4),
        ])
        out = unroll_speech(self.u, "тест")
        self.assertEqual(out["invariant"], "помощь")
        # «Тест окажет помощь общине.» — Oper1 + дательный моста
        self.assertEqual(out["phrase"], "Тест окажет помощь общине.")
        self.assertIn("Oper1", out["steps"][2])

    def test_magn_gate(self):
        self.u.put_lattice_batch([
            _row("ROOT", "node_ночь", "ночь", z=3),
            _row("node_ночь", "prop_долг", "долг", z=5),
            _row("node_ночь", "prop_тишина", "тишина", z=2),
        ])
        hot = unroll_speech(self.u, "ночь", intensity=0.9)
        self.assertIn("гробов", hot["phrase"], "Magn ≥0.85 не открыт")
        cold = unroll_speech(self.u, "ночь", intensity=0.5)
        self.assertNotIn("гробов", cold["phrase"], "Magn открыт ниже гейта")
        self.assertIn("тишину", cold["phrase"])

    def test_adjective_invariant_agrees(self):
        # существительных нет → инвариант-прилагательное согласуется
        # с подлежащим («мир» → могущественный)
        self.u.put_lattice_batch([
            _row("ROOT", "node_мир", "мир", z=4),
            _row("node_мир", "prop_могущественный", "могущественный", z=4),
            _row("node_мир", "prop_думать", "думать", z=4),
        ])
        out = unroll_speech(self.u, "мир")
        self.assertEqual(out["invariant"], "могущественный")
        self.assertEqual(out["phrase"], "Мир — могущественный.")

    def test_no_bridge_keeps_grammar(self):
        self.u.put_lattice_batch([
            _row("ROOT", "node_англичанин", "англичанин", z=4),
            _row("node_англичанин", "prop_победа", "победа", z=5),
        ])
        out = unroll_speech(self.u, "англичанин")
        self.assertEqual(out["phrase"], "Англичанин — победа.")
        self.assertIsNone(out["bridge"])
        self.assertNotIn("через", out["phrase"])

    def test_unknown_subject_raises(self):
        with self.assertRaises(KeyError):
            unroll_speech(self.u, "нет_такого")

    def test_image_levels_by_floor(self):
        self.u.put_lattice_batch([
            _row("ROOT", "node_роща", "роща", z=2),
            _row("node_роща", "prop_долг", "долг", z=5),
            _row("node_роща", "prop_корень", "корень", z=2),
            _row("node_роща", "prop_свет", "свет", z=1),
        ])
        levels = image_levels(self.u, "node_роща")
        self.assertEqual(set(levels), {5, 2, 1})
        self.assertEqual(levels[5][0][0], "долг")


class TestOnRealPipeline(unittest.TestCase):
    def test_unroll_after_grow_book(self):
        tmp = tempfile.mkdtemp(prefix="unroll_e2e_")
        db = str(Path(tmp) / "living.db")
        u = HoloUniverse(db)
        u.ensure_schema()
        u.seed_core_genome()
        grow_book(db, ["Истинная сила растёт из единства людей."],
                  "book:test")
        u2 = HoloUniverse(db)
        out = unroll_speech(u2, "сила")
        self.assertTrue(out["phrase"].startswith("Сила"))
        self.assertTrue(out["phrase"].endswith("."))
        self.assertTrue(all(ord(c) < 0x400 or c in " —." or c.isalpha()
                            or c in "а-яёА-ЯЁ" for c in out["phrase"]),
                        f"не чистая русская фраза: {out['phrase']}")


if __name__ == "__main__":
    unittest.main()
