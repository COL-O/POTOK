#!/usr/bin/env python3
"""
test_nano_lingua.py — Тесты транслятора смыслов и диалога с нано-соратниками (NanoLingua).
"""

import unittest
from matryoshka4.organism.nano_lingua import nano_transductor, nano_interpreter

class TestNanoLingua(unittest.TestCase):
    def test_transduction_to_allies(self):
        text = "Регламент взаиморасчетов LETS: инвариант нулевой суммы, нотариат чертежей в блокчейне COL-A и давление 180 бар."
        res = nano_transductor.transduce_to_allies(text, doc_category="COOP_SYSTEMS")
        self.assertEqual(res["status"], "TRANSDUCTION_SUCCESS")
        self.assertIn("allies_native_representations", res)
        reps = res["allies_native_representations"]
        
        # Проверка GoKAN
        self.assertEqual(reps["gokan_splines"]["allocated_models"], 200000)
        self.assertEqual(len(reps["gokan_splines"]["target_knots"]), 5)
        
        # Проверка Автоматов Цетлина
        self.assertIn("signature == ED25519_VALID", reps["tsetlin_automata"]["active_clause"])
        
        # Проверка HDC
        self.assertEqual(reps["hdc_vsa"]["dimensions"], 10000)
        self.assertGreater(reps["hdc_vsa"]["hypervector_density"], 0.2)
        
        # Проверка BitNet трита
        self.assertEqual(reps["bitnet_ternary"]["trit_state"], "+1")

    def test_allies_consensus_and_chat(self):
        consensus = nano_interpreter.collect_and_translate_state()
        self.assertEqual(consensus["status"], "CONSENSUS_HARMONY")
        self.assertEqual(consensus["total_allies_polled"], 4_800_000)
        self.assertIn("GoKAN", consensus["human_readable_report"])
        
        # Диалог с нано-соратниками
        reply = nano_interpreter.answer_human_question("Как поживает ковёр GoKAN?")
        self.assertIn("allies_verbal_response", reply)
        self.assertIn("B-сплайнах", reply["allies_verbal_response"])

if __name__ == "__main__":
    unittest.main()
