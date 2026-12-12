#!/usr/bin/env python3
"""Тесты 4-уровневого конвейера локального ИИ (local_ai_pipeline, текст 23).

Уровни: МГУА (телеметрия) → HDC (поиск) → Tsetlin (роутинг) →
BitNet (внешний, честно не ставим). Проверяем корректность маршрутов,
прозрачность правил, размеры, тайминги и честность nano-фильтра.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask

from local_ai_pipeline import (pipeline_bp, run_all, HdcIndex,
                               make_docs, encode_text)
from hdc_binary import hamming, D


class TestPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = run_all(seed=0)
        cls.fast, cls.llm = cls.r["scenarios"]

    def test_four_levels(self):
        """Все4 уровня присутствуют в каждом сценарии и в стеке."""
        for s in self.r["scenarios"]:
            lv = s["levels_ms"]
            for key in ("l1_telemetry", "l2_hdc_search",
                        "l3_tsetlin_route", "l4_context_pack"):
                self.assertIn(key, lv)
        stack = self.r["stack"]
        for word in ("МГУА", "HDC", "Tsetlin", "BitNet"):
            self.assertIn(word, stack)

    def test_fast_path_finds_target(self):
        """Простой запрос: быстрый путь, договор за март найден,
        LLM не нужен."""
        s = self.fast
        self.assertFalse(s["need_llm"])
        self.assertEqual(s["answer"]["mode"], "fast_path")
        self.assertEqual(s["answer"]["top"]["id"], "doc-contract-mar")

    def test_complex_route_prepares_context(self):
        """Сложный запрос: маршрут → LLM(внешний), контекст-пакет собран,
        BitNet честно НЕ установлен (nano-правило)."""
        s = self.llm
        self.assertTrue(s["need_llm"])
        self.assertEqual(s["answer"]["mode"], "llm_external")
        pack = s["answer"]["pack"]
        self.assertFalse(pack["installed"])
        self.assertIn("не ставим", pack["external"])
        self.assertGreaterEqual(len(pack["paragraphs"]), 1)
        self.assertTrue(pack["would_send_to_llm"])

    def test_router_accuracy(self):
        """Роутер обучен: точность на привычках ≥0.95."""
        self.assertGreaterEqual(self.r["router_accuracy"], 0.95)

    def test_router_rules_transparent(self):
        """Правила Tsetlin прозрачны: строки литералов, можно читать."""
        rules = self.fast["router_rules"]
        self.assertGreater(len(rules), 0)
        for rule in rules:
            self.assertIn("x", rule)

    def test_level1_predictive_control(self):
        """МГУА-телеметрия: прогноз роста >2°C → эконом-режим,
        деплой-формула — сотни байт."""
        tel = self.fast["telemetry"]
        self.assertTrue(tel["economy_mode"])
        self.assertGreater(tel["rise_c"], 2.0)
        self.assertLessEqual(tel["deploy_bytes"], 400)

    def test_sizes_nano(self):
        """Индекс200 документов:250 КБ упакованных (1250 Б/док),
        роутер —96 Б, GMDH —104 Б; уровень4 — внешний в ГБ (не ставим)."""
        sz = self.r["sizes"]
        self.assertEqual(sz["index_docs"], 200)
        self.assertEqual(sz["index_packed_bytes"], 200 * (D // 8))
        self.assertLess(sz["index_unpacked_ram_bytes"], 3 * 1024 * 1024)
        self.assertLessEqual(sz["router_bytes"], 512)
        self.assertIn("не ставим", sz["level4_external_gb"])

    def test_timings(self):
        """Полный проход4 уровней — единицы миллисекунд; роутинг Tsetlin
        — доли мс (заявка ~10 мкс в статье — наш класс порядка0.1–1 мс)."""
        for s in self.r["scenarios"]:
            self.assertLess(s["total_ms"], 50)
            self.assertLess(s["levels_ms"]["l3_tsetlin_route"], 5)

    def test_external_plan_honest(self):
        """Полная сборка перечисляет внешние библиотеки; torchhd
        ОТКЛОНЁН nano-правилом."""
        plan = " ".join(self.r["external_plan"])
        self.assertIn("bitnet.cpp", plan)
        self.assertIn("tmu", plan)
        self.assertIn("ОТКЛОНЁН", plan)

    def test_index_search_quality(self):
        """HDC-индекс: запрос находит нужный документ первым."""
        index = HdcIndex(make_docs())
        hits, _ = index.search("договор подряда март")
        self.assertEqual(hits[0]["id"], "doc-contract-mar")
        self.assertGreater(hits[0]["sim"], 0.6)


class TestEndpoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app = Flask(__name__)
        app.register_blueprint(pipeline_bp)
        cls.client = app.test_client()

    def test_get(self):
        resp = self.client.get("/api/nano/pipeline?seed=0")
        self.assertEqual(resp.status_code, 200)
        j = resp.get_json()
        self.assertTrue(j["ok"])
        self.assertIn("конвейер", j["architecture"])
        self.assertGreaterEqual(j["router_accuracy"], 0.95)

    def test_post(self):
        resp = self.client.post("/api/nano/pipeline", json={"seed": 1})
        self.assertEqual(resp.status_code, 200)
        j = resp.get_json()
        self.assertTrue(j["ok"])
        self.assertEqual(len(j["scenarios"]), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
