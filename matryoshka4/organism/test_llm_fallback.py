# -*- coding: utf-8 -*-
"""Тесты LLM-фолбэка честного нуля (№158: Colab CPU + GGUF).

Тестируем СИСТЕМУ: фолбэк выключен без env, трогает ТОЛЬКО hypothesis,
маркирует status=llm, не ломает контракт, честно переживает сеть вниз.
"""
import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

try:
    from .llm_fallback import (fallback_enabled, llm_hypothesis_fallback,
                               PROMPT_SYSTEM)
except ImportError:  # pragma: no cover
    from llm_fallback import (fallback_enabled, llm_hypothesis_fallback,
                              PROMPT_SYSTEM)


class _MockHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(n) or b"{}")
        assert body.get("messages"), "payload без messages"
        resp = json.dumps({
            "choices": [{"message": {
                "role": "assistant",
                "content": "Не знаю точно — в открытых источниках нет "
                           "подтверждённого ответа."}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(resp)))
        self.end_headers()
        self.wfile.write(resp)

    def log_message(self, *a):  # тихий сервер в тесте
        pass


class TestDisabledByDefault(unittest.TestCase):
    def test_not_enabled_without_env(self):
        with mock.patch.dict(os.environ, {"M4_LLM_HYP_URL": ""}):
            self.assertFalse(fallback_enabled())

    def test_hypothesis_unchanged_without_env(self):
        out = {"status": "hypothesis", "answer": "Честный ответ: нет."}
        with mock.patch.dict(os.environ, {"M4_LLM_HYP_URL": ""}):
            res = llm_hypothesis_fallback("Вопрос", dict(out))
        self.assertEqual(res["status"], "hypothesis")
        self.assertNotIn("llm_fallback", res)

    def test_content_statuses_never_touched(self):
        # условие1: quote/inventory/cortex НЕ подменяются даже с живым env
        server = HTTPServer(("127.0.0.1", 0), _MockHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_address[1]}"
        try:
            for st in ("quote", "inventory", "cortex", "dict", "law"):
                out = {"status": st, "answer": "текст ответа"}
                with mock.patch.dict(os.environ, {"M4_LLM_HYP_URL": url}):
                    res = llm_hypothesis_fallback("Вопрос", out)
                self.assertEqual(res["status"], st, st)
                self.assertNotIn("llm_fallback", res, st)
        finally:
            server.shutdown()
            server.server_close()


class TestLiveEndpoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), _MockHandler)
        threading.Thread(target=cls.server.serve_forever,
                         daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_hypothesis_becomes_llm(self):
        out = {"status": "hypothesis", "answer": "Честный ответ: нет."}
        with mock.patch.dict(os.environ, {"M4_LLM_HYP_URL": self.url,
                                          "M4_LLM_HYP_MODEL": "test-gguf"}):
            res = llm_hypothesis_fallback("Кто написал X?", out)
        self.assertEqual(res["status"], "llm")
        self.assertIn("[LLM test-gguf", res["answer"])
        self.assertIn("не корпус", res["answer"])
        self.assertEqual(res["llm_fallback"]["model"], "test-gguf")
        # условие3: провенанса «из книг» нет
        self.assertNotIn("из книг", res["answer"])

    def test_dead_endpoint_keeps_honest_zero(self):
        out = {"status": "hypothesis", "answer": "Честный ответ: нет."}
        with mock.patch.dict(os.environ,
                             {"M4_LLM_HYP_URL": "http://127.0.0.1:1"}):
            res = llm_hypothesis_fallback("Вопрос", out)
        self.assertEqual(res["status"], "hypothesis")

    def test_prompt_system_declares_honesty(self):
        self.assertIn("не знаешь", PROMPT_SYSTEM)


class TestNatureBridgeHook(unittest.TestCase):
    """Хук в synthesize_answer: без env — поведение не меняется."""

    def test_bridge_hypothesis_without_env(self):
        from .nature_bridge import synthesize_answer
        r = synthesize_answer("Кто написал «Войну и мир»?")
        with mock.patch.dict(os.environ, {"M4_LLM_HYP_URL": ""}):
            r2 = synthesize_answer("Кто написал «Войну и мир»?")
        self.assertEqual(r2["status"], "hypothesis")
        self.assertNotIn("llm_fallback", r2)


if __name__ == "__main__":
    unittest.main()
