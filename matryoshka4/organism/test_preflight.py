"""Тесты предполётного опроса (preflight) — лист допуска перед пуском.

Проверяют сам ЛИСТ: структуру, внутреннюю фазу (борт — она работает
офлайн и в CI), устойчивость к падению проверки (опрос не должен падать
вместо системы) и запись отчёта.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from matryoshka4.runtime.preflight import (  # noqa: E402
    GROUPS, QUICK_GROUPS, OK, FAIL, WARN, SKIP,
    run_preflight, _port, _verify_assembly,
)


class TestPreflightList(unittest.TestCase):
    """Опросный лист: структура и фаза «Борт» (офлайн)."""

    def test_groups_cover_all_phases(self):
        """Лист должен покрывать весь корпус: борт, схема конструктора,
        ядро, сборка (в корпусе vs на складе), память, речь,
        наблюдаемость, цех, инвентарь записанных фактов."""
        expected = {"board", "scheme", "core", "assembly", "memory",
                    "speech", "flight", "observe", "shop", "inventory"}
        self.assertEqual(set(GROUPS), expected)
        self.assertEqual(QUICK_GROUPS,
                         ["board", "scheme", "core", "memory", "speech"])

    def test_constructor_canon_present(self):
        """Канон сборки 15.12 (#29) зашит в лист дословно: без него
        лист снова станет примитивом 20%."""
        from matryoshka4.runtime import preflight as pf
        self.assertEqual((pf.CANON_SCHEME_NODES, pf.CANON_SCHEME_EDGES),
                         (164, 492))
        self.assertEqual(pf.CANON_PROBES_MIN, 105)
        self.assertEqual(pf.CANON_MODULE_MAP, 168)
        self.assertEqual(pf.CANON_MODELS, 4_800_000)
        self.assertGreaterEqual(len(pf.LINE_PORTS), 15)

    def test_quick_never_flies_or_mutates(self):
        """Быстрый вход не пишет в базу: полёт (загрузка/удаление книги)
        только в полном режиме."""
        report = run_preflight(groups=["flight"], mode="quick", quiet=True)
        self.assertEqual(report["checks"][0]["status"], SKIP)

    # ── трасса СБОРКИ ответа: тесты обязаны уметь падать ──────────────
    def _good_assembly(self):
        return {
            "links": [
                {"link": "лемматайзер", "ok": True, "detail": "4 лемм"},
                {"link": "вектора нод книги", "ok": True, "detail": "ноды"},
                {"link": "иммунитет (правда знаний)", "ok": True,
                 "detail": "truth=1.00"},
                {"link": "4D-мост", "ok": True,
                 "detail": "изоморфизм 0.68, роль граница, Z=2"},
                {"link": "цитата из книги", "ok": True,
                 "detail": "score 0.6, «Хинд Сварадж»"},
                {"link": "контекст сессии", "ok": False,
                 "detail": "первый ход — контекста ещё нет"},
            ],
            "parts": 5, "expected": 6, "why": "закон", "status": "law"}

    def test_verify_assembly_accepts_good_trace(self):
        ok, msg = _verify_assembly(self._good_assembly(),
                                   expect_book="Хинд")
        self.assertTrue(ok, msg)

    def test_verify_assembly_fails_when_link_dies(self):
        """Модуль замолчал в сборке → тест ДОЛЖЕН упасть и назвать звено."""
        a = self._good_assembly()
        a["links"][3] = {"link": "4D-мост", "ok": False, "detail": "моста нет"}
        a["links"][4] = {"link": "цитата из книги", "ok": False,
                         "detail": "не набрала MIN_QUOTE"}
        a["parts"] = 3
        ok, msg = _verify_assembly(a, expect_book="Хинд")
        self.assertFalse(ok)
        self.assertIn("4D-мост", msg)

    def test_verify_assembly_fails_on_silent_link(self):
        """Не участвовало без причины → падаем (иначе «всё всегда хорошо»)."""
        a = self._good_assembly()
        a["links"][4] = {"link": "цитата из книги", "ok": False, "detail": ""}
        a["parts"] = 4
        ok, msg = _verify_assembly(a)
        self.assertFalse(ok)
        self.assertIn("БЕЗ причины", msg)

    def test_verify_assembly_fails_when_not_etalon(self):
        """Ответ не из эталонной книги → падаем: сборка не по канону."""
        a = self._good_assembly()
        a["links"][4]["detail"] = "score 0.4, «Притча о роще»"
        ok, msg = _verify_assembly(a, expect_book="Хинд")
        self.assertFalse(ok)
        self.assertIn("эталон", msg)

    def test_verify_assembly_fails_on_low_participation(self):
        """Участвовало меньше половины звеньев → падаем."""
        a = self._good_assembly()
        for i in (1, 2, 3, 4, 5):
            a["links"][i]["ok"] = False
            a["links"][i]["detail"] = "причина"
        a["parts"] = 1
        ok, msg = _verify_assembly(a, min_parts=4)
        self.assertFalse(ok)
        self.assertIn("лишь 1/6", msg)

    def test_build_assembly_marks_reasons(self):
        """Живой построитель трассы: у молчащих звеньев есть причина."""
        from matryoshka4.organism import nature_bridge as nb
        a = nb.build_assembly("просто тест", "",
                              {"status": "hypothesis"})
        self.assertGreaterEqual(len(a["links"]), 5)
        self.assertEqual(a["parts"],
                         sum(1 for l in a["links"] if l["ok"]))
        for l in a["links"]:
            if not l["ok"]:
                self.assertTrue(str(l["detail"]).strip(),
                                f"звено {l['link']} молчит без причины")

    # ── инвентарь методов: полнота сборки ответа ──────────────────────
    def test_methods_inventory_is_complete(self):
        """Инвентарь: >20 методов, у каждого школа/модуль/флаг сборки;
        стоящие мимо чата НЕ спрятаны (иначе тест врёт о полноте)."""
        from matryoshka4.runtime.preflight import (  # noqa: PLC0415
            METHODS, METHODS_IN_CHAT, METHODS_IDLE)
        self.assertGreater(len(METHODS), 20, "обещано больше 20 методов")
        for m in METHODS:
            self.assertEqual(len(m), 4)
            self.assertTrue(m[0] and m[1] and m[2], f"дыра в инвентаре: {m}")
        self.assertEqual(len(METHODS_IN_CHAT) + len(METHODS_IDLE),
                         len(METHODS))
        self.assertGreaterEqual(len(METHODS_IN_CHAT), 10)
        self.assertGreaterEqual(len(METHODS_IDLE), 5,
                                "стоящие мимо должны быть видны")
        # советская школа обязана быть представлена
        soviet = [m for m in METHODS if "совет" in m[1]]
        self.assertGreaterEqual(len(soviet), 4)

    def test_methods_report_fails_when_group_dies(self):
        """Умерла группа методов в сборке → тест падает с именами."""
        from matryoshka4.runtime.preflight import _methods_report  # noqa: PLC0415
        ok, msg = _methods_report({"nano": True, "daisy": True,
                                   "cortex": True, "allies": True})
        self.assertTrue(ok, msg)
        self.assertIn("15/27", msg)
        ok, msg = _methods_report({"nano": False, "daisy": True,
                                   "cortex": True, "allies": True})
        self.assertFalse(ok)
        self.assertIn("nano", msg)
        self.assertIn("Бонгард", msg)   # имя вышедшего метода

    def test_quick_skips_heavy_presence(self):
        """Быстрый вход не поднимает4.8M моделей — присутствие в SKIP."""
        report = run_preflight(groups=["assembly"], mode="quick", quiet=True)
        pres = [c for c in report["checks"] if c["id"] == "Сбор.1"][0]
        self.assertEqual(pres["status"], SKIP)

    def test_every_check_has_id_title_fn(self):
        for g, checks in GROUPS.items():
            self.assertGreater(len(checks), 0, f"группа {g} пуста")
            for cid, title, fn in checks:
                self.assertTrue(cid and title, f"неполная запись в {g}")
                self.assertTrue(callable(fn), f"{cid}: не функция")

    def test_board_phase_passes_offline(self):
        """Фаза «Борт» — без сети: в репо всегда должна быть готова
        (каталог=реестр, эталон Ганди). В CI и в песочнице — зелёная."""
        report = run_preflight(groups=["board"], quiet=True)
        fails = [c for c in report["checks"] if c["status"] == FAIL]
        self.assertEqual(fails, [],
                         f"борт не готов офлайн: "
                         f"{[(c['id'], c['detail']) for c in fails]}")

    def test_report_schema(self):
        report = run_preflight(groups=["board"], quiet=True)
        s = report["summary"]
        for key in ("OK", "FAIL", "WARN", "SKIP", "total",
                    "duration_ms", "ready", "mode", "at"):
            self.assertIn(key, s)
        self.assertEqual(s["total"], len(report["checks"]))
        self.assertEqual(s["OK"] + s["FAIL"] + s["WARN"] + s["SKIP"],
                         s["total"])
        for c in report["checks"]:
            self.assertIn(c["status"], (OK, FAIL, WARN, SKIP))
            self.assertIn("detail", c)
        # отчёт должен сериализоваться и лежать на диске
        json.dumps(report, ensure_ascii=False)
        last = ROOT / "matryoshka4" / "data" / "preflight" / "last.json"
        self.assertTrue(last.exists(), "отчёт last.json не записан")
        json.loads(last.read_text(encoding="utf-8"))

    def test_check_failure_becomes_fail_not_crash(self):
        """Упавшая проверка — это ✗ в листе, а не падение опроса:
        система опрашивает, а не болеет вместе с бортом."""
        def _boom():
            raise RuntimeError("имитация обрыва связи")

        GROUPS["_tst"] = [("Тест.1", "падает", _boom)]
        try:
            report = run_preflight(groups=["_tst"], quiet=True)
        finally:
            GROUPS.pop("_tst", None)
        c = report["checks"][0]
        self.assertEqual(c["status"], FAIL)
        self.assertIn("исключение", c["detail"])
        self.assertFalse(report["summary"]["ready"])

    def test_dead_port_is_fail_not_hang(self):
        """Мёртвый порт отвечает быстро и без зависаний."""
        self.assertFalse(_port("127.0.0.1", 1, timeout=0.3))


if __name__ == "__main__":
    unittest.main()
