"""
Юнит-тесты для метода схемного диалога Д-РА-КОН с использованием значков УПК
(matryoshka4/organism/drakon_schema_dialogue.py).
"""

import unittest
from typing import Dict, Any

try:
    from organism.drakon_schema_dialogue import drakon_schema_dialogue
except ModuleNotFoundError:
    from matryoshka4.organism.drakon_schema_dialogue import drakon_schema_dialogue


class TestDrakonSchemaDialogue(unittest.TestCase):

    def setUp(self):
        self.engine = drakon_schema_dialogue

    def test_learn_drakon_method(self):
        res = self.engine.learn_drakon_method()
        self.assertEqual(res["status"], "OK")
        self.assertTrue(self.engine.is_method_learned)
        self.assertGreaterEqual(len(res["rules_mastered"]), 5)
        self.assertIn("lifetrac_assembly", res["schemes_available"])

    def test_process_dialogue_lifetrac(self):
        res = self.engine.process_dialogue_request("Собрать и опрессовать трактор LifeTrac", speaker_role="Мастер Цеха")
        self.assertEqual(res["status"], "OK")
        self.assertEqual(res["selected_scheme_id"], "lifetrac_assembly")
        self.assertIn("СХЕМА Д-РА-КОН", res["ascii_scheme"])
        self.assertIn("⟦🔥📐:Раскроить плиту ezdxf⟧", res["ascii_scheme"])
        self.assertIn("⟦🤖⚡⚡:Сварить несущий шов⟧", res["ascii_scheme"])
        self.assertIn("⟦🌊180:Опрессовать 180 бар⟧", res["ascii_scheme"])
        self.assertGreater(res["nodes_count"], 5)

    def test_process_dialogue_overjump(self):
        res = self.engine.process_dialogue_request("Как перепрыгнуть через каменную стену?", speaker_role="Ученик")
        self.assertEqual(res["status"], "OK")
        self.assertEqual(res["selected_scheme_id"], "overjump_dynamics")
        self.assertIn("⟦🛡️🏃↷🧱:Перепрыгнуть⟧", res["ascii_scheme"])

    def test_render_drakon_svg(self):
        svg = self.engine.render_drakon_svg("lifetrac_assembly")
        self.assertIn("<svg", svg)
        self.assertIn("grad_shampur", svg)
        self.assertIn("Линия Главного Шампура", svg)
        self.assertIn("СХЕМА Д-РА-КОН", svg)
        self.assertGreater(len(svg), 2000)


if __name__ == "__main__":
    unittest.main()
