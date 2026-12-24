# -*- coding: utf-8 -*-
"""Тесты tier1-верификатора цитат — адаптация citesure (№155).

Тестируем СИСТЕМУ честности: подтверждение/отрицание ответа источником,
их пороги banding (0.6/0.3), маркер в ответе, интеграцию в nature_bridge.
"""
import unittest

try:
    from .quote_verifier import (CITESURE_CALIBRATED, HIGH_OVERLAP_THRESHOLD,
                                 LOW_OVERLAP_THRESHOLD, marker_for,
                                 status_for, verify_against_chunks,
                                 weighted_coverage, _content_lemmas)
except ImportError:  # pragma: no cover
    from quote_verifier import (CITESURE_CALIBRATED, HIGH_OVERLAP_THRESHOLD,
                                LOW_OVERLAP_THRESHOLD, marker_for,
                                status_for, verify_against_chunks,
                                weighted_coverage, _content_lemmas)


class TestVerifyAgainstChunks(unittest.TestCase):
    def test_calibrated_thresholds_from_citesure(self):
        self.assertEqual(HIGH_OVERLAP_THRESHOLD, 0.6)
        self.assertEqual(LOW_OVERLAP_THRESHOLD, 0.3)
        self.assertTrue(CITESURE_CALIBRATED)  # citesure 0.2.3 в среде

    def test_supported_when_source_contains_claim(self):
        v = verify_against_chunks(
            "Лев Толстой написал Войну и мир",
            ["Война и мир — роман-эпопея Льва Николаевича Толстого."])
        self.assertEqual(v["status"], "supported")
        self.assertGreaterEqual(v["score"], 0.6)

    def test_unsupported_when_mismatch(self):
        v = verify_against_chunks("Кот марксит луну",
                                  ["Война и мир — роман Толстого."])
        self.assertEqual(v["status"], "unsupported")
        self.assertEqual(marker_for(v),
                         "⚠ не подтверждено источником "
                         "(tier1 overlap=0.00, порог 0.60)")

    def test_ambiguous_middle_band(self):
        # частичное покрытие → между 0.3 и 0.6
        v = verify_against_chunks(
            "война мир роман толстой год",
            ["роман толстой совсем другая тема про садоводство и огород"])
        self.assertIn(v["status"], ("ambiguous", "unsupported"))

    def test_empty_claim_honest_zero(self):
        v = verify_against_chunks("", ["текст"])
        self.assertEqual(v["score"], 0.0)
        self.assertEqual(v["status"], "unsupported")

    def test_empty_passages(self):
        v = verify_against_chunks("война мир", [])
        self.assertEqual(v["status"], "unsupported")

    def test_marker_empty_when_supported(self):
        v = verify_against_chunks(
            "Лев Толстой написал Войну и мир",
            ["Война и мир — роман Льва Николаевича Толстого."])
        self.assertEqual(marker_for(v), "")

    def test_status_for_thresholds(self):
        self.assertEqual(status_for(0.61), "supported")
        self.assertEqual(status_for(0.30), "ambiguous")
        self.assertEqual(status_for(0.29), "unsupported")

    def test_weighted_coverage_entities_count_double(self):
        claim = ["война", "мир", "толстой"]
        passage = ["война", "мир", "роман"]
        base = weighted_coverage(claim, passage)
        boosted = weighted_coverage(claim, passage, entity_lems={"толстой"})
        # толстой не в passage — его двойной вес НЕ даёт очков
        self.assertLess(boosted, base + 0.001)
        self.assertAlmostEqual(base, 2 / 3, places=5)


class TestNatureBridgeIntegration(unittest.TestCase):
    """Интеграция: tier1/оператор/согласие в ответе (C3/C5)."""

    def test_relation_operator_hdc(self):
        from .nature_bridge import synthesize_answer
        r = synthesize_answer("Как связаны словари и корпус?")
        self.assertEqual(r.get("knowledge_type"), "relation")
        op = r.get("operator")
        self.assertIsNotNone(op)
        self.assertEqual(op["name"], "hdc")
        self.assertTrue(op["called"])

    def test_time_operator_marks_stage(self):
        from .nature_bridge import synthesize_answer
        r = synthesize_answer("Что было раньше: X или Y?")
        op = r.get("operator")
        self.assertIsNotNone(op)
        self.assertEqual(op["name"], "cfc")
        self.assertFalse(op["called"])  # честно: ансамбль — этап

    def test_agreement_present_with_context(self):
        from .nature_bridge import synthesize_answer
        r = synthesize_answer(
            "Как связаны словари и корпус?",
            context="Словари Colab служат для лемматизации корпуса книг.")
        self.assertIn("agreement", r)

    def test_quote_tier1_own_chunk_not_from_history(self):
        # quote несёт собственный chunk — supported, без проверки
        # против истории чата (ctx = реплики, не корпус: маркер врал)
        from .nature_bridge import synthesize_answer
        r = synthesize_answer("Почему Ганди поехал в Африку вместо Индии?",
                              context="рандомные реплики чата")
        v = r.get("provenance_tier1")
        self.assertIsNotNone(v)
        self.assertEqual(v["source"], "quote-own-chunk")
        self.assertEqual(v["status"], "supported")
        self.assertNotIn("не подтверждено источником", r["answer"])

    def test_contract_still_intact(self):
        from .nature_bridge import synthesize_answer
        r = synthesize_answer("Что такое GoKAN ковёр?")
        self.assertIn("contract", r)
        self.assertIn("knowledge_type", r)


if __name__ == "__main__":
    unittest.main()
