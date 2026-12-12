#!/usr/bin/env python3
"""Тесты чат-контура без больших НС (nano_chat)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism.nano_chat import answer, chat_bp  # noqa: E402


class TestNanoChatRules(unittest.TestCase):
    def test_empty_message_honest(self):
        r = answer("")
        self.assertEqual(r["source"], "rules")
        self.assertIn("Пустой", r["answer"])

    def test_greeting(self):
        r = answer("Привет!")
        self.assertEqual(r["source"], "rules")
        self.assertIn("МАТРЁШКА", r["answer"])

    def test_identity_mentions_no_llm(self):
        r = answer("кто ты?")
        self.assertEqual(r["source"], "rules")
        low = r["answer"].lower()
        self.assertIn("без больших нейросетей", low)
        self.assertIn("cortex", low)

    def test_help_lists_commands(self):
        r = answer("помощь")
        self.assertEqual(r["source"], "rules")
        for word in ("статус", "голос", "настройки"):
            self.assertIn(word, r["answer"].lower())

    def test_voice_rule_explains_two_nodes(self):
        r = answer("как устроена озвучка?")
        self.assertEqual(r["source"], "rules")
        self.assertIn("8700", r["answer"])
        self.assertIn("8702", r["answer"])
        self.assertIn("не дубли", r["answer"])

    def test_status_rule_is_live(self):
        r = answer("статус портов")
        self.assertEqual(r["source"], "rules")
        self.assertIn("узлов отвечают", r["answer"])
        # живая проверка: хотя бы один узел назван с портом
        self.assertIn(":8003", r["answer"])

    def test_modules_rule_lists_endpoints(self):
        r = answer("какие нано-модули есть?")
        self.assertEqual(r["source"], "rules")
        self.assertIn("/api/nano/pipeline", r["answer"])


class TestNanoChatBrainAndFallback(unittest.TestCase):
    def test_fallback_without_brain_is_honest(self):
        r = answer("а вдруг что-то совсем непонятное", use_brain=False)
        self.assertEqual(r["source"], "fallback")
        self.assertIn("не нашёл", r["answer"])
        self.assertIn("помощь", r["answer"])

    def test_unknown_goes_to_brain_or_fallback(self):
        r = answer("какова биогармония поля Вернадского сегодня?")
        self.assertTrue(
            r["source"].startswith(("cortex", "nano_lingua", "fallback")),
            f"неожиданный источник: {r['source']}",
        )
        self.assertTrue(r["answer"])

    def test_response_shape(self):
        r = answer("привет")
        for key in ("question", "answer", "source", "ms", "speak_url"):
            self.assertIn(key, r)
        self.assertGreaterEqual(r["ms"], 0)
        self.assertTrue(r["speak_url"].startswith("/api/voice/synthesize?text="))

    def test_speak_url_encodes_text(self):
        r = answer("статус")
        self.assertIn("%20", r["speak_url"])  # пробелы закодированы


class TestNanoChatEndpoint(unittest.TestCase):
    def setUp(self):
        from flask import Flask

        app = Flask(__name__)
        app.register_blueprint(chat_bp)
        self.client = app.test_client()

    def test_post_endpoint(self):
        res = self.client.post("/api/nano/chat", json={"message": "привет"})
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["source"], "rules")
        self.assertTrue(data["answer"])

    def test_post_without_brain(self):
        res = self.client.post(
            "/api/nano/chat", json={"message": "абракадабра", "brain": False}
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["source"], "fallback")


if __name__ == "__main__":
    unittest.main()
