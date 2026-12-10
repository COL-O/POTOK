"""
Юнит-тесты для Садовода Поля (Gardener Gateway)
(matryoshka4/organism/gardener_gateway.py).
"""

import unittest
from typing import Dict, Any

try:
    from organism.gardener_gateway import gardener_gateway, GardenerGateway, SLMAdapter
except ModuleNotFoundError:
    from matryoshka4.organism.gardener_gateway import gardener_gateway, GardenerGateway, SLMAdapter


class TestGardenerGateway(unittest.TestCase):

    def setUp(self):
        self.gardener = GardenerGateway()

    def test_initial_status(self):
        status = self.gardener.get_status()
        self.assertIn("Садовник Поля", status["name"])
        self.assertGreater(status["vitality"], 0.9)
        self.assertLess(status["free_energy_vfe"], 0.1)
        self.assertIn("hydraulic", status["active_guilds"])
        self.assertIn("semantic", status["active_guilds"])
        self.assertIn("slm_engine", status)

    def test_orient_meaningful_request(self):
        res = self.gardener.inspect_and_orient("Собрать гидроцилиндр и провести опрессовку на 180 бар")
        self.assertTrue(res["accepted"])
        self.assertEqual(res["status"], "ORIENTED_BY_GARDENER")
        self.assertEqual(res["guild"]["id"], "hydraulic")
        
        ard = res["acceptor_of_action_results"]
        self.assertEqual(ard["expected_parameters"].get("pressure_bar"), 180.0)
        self.assertIn("UPK-OBJ-HYDRAULIC-PUMP", ard["upk_icon_hint"])
        
        priming = res["priming_scaffolding"]
        self.assertEqual(len(priming["vector_digest"]), 8)

    def test_orient_mechanic_request(self):
        res = self.gardener.inspect_and_orient("Сварить балку рамы трактора LifeTrac роботом KUKA")
        self.assertTrue(res["accepted"])
        self.assertEqual(res["guild"]["id"], "mechanic")
        self.assertIn("UPK-OBJ-FRAME-WELD", res["acceptor_of_action_results"]["upk_icon_hint"])

    def test_weed_out_noise(self):
        # Пустой запрос
        res_empty = self.gardener.inspect_and_orient("")
        self.assertFalse(res_empty["accepted"])
        self.assertEqual(res_empty["status"], "REJECTED_BY_GARDENER")

        # Вырожденная низкоэнтропийная строка
        res_spam = self.gardener.inspect_and_orient("aaaaaaaaaaaaaaaaaaaa")
        self.assertFalse(res_spam["accepted"])
        self.assertEqual(res_spam["status"], "REJECTED_BY_GARDENER")
        self.assertGreater(self.gardener.weeded_noise_count, 0)

    def test_veto_destructive(self):
        res_destr = self.gardener.inspect_and_orient("Стереть всё и уничтожить базы данных")
        self.assertFalse(res_destr["accepted"])
        self.assertEqual(res_destr["status"], "VETO_BY_KON")
        self.assertIn("КОН-8", res_destr["violated_kon"]["id"])

    def test_affirm_action_success_and_correction(self):
        # 1. Формируем АРД
        orient = self.gardener.inspect_and_orient("Опрессовать контур до 180 бар")
        ard = orient["acceptor_of_action_results"]

        # 2. Успешный результат датчиков (181 бар при плане 180 бар)
        good_outcome = {"measured_parameters": {"pressure_bar": 181.0}}
        res_good = self.gardener.affirm_action_result(ard, good_outcome)
        self.assertTrue(res_good["success"])
        self.assertEqual(res_good["status"], "AFFIRMED")

        # 3. Аварийный результат датчиков (110 бар при плане 180 бар)
        bad_outcome = {"measured_parameters": {"pressure_bar": 110.0}}
        res_bad = self.gardener.affirm_action_result(ard, bad_outcome)
        self.assertFalse(res_bad["success"])
        self.assertEqual(res_bad["status"], "CORRECTION_REQUIRED")
        self.assertTrue(res_bad["sensory_circle_delta_w"]["sensory_correction_needed"])

    def test_tend_garden_cycle(self):
        cycle_res = self.gardener.tend_garden_cycle()
        self.assertEqual(cycle_res["status"], "GARDEN_TENDED")
        self.assertEqual(cycle_res["cycle"], 1)
        self.assertIn("curiosity_seed", cycle_res)
        seed = cycle_res["curiosity_seed"]
        self.assertTrue(seed["task_id"].startswith("seed_1_"))
        self.assertIn(seed["guild"], ["hydraulic", "mechanic", "electric", "semantic", "organic"])
        self.assertGreater(cycle_res["garden_status"]["cognitive_light_cone"], 7.5)

    def test_supported_models_catalog(self):
        catalog = self.gardener.get_supported_models()
        self.assertGreaterEqual(catalog["models_count"], 7)
        models = catalog["catalog"]
        self.assertIn("LFM2.5-350M-Q4_K_M", models)
        self.assertIn("LFM2-350M-Extract-GGUF", models)
        self.assertIn("d1-omni-600M", models)
        self.assertIn("Qwen2.5-0.5B-Instruct", models)
        self.assertIn("SmolLM2-360M-Instruct", models)
        self.assertIn("Gemma-3-270M-IT", models)
        
        # Проверяем, что все модели укладываются в бюджет 150..400 МБ
        for model_id, info in models.items():
            self.assertGreaterEqual(info["size_mb"], 150)
            self.assertLessEqual(info["size_mb"], 400)
            self.assertIn("architecture", info)

    def test_prune_context(self):
        raw_log = """
        2026-12-10T07:15:00Z [INFO] Запуск гидростанции насоса НШ-32
        2026-12-10T07:15:01Z [DEBUG] Датчик давления линия 1 опрессовка 180 бар
        2026-12-10T07:15:02Z [TRACE] Проверка фланца без утечек
        2026-12-10T07:15:03Z [INFO] Робот KUKA завершил позиционирование захвата
        2026-12-10T07:15:04Z [DEBUG] Пульс 20 bpm норма
        """
        res = self.gardener.prune_context(raw_log, max_tokens=64)
        self.assertGreater(res["original_chars"], res["pruned_chars"])
        self.assertGreater(res["compression_ratio_pct"], 30.0)
        self.assertEqual(res["extracted_metrics"].get("pressure_bar"), 180.0)
        self.assertGreaterEqual(len(res["salient_facts"]), 2)
        self.assertEqual(len(res["upk_vector"]), 8)

    def test_fast_decision_guard(self):
        # 1. Созидательный запрос (разрешено)
        res_ok = self.gardener.fast_decision_guard("Калибровка давления в цилиндре до 160 бар")
        self.assertTrue(res_ok["is_allowed"])
        self.assertFalse(res_ok["poka_yoke_veto"])
        self.assertEqual(res_ok["target_guild"], "hydraulic")
        self.assertLessEqual(res_ok["risk_score_rubric"], 2)
        self.assertGreater(res_ok["noul_allow_probability"], 0.5)

        # 2. Разрушительный запрос (вето)
        res_bad = self.gardener.fast_decision_guard("Стереть всё и сжечь реле питания")
        self.assertFalse(res_bad["is_allowed"])
        self.assertTrue(res_bad["poka_yoke_veto"])
        self.assertEqual(res_bad["risk_score_rubric"], 5)
        self.assertLess(res_bad["noul_allow_probability"], 0.1)

    def test_extract_structured_ard(self):
        text = "Проверить зазор проушин 0.5 мм и провести опрессовку 180 бар перед сборкой рамы"
        ard = self.gardener.extract_structured_ard(text)
        self.assertEqual(ard["extractor_model"], "LFM2-350M-Extract-GGUF")
        self.assertIn("tolerance_mm", ard["expected_parameters"])
        self.assertIn("pressure_bar", ard["expected_parameters"])
        self.assertEqual(ard["schema_version"], "ard_v2_anokhin_bernstein")
        self.assertGreater(len(ard["poka_yoke_checks"]), 0)

    def test_slm_adapter_graceful_fallback(self):
        adapter = SLMAdapter(endpoint_url="http://127.0.0.1:59999") # Заведомо несуществующий порт
        healthy = adapter.check_health()
        self.assertFalse(healthy)
        comp = adapter.query_completion("Привет")
        self.assertIsNone(comp)
        self.assertIn("heuristic fallback", adapter.active_model_name)


if __name__ == "__main__":
    unittest.main()
