#!/usr/bin/env python3
"""Тесты этапа Г: чат через Ромашки (консенсус-вето, вопрос при энтропии)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism.chamomile import ChamomileStore  # noqa: E402
from matryoshka4.organism.daisy_chat import (  # noqa: E402
    daisy_answer,
    encode_text,
    field_metrics,
    fold512,
    query_passport,
    stem,
)
from matryoshka4.organism.test_chamomile_garden import _make_daisy  # noqa: E402


def _jac(a: bytes, b: bytes) -> float:
    A = np.unpackbits(np.frombuffer(a, dtype=np.uint8))
    B = np.unpackbits(np.frombuffer(b, dtype=np.uint8))
    inter = np.logical_and(A, B).sum()
    union = np.logical_or(A, B).sum()
    return float(inter) / float(union)


class TestPassport(unittest.TestCase):
    def test_stemmer_joins_word_forms(self):
        self.assertEqual(stem("голосом"), stem("голос"))
        self.assertEqual(stem("свёртке"), stem("свёртка"))
        self.assertEqual(stem("ночью"), stem("ночная"))

    def test_fold512_deterministic_64b(self):
        q1 = query_passport("статус системы")
        q2 = query_passport("статус системы")
        self.assertEqual(q1, q2)
        self.assertEqual(len(q1), 64)

    def test_related_texts_closer_than_foreign(self):
        base = query_passport("статус системы порты живые")
        related = query_passport("какой статус системы")
        foreign = query_passport("голос озвучка синтез речи")
        self.assertGreater(_jac(base, related), _jac(base, foreign))


class TestFieldMetrics(unittest.TestCase):
    def test_single_candidate(self):
        m = field_metrics([{"cluster_id": "a", "jaccard": 0.5}])
        self.assertEqual(m["support"], 0.5)
        self.assertEqual(m["entropy"], 0.0)
        self.assertEqual(m["margin"], 0.5)

    def test_equal_leaders_high_entropy(self):
        m = field_metrics([{"cluster_id": "a", "jaccard": 0.5},
                           {"cluster_id": "b", "jaccard": 0.5}])
        self.assertEqual(m["margin"], 0.0)
        self.assertGreater(m["entropy"], 0.9)

    def test_empty_field(self):
        m = field_metrics([])
        self.assertEqual(m["support"], 0.0)
        self.assertEqual(m["entropy"], 1.0)


class TestDaisyAnswer(unittest.TestCase):
    def setUp(self):
        self.st = ChamomileStore(db_path=tempfile.mktemp(suffix=".db"))
        self.topics = {
            "CH-Q-status": "статус системы порты живые отвечают",
            "CH-Q-voice": "голос озвучка синтез речь толмач",
            "CH-Q-sleep": "сон ночная консолидация свёртка",
        }
        for cid, phrase in self.topics.items():
            self.st.put(_make_daisy(cid, b"\x01" * 64),
                        core_hdc=query_passport(phrase))

    def test_consensus_answers_with_daisy_meta(self):
        r = daisy_answer("какой статус системы", store=self.st)
        self.assertEqual(r["daisy"]["decision"], "consensus")
        self.assertTrue(r["source"].startswith("daisy:"))
        self.assertIn("CH-Q-status", r["daisy"]["matched"])
        self.assertTrue(r["answer"])

    def test_consensus_bumps_usage_and_resonance(self):
        daisy_answer("статус системы порты", store=self.st)
        stats = self.st.get_daisy_stats("CH-Q-status")
        self.assertIsNotNone(stats)
        self.assertEqual(stats[0]["usage"], 1)
        rec = self.st.get("CH-Q-status")
        self.assertAlmostEqual(rec["resonance"], 0.05, places=6)

    def test_veto_asks_question_on_twin_leaders(self):
        # два равных лидера (отрыв < 0.04) — вето вместо догадки
        self.st.put(_make_daisy("CH-Q-раз", b"\x02" * 64),
                    core_hdc=query_passport("мама мыла раму"))
        self.st.put(_make_daisy("CH-Q-два", b"\x03" * 64),
                    core_hdc=query_passport("мама мыла раму"))
        r = daisy_answer("мама мыла раму", store=self.st)
        self.assertEqual(r["source"], "daisy_veto")
        self.assertEqual(r["daisy"]["decision"], "veto")
        self.assertIn("Консенсус-вето", r["answer"])
        self.assertIn("раз", r["answer"])   # слаги-кандидаты в вопросе

    def test_abstain_when_field_silent(self):
        empty = ChamomileStore(db_path=tempfile.mktemp(suffix=".db"))
        r = daisy_answer("абракадабра буримобо", use_brain=False, store=empty)
        self.assertTrue(r["source"].startswith("daisy_abstain:"))
        self.assertEqual(r["daisy"]["decision"], "abstain")
        self.assertIn("молчат", r["answer"])
        self.assertIn("не нашёл", r["answer"])  # честный фолбэк цепочки

    def test_loose_daisy_beats_far_meta(self):
        # одиночная Ромашка вне дерева видна маршруту (плоский добор)
        self.st.put(_make_daisy("CH-FAR", b"\x7f" * 64),
                    core_hdc=bytes([0xAA]) * 64)
        self.st.put_group("META-FAR", kind="meta", level=2,
                          member_ids=["CH-FAR"], core_hdc=bytes([0xAA]) * 64)
        r = daisy_answer("сон ночная свёртка", store=self.st)
        self.assertEqual(r["daisy"]["decision"], "consensus")
        self.assertIn("CH-Q-sleep", r["daisy"]["matched"])

    def test_empty_message_delegates_to_rules(self):
        r = daisy_answer("", store=self.st)
        self.assertEqual(r["source"], "rules")
        self.assertIn("Пустой", r["answer"])


class TestEndpoint(unittest.TestCase):
    def test_post_daisy_endpoint(self):
        from flask import Flask
        from matryoshka4.organism.daisy_chat import daisy_bp
        app = Flask(__name__)
        app.register_blueprint(daisy_bp)
        c = app.test_client()
        res = c.post("/api/nano/chat/daisy",
                     json={"message": "абракадабра", "brain": False})
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("daisy", data)
        self.assertIn(data["daisy"]["decision"],
                      ("consensus", "veto", "abstain"))


if __name__ == "__main__":
    unittest.main()
