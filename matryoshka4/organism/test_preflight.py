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
    run_preflight, _port,
)


class TestPreflightList(unittest.TestCase):
    """Опросный лист: структура и фаза «Борт» (офлайн)."""

    def test_groups_cover_all_phases(self):
        """Лист должен покрывать все фазы: борт, ядро, память, речь,
        наблюдаемость, цех — как в опросе перед вылетом."""
        expected = {"board", "core", "memory", "speech", "observe", "shop"}
        self.assertEqual(set(GROUPS), expected)
        self.assertEqual(QUICK_GROUPS,
                         ["board", "core", "memory", "speech"])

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
