#!/usr/bin/env python3
"""
matryoshka4/runtime/scripts/test_e2e_pipeline.py — Автоматический тест сквозного конвейера сборки LifeTrac V1
Проверяет все 9 этапов автономного цикла производства:
  1. ODK: Сбор доноров во дворе
  2. tb-core: Цифровые паспорта Catena-X & AAS v3.0
  3. InvenTree ERP: Складской учёт партий
  4. OFacT & CAD: Адаптивный подбор сборки и DXF адаптер
  5. CozoDB RoboFactory: 4-ячеечная сборка Tesla Unboxed
  6. OpenObserve: Гидротест 180 бар и OTLP-логи
  7. Поле Вернадского: Вживление событий (Цетлин, PINN, 200k GoKAN, CfC)
  8. LETS: Инвариант замкнутого клиринга Zero-Sum
  9. Action Cortex: Исполнительный контур осмысленных действий без LLM
"""

import sys
import unittest
import urllib.request
import json
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(WORKSPACE_ROOT / "matryoshka4"))


def http_get(url: str, auth: tuple = None, timeout: float = 3.0):
    headers = {"Content-Type": "application/json", "Host": "localhost"}
    if auth:
        import base64
        enc = base64.b64encode(f"{auth[0]}:{auth[1]}".encode()).decode()
        headers["Authorization"] = f"Basic {enc}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def http_post(url: str, data: dict, auth: tuple = None, timeout: float = 3.0):
    body = json.dumps(data).encode("utf-8")
    headers = {"Content-Type": "application/json", "Host": "localhost"}
    if auth:
        import base64
        enc = base64.b64encode(f"{auth[0]}:{auth[1]}".encode()).decode()
        headers["Authorization"] = f"Basic {enc}"
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


class TestE2EAssemblyPipeline(unittest.TestCase):

    def test_01_tbcore_health_and_passports(self):
        """ШАГ 1-2: tb-core доступен и регистрирует паспорта Catena-X"""
        res = http_get("http://127.0.0.1:3300/health")
        self.assertIn(res.get("status"), ["ok", "healthy"])
        
        passports = http_get("http://127.0.0.1:3300/api/v1/passports")
        self.assertIn("items", passports)
        self.assertGreaterEqual(passports.get("count", len(passports.get("items", []))), 3)

    def test_02_inventree_stock(self):
        """ШАГ 3: InvenTree ERP складской учет"""
        parts = http_get("http://127.0.0.1:8001/api/part/", auth=("admin", "admin123"))
        self.assertIsInstance(parts, list)
        self.assertGreaterEqual(len(parts), 3)

    def test_03_cozodb_robofactory_cycle(self):
        """ШАГ 4-5: CozoDB RoboFactory выполняет автономный цикл сборки"""
        cycle = http_post("http://127.0.0.1:8002/api/factory/run-cycle", {"product_code": "LIFETRAC-V1-AUTONOMOUS"})
        self.assertEqual(cycle.get("status"), "COMPLETED")
        self.assertIn("cycle_id", cycle)
        self.assertIn("log", cycle)
        self.assertGreaterEqual(len(cycle["log"]), 5)

    def test_04_openobserve_telemetry(self):
        """ШАГ 6: OpenObserve фиксирует телеметрию гидротеста"""
        rec = {
            "machine": "GVCS-LIFETRAC-V1",
            "test": "PRESSURE_TEST_180_BAR",
            "pressure_bar": 180.4,
            "status": "PASSED"
        }
        res = http_post("http://127.0.0.1:5080/api/default/potok_metrics/_json", rec)
        # OpenObserve возвращает код 200 или status ok
        self.assertTrue(isinstance(res, dict))

    def test_05_vernadsky_field_inoculation(self):
        """ШАГ 7: Поле Вернадского одобряет гидротест (Цетлин + PINN + GoKAN)"""
        res = http_post("http://127.0.0.1:8003/api/organism/vernadsky/actuate", {
            "program": "RoboFactory_CozoDB",
            "event": "FINAL_CERTIFICATION_LIFETRAC_V1",
            "data": {"pressure_bar": 180.4, "power_kw": 22.1}
        })
        self.assertTrue(res.get("field_approved"), f"Поле должно одобрить: {res}")
        self.assertEqual(res.get("tsetlin_verdict"), "PASSED")
        self.assertGreater(res.get("pinn_safety_factor", 0), 1.5)

    def test_06_lets_coop_balance(self):
        """ШАГ 8: Инвариант LETS Zero-Sum строго равен 0"""
        res = http_get("http://127.0.0.1:3300/api/v1/coop/balances")
        self.assertEqual(res.get("total_lets_sum"), 0)
        self.assertTrue(res.get("is_zero_sum"))

    def test_07_action_cortex_deliberate_cycle(self):
        """ШАГ 9: Исполнительный координатор выполняет осмысленное действие без LLM"""
        res = http_post("http://127.0.0.1:8003/api/organism/action/scenario", {"scenario": "weld_deviation"})
        self.assertEqual(res.get("status"), "DELIBERATE_ACTION_COMPLETED")
        self.assertIn("decision", res)
        self.assertIn("liquid_trajectory", res)
        self.assertIn("execution", res)
        self.assertLess(res.get("elapsed_ms", 100), 50.0)


if __name__ == "__main__":
    unittest.main()
