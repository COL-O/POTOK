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

    def test_train_models_on_rakon_schemes(self):
        train_res = self.engine.train_models_on_rakon_schemes(epochs=5)
        self.assertEqual(train_res["status"], "OK")
        self.assertEqual(train_res["epochs"], 5)
        self.assertGreater(train_res["accuracy"], 0.95)
        self.assertLess(train_res["loss_curve"][-1], train_res["loss_curve"][0])
        self.assertGreaterEqual(len(train_res["method_axioms"]), 5)

    def test_execute_drakon_step_shampur_and_trilemma(self):
        # Шаг 1: действие (раскрой) -> шаг 2
        s1 = self.engine.execute_drakon_step("lifetrac_assembly", 1)
        self.assertEqual(s1["status"], "OK")
        self.assertEqual(s1["next_step"], 2)

        # Шаг 4: опрессовка 180 бар - штатное давление 182 бар -> +1 Шампур -> шаг 5
        s4_plus = self.engine.execute_drakon_step("lifetrac_assembly", 4, {"pressure": 182.0, "delta_p": 0.1})
        self.assertEqual(s4_plus["trit_selected"], 1)
        self.assertEqual(s4_plus["next_step"], 5)
        self.assertIn("+1", s4_plus["trit_name"])

        # Шаг 4: давление 160 бар (недобор) -> 0 Адаптация -> переход на обход (шаг 7: подтяжка РВД)
        s4_zero = self.engine.execute_drakon_step("lifetrac_assembly", 4, {"pressure": 160.0, "delta_p": 1.2})
        self.assertEqual(s4_zero["trit_selected"], 0)
        self.assertEqual(s4_zero["next_step"], 7)
        self.assertIn("0", s4_zero["trit_name"])

        # Шаг 4: давление 110 бар (свищ/разрыв) -> -1 Вето/Poka-Yoke -> переход на вето (шаг 8: андон брака)
        s4_minus = self.engine.execute_drakon_step("lifetrac_assembly", 4, {"pressure": 110.0, "delta_p": 15.0})
        self.assertEqual(s4_minus["trit_selected"], -1)
        self.assertEqual(s4_minus["next_step"], 8)
        self.assertIn("-1", s4_minus["trit_name"])

    def test_multiagent_drakon_collaboration(self):
        res = self.engine.run_multiagent_drakon_collaboration("Сборка трактора LifeTrac V1")
        self.assertEqual(res["status"], "OK")
        self.assertTrue(res["consensus_achieved"])
        self.assertGreaterEqual(res["kuramoto_coherence"], 0.95)
        self.assertEqual(len(res["dialogue_steps"]), 6)
        roles = [step["agent_role"] for step in res["dialogue_steps"]]
        self.assertIn("Архитектор", roles)
        self.assertIn("Мастер Плазмореза", roles)
        self.assertIn("Робот KUKA", roles)
        self.assertIn("Инспектор ОТК", roles)
        self.assertIn("Летописец", roles)
        self.assertIn("Казначей", roles)


if __name__ == "__main__":
    unittest.main()

