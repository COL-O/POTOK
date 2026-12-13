#!/usr/bin/env python3
"""Тесты модуля очереди 13: WiSARD/BTHOWeN «оперативка» (1 такт на слово)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism.wisard_registry import (  # noqa: E402
    N_BITS,
    RAMS,
    WisardRegistry,
    addresses,
    admit_dialog,
    get_wisard,
    reset_wisard,
    wisard_bp,
    word_stems,
)
from matryoshka4.organism.daisy_chat import encode_text, fold512  # noqa: E402


class TestAddresses(unittest.TestCase):
    def test_shape_and_range(self):
        fold = fold512(encode_text("огонь"))
        addr = addresses(fold)
        self.assertEqual(addr.shape, (RAMS,))
        self.assertTrue((addr < 256).all())
        self.assertEqual(len(fold) * 8, N_BITS)

    def test_deterministic_and_word_specific(self):
        a1 = addresses(fold512(encode_text("огонь")))
        a2 = addresses(fold512(encode_text("огонь")))
        a3 = addresses(fold512(encode_text("вода")))
        self.assertEqual(list(a1), list(a2))
        self.assertNotEqual(list(a1), list(a3))


class TestWordStems(unittest.TestCase):
    def test_filters(self):
        self.assertEqual(word_stems("Огонь, жар!"), ["ого", "жар"])
        self.assertEqual(word_stems("123 45"), [])          # без букв
        self.assertEqual(word_stems(""), [])
        # цифры внутри токена не спасают: «2026» — не слово
        self.assertNotIn("2026", word_stems("год 2026"))
        # повторы схлопываются
        self.assertEqual(word_stems("жар жар жар"), ["жар"])


class TestAdmit(unittest.TestCase):
    def setUp(self):
        reset_wisard()

    def test_new_word_one_tick(self):
        r = get_wisard().admit_text("огонь")
        self.assertEqual(r["admitted"], ["ого"])     # стем конвейера
        self.assertEqual(r["known"], 0)
        self.assertEqual(r["ticks"], 1)              # ровно один такт
        self.assertEqual(get_wisard().response(
            fold512(encode_text("огонь"))), 1.0)     # mean по RAM

    def test_repeat_not_new_but_reinforced(self):
        get_wisard().admit_text("огонь")
        r = get_wisard().admit_text("огонь")
        self.assertEqual(r["admitted"], [])
        self.assertEqual(r["known"], 1)
        self.assertEqual(r["ticks"], 1)              # такт не растёт
        self.assertEqual(get_wisard().response(
            fold512(encode_text("огонь"))), 2.0)     # укрепление

    def test_two_new_words_two_ticks(self):
        r = get_wisard().admit_text("огонь жар")
        self.assertEqual(sorted(r["admitted"]), ["жар", "ого"])
        self.assertEqual(r["ticks"], 2)              # по одному такту на слово

    def test_recognize_familiar_vs_novel(self):
        get_wisard().admit_text("огонь")
        r = get_wisard().recognize_text("огонь луна")
        self.assertEqual(r["familiar"], ["ого"])
        self.assertEqual(r["novel"], ["лун"])
        # случайная коллизия адреса допустима (<1.0 = не записано)
        self.assertLess(r["responses"]["лун"], 1.0)

    def test_status(self):
        get_wisard().admit_text("огонь жар")
        st = get_wisard().status()
        self.assertEqual(st["stems"], 2)
        self.assertEqual(st["ticks"], 2)
        self.assertEqual(st["rams"], RAMS)
        self.assertEqual(st["n_bits"], N_BITS)
        self.assertIn("оперативка", st["concept"])


class TestDaisyBridge(unittest.TestCase):
    def test_reply_feeds_registry(self):
        from matryoshka4.organism.daisy_chat import daisy_answer
        reset_wisard()
        r = daisy_answer("привет", use_brain=False)
        w = r["daisy"].get("wisard")
        self.assertIsNotNone(w)
        self.assertIn("привет", w["admitted"])
        self.assertEqual(w["ticks"], 1)
        # вторая реплика со словом уже не пишется
        r2 = daisy_answer("привет", use_brain=False)
        self.assertEqual(r2["daisy"]["wisard"]["admitted"], [])
        self.assertEqual(r2["daisy"]["wisard"]["known"], 1)


class TestEndpoints(unittest.TestCase):
    def setUp(self):
        from flask import Flask
        reset_wisard()
        app = Flask(__name__)
        app.register_blueprint(wisard_bp)
        self.c = app.test_client()

    def test_admit_recognize_status(self):
        res = self.c.post("/api/nano/wisard/admit",
                          json={"text": "огонь жар"})
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(sorted(data["admitted"]), ["жар", "ого"])

        res = self.c.post("/api/nano/wisard/recognize",
                          json={"text": "огонь дождь"})
        data = res.get_json()
        self.assertEqual(data["familiar"], ["ого"])
        self.assertEqual(data["novel"], ["дожд"])

        res = self.c.get("/api/nano/wisard/status")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["stems"], 2)

    def test_reset_between(self):
        reset_wisard()
        self.assertEqual(get_wisard().status()["stems"], 0)


if __name__ == "__main__":
    unittest.main()
