#!/usr/bin/env python3
"""Тесты Пробирника: система проб стыковок кусков (словарь↔книга↔Cozo↔
ответ↔рост↔цикл) — контракты между кусками, а не изолированные тесты."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism import probe_harness as ph  # noqa: E402


class TestRegistry(unittest.TestCase):
    """Реестр проб: каждый стык кусков представлен."""

    def test_registry_covers_all_stitches(self):
        groups = {p.group for p in ph.PROBES}
        for g in ("словарь", "книга", "этика", "сцена", "ответ", "рост",
                  "иммунитет", "цикл", "агент", "живой", "ядро", "макро"):
            self.assertIn(g, groups, f"нет проб группы «{g}»")
        self.assertGreaterEqual(len(ph.PROBES), 16)
        ids = [p.id for p in ph.PROBES]
        self.assertEqual(len(ids), len(set(ids)), "дубли id проб")
        for pid in ("apple-archetype", "hdc-genome", "apple-garden"):
            self.assertIn(pid, ids, f"проба Г1-блока4 «{pid}» не зарегистрирована")

    def test_registry_has_clean_and_live(self):
        self.assertTrue(any(not p.live for p in ph.PROBES))
        self.assertTrue(any(p.live for p in ph.PROBES))

    def test_module_presence_probes_match_organs(self):
        """MODULE_IDS дословно = ORGANS; каждому из 84 есть проба присутствия."""
        from matryoshka4.organism.project_memory import ORGANS
        organs_ids = [o["module_id"] for o in ORGANS]
        self.assertEqual(len(organs_ids), 84)
        self.assertEqual(list(ph.MODULE_IDS), organs_ids,
                         "MODULE_IDS разошёлся с ORGANS — обновиMODULE_IDS")
        ids = {p.id for p in ph.PROBES}
        for mid in organs_ids:
            self.assertIn(f"module-{mid}", ids,
                          f"нет пробы присутствия module-{mid}")


class TestCleanRun(unittest.TestCase):
    """Чистый режим: куски собираются с нуля, все стыки склеиваются."""

    def test_clean_all_green_quick(self):
        rep = ph.run_probes(mode="clean", quick=True)
        bad = [r for r in rep["results"] if not r["ok"]]
        self.assertEqual(
            bad, [],
            "не склеились стыки: "
            + "; ".join(f"{r['id']}: {r['detail']}" for r in bad))
        self.assertGreaterEqual(rep["total"], 8)   # quick без медленных
        self.assertEqual(rep["failed"], 0)
        self.assertGreater(rep["seconds"], 0)

    def test_report_format(self):
        rep = ph.run_probes(mode="clean", quick=True)
        text = ph.format_report(rep)
        self.assertIn("ПРОБИРНИК", text)
        self.assertIn("✓" if rep["failed"] == 0 else "✗", text)
        self.assertIn("СТЫКИ" if rep["failed"] == 0 else "НЕ СКЛЕИЛОСЬ", text)


class TestRest(unittest.TestCase):
    """REST-пробы: список и живой режим на сервере/тест-клиенте."""

    @classmethod
    def setUpClass(cls):
        from flask import Flask
        from matryoshka4.organism.book_parser import book_bp
        app = Flask(__name__)
        app.register_blueprint(book_bp)
        cls.c = app.test_client()

    def test_probe_list(self):
        r = self.c.get("/api/nano/probe/list")
        self.assertEqual(r.status_code, 200)
        probes = r.get_json()["probes"]
        self.assertGreaterEqual(len(probes), 13)
        self.assertTrue(any(p["mode"] == "live" for p in probes))

    def test_probe_run_live_report(self):
        r = self.c.post("/api/nano/probe/run", json={"mode": "live",
                                                     "quick": True})
        self.assertEqual(r.status_code, 200)
        rep = r.get_json()
        self.assertEqual(rep["mode"], "live")
        self.assertGreaterEqual(rep["total"], 4)     # live-пробы без slow
        self.assertEqual(rep["passed"] + rep["failed"], rep["total"])
        for row in rep["results"]:
            self.assertIn("id", row)
            self.assertIn("ok", row)
            self.assertIn("ms", row)

    def test_probe_run_rejects_bad_mode(self):
        r = self.c.post("/api/nano/probe/run", json={"mode": "magic"})
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
