#!/usr/bin/env python3
"""
matryoshka4/organism/test_hdc_semantic_space.py — Тесты семантического пространства HDC
(D = 10 000): детерминированные образы, Python API, REST-маршруты /api/hdc/*.

Сканы в тестах идут с limit (первые N лемм), чтобы suite оставался быстрым;
полноту ранжирования на 87k лемм проверяет Colab-ноутбук dict_pipeline.ipynb.
"""

import sys
import unittest
from pathlib import Path

import numpy as np
from flask import Flask

ORGANISM_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ORGANISM_DIR))

from hdc_semantic_space import (  # noqa: E402
    D, ensure_data, encode, hv, hv_int8, neighbors, similarity,
    hdc_bp,
)


class TestHdcSemanticSpace(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.st = ensure_data()
        app = Flask(__name__)
        app.register_blueprint(hdc_bp)
        cls.client = app.test_client()

    # -------- образы
    def test_hv_deterministic(self):
        a1, a2 = hv("вода"), hv("вода")
        self.assertEqual(a1.shape, (D,))
        np.testing.assert_array_equal(a1, a2)

    def test_hv_distinct_words_differ(self):
        a, b = hv("вода"), hv("огонь")
        cos = float(a @ b) / D
        self.assertLess(abs(cos), 0.1)  # образы почти ортогональны

    def test_hv_values_are_bipolar(self):
        v = hv_int8("тест")
        self.assertTrue(set(np.unique(v).tolist()) <= {-1, 1})

    def test_encode_normalized(self):
        v = encode("домашний очаг и печь")
        self.assertEqual(v.shape, (D,))
        self.assertAlmostEqual(float(np.linalg.norm(v)), 1.0, places=3)

    def test_similarity_range_and_symmetry(self):
        s = similarity("кот", "кошка")
        self.assertGreaterEqual(s, -1.0)
        self.assertLessEqual(s, 1.0)
        self.assertAlmostEqual(s, similarity("кошка", "кот"), places=5)

    # -------- Python API
    def test_ensure_data_loaded(self):
        self.assertTrue(self.st["loaded"])
        self.assertGreater(len(self.st["lemmas"]), 50000)
        self.assertGreater(sum(len(v) for v in self.st["by_src"].values()), 100000)

    def test_neighbors_fast_with_limit(self):
        word = next(iter(self.st["by_src"]))
        res = neighbors(word, k=5, limit=1500)
        self.assertLessEqual(len(res), 5)
        for item in res:
            self.assertIn("lemma", item)
            self.assertIn("score", item)
            self.assertNotEqual(item["lemma"], word)

    # -------- REST
    test_words = None  # заполняется в setUpClass

    def _some_word(self):
        return next(iter(self.st["by_src"]))

    def test_status_route(self):
        r = self.client.get("/api/hdc/status")
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assertEqual(data["D"], D)
        self.assertTrue(data["loaded"])
        self.assertGreater(data["lemmas"], 50000)
        self.assertGreater(data["assoc_edges"], 100000)

    def test_vector_summary_and_full(self):
        r = self.client.get("/api/hdc/vector?word=вода")
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assertEqual(data["D"], D)
        self.assertEqual(len(data["fingerprint"]), 16)

        r = self.client.get("/api/hdc/vector?word=вода&fmt=full")
        data = r.get_json()
        self.assertEqual(len(data["vector"]), D)
        self.assertTrue(all(x in (-1, 1) for x in data["vector"][:100]))

    def test_vector_requires_word(self):
        r = self.client.get("/api/hdc/vector")
        self.assertEqual(r.status_code, 400)

    def test_meaning_route(self):
        word = self._some_word()
        r = self.client.get(f"/api/hdc/meaning?word={word}&k=3")
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assertEqual(data["word"], word)
        self.assertTrue(data["in_dictionary"])
        self.assertTrue(data["definition"])
        self.assertLessEqual(len(data["associations"]), 3)
        self.assertLessEqual(len(data["synsets"]), 3)

    def test_similar_route_with_limit(self):
        word = self._some_word()
        r = self.client.get(f"/api/hdc/similar?word={word}&k=5&limit=1500")
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assertIn(data["mode"], ("aura", "synset"))
        self.assertLessEqual(len(data["neighbors"]), 5)
        for n in data["neighbors"]:
            self.assertNotEqual(n["lemma"], word)

    def test_nearest_route_with_limit(self):
        word = self._some_word()  # фраза из слова со связями -> режим aura-phrase
        r = self.client.get(f"/api/hdc/nearest?text={word}&k=5&limit=1500")
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assertEqual(len(data["nearest"]), 5)
        self.assertIn(data["mode"], ("aura-phrase", "synset-phrase"))

    def test_nearest_requires_text(self):
        r = self.client.get("/api/hdc/nearest")
        self.assertEqual(r.status_code, 400)

    def test_link_route_assoc_pair(self):
        a = self._some_word()
        b = self.st["by_src"][a][0]
        r = self.client.get(f"/api/hdc/link?from={a}&to={b}")
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assertTrue(data["assoc_a_to_b"])
        self.assertEqual(data["relation"], "ассоциация")

    def test_link_requires_both(self):
        r = self.client.get("/api/hdc/link?from=вода")
        self.assertEqual(r.status_code, 400)

    # -------- мост к предметному ядру (TernaryHDC)
    def test_bridge_direct_hit(self):
        r = self.client.get("/api/hdc/bridge?word=%D1%81%D0%B2%D0%B0%D1%80%D0%BA%D0%B0")
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assertEqual(data["symbol"], "ACT_WELD_SEAM")
        self.assertEqual(data["via"], "direct")
        self.assertEqual(data["ternary"]["dim"], 10000)

    def test_bridge_neighbor_expansion(self):
        # слово, чей ассоциативный сосед есть в глоссарии
        from hdc_semantic_space import PRODUCTION_GLOSSARY, to_production
        pair = None
        for w, nbs in self.st["by_src"].items():
            hit = [n for n in nbs if n in PRODUCTION_GLOSSARY]
            if hit and w not in PRODUCTION_GLOSSARY:
                pair = (w, hit[0])
                break
        if pair is None:
            self.skipTest("нет пары для расширения через соседа")
        res = to_production(pair[0])
        self.assertEqual(res["symbol"], PRODUCTION_GLOSSARY[pair[1]])
        self.assertTrue(res["via"].startswith("neighbor:"))

    def test_bridge_no_match(self):
        r = self.client.get("/api/hdc/bridge?word=абракадабрабыбва")
        data = r.get_json()
        self.assertIsNone(data["symbol"])

    # -------- живой слой: стимул -> растекание -> затухание
    def test_stimulus_and_pulse_spread(self):
        r = self.client.post("/api/hdc/stimulus", json={"word": "река"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["stimulus"], "река")

        r = self.client.post("/api/hdc/pulse")
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assertGreater(data["energy"], 0.0)
        self.assertTrue(data["top"])
        # активация дошла до соседей «реки» по ассоциативным рёбрам
        neighbors = set(self.st["by_src"].get("река", []))
        top_words = {t["lemma"] for t in data["top"]}
        self.assertTrue(neighbors & top_words,
                        f"нет соседей реки в топе: {top_words}")

    def test_pulse_state_and_ticks(self):
        r = self.client.get("/api/hdc/pulse")
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assertIn("ticks", data)
        self.assertIn("energy", data)
        r2 = self.client.post("/api/hdc/pulse")
        self.assertGreaterEqual(r2.get_json()["ticks"], data["ticks"])

    def test_stimulus_requires_word(self):
        r = self.client.post("/api/hdc/stimulus", json={})
        self.assertEqual(r.status_code, 400)

    # -------- проекция: общий язык сетей разного калибра
    def test_project_deterministic(self):
        r1 = self.client.get("/api/hdc/project?word=%D1%80%D0%B5%D0%BA%D0%B0")
        r2 = self.client.get("/api/hdc/project?word=%D1%80%D0%B5%D0%BA%D0%B0")
        d1, d2 = r1.get_json(), r2.get_json()
        self.assertEqual(d1["code_hex"], d2["code_hex"])
        self.assertEqual(d1["bits"], 64)
        self.assertEqual(len(d1["code_hex"]), 16)  # 64 бита = 16 hex

    def test_project_comparison_coarse_vs_full(self):
        r = self.client.get(
            "/api/hdc/project?words=%D1%80%D0%B5%D0%BA%D0%B0,%D1%80%D1%83%D1%87%D0%B5%D0%B9,%D1%8F%D0%B1%D0%BB%D0%BE%D0%BA%D0%BE")
        data = r.get_json()
        pairs = {(c["a"], c["b"]): c for c in data["comparisons"]}
        near = pairs[("река", "ручей")]
        far = pairs[("река", "яблоко")]
        for c in (near, far):
            self.assertGreaterEqual(c["coarse"], 0.0)
            self.assertLessEqual(c["coarse"], 1.0)
        self.assertLessEqual(far["coarse"], 1.0)
        # полная геометрия: река ближе к ручью, чем к яблоку
        self.assertGreater(near["full"], far["full"])

    # -------- закрепление: обратный мост и контекст для LLM
    def test_symbol_reverse_bridge(self):
        r = self.client.get("/api/hdc/symbol?sym=ACT_WELD_SEAM")
        data = r.get_json()
        self.assertTrue(data["found"])
        words = [w["word"] for w in data["words"]]
        self.assertIn("сварка", words)
        self.assertEqual(len(data["words"][0]["hv_fingerprint"]), 16)

    def test_symbol_unknown(self):
        r = self.client.get("/api/hdc/symbol?sym=NOPE_XYZ")
        self.assertFalse(r.get_json()["found"])

    def test_build_context_reusable(self):
        # ядро контекста доступно другим модулям (решатель и др.)
        from hdc_semantic_space import build_context
        d = build_context("вода")
        self.assertTrue(d["found"])
        self.assertIn("СЛОВО: вода", d["context"])

    def test_distill_card_roundtrip(self):
        # дистилляция: карточка сжимает знание, pack/unpack без потери
        from hdc_semantic_space import pack_trits, unpack_trits, project_bits
        code = project_bits("река", 256)
        rt = unpack_trits(pack_trits(code), 256)
        self.assertEqual(rt, code)

    def test_distill_route(self):
        r = self.client.get("/api/hdc/distill?words=%D1%80%D0%B5%D0%BA%D0%B0,%D1%80%D1%83%D1%87%D0%B5%D0%B9")
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertEqual(len(d["cards"]), 2)
        self.assertEqual(d["cards"][0]["bits"], 256)
        self.assertEqual(len(d["cards"][0]["nanocode"]), 128)  # 256 тритов / 4 на байт = 64 байта = 128 hex
        self.assertGreater(d["bytes"]["full_map"] // d["bytes"]["card"], 100)
        pair = d["pairs"][0]
        self.assertTrue(0.0 <= pair["card_sim"] <= 1.0)
        self.assertIn("full_sim", pair)

    def test_platonic_alignment(self):
        # платоновская проверка: нано-код (64б) против полной карты (10k)
        r = self.client.get("/api/hdc/platonic?pairs=40&seed=42")
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertEqual(d["pairs"], 40)
        self.assertTrue(-1.0 <= d["corr_coarse_full"] <= 1.0)
        self.assertTrue(0.0 <= d["auc_near_over_far"] <= 1.0)
        self.assertIn("verdict", d)

    def test_record_event_bus(self):
        # единая шина событий (СТЫКОВКА, шаг 1)
        from symbiosis import record_event
        ok = record_event("test", "unit_check", {"probe": True})
        self.assertIsInstance(ok, bool)

    def test_context_for_llm(self):
        r = self.client.get("/api/hdc/context?word=%D0%B2%D0%BE%D0%B4%D0%B0")
        data = r.get_json()
        self.assertTrue(data["found"])
        self.assertIn("СЛОВО: вода", data["context"])
        self.assertIn("ТОЛКОВАНИЕ", data["context"])
        self.assertIn("intent=", data["context"])

    def test_semantic_tick_has_intent(self):
        self.client.post("/api/hdc/stimulus", json={"word": "вода"})
        r = self.client.post("/api/hdc/pulse")
        data = r.get_json()
        self.assertIn("intent", data)
        if data["top"]:
            self.assertEqual(len(data["intent"]), 16)


if __name__ == "__main__":
    unittest.main(verbosity=2)
