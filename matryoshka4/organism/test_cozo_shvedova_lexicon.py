#!/usr/bin/env python3
"""
test_cozo_shvedova_lexicon.py — Тесты Общей Семантической Базы CozoDB (Шведова & Жинкин).
"""

import unittest
from matryoshka4.organism.cozo_shvedova_lexicon import cozo_shvedova_lexicon

class TestCozoShvedovaLexicon(unittest.TestCase):
    def test_volumes_count(self):
        vols = cozo_shvedova_lexicon.get_volumes()
        self.assertEqual(len(vols), 4)
        vol_ids = [v["vol_id"] for v in vols]
        self.assertIn(1, vol_ids)
        self.assertIn(4, vol_ids)

    def test_classes_count(self):
        classes = cozo_shvedova_lexicon.get_classes()
        self.assertGreaterEqual(len(classes), 10)
        c_ids = [c["class_id"] for c in classes]
        self.assertIn("CLASS-ACTION-PHYSICAL", c_ids)
        self.assertIn("CLASS-HUMAN-ROLES", c_ids)

    def test_lexicon_lookup(self):
        w = cozo_shvedova_lexicon.get_word_by_ru("Перепрыгнуть")
        self.assertIsNotNone(w)
        self.assertEqual(w["word_ru"], "Перепрыгнуть")
        self.assertIn("барьер", w["layer4_context_name"])

        w2 = cozo_shvedova_lexicon.get_word_by_ru("Сварить несущий шов")
        self.assertIsNotNone(w2)
        self.assertIn("KUKA", w2["layer2_name"])

    def test_svg_generation_from_cozo(self):
        svg = cozo_shvedova_lexicon.generate_svg_from_cozo("Опрессовать 180 бар")
        self.assertIn("<svg", svg)
        self.assertIn("COZODB DATALOG", svg)
        self.assertIn("180", svg)

    def test_datalog_query(self):
        res = cozo_shvedova_lexicon.execute_custom_datalog("?[count(word_id)] := *upk_lexicon{word_id}")
        self.assertEqual(res["status"], "SUCCESS")
        self.assertGreater(res["rows"][0][0], 10)

if __name__ == "__main__":
    unittest.main()
