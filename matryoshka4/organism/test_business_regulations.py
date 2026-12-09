#!/usr/bin/env python3
"""
test_business_regulations.py — Тесты Бизнес-Процессов и Регламентов Артели ПОТОК.
"""

import unittest
from matryoshka4.organism.business_regulations import business_regulations_engine

class TestBusinessRegulationsEngine(unittest.TestCase):
    def test_processes_registry(self):
        bps = business_regulations_engine.get_all_processes()
        self.assertEqual(len(bps), 10)
        bp_ids = [bp["id"] for bp in bps]
        self.assertIn("BP-01", bp_ids)
        self.assertIn("BP-05", bp_ids)
        self.assertIn("BP-10", bp_ids)

        bp3 = business_regulations_engine.get_process_by_id("BP-03")
        self.assertIsNotNone(bp3)
        self.assertIn("ezdxf", bp3["tools"][0])
        self.assertIn("+1", bp3["drakon_trit_mapping"])

    def test_sops_registry(self):
        sops = business_regulations_engine.get_all_sops()
        self.assertEqual(len(sops), 6)
        codes = [s["code"] for s in sops]
        self.assertIn("SOP-01", codes)
        self.assertIn("SOP-03", codes)
        self.assertIn("SOP-06", codes)

    def test_andon_cord_pull(self):
        res = business_regulations_engine.pull_andon_cord(
            station_id="STATION-TEST-01",
            reason="Тестовая остановка: перекос заготовки",
            reported_by="Тестер"
        )
        self.assertEqual(res["status"], "ANDON_TRIGGERED")
        self.assertEqual(res["event"]["drakon_trit"], -1)
        self.assertEqual(res["event"]["status"], "HALTED (-1)")

    def test_sociocratic_consent(self):
        # 1. Без возражений -> согласие (+1)
        res_ok = business_regulations_engine.check_sociocratic_consent(
            proposal_id="PROP-T1",
            title="Предложение 1",
            objections=[]
        )
        self.assertEqual(res_ok["decision_trit"], 1)
        self.assertIn("CONSENT_ACHIEVED", res_ok["status"])

        # 2. Незначительные возражения -> адаптация (0)
        res_adapt = business_regulations_engine.check_sociocratic_consent(
            proposal_id="PROP-T2",
            title="Предложение 2",
            objections=["Нужно уточнить график дежурств на выходные"]
        )
        self.assertEqual(res_adapt["decision_trit"], 0)
        self.assertIn("ADAPTATION_ROUND", res_adapt["status"])

        # 3. Нарушение КОНов -> вето (-1)
        res_veto = business_regulations_engine.check_sociocratic_consent(
            proposal_id="PROP-T3",
            title="Предложение 3",
            objections=["Нарушает КОН-00 о защите воли человека"]
        )
        self.assertEqual(res_veto["decision_trit"], -1)
        self.assertIn("VETO_OBJECTION", res_veto["status"])

    def test_operational_metrics(self):
        m = business_regulations_engine.get_operational_metrics()
        self.assertEqual(m["status"], "OPERATIONAL_HEALTH_EXCELLENT")
        self.assertEqual(m["total_business_processes"], 10)
        self.assertEqual(m["total_sops"], 6)

if __name__ == "__main__":
    unittest.main()
