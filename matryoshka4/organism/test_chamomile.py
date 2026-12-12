#!/usr/bin/env python3
"""Тесты «Ромашки»: протокол16 Б, упаковка, консенсус, хранение, демо."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism.chamomile import (  # noqa: E402
    CORE_SLOTS,
    FLAG_ABSTAIN,
    FRAME_SIZE,
    PETAL_SLOTS,
    ROLE_CODES,
    Chamomile,
    ChamomileStore,
    PetalFrame,
    aggregate,
    build_demo_chamomile,
    chamomile_bp,
)


class TestPetalFrame(unittest.TestCase):
    def test_exactly_16_bytes(self):
        f = PetalFrame(role=2, confidence=99, flags=1, values=[1] * 12)
        raw = f.pack()
        self.assertEqual(len(raw), FRAME_SIZE)
        self.assertEqual(FRAME_SIZE, 16)

    def test_roundtrip(self):
        f = PetalFrame(role=ROLE_CODES["mgu"], confidence=77,
                       flags=0, values=[-128, 127, 5, -3, 0, 1, 2, 3, 4, 5, 6, 7])
        g = PetalFrame.from_bytes(f.pack())
        self.assertEqual(g.role, f.role)
        self.assertEqual(g.confidence, 77)
        self.assertEqual(g.values, f.values)

    def test_clamps_out_of_range(self):
        f = PetalFrame(confidence=999, values=[500] + [0] * 11)
        g = PetalFrame.from_bytes(f.pack())
        self.assertEqual(g.confidence, 127)
        self.assertEqual(g.values[0], 127)

    def test_wrong_length_rejected(self):
        with self.assertRaises(ValueError):
            PetalFrame.from_bytes(b"short")

    def test_abstain_flag(self):
        f = PetalFrame(flags=FLAG_ABSTAIN, confidence=0)
        self.assertTrue(f.abstains)
        self.assertTrue(PetalFrame.from_bytes(f.pack()).abstains)


class TestContainerAndMask(unittest.TestCase):
    def test_pack_unpack_roundtrip(self):
        from matryoshka4.organism.chamomile import Slot
        core = [Slot("hdc", b"\x01" * 64), Slot("cfc", b"\x02" * 100),
                Slot("tsetlin", b"\x03" * 8), Slot("mgu", b"{}")]
        petals = [Slot("a", b"p1"), Slot("b", b"p2"), Slot("c", b""),
                  Slot("d", b"p4"), Slot("e", b"p5"), Slot("f", b"p6")]
        ch = Chamomile(cluster_id="CH-test", core=core, petals=petals)
        packed = ch.pack()
        back = Chamomile.unpack("CH-test", packed["core_blob"],
                                packed["petals_blob"])
        self.assertEqual([s.blob for s in back.core],
                         [s.blob for s in ch.core])
        self.assertEqual([s.blob for s in back.petals],
                         [s.blob for s in ch.petals])

    def test_petal_mask_bits(self):
        from matryoshka4.organism.chamomile import Slot
        core = [Slot("x", b"c")] * CORE_SLOTS
        petals = [Slot("x", b"1"), Slot("x", b"2"), Slot("x", b""),
                  Slot("x", b"4"), Slot("x", b""), Slot("x", b"6")]
        ch = Chamomile(cluster_id="CH-m", core=core, petals=petals)
        # биты0,1,3,5 → 0b101011 = 43
        self.assertEqual(ch.petal_mask, 0b101011)

    def test_wrong_slot_count_rejected(self):
        from matryoshka4.organism.chamomile import Slot
        with self.assertRaises(ValueError):
            Chamomile(cluster_id="x", core=[Slot("a", b"")],
                      petals=[Slot("a", b"")] * PETAL_SLOTS)

    def test_honest_stride_verdict(self):
        from matryoshka4.organism.chamomile import Slot
        big = [Slot("x", b"z" * 500)] * CORE_SLOTS
        petals = [Slot("x", b"z" * 300)] * PETAL_SLOTS
        ch = Chamomile(cluster_id="CH-big", core=big, petals=petals)
        packed4k = ch.pack(stride=4096)
        packed1k = ch.pack(stride=1024)
        self.assertFalse(packed1k["fits_stride"])   # жёсткий контроль бюджета
        self.assertGreater(packed1k["over_bytes"], 0)
        self.assertTrue(packed4k["fits_stride"])


class TestAggregate(unittest.TestCase):
    def test_agreement_of_two_confident(self):
        f1 = PetalFrame(role=1, confidence=90, values=[10] * 12)
        f2 = PetalFrame(role=2, confidence=70, values=[8] * 12)
        out = aggregate([f1, f2])
        self.assertEqual(out["n_active"], 2)
        self.assertGreater(out["agreement"], 0.9)
        self.assertTrue(all(v > 0 for v in out["verdict"]))

    def test_conflict_lowers_agreement(self):
        f1 = PetalFrame(role=1, confidence=90, values=[10] * 12)
        f2 = PetalFrame(role=2, confidence=90, values=[-10] * 12)
        out = aggregate([f1, f2])
        self.assertLess(out["agreement"], 0.6)

    def test_abstain_ignored(self):
        f1 = PetalFrame(role=1, confidence=90, values=[5] * 12)
        f2 = PetalFrame(role=2, confidence=0, flags=FLAG_ABSTAIN)
        out = aggregate([f1, f2])
        self.assertEqual(out["n_active"], 1)
        self.assertEqual(out["n_abstain"], 1)

    def test_all_abstain(self):
        out = aggregate([PetalFrame(flags=FLAG_ABSTAIN, confidence=0)])
        self.assertEqual(out["n_active"], 0)
        self.assertEqual(out["entropy"], 1.0)


class TestDemoAndStore(unittest.TestCase):
    def test_demo_daisy_fits_page(self):
        ch, rep = build_demo_chamomile()
        self.assertEqual(len(ch.core), CORE_SLOTS)
        self.assertEqual(len(ch.petals), PETAL_SLOTS)
        packed = rep["packed"]
        self.assertLessEqual(packed["total_bytes"], 4096)
        self.assertTrue(packed["fits_stride"])
        # настоящие веса CfC реально упакованы
        self.assertGreater(rep["cfc_real_params"], 0)
        self.assertEqual(ch.petal_mask, 0b111111)

    def test_store_roundtrip(self):
        ch, _ = build_demo_chamomile()
        store = ChamomileStore(db_path=tempfile.mktemp(suffix=".db"))
        store.put(ch, core_hdc=b"\xaa" * 64)
        back = store.get(ch.cluster_id)
        self.assertIsNotNone(back)
        self.assertEqual(back["petal_mask"], ch.petal_mask)
        self.assertEqual(back["core_hdc"], b"\xaa" * 64)
        self.assertEqual(store.count(), 1)
        # ключевой seek, а не скан: несуществующий — None
        self.assertIsNone(store.get("CH-НЕТ"))

    def test_endpoint_demo(self):
        from flask import Flask
        import matryoshka4.organism.chamomile as mod

        old = mod._store_ch
        mod._store_ch = ChamomileStore(db_path=tempfile.mktemp(suffix=".db"))
        try:
            app = Flask(__name__)
            app.register_blueprint(chamomile_bp)
            c = app.test_client()
            res = c.get("/api/nano/chamomile/demo")
            self.assertEqual(res.status_code, 200)
            data = res.get_json()
            self.assertEqual(data["frame_size"], 16)
            self.assertEqual(len(data["frame_hex"]), 32)
            self.assertTrue(data["packed"]["fits_stride"])
            self.assertIn("consensus_demo", data)
        finally:
            mod._store_ch = old


if __name__ == "__main__":
    unittest.main()
