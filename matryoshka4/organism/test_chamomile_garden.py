#!/usr/bin/env python3
"""Тесты ночного сада: свёртка в Мета-Ромашки, кросс-опыление, «садовник»."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism.chamomile import (  # noqa: E402
    Chamomile,
    ChamomileStore,
    Slot,
)
from matryoshka4.organism.nano_model_store import NanoModelStore  # noqa: E402
from matryoshka4.organism.sleep_consolidator import SleepConsolidator  # noqa: E402


def _hdc(seed: int, flip_bits: int = 0) -> bytes:
    b = bytearray(np.random.default_rng(seed).integers(
        0, 256, size=64, dtype=np.uint8).tobytes())
    for i in range(flip_bits):
        b[i % 64] ^= 1 << (i % 8)
    return bytes(b)


def _mgu(terms) -> bytes:
    return json.dumps({"terms": [[c, k] for c, k in terms]}).encode()


def _make_daisy(cid: str, hdc: bytes, mgu_terms=None, tset_mask=None) -> Chamomile:
    core = [
        Slot("hdc", hdc, "real"),
        Slot("cfc", b"\x01" * 8, "format-synth"),
        Slot("tsetlin", tset_mask if tset_mask is not None
             else bytes([1, 0] * 16), "format-synth"),
        Slot("mgu", _mgu(mgu_terms or [[0.5, "base"]]), "format-synth"),
    ]
    petals = [Slot("mgu", _mgu(mgu_terms or [[0.5, "base"]]), "format-synth")]
    petals += [Slot(f"p{i}", f"blob{i}".encode(), "format-synth")
               for i in range(1, 6)]
    return Chamomile(cluster_id=cid, core=core, petals=petals)


class TestFold(unittest.TestCase):
    def setUp(self):
        self.ch = ChamomileStore(db_path=tempfile.mktemp(suffix=".db"))
        self.sc = SleepConsolidator(
            NanoModelStore(db_path=tempfile.mktemp(suffix=".db")),
            chamomile_store=self.ch)

    def test_fold_similar_into_meta(self):
        base = _hdc(1)
        for i in range(12):
            ch = _make_daisy(f"CH-{i}", _hdc(1, flip_bits=i % 4))
            self.ch.put(ch)
        out = self.sc.fold_meta_daisies(min_members=10, max_hamming=48)
        self.assertEqual(out["groups_folded"], 1)
        self.assertEqual(out["members_used"], 10)
        metas = self.ch.list_groups(kind="meta")
        self.assertEqual(len(metas), 1)
        self.assertEqual(len(metas[0]["member_ids"]), 10)
        self.assertEqual(len(metas[0]["core_hdc"]), 64)  # мажоритарное ядро

    def test_fold_skips_dissimilar(self):
        for i in range(12):
            self.ch.put(_make_daisy(f"CH-{i}", _hdc(100 + i)))
        out = self.sc.fold_meta_daisies(min_members=10)
        self.assertEqual(out["groups_folded"], 0)
        self.assertEqual(self.ch.list_groups(kind="meta"), [])

    def test_fold_too_few(self):
        for i in range(5):
            self.ch.put(_make_daisy(f"CH-{i}", _hdc(7)))
        out = self.sc.fold_meta_daisies(min_members=10)
        self.assertEqual(out["groups_folded"], 0)


class TestCrossPollination(unittest.TestCase):
    def setUp(self):
        self.ch = ChamomileStore(db_path=tempfile.mktemp(suffix=".db"))
        self.sc = SleepConsolidator(
            NanoModelStore(db_path=tempfile.mktemp(suffix=".db")),
            chamomile_store=self.ch)

    def test_terms_flow_donor_to_receiver(self):
        hdc = _hdc(5)
        donor = _make_daisy("CH-A", hdc,
                            mgu_terms=[[9.9, "lucky_formula"], [0.3, "base"]])
        recv = _make_daisy("CH-B", hdc, mgu_terms=[[0.5, "base"]])
        self.ch.put(donor)
        self.ch.put(recv)
        self.ch.put_group("META-T", kind="meta", level=2,
                          member_ids=["CH-A", "CH-B"], core_hdc=hdc)
        out = self.sc.cross_pollinate()
        self.assertGreaterEqual(out["pairs"], 1)
        self.assertGreaterEqual(out["terms_exchanged"], 1)
        back = self.ch.get("CH-B")
        ch = Chamomile.unpack("CH-B", back["core_blob"], back["petals_blob"])
        terms = json.loads(ch.core[3].blob.decode())["terms"]
        keys = [k for _, k in terms]
        self.assertIn("lucky_formula", keys)  # получатель обогатился

    def test_tsetlin_clauses_inherited(self):
        hdc = _hdc(6)
        donor = _make_daisy("CH-A", hdc, tset_mask=bytes([1, 1, 1, 1] * 8))
        recv = _make_daisy("CH-B", hdc, tset_mask=bytes([1, 0, 0, 0] * 8))
        self.ch.put(donor)
        self.ch.put(recv)
        self.ch.put_group("META-T", kind="meta", level=2,
                          member_ids=["CH-A", "CH-B"], core_hdc=hdc)
        out = self.sc.cross_pollinate()
        self.assertGreaterEqual(out["clauses_added"], 1)
        back = self.ch.get("CH-B")
        ch = Chamomile.unpack("CH-B", back["core_blob"], back["petals_blob"])
        mask = np.frombuffer(ch.core[2].blob, dtype=np.uint8)
        self.assertTrue((mask == 1).all())  # OR: все клаузы донора унаследованы

    def test_terms_cap_respected(self):
        hdc = _hdc(8)
        full = [[float(i), f"t{i}"] for i in range(16)]
        donor = _make_daisy("CH-A", hdc, mgu_terms=[[9.9, "extra"]] + full[:15])
        recv = _make_daisy("CH-B", hdc, mgu_terms=full)
        self.ch.put(donor)
        self.ch.put(recv)
        self.ch.put_group("META-T", kind="meta", level=2,
                          member_ids=["CH-A", "CH-B"], core_hdc=hdc)
        out = self.sc.cross_pollinate()
        # кап16 уже исчерпан — лишний терм не влез
        self.assertEqual(out["terms_exchanged"], 0)


class TestGardener(unittest.TestCase):
    def setUp(self):
        self.ch = ChamomileStore(db_path=tempfile.mktemp(suffix=".db"))
        self.sc = SleepConsolidator(
            NanoModelStore(db_path=tempfile.mktemp(suffix=".db")),
            chamomile_store=self.ch)

    def test_fitness_formula(self):
        f0 = SleepConsolidator.gardener_fitness({"confidence": 0.5, "usage": 0})
        self.assertAlmostEqual(f0, 0.3)
        f1 = SleepConsolidator.gardener_fitness(
            {"confidence": 1.0, "usage": 50})
        self.assertAlmostEqual(f1, 1.0)
        f2 = SleepConsolidator.gardener_fitness(
            {"confidence": 0.0, "usage": 1000})  # usage насыщается на 50
        self.assertAlmostEqual(f2, 0.4)

    def test_boost_curiosity_without_neighbours(self):
        hdc = _hdc(9)
        self.ch.put(_make_daisy("CH-W", hdc))
        weak = [{"confidence": 0.1, "usage": 0} for _ in range(6)]
        self.ch.put_daisy_stats("CH-W", weak)
        out = self.sc.gardener_pass(min_fitness=0.3)
        self.assertEqual(out["checked"], 1)
        self.assertEqual(out["boosted"], 6)
        self.assertEqual(out["replaced"], 0)
        stats = self.ch.get_daisy_stats("CH-W")
        self.assertTrue(all(s.get("curious") for s in stats))
        self.assertTrue(all(s["usage"] == 1 for s in stats))

    def test_replace_with_better_neighbour(self):
        hdc = _hdc(11)
        recv = _make_daisy("CH-WEAK", hdc,
                           mgu_terms=[[0.1, "weak_term"]])
        donor = _make_daisy("CH-GOOD", hdc,
                            mgu_terms=[[9.9, "good_term"]])
        self.ch.put(recv)
        self.ch.put(donor)
        self.ch.put_group("META-G", kind="meta", level=2,
                          member_ids=["CH-WEAK", "CH-GOOD"], core_hdc=hdc)
        weak = [{"confidence": 0.1, "usage": 0} for _ in range(6)]
        good = [{"confidence": 1.0, "usage": 50} for _ in range(6)]
        self.ch.put_daisy_stats("CH-WEAK", weak)
        self.ch.put_daisy_stats("CH-GOOD", good)
        out = self.sc.gardener_pass(min_fitness=0.3)
        # слабых лепестков6, кап замен — 3
        self.assertEqual(out["replaced"], 3)
        self.assertEqual(out["boosted"], 0)
        # лепесток0 слабого теперь как у донора (good_term)
        back = self.ch.get("CH-WEAK")
        ch = Chamomile.unpack("CH-WEAK", back["core_blob"], back["petals_blob"])
        terms = json.loads(ch.petals[0].blob.decode())["terms"]
        self.assertIn("good_term", [k for _, k in terms])

    def test_no_stats_skipped(self):
        self.ch.put(_make_daisy("CH-NOSTAT", _hdc(12)))
        out = self.sc.gardener_pass()
        self.assertEqual(out["checked"], 0)
        self.assertEqual(out["replaced"], 0)


class TestCycleIntegration(unittest.TestCase):
    def test_cycle_has_garden_phases(self):
        ch = ChamomileStore(db_path=tempfile.mktemp(suffix=".db"))
        sc = SleepConsolidator(
            NanoModelStore(db_path=tempfile.mktemp(suffix=".db")),
            chamomile_store=ch)
        stats = sc.consolidate_cycle(prune=False)
        self.assertEqual(stats["phase"], "done")
        for key in ("fold_groups_folded", "fold2_groups_folded",
                    "pollinate_pairs", "gardener_checked"):
            self.assertIn(key, stats)
            self.assertEqual(stats[key], 0)  # пустой сад — честные нули

    def test_groups_roundtrip(self):
        ch = ChamomileStore(db_path=tempfile.mktemp(suffix=".db"))
        ch.put_group("META-X", kind="meta", level=2,
                     member_ids=["a", "b"], core_hdc=b"\x01" * 64)
        g = ch.get_group("META-X")
        self.assertEqual(g["kind"], "meta")
        self.assertEqual(g["level"], 2)
        self.assertEqual(g["member_ids"], ["a", "b"])
        self.assertIsNone(ch.get_group("META-НЕТ"))


class TestFractal(unittest.TestCase):
    """Фрактальность: Мета-Ромашки сворачиваются в Мета-Мета («Матрёшка»)."""

    def setUp(self):
        self.ch = ChamomileStore(db_path=tempfile.mktemp(suffix=".db"))
        self.sc = SleepConsolidator(
            NanoModelStore(db_path=tempfile.mktemp(suffix=".db")),
            chamomile_store=self.ch)

    def _meta(self, gid: str, hdc: bytes, members):
        self.ch.put_group(gid, kind="meta", level=2,
                          member_ids=members, core_hdc=hdc)

    def test_fold_fractal_merges_similar_metas(self):
        base = _hdc(21)
        for i in range(3):
            self._meta(f"M-{i}", _hdc(21, flip_bits=i * 3), [f"d{i}"])
        self._meta("M-JUNK", _hdc(999), ["dj"])  # чужое ядро — не войдёт
        out = self.sc.fold_fractal(min_members=3)
        self.assertEqual(out["groups_folded"], 1)
        self.assertEqual(out["metas_used"], 3)
        lvl3 = [g for g in self.ch.list_groups(kind="meta")
                if g["level"] == 3]
        self.assertEqual(len(lvl3), 1)
        self.assertEqual(sorted(lvl3[0]["member_ids"]),
                         ["M-0", "M-1", "M-2"])
        self.assertEqual(len(lvl3[0]["core_hdc"]), 64)

    def test_fold_fractal_too_few(self):
        self._meta("M-0", _hdc(21), ["d0"])
        self._meta("M-1", _hdc(21, flip_bits=3), ["d1"])
        out = self.sc.fold_fractal(min_members=3)
        self.assertEqual(out["groups_folded"], 0)

    def test_route_descends_tree(self):
        from matryoshka4.organism.chamomile import route
        base = _hdc(33)
        for i in range(3):
            self.ch.put(_make_daisy(f"CH-F{i}", _hdc(33, flip_bits=i * 4)))
        self._meta("M-0", base, ["CH-F0", "CH-F1", "CH-F2"])
        self.ch.put_group("META2-0", kind="meta", level=3,
                          member_ids=["M-0"], core_hdc=base)
        out = route(base, k=2, store=self.ch)
        self.assertEqual(out["depth"], 2)
        self.assertEqual([p["level"] for p in out["path"]], [3, 2])
        self.assertEqual(out["path"][0]["jaccard"], 1.0)
        # внизу — Ромашки, точное ядро первым
        self.assertEqual(out["candidates"][0]["cluster_id"], "CH-F0")
        self.assertEqual(out["candidates"][0]["jaccard"], 1.0)
        self.assertEqual(len(out["candidates"]), 2)  # k=2

    def test_route_empty_tree(self):
        from matryoshka4.organism.chamomile import route
        out = route(_hdc(1), store=self.ch)
        self.assertEqual(out["path"], [])
        self.assertEqual(out["candidates"], [])
        self.assertEqual(out["depth"], 0)
        self.assertIsNone(out["lateral"])

    def test_fold_orders_center_first(self):
        """4+6: в центре узла — 4 самых стабильных (resonance)."""
        base = _hdc(1)
        for i in range(10):
            ch = _make_daisy(f"CH-{i}", base)
            ch.resonance = float(i)  # стабильность растёт с номером
            self.ch.put(ch)
        self.sc.fold_meta_daisies(min_members=10)
        g = self.ch.list_groups(kind="meta")[0]
        self.assertEqual(len(g["member_ids"]), 10)
        self.assertEqual(g["member_ids"][:4],
                         ["CH-9", "CH-8", "CH-7", "CH-6"])  # центр
        self.assertEqual(g["member_ids"][4], "CH-5")          # лепестки

    def test_route_lateral_step(self):
        """Двойная проводимость: спуск слаб → шаг вбок к лучшему семейству."""
        from matryoshka4.organism.chamomile import route
        q = _hdc(50)
        # два семейства попадают в топ-2 корневого среза (64 бита),
        # но их Ромашки далеки от запроса
        for tag, seed in (("X", 999), ("Y", 888)):
            for i in range(2):
                self.ch.put(_make_daisy(f"CH-{tag}{i}", _hdc(seed + i)))
            self._meta(f"M-{tag}", _hdc(seed), [f"CH-{tag}0", f"CH-{tag}1"])
            # корень X/Y совпадает с q → корневой срез 64 бита = 1.0
            self.ch.put_group(f"META2-{tag}", kind="meta", level=3,
                              member_ids=[f"M-{tag}"], core_hdc=bytes(q))
        # семейство Z — полное ядро = запрос, но корень в первых 8 байтах
        # намеренно далёк → в топ-2 корневого среза не попадает
        for i in range(2):
            self.ch.put(_make_daisy(f"CH-Z{i}", q))
        self._meta("M-Z", q, ["CH-Z0", "CH-Z1"])
        far = bytearray(q)
        for i in range(8):
            far[i] ^= 0xFF
        self.ch.put_group("META2-Z", kind="meta", level=3,
                          member_ids=["M-Z"], core_hdc=bytes(far))
        out = route(q, k=4, store=self.ch)
        # спуск ушёл в X/Y (слабые кандидаты) и шагнул вбок к Z
        self.assertIsNotNone(out["lateral"])
        self.assertEqual(out["lateral"]["to"], "M-Z")
        top = out["candidates"][0]
        self.assertEqual(top["cluster_id"], "CH-Z0")
        self.assertEqual(top["jaccard"], 1.0)
        for c in out["candidates"]:
            self.assertIn(c["role"], ("core", "petal"))


if __name__ == "__main__":
    unittest.main()
