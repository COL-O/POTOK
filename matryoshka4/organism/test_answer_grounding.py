# -*- coding: utf-8 -*-
"""Склейка входов (слово 27.12, №161): голос не имеет права заглушать мысль.

Замер napravleniya.py: из 5 чатов по существу отвечал один (nano), остальные
несли свой статус — self-help 0/16, cortex 4/16, allies 2/16. Тесты держат
стык: вода → приклеена сборка; свой ответ по теме → не перебит; сборка
считается один раз; сбой сборки не молчится.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
for _p in (str(ROOT), str(ROOT / "matryoshka4"),
           str(ROOT / "matryoshka4" / "organism")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from organism import answer_grounding as ag  # noqa: E402

WATER = ("Организм находится в состоянии биогармонии (индекс согласованности "
         "пучка: 100.0%). Рой из 1 000 кортикальных колонок удерживает "
         "устойчивый консенсус по объекту 'LIFETRAC_V1' с достоверностью "
         "67.1%. Свободная энергия Фристона стабильна (VFE = 2.310).")
OWN_GOOD = ("Ответ из книг: «Но затем он от этой мысли отказался: Ганди "
            "решил, напротив, навсегда остаться в Южной Африке, бросить "
            "свое дело, адвокатскую практику».")
Q_GANDI = "Почему Ганди поехал в Африку вместо Индии?"


class TestWaterDetector(unittest.TestCase):
    def test_long_selfstatus_is_not_substantive(self):
        self.assertFalse(ag.is_substantive(Q_GANDI, WATER))

    def test_topical_answer_is_substantive(self):
        self.assertTrue(ag.is_substantive(Q_GANDI, OWN_GOOD))

    def test_short_text_is_not_substantive(self):
        self.assertFalse(ag.is_substantive(Q_GANDI, "Ганди."))

    def test_question_without_content_words_passes(self):
        self.assertTrue(ag.is_substantive("?", OWN_GOOD))

    def test_topic_match_reads_the_whole_answer(self):
        # 30 разных слов впереди: обрезка content_lemmas до 25 не должна
        # прятать термин в конце длинного живого отчёта.
        filler = ("дом река лес поле город сад книга вода огонь земля "
                  "воздух свет тень путь камень птица рыба зверь трава "
                  "домик мост дорога небо облако")
        text = filler + " матрешка — полая кукла, вложенная в проект."
        self.assertTrue(ag.is_substantive(
            "Что такое матрёшка в проекте?", text))


class TestGrounding(unittest.TestCase):
    def setUp(self):
        ag.reset_memo()

    def test_water_gets_the_organism_answer(self):
        g = ag.grounded("cortex", Q_GANDI, WATER)
        out = g["answer"]
        self.assertIn("сборка организма", out)
        self.assertNotEqual(out.strip(), WATER.strip())
        # ответ обязан быть про Африку/Ганди, а не про VFE
        self.assertTrue("африк" in out.lower() or "ганди" in out.lower(),
                        out[:200])
        self.assertTrue(g["grounding"]["стык"])
        self.assertEqual(g["grounding"]["собственный"], "вода/статус")

    def test_own_substantive_answer_is_not_overwritten(self):
        g = ag.grounded("nano", Q_GANDI, OWN_GOOD)
        self.assertEqual(g["answer"], OWN_GOOD)
        self.assertFalse(g["grounding"]["стык"])
        self.assertEqual(g["grounding"]["собственный"], "по теме")
        self.assertIn("contract", g)

    def test_contract_travels_with_the_answer(self):
        g = ag.grounded("self-help", "Что такое дружба?",
                        "Ассистент Отделения проанализировал ваш запрос.")
        c = g.get("contract") or {}
        self.assertTrue(c.get("provenance"),
                        "провенанс обязан доехать до входа")
        self.assertEqual(g["grounding"]["тип_знания"], "definition")

    def test_project_answer_keeps_its_code_contract(self):
        question = "Что такое матрёшка в проекте?"
        out = ag.assembly_for(question) or {}
        own = str(out.get("answer") or "")
        g = ag.grounded("cortex", question, own)
        self.assertEqual(g["answer"], own)
        self.assertIn("fractal_matryoshka.py", g["answer"])
        contract = g.get("contract") or {}
        self.assertIn("код проекта", str(contract.get("provenance")))
        self.assertGreater(contract.get("confidence"), 0.0)
        self.assertIn("FractalMatryoshkaHierarchy", g["answer"])
        self.assertIn("fractal_matryoshka.py",
                      contract.get("verification", {}).get("вердикт", ""))

    def test_four_voices_stay_four_voices(self):
        """Полёт.3 живёт и после склейки: тексты входов различны."""
        texts = set()
        for v in ("cortex", "allies", "self-help", "daisy"):
            texts.add(ag.grounded(v, "Что такое ненасилие?", WATER)["answer"])
        self.assertEqual(len(texts), 4, "склейка сравняла голоса входов")

    def test_assembly_counted_once_per_question(self):
        calls = {"n": 0}
        import organism.nature_bridge as nb
        real = nb.synthesize_answer

        def counting(q, context=""):
            calls["n"] += 1
            return real(q, context)

        nb.synthesize_answer = counting
        try:
            ag.reset_memo()
            for v in ("cortex", "allies", "self-help"):
                ag.grounded(v, Q_GANDI, WATER)
            self.assertEqual(calls["n"], 1, "сборка пересчитывается на вход")
        finally:
            nb.synthesize_answer = real
            ag.reset_memo()

    def test_irrelevant_assembly_is_not_glued(self):
        import organism.nature_bridge as nb
        real = nb.synthesize_answer
        nb.synthesize_answer = lambda q, context="": {
            "status": "inventory",
            "answer": "Инвентарь проекта: 86 органов, словари и шпаргалка.",
            "contract": {},
        }
        try:
            ag.reset_memo()
            g = ag.grounded("allies", "Что такое матрёшка в проекте?", WATER)
            low = g["answer"].lower()
            self.assertNotIn("инвентарь", low, g["answer"][:300])
            self.assertTrue("честный" in low or "не нашёл" in low,
                            "нужен честный ноль, а не вторая вода")
        finally:
            nb.synthesize_answer = real
            ag.reset_memo()

    def test_honest_zero_does_not_keep_own_water(self):
        import organism.nature_bridge as nb
        real = nb.synthesize_answer
        nb.synthesize_answer = lambda q, context="": {
            "status": "hypothesis",
            "answer": "Статус 0: в корпусе нет подтверждённого ответа.",
            "contract": {},
        }
        try:
            ag.reset_memo()
            g = ag.grounded("cortex", Q_GANDI, WATER)
            self.assertIn("Статус 0", g["answer"])
            self.assertNotIn("биогармонии", g["answer"])
        finally:
            nb.synthesize_answer = real
            ag.reset_memo()

    def test_assembly_failure_is_visible_not_silent(self):
        import organism.nature_bridge as nb
        real = nb.synthesize_answer
        nb.synthesize_answer = lambda q, context="": (_ for _ in ()).throw(
            RuntimeError("нет базы"))
        try:
            ag.reset_memo()
            g = ag.grounded("cortex", Q_GANDI, WATER)
            self.assertIn("answer", g)
            self.assertTrue(str(g["answer"]).strip(), "вход не должен молчать")
            self.assertTrue(g["grounding"].get("error"),
                            "сбой стыка обязан быть виден")
            self.assertFalse(g["grounding"]["стык"])
            self.assertEqual(g["grounding"]["собственный"], "вода/статус")
        finally:
            nb.synthesize_answer = real
            ag.reset_memo()

    def test_honest_zero_not_replaced_by_water(self):
        g = ag.grounded("allies", "Как работает термоядерный синтез?", WATER)
        low = g["answer"].lower()
        self.assertTrue("честный" in low or "нет" in low or "статус 0" in low,
                        g["answer"][:200])
        self.assertNotIn("LIFETRAC", g["answer"].split("отвечает сборка")
                         [-1])

    def test_daisy_veto_keeps_zero_contract_not_random_answer(self):
        g = ag.grounded(
            "daisy", "Как связаны труд и капитал?",
            "Консенсус-вето: Ромашки не уверены — уточните вопрос — "
            "ближе «status» или «settings»?")
        self.assertIn("Консенсус-вето", g["answer"])
        self.assertNotIn("Ответ из книг", g["answer"])
        self.assertNotIn("settings", g["answer"].lower())
        self.assertIn("Статус 0", g["answer"])
        contract = g.get("contract") or {}
        self.assertEqual(contract.get("status"), "hypothesis")
        self.assertEqual(contract.get("confidence"), 0.0)
        self.assertEqual(contract.get("provenance"), "")

    def test_stats_count_joints(self):
        ag.reset_memo()
        st0 = ag.stats()
        ag.grounded("daisy", "Что такое матрёшка в проекте?",
                    "Ромашки не уверены — уточните вопрос.")
        st1 = ag.stats()
        self.assertGreater(st1["вызов"], st0["вызов"])
        self.assertGreaterEqual(st1["приклеена_сборка"], st0["приклеена_сборка"]
                                + 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
