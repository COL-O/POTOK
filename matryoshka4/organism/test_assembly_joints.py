# -*- coding: utf-8 -*-
"""Стыки сборки (слово 25.12, №160: «помоги Руслу собрать организм»).

Четыре провала осмысленности, найденных трассировкой 12 вопросов (note77),
и дирижёр сборки (таблица судеб методов, №157). Тесты проверяют СИСТЕМУ:
не «функция вернула dict», а что ответ на вопрос стал по существу.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "matryoshka4") not in sys.path:
    sys.path.insert(0, str(ROOT / "matryoshka4"))
ORG = Path(__file__).resolve().parent
if str(ORG) not in sys.path:
    sys.path.insert(0, str(ORG))

from organism import method_registry as mr  # noqa: E402
from organism.nature_bridge import synthesize_answer  # noqa: E402

_ALLOWED = {"в-ответе", "фон", "этап", "вакуум"}
_OWNERS = {"сборщик", "основатель", "агент"}


class TestClockJoint(unittest.TestCase):
    """«Который час?» больше не отвечает цитатами Ганди со словом «часов»."""

    def test_clock_is_own_knowledge_type(self):
        for q in ["Который час?", "Сколько сейчас времени?",
                  "Какая сегодня дата?", "Какое сегодня число?"]:
            self.assertEqual(mr.knowledge_type(q), "clock", q)

    def test_history_time_is_still_time(self):
        # «Когда был…», «во сколько» — это про корпус, а не про часы
        self.assertEqual(mr.knowledge_type("Когда был Ганди?"), "time")
        self.assertEqual(mr.knowledge_type("Во сколько открыто?"), "time")

    def test_clock_routes_to_system_clock(self):
        self.assertIn("system_clock", mr.route("Который час?")["methods"])

    def test_clock_answer_is_a_reading_not_a_quote(self):
        r = synthesize_answer("Который час?")
        body = str(r.get("answer") or "")
        self.assertTrue(any(ch.isdigit() for ch in body), body[:120])
        # ни про Ганди, ни про книги — часы не выдумываются из корпуса
        self.assertNotIn("Ганди", body)
        self.assertIn("часов", body.lower())
        self.assertEqual(r.get("knowledge_type"), "clock")
        self.assertEqual((r.get("operator") or {}).get("name"), "system_clock")
        self.assertTrue((r.get("operator") or {}).get("called"))
        self.assertTrue(r.get("clock"), "показание часов должно быть в payload")

    def test_clock_contract_declares_non_corpus_source(self):
        c = synthesize_answer("Который час?").get("contract") or {}
        self.assertIn("часы", str(c.get("provenance")))
        self.assertNotIn("книга", str(c.get("provenance")))
        self.assertEqual(c.get("confidence"), 1.0)


class TestTermFidelity(unittest.TestCase):
    """«Чёрная дыра» не выдаётся за определение через дальское «дыра»."""

    def test_partial_term_is_marked_honestly(self):
        r = synthesize_answer("Что такое чёрная дыра?")
        body = str(r.get("answer") or "")
        self.assertIn("в словарях проекта нет", body)
        self.assertIn("НЕ определение термина", body)
        fid = r.get("dict_fidelity") or {}
        self.assertEqual(fid.get("term"), "чёрная дыра")
        self.assertFalse(fid.get("exact"))
        self.assertIn("дыра", str(fid.get("matched")))
        self.assertIn("частично", str(
            (r.get("contract") or {}).get("verification", {})
            .get("термин")))

    def test_exact_term_is_not_covered_in_shame(self):
        r = synthesize_answer("Что такое дружба?")
        body = str(r.get("answer") or "")
        self.assertNotIn("НЕ определение термина", body)
        self.assertIn("близкие отношения", body.lower())
        self.assertTrue((r.get("dict_fidelity") or {}).get("exact"),
                        "«дружба» есть в словарях целиком")


class TestOutputContract(unittest.TestCase):
    """Контракт выхода: провенанс и уверенность — с названным источником."""

    def test_provenance_filled_where_source_is_known(self):
        cases = {
            "Почему Ганди поехал в Африку вместо Индии?": "книга",
            "Что такое дружба?": "словари",
            # не общий инвентарь, а живой класс иерархии
            "Сколько матрёшек в проекте?": "код проекта",
            "Как устроен пчелиный рой в проекте?": "тех-слой",
        }
        for q, want in cases.items():
            c = synthesize_answer(q).get("contract") or {}
            self.assertIn(want, str(c.get("provenance")), q)

    def test_honest_zero_keeps_empty_provenance(self):
        c = synthesize_answer("Кто написал «Войну и мир»?").get("contract") or {}
        self.assertEqual(c.get("status"), "hypothesis")
        self.assertEqual(str(c.get("provenance")), "")
        self.assertEqual(c.get("confidence"), 0.0)
        self.assertIn("честный ноль", str(
            c.get("verification", {}).get("вердикт")))

    def test_confidence_always_explains_itself(self):
        for q in ["Что такое дружба?", "Который час?",
                  "Сколько матрёшек в проекте?",
                  "Кто написал «Войну и мир»?"]:
            c = synthesize_answer(q).get("contract") or {}
            self.assertTrue(str(c.get("confidence_basis") or "").strip(), q)
            self.assertTrue(str(
                c.get("verification", {}).get("вердикт") or "").strip(), q)

    def test_dead_keys_are_gone_from_contract(self):
        # quote_confidence/quote_verdict не выставляет ни один модуль —
        # контракт больше не может на них ссылаться
        src = (ORG / "nature_bridge.py").read_text(encoding="utf-8")
        self.assertEqual(src.count('out.get("quote_confidence")'), 0)
        self.assertEqual(src.count('out.get("quote_verdict")'), 0)


class TestMeaningfulDirections(unittest.TestCase):
    """Слово №161: ответ обязан быть про вопрос, а не про свой статус."""

    def test_project_definition_uses_project_module(self):
        r = synthesize_answer("Что такое матрёшка в проекте?")
        body = str(r.get("answer") or "")
        self.assertEqual(r.get("status"), "cortex", body[:180])
        self.assertIn("10 вложенных уровней", body.lower(), body[:300])
        self.assertIn("fractal_matryoshka.py", body, body[:400])
        self.assertNotIn("полая", body.lower(), body[:300])
        self.assertNotIn("Инвентарь проекта", body)
        self.assertIn("код проекта",
                      str((r.get("contract") or {}).get("provenance")))

    def test_project_matryoshka_variants_do_not_fall_into_dictionary(self):
        for question in ("Что такое матрёшка-фрактальность вычислений?",
                         "Что такое проектная матрёшка?"):
            r = synthesize_answer(question)
            body = str(r.get("answer") or "")
            self.assertEqual(r.get("status"), "cortex", question)
            self.assertIn("FractalMatryoshkaHierarchy", body, question)
            self.assertIn("fractal_matryoshka.py", body, question)
            self.assertNotIn("НЕ определение термина", body, question)
            self.assertEqual(r.get("project_source"),
                             "matryoshka4/organism/fractal_matryoshka.py")

    def test_m10_question_reads_the_selected_real_level(self):
        from organism.fractal_matryoshka import FractalMatryoshkaHierarchy

        question = "Сколько матрёшек в проекте и что означает M10?"
        r = synthesize_answer(question)
        body = str(r.get("answer") or "")
        last = FractalMatryoshkaHierarchy().levels[-1]
        self.assertEqual(r.get("status"), "cortex", body[:250])
        self.assertIn("10 вложенных уровней", body.lower())
        self.assertEqual((r.get("project_level") or {}).get("level"), 10)
        self.assertIn(last.name, body)
        self.assertIn(last.purpose, body)
        self.assertIn(str(last.scale), body)
        self.assertNotIn("Инвентарь проекта", body)
        contract = r.get("contract") or {}
        self.assertIn("FractalMatryoshkaHierarchy",
                      str(contract.get("confidence_basis")))
        self.assertIn("код проекта", str(contract.get("provenance")))

    def test_answer_assembly_procedure_is_not_tractor(self):
        r = synthesize_answer("Как устроена сборка ответа?")
        body = str(r.get("answer") or "")
        self.assertNotIn("LifeTrac", body, body[:250])
        self.assertIn("сборк", body.lower(), body[:250])
        self.assertTrue(any(x in body.lower() for x in
                            ("словар", "книг", "источник", "провер")),
                        body[:400])

    def test_relation_without_both_entities_is_honest_zero(self):
        for question in ("Как связаны труд и капитал?",
                         "Как связаны рой и матрёшка?"):
            r = synthesize_answer(question)
            body = str(r.get("answer") or "")
            self.assertEqual(r.get("status"), "hypothesis", body[:250])
            self.assertIn("Статус 0", body, body[:250])

    def test_relation_with_shared_source_is_not_a_random_bridge(self):
        r = synthesize_answer("Как связаны любовь и правда в учении Ганди?")
        body = str(r.get("answer") or "")
        self.assertEqual(r.get("status"), "quote", body[:250])
        self.assertIn("любви и правды", body.lower(), body[:400])
        self.assertNotIn("роща", body.lower(), body[:400])

    def test_comparison_without_both_sides_is_honest_zero(self):
        r = synthesize_answer("Чем ненасилие отличается от пассивности?")
        body = str(r.get("answer") or "")
        self.assertEqual(r.get("status"), "hypothesis", body[:250])
        self.assertIn("Статус 0", body, body[:250])
        self.assertNotIn("Ответ из книг", body, body[:400])

    def test_comparison_with_both_sides_in_one_source_is_answered(self):
        cases = {
            "Чем ненасилие отличается от слабости?": (
                "ненасилие", "не слабость"),
            "Чем ненасилие отличается от насилия?": (
                "ненасилие", "от насилия"),
            "Чем роща отличается от одинокого дерева?": (
                "роща", "одинокое дерево"),
        }
        for question, sides in cases.items():
            r = synthesize_answer(question)
            body = str(r.get("answer") or "").lower()
            self.assertEqual(r.get("status"), "quote", question)
            self.assertTrue(all(side in body for side in sides),
                            (question, body[:400]))
            self.assertNotIn("природный прототип", body, question)
            self.assertTrue((r.get("contract") or {}).get("provenance"),
                            question)

    def test_new_question_does_not_inherit_previous_topic(self):
        r = synthesize_answer(
            "Во сколько открыто?",
            context="Почему Ганди поехал в Африку вместо Индии?")
        body = str(r.get("answer") or "")
        self.assertNotIn("Ганди", body, body[:300])
        self.assertEqual(r.get("status"), "hypothesis", body[:250])

    def test_time_question_requires_date_in_answer_not_source_title(self):
        r = synthesize_answer("Когда Ганди вернулся в Индию?")
        body = str(r.get("answer") or "")
        self.assertEqual(r.get("status"), "hypothesis", body[:250])
        self.assertTrue("Статус 0" in body or "Честный" in body, body[:250])

    def test_refusal_question_does_not_pass_off_partial_quote(self):
        r = synthesize_answer("Есть ли противоречие в источниках про Ганди?")
        body = str(r.get("answer") or "")
        self.assertEqual(r.get("status"), "hypothesis", body[:250])
        self.assertIn("противореч", body.lower(), body[:300])
        self.assertTrue("Статус 0" in body or "Честный" in body, body[:250])


class TestConductor(unittest.TestCase):
    """Дирижёр сборки: судьба каждого из 27 методов — в коде, не в памяти."""

    def test_full_inventory(self):
        self.assertEqual(len(mr.METHOD_STATUS), 27)
        self.assertEqual([r["n"] for r in mr.METHOD_STATUS], list(range(1, 28)))

    def test_every_row_is_actionable(self):
        for r in mr.METHOD_STATUS:
            self.assertEqual(set(r), set(mr.METHOD_STATUS[0]), r["n"])
            for key in ("метод", "модуль", "статус", "где", "владелец"):
                self.assertTrue(str(r[key]).strip(), f"{r['n']}/{key}")
            self.assertIn(r["статус"], _ALLOWED, r["метод"])
            self.assertIn(r["владелец"], _OWNERS, r["метод"])

    def test_assembly_gaps_are_visible(self):
        gaps = mr.assembly_gaps()
        self.assertTrue(gaps, "простаивающих методов меньше 7 не стало")
        names = {g["метод"] for g in gaps}
        self.assertNotIn("Машина Тетслина", names)
        self.assertNotIn("ГМДХ/МГУА Ивахненко", names)
        self.assertIn("Сон-консолидация памяти", names)
        # то, что реально в ответе, в пробелах не числится
        self.assertNotIn("Пморфология pymorphy3", names)

    def test_data_vertical_methods_are_not_vacuum(self):
        rows = {r["n"]: r for r in mr.METHOD_STATUS}
        for number in (16, 17):
            self.assertEqual(rows[number]["статус"], "в-ответе")
            self.assertIn("reasoning_vertical.py", rows[number]["модуль"])

    def test_counts_add_up(self):
        cnt = mr.status_counts()
        self.assertEqual(sum(cnt.values()), 27)
        self.assertGreaterEqual(cnt.get("в-ответе", 0), 15)

    def test_conductor_report_is_a_table(self):
        rep = mr.conductor_report()
        self.assertEqual(rep.count("\n| 2 |"), 1)
        for r in mr.METHOD_STATUS:
            self.assertIn(str(r["метод"]), rep)
        self.assertIn("Сводка", rep)

    def _mods(self, row):
        return {m.strip().replace(".py", "") for m in row["модуль"].split(",")
                if m.strip() and "." not in m}

    def test_committed_doc_matches_code(self):
        """Лежащий в git док-дирижёр обязан совпадать с кодом (№160).

        Иначе сборщик строит организм по устаревшей карте — ровно та
        претензия, из-за которой таблица и переехала в код.
        """
        sys.path.insert(0, str(ROOT / "matryoshka4" / "runtime"))
        import gen_conductor_doc as g
        doc = g.DOC.read_text(encoding="utf-8")
        a, b = doc.find(g.MARK_A), doc.find(g.MARK_B)
        self.assertGreater(a, 0, "нет маркера начала генерации")
        self.assertGreater(b, a, "нет маркера конца генерации")
        self.assertEqual(doc[a:b + len(g.MARK_B)].strip(),
                         g.generated_block().strip(),
                         "docs/ДИРИЖЁР-СБОРКИ.md устарел: "
                         "python3 matryoshka4/runtime/gen_conductor_doc.py")

    def test_vacuum_modules_really_are_unimported(self):
        """Строка «вакуум» лжёт, если модуль зовёт что-то живое.

        Допустимый импортер — только тест или такой же вакуумный модуль
        (мёртвые могут ссылаться друг на друга: bee_nav ↔ bee_attention,
        sleep_consolidator → mgua_exam).
        """
        gaps = [r for r in mr.METHOD_STATUS if r["статус"] == "вакуум"]
        self.assertTrue(gaps)
        dead = set()
        for r in gaps:
            dead |= self._mods(r)
        for r in gaps:
            for mod in self._mods(r):
                for f in ORG.glob("*.py"):
                    if f.name.startswith("test_") or f.stem in dead:
                        continue
                    text = f.read_text(encoding="utf-8", errors="ignore")
                    if ("import " + mod in text
                            or "from ." + mod in text):
                        self.fail(f"{mod}: статус «вакуум», но живой "
                                  f"модуль {f.name} его импортирует")


if __name__ == "__main__":
    unittest.main(verbosity=2)
