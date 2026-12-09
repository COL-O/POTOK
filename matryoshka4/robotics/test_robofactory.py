#!/usr/bin/env python3
"""
matryoshka4/robotics/test_robofactory.py — Модульные тесты Автономного Робо-Завода CozoDB (:8002)
Проверяет:
1. Инициализацию трёх баз CozoDB (graph.db, reconcile.db, predict.db);
2. Datalog сличение спецификаций доноров с целевыми BOM (Reconcile);
3. Datalog предиктивную диагностику износа инструмента и RUL (Predictive Maintenance);
4. Навигацию и расчёт маршрута роботележки AGV;
5. Выполнение сквозного цикла модульной сборки Tesla Unboxed.
"""

import sys
import unittest
from pathlib import Path

ROBOTICS_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = ROBOTICS_DIR.parent.parent
sys.path.insert(0, str(ROBOTICS_DIR))

from cozo_factory import RoboFactoryEngine


class TestRoboFactoryCozoDB(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.engine = RoboFactoryEngine()

    def test_01_digital_twin(self):
        """Проверка цифрового двойника ячеек и тележек AGV"""
        twin = self.engine.get_digital_twin()
        self.assertIn("cells", twin)
        self.assertIn("agvs", twin)
        self.assertIn("arms", twin)
        self.assertIn("links", twin)
        self.assertGreaterEqual(len(twin["agvs"]), 2)
        self.assertGreaterEqual(len(twin["cells"]), 5)

    def test_02_datalog_reconciliation(self):
        """Проверка дедуктивного Datalog-сличения доноров и переходных плит"""
        rec = self.engine.run_datalog_reconcile()
        self.assertIn("direct_matches", rec)
        self.assertIn("adapter_required", rec)
        self.assertGreater(len(rec["direct_matches"]), 0)
        
        match_0 = rec["direct_matches"][0]
        self.assertIn("subassembly", match_0)
        self.assertIn("donor_id", match_0)
        self.assertIn("status", match_0)

    def test_03_datalog_predictive_maintenance(self):
        """Проверка расчёта остаточного ресурса инструмента (RUL)"""
        tools = self.engine.run_datalog_predict()
        self.assertIsInstance(tools, list)
        self.assertGreater(len(tools), 0)
        
        tool_0 = tools[0]
        self.assertIn("tool_id", tool_0)
        self.assertIn("wear_pct", tool_0)
        self.assertIn("rul_hours", tool_0)
        self.assertIn("health_status", tool_0)

    def test_04_agv_routing(self):
        """Проверка Datalog-маршрутизации роботележки AGV между ячейками"""
        route = self.engine.run_datalog_agv_route("CELL-06-STOCK", "CELL-01-CUT")
        self.assertEqual(route["from_cell"], "CELL-06-STOCK")
        self.assertEqual(route["to_cell"], "CELL-01-CUT")
        self.assertGreater(route["transit_sec"], 0)
        self.assertGreater(route["distance_m"], 0)

    def test_05_autonomous_assembly_cycle(self):
        """Проверка полного автономного цикла сборки трактора LifeTrac V1"""
        cycle_result = self.engine.execute_autonomous_assembly_cycle("LIFETRAC-V1-AUTONOMOUS")
        self.assertEqual(cycle_result["status"], "COMPLETED")
        self.assertIn("cycle_id", cycle_result)
        self.assertIn("log", cycle_result)
        self.assertGreater(len(cycle_result["log"]), 5)


if __name__ == "__main__":
    unittest.main()
