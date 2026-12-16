#!/usr/bin/env python3
"""Тесты единой шпаргалки лёгкого ИИ (cheatsheet, текст 21).

Реестр всех архитектур (блоки А–Х), статусы2026, честность эндпоинтов
и модулей, живая сверка констант с реальными модулями, документ-шпаргалка.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask

from cheatsheet import (cheatsheet_bp, run_all, ARCHITECTURES,
                        EXTERNAL_TOOLS, SOVIET_STACK, NANO_RULE)

ORGANISM = os.path.dirname(os.path.abspath(__file__))
# Документ-шпаргалка лежит в корне репозитория (docs/matryoshka4) или в корне
# установки (matryoshka4/docs/matryoshka4) — проверяем оба корня, чтобы тест
# шёл и в клоне POTOK, и в развёрнутом организме.
DOC_CANDIDATES = [
    os.path.join(ORGANISM, "..", "docs", "matryoshka4",
                 "ШПАРГАЛКА-ЛЕГКИЙ-ИИ.md"),
    os.path.join(ORGANISM, "..", "..", "docs", "matryoshka4",
                 "ШПАРГАЛКА-ЛЕГКИЙ-ИИ.md"),
]
DOC = next((p for p in DOC_CANDIDATES if os.path.exists(p)), DOC_CANDIDATES[0])


class TestRegistry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = run_all()

    def test_registry_complete(self):
        """В реестре ≥14 архитектур, счётчик совпадает со списком."""
        self.assertGreaterEqual(self.res["count"], 14)
        self.assertEqual(self.res["count"], len(ARCHITECTURES))
        self.assertEqual(len({a["id"] for a in ARCHITECTURES}),
                         len(ARCHITECTURES))

    def test_required_fields(self):
        """У каждой записи — все поля (id, name, block, module, status,
        main_op, key_numbers, endpoint)."""
        need = {"id", "name", "block", "module", "status2026",
                "main_op", "key_numbers", "endpoint"}
        for a in ARCHITECTURES:
            self.assertTrue(need <= set(a), a.get("id"))

    def test_statuses_match_text21(self):
        """Статусы — только из {готово, внедряется, лаборатория};
        сводка counts сходится."""
        allowed = {"готово", "внедряется", "лаборатория"}
        for a in ARCHITECTURES:
            self.assertIn(a["status2026"], allowed, a["id"])
        c = self.res["status_counts"]
        self.assertEqual(sum(c.values()), self.res["count"])
        self.assertGreaterEqual(c["готово"], 8)

    def test_endpoints_and_modules_honest(self):
        """Эндпоинты — /api/..., модули реально существуют в проекте."""
        for a in ARCHITECTURES:
            self.assertTrue(a["endpoint"].startswith("/api/"), a["id"])
            self.assertNotIn(" ", a["endpoint"], a["id"])
            self.assertTrue(os.path.exists(os.path.join(ORGANISM,
                                                        a["module"])),
                            a["module"])

    def test_verified_constants(self):
        """Живая сверка: константы шпаргалки == константы модулей."""
        v = self.res["verified_constants"]
        self.assertEqual(v["hdc_dim"], 10000)
        self.assertEqual(v["hdc_packed_bytes"], 1250)
        self.assertEqual(v["rns_moduli"], [5, 7, 8, 9])
        self.assertEqual(v["rns_M"], 5 * 7 * 8 * 9)
        self.assertEqual(v["rns_register_bits"], 4)
        self.assertEqual(v["tsetlin_true_terms"], 2)

    def test_soviet_stack_and_unified(self):
        """Советский стек (6 пунктов) и единый контур на месте."""
        self.assertGreaterEqual(len(SOVIET_STACK), 6)
        self.assertGreaterEqual(len(self.res["soviet_stack"]), 6)
        u = self.res["unified"]
        for word in ("HDC", "Tsetlin", "KAN", "Bee-Nav"):
            self.assertIn(word, u)
        self.assertIn("numpy", NANO_RULE)

    def test_external_tools_filtered(self):
        """Внешние инструменты — только ссылки с пометкой «не ставим»
        (фильтр nano-подхода: torch-стек не ставится)."""
        names = {t["name"] for t in EXTERNAL_TOOLS}
        self.assertTrue(any("bitnet" in n for n in names))
        self.assertTrue(any("tmu" in n for n in names))
        self.assertTrue(any("не ставим" in t["note"]
                            for t in EXTERNAL_TOOLS))


class TestDocument(unittest.TestCase):
    def test_doc_exists_and_covers_blocks(self):
        """Документ-шпаргалка существует и покрывает блоки Л–Х
        и живой эндпоинт."""
        self.assertTrue(os.path.exists(DOC), DOC)
        text = open(DOC, encoding="utf-8").read()
        for marker in ("Bee-Nav", "Tsetlin", "HDC", "ESN", "СОК/RNS",
                       "МГУА", "/api/nano/cheatsheet", "Нано-правило",
                       "bitnet", "Единая архитектура"):
            self.assertIn(marker, text, marker)
        self.assertGreater(len(text), 3000)


class TestEndpoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app = Flask(__name__)
        app.register_blueprint(cheatsheet_bp)
        cls.client = app.test_client()

    def test_get(self):
        resp = self.client.get("/api/nano/cheatsheet")
        self.assertEqual(resp.status_code, 200)
        j = resp.get_json()
        self.assertTrue(j["ok"])
        self.assertGreaterEqual(j["count"], 14)
        self.assertEqual(j["verified_constants"]["hdc_dim"], 10000)

    def test_post(self):
        resp = self.client.post("/api/nano/cheatsheet", json={})
        self.assertEqual(resp.status_code, 200)
        j = resp.get_json()
        self.assertTrue(j["ok"])
        self.assertIn("Шпаргалка", j["architecture"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
