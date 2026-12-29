# -*- coding: utf-8 -*-
"""Focused checks for source-gated project answers and quote intent."""
from __future__ import annotations

import unittest

from organism.nature_bridge import synthesize_answer
from organism.tech_domain import project_module_answer


class TestProjectAnswerRoutes(unittest.TestCase):
    def test_silero_uses_executable_voice_api(self):
        out = project_module_answer("Как устроен голосовой двойник Silero?")
        self.assertIsNotNone(out)
        self.assertEqual(out["project_module"], "voice_backend")
        self.assertIn("synthesize_wav", out["source"])
        self.assertTrue(out["evidence"])

    def test_kuramoto_uses_executable_coherence_api(self):
        out = project_module_answer(
            "Зачем нужен регистр когерентности курамото?")
        self.assertIsNotNone(out)
        self.assertEqual(out["project_module"], "pulsation")
        self.assertIn("kuramoto", out["source"])
        self.assertIn("когерентность", out["required_terms"])

    def test_gandhi_quote_keeps_the_answer_name(self):
        out = synthesize_answer(
            "Кто первый обратил внимание на Ганди и почему это важно?")
        self.assertNotEqual(out.get("status"), "hypothesis")
        self.assertIn("Толстой", str(out.get("answer") or ""))

    def test_black_hole_does_not_open_project_route(self):
        self.assertIsNone(project_module_answer("Что такое чёрная дыра?"))
        out = synthesize_answer("Что такое чёрная дыра?")
        self.assertEqual(out.get("status"), "hypothesis")
        self.assertIn("НЕ определение термина", str(out.get("answer") or ""))

    def test_curated_general_terms_are_exact_and_source_backed(self):
        cases = (
            ("Как устроена ДНК?", "днк", "ncbi.nlm.nih.gov"),
            ("Как работает интернет?", "интернет", "cloudflare.com"),
        )
        for question, lemma, host in cases:
            with self.subTest(question=question):
                self.assertIsNone(project_module_answer(question))
                out = synthesize_answer(question)
                self.assertEqual(out.get("status"), "dict")
                self.assertEqual((out.get("dict") or {}).get("lemma"), lemma)
                self.assertTrue((out.get("dict_fidelity") or {}).get("exact"))
                self.assertIn(host, str(out.get("answer") or ""))
                self.assertNotIn("holo_universe", str(out.get("answer") or ""))
                self.assertNotIn("action_cortex", str(out.get("answer") or ""))


if __name__ == "__main__":
    unittest.main()
