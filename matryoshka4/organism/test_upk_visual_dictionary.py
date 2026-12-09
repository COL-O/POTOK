#!/usr/bin/env python3
"""
test_upk_visual_dictionary.py — Тесты Универсального Предметного Кода Жинкина и Классов Шведовой.
"""

import unittest
from matryoshka4.organism.upk_visual_dictionary import upk_visual_engine, SHVEDOVA_CLASSES

class TestUPKVisualDictionary(unittest.TestCase):
    def test_shvedova_classes(self):
        classes = upk_visual_engine.get_shvedova_classes()
        self.assertEqual(len(classes), 4)
        self.assertIn("ACTION", classes)
        self.assertIn("OBJECT", classes)
        self.assertIn("HUMAN", classes)
        self.assertIn("STATE", classes)
        self.assertEqual(classes["ACTION"]["shape"], "shield")

    def test_glyphs_registry(self):
        glyphs = upk_visual_engine.get_all_glyphs()
        self.assertGreaterEqual(len(glyphs), 10)
        
        # Проверка "Прыгать"
        jump = upk_visual_engine.get_glyph_by_id("UPK-001")
        self.assertIsNotNone(jump)
        self.assertEqual(jump["word_ru"], "Прыгать")
        self.assertEqual(jump["aspect"], "imperfective")
        self.assertIn("layer1_backdrop", jump["zhinkin_code"])
        self.assertIn("layer3_vector", jump["zhinkin_code"])

        # Проверка "Перепрыгнуть"
        over_jump = upk_visual_engine.get_glyph_by_id("UPK-002")
        self.assertIsNotNone(over_jump)
        self.assertEqual(over_jump["aspect"], "perfective")
        self.assertIn("барьер", over_jump["zhinkin_code"]["layer4_context"]["name"])

    def test_upk_4layer_badge_svg(self):
        svg = upk_visual_engine.generate_upk_4layer_badge_svg("UPK-003")
        self.assertIn("<svg", svg)
        self.assertIn("СЛОЙ 2 (ЯДРО)", svg)
        self.assertIn("СЛОЙ 3 (ВЕКТОР)", svg)
        self.assertIn("СЛОЙ 4 (СРЕДА)", svg)
        self.assertIn("УПК ЖИНКИНА", svg)

    def test_dynamic_synthesis(self):
        res = upk_visual_engine.synthesize_upk_glyph(
            word_ru="Ковать раму",
            shvedova_class="ACTION",
            core_name="Кузнец с молотом",
            core_symbol="🔨",
            vector_desc="Ударная ковка стали",
            vector_symbol="⚡ ➔",
            context_name="Наковальня цеха",
            context_symbol="🔩",
            description="Горячая деформация профиля рамы"
        )
        self.assertEqual(res["status"], "SYNTHESIZED")
        g = res["glyph"]
        self.assertEqual(g["word_ru"], "Ковать раму")
        self.assertEqual(g["zhinkin_code"]["layer2_core"]["symbol"], "🔨")

if __name__ == "__main__":
    unittest.main()
