"""
Юнит-тесты для Садовода Поля (Gardener Gateway)
(matryoshka4/organism/gardener_gateway.py).
"""

import unittest
from typing import Dict, Any

try:
    from organism.gardener_gateway import gardener_gateway, GardenerGateway
except ModuleNotFoundError:
    from matryoshka4.organism.gardener_gateway import gardener_gateway, GardenerGateway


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


if __name__ == "__main__":
    unittest.main()
