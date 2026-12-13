#!/usr/bin/env python3
"""Тесты этапа Н4: «Чувства» (доминанта, LNN-пульс, осциллятор, ESN)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

# bare-стиль — тот же модуль, что использует daisy в рантайме
import organism.sense_layer as sl  # noqa: E402
from organism.sense_layer import (  # noqa: E402
    INTENT_TEMPLATES,
    DominanceAnchor,
    EsIntent,
    LnnPulse,
    feed_dialog,
    reset_senses,
    resonance_judge,
)
from organism.daisy_chat import fold512, encode_text  # noqa: E402


class TestDominance(unittest.TestCase):
    def setUp(self):
        reset_senses()

    def tearDown(self):
        reset_senses()

    def test_repeated_theme_dominates(self):
        a = DominanceAnchor()
        a.push("ключ и ремонт ванны")
        a.push("ремонт кухни затянулся")
        a.push("погода сегодня ясная")
        self.assertEqual(a.dominant()[0], "ремонт")

    def test_buffer_capped(self):
        a = DominanceAnchor(cap=5)
        for i in range(8):
            a.push(f"реплика номер {i}")
        self.assertEqual(len(a.messages), 5)

    def test_empty_anchor(self):
        a = DominanceAnchor()
        self.assertEqual(a.dominant(), [])
        self.assertIsNone(a.context_hdc())


class TestLnnPulse(unittest.TestCase):
    def test_rapid_short_message_raises_urgency(self):
        p = LnnPulse()
        r = p.feed("ок", dt=2.0)
        self.assertGreater(r["state"], 0.6)
        self.assertTrue(r["urgent"])
        self.assertEqual(r["mode"], "срочный → кратко")

    def test_slow_long_message_lowers_urgency(self):
        p = LnnPulse()
        p.feed("ок", dt=2.0)
        long_text = "это очень длинное сообщение " * 15
        r = p.feed(long_text, dt=120.0)
        self.assertLess(r["state"], 0.5)
        self.assertLessEqual(r["state"], 0.6)

    def test_tau_shrinks_when_excited(self):
        p = LnnPulse()
        excited = p.feed("ок", dt=1.0)          # возбуждение → τ мала
        calm = LnnPulse()
        calm.state = 0.1
        calm_r = calm.feed("очень длинное сообщение " * 20, dt=200.0)
        self.assertLess(excited["tau"], calm_r["tau"])

    def test_deterministic_state(self):
        a = LnnPulse().feed("привет", dt=5.0)
        b = LnnPulse().feed("привет", dt=5.0)
        self.assertEqual(a["state"], b["state"])


class TestOscillatorJudge(unittest.TestCase):
    def test_context_closer_candidate_wins(self):
        ctx = fold512(encode_text("ремонт ключ вода ванная"))
        a = fold512(encode_text("ремонт ключ ванны"))
        b = fold512(encode_text("космос ракета орбита"))
        out = resonance_judge(a, b, ctx)
        self.assertEqual(out["winner"], "a")
        self.assertGreater(out["sync_a"], out["sync_b"])

    def test_deterministic(self):
        ctx = fold512(encode_text("тема диалога"))
        a = fold512(encode_text("первый кандидат"))
        b = fold512(encode_text("второй кандидат"))
        self.assertEqual(resonance_judge(a, b, ctx),
                         resonance_judge(a, b, ctx))


class TestEsIntent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clf = EsIntent()

    def test_train_templates_fit(self):
        for cls_name, phrases in INTENT_TEMPLATES.items():
            for p in phrases:
                self.assertEqual(self.clf.predict(p)["intent"], cls_name,
                                 msg=p)

    def test_generalizes_to_new_phrases(self):
        held = [("статус системы сейчас", "status"),
                ("нужна твоя помощь", "help"),
                ("помоги мне пожалуйста", "help"),
                ("я устал, сплю", "sleep"),
                ("запомни пожалуйста", "memorize"),
                ("привет чем занят", "other")]
        for text, want in held:
            r = self.clf.predict(text)
            self.assertEqual(r["intent"], want, msg=f"{text} → {r}")
            self.assertGreater(r["confidence"], 0.2)

    def test_deterministic_weights(self):
        a = EsIntent().predict("помоги разобраться")
        b = EsIntent().predict("помоги разобраться")
        self.assertEqual(a, b)


class TestFeedDialog(unittest.TestCase):
    def setUp(self):
        reset_senses()

    def tearDown(self):
        reset_senses()

    def test_feed_pushes_anchor_and_pulse(self):
        r = feed_dialog("ремонт снова напоминает о себе")
        self.assertIn("state", r)
        self.assertIn("ремонт", sl.ANCHOR.dominant())


class TestEndpoint(unittest.TestCase):
    def setUp(self):
        reset_senses()

    def tearDown(self):
        reset_senses()

    def test_all_endpoints(self):
        from flask import Flask
        app = Flask(__name__)
        app.register_blueprint(sl.senses_bp)
        c = app.test_client()

        r = c.post("/api/nano/senses/pulse",
                   json={"text": "ремонт кухни срочно"})
        d = r.get_json()
        self.assertEqual(r.status_code, 200)
        self.assertIn("ремонт", d["dominant"])
        self.assertGreater(d["pulse"]["state"], 0.5)

        r = c.post("/api/nano/senses/resonance",
                   json={"a": "ремонт ключ", "b": "космос ракета"})
        d = r.get_json()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(d["winner"], "a")

        r = c.post("/api/nano/senses/intent", json={"text": "запомни правило"})
        d = r.get_json()
        self.assertEqual(d["intent"], "memorize")
        self.assertLess(d["ms"], 500)

        r = c.get("/api/nano/senses/status")
        st = r.get_json()
        self.assertIn("Н4", st["concept"])
        self.assertEqual(st["anchor_len"], 1)

        # пустой якорь → резонанс невозможен (400)
        reset_senses()
        r = c.post("/api/nano/senses/resonance",
                   json={"a": "x", "b": "y"})
        self.assertEqual(r.status_code, 400)


class TestDaisyBridge(unittest.TestCase):
    def setUp(self):
        reset_senses()

    def tearDown(self):
        reset_senses()

    def test_every_reply_feeds_pulse_and_anchor(self):
        from matryoshka4.organism.chamomile import ChamomileStore
        from matryoshka4.organism.daisy_chat import daisy_answer

        empty = ChamomileStore(db_path=tempfile.mktemp(suffix=".db"))
        r = daisy_answer("абракадабра буримобо", use_brain=False, store=empty)
        self.assertIn("pulse", r["daisy"])
        self.assertIn("state", r["daisy"]["pulse"])
        self.assertTrue(sl.ANCHOR.messages)  # якорь подпитан репликой

    def test_veto_carries_resonance_hint(self):
        from matryoshka4.organism.chamomile import ChamomileStore
        from matryoshka4.organism.daisy_chat import daisy_answer, query_passport
        from matryoshka4.organism.test_chamomile_garden import _make_daisy

        st = ChamomileStore(db_path=tempfile.mktemp(suffix=".db"))
        st.put(_make_daisy("CH-Q-раз", b"\x02" * 64),
               core_hdc=query_passport("мама мыла раму"))
        st.put(_make_daisy("CH-Q-два", b"\x03" * 64),
               core_hdc=query_passport("мама мыла раму"))
        # якорь темы подпитан — у судьи есть контекст
        sl.ANCHOR.push("мама мыла раму в ванной")
        sl.ANCHOR.push("рама и мама снова")
        r = daisy_answer("мама мыла раму", store=st)
        self.assertEqual(r["source"], "daisy_veto")            # контракт цел
        self.assertIn("Уточните", r["answer"])
        # совет судьи — только в метаданных
        self.assertIn("resonance", r["daisy"])
        self.assertIn(r["daisy"]["resonance"]["hint_slug"], ("раз", "два"))


if __name__ == "__main__":
    unittest.main()
