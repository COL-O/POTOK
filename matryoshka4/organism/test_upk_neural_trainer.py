"""
Юнит-тесты для модуля обучения и общения моделей на базе УПК Жинкина и словаря Шведовой
(matryoshka4/organism/upk_neural_trainer.py).
"""

import unittest
from typing import Dict, Any

try:
    from organism.upk_neural_trainer import upk_neural_brain
except ModuleNotFoundError:
    from matryoshka4.organism.upk_neural_trainer import upk_neural_brain


class TestUPKNeuralTrainer(unittest.TestCase):

    def setUp(self):
        self.brain = upk_neural_brain

    def test_teach_all_models_convergence(self):
        res = self.brain.teach_all_models(epochs=4)
        self.assertEqual(res["status"], "OK")
        self.assertTrue(self.brain.is_trained)
        self.assertEqual(self.brain.trained_models_count, 600000)
        self.assertGreater(self.brain.accuracy, 0.95)
        self.assertLess(res["final_loss"], 0.3)
        self.assertGreaterEqual(res["vocabulary_size"], 10)
        self.assertGreater(len(res["loss_curve"]), 0)

    def test_transcribe_text_to_upk(self):
        text = "Мастер выполняет сварить несущий шов и опрессовать 180 бар"
        res = self.brain.transcribe_text_to_upk(text)
        self.assertEqual(res["status"], "OK")
        self.assertIn("[ОБРАЗЫ УПК]:", res["dual_track_text"])
        self.assertIn("[РУССКИЙ   ]:", res["dual_track_text"])
        self.assertGreater(res["concepts_recognized"], 0)
        self.assertTrue(any("⟦" in c["upk_code"] for c in res["concepts"]))

    def test_converse_with_models_welding(self):
        res = self.brain.converse_with_models("Сварить несущий шов рамы роботом KUKA", speaker_role="Мастер Сборки")
        self.assertEqual(res["status"], "OK")
        self.assertIn("⟦🤖⚡⚡:Сварить несущий шов⟧", res["reply_upk"])
        self.assertEqual(res["motor_action_triggered"], "PRIMITIVE_FEED_MODULATE")
        self.assertIn("+1", res["drakon_packet"]["trit_name"])

    def test_converse_with_models_pressure_test(self):
        res = self.brain.converse_with_models("Провести опрессовку 180 бар гидролинии", speaker_role="Инспектор ОТК")
        self.assertEqual(res["status"], "OK")
        self.assertIn("180", res["reply_upk"])
        self.assertEqual(res["motor_action_triggered"], "PRIMITIVE_VALVE_THROTTLE")

    def test_get_status_metrics(self):
        status = self.brain.get_status()
        self.assertEqual(status["status"], "OK")
        self.assertEqual(status["trained_models_count"], 600000)
        self.assertGreater(status["vocabulary_size"], 0)


if __name__ == "__main__":
    unittest.main()
