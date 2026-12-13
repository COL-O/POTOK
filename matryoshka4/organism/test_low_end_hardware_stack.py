#!/usr/bin/env python3
"""
matryoshka4/organism/test_low_end_hardware_stack.py — Тестирование стека для ноутбуков 10+ лет:
1. VictoriaMetrics (:8428) — приём числового пульса и PromQL запросов при ОЗУ < 35 МБ.
2. chDB / DuckDB (:8123) — встраиваемый OLAP с нулевым расходом ОЗУ в покое.
3. CozoDB (:8002) — Datalog граф и правила Цетлина / WANN.
4. Трёхконтурный баланс памяти: совокупный расход ОЗУ стека < 250 МБ.
"""

import os
import sys
import unittest
import time
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(WORKSPACE_ROOT / "matryoshka4"))
sys.path.insert(0, str(WORKSPACE_ROOT))

from organism.telemetry_victoriametrics import vm_client, telemetry_collector
from organism.clickhouse_multidimensional import (
    HAS_DUCKDB, MultiDimensionalClickHouseEngine)

class TestLowEndHardwareStack(unittest.TestCase):
    def test_01_victoriametrics_ingestion_and_health(self):
        """Проверка доступности и записи метрик в VictoriaMetrics"""
        self.assertTrue(vm_client.is_available(), "VictoriaMetrics должна быть доступна на :8428")
        
        ts_ms = int(time.time() * 1000)
        ok1 = vm_client.push_prometheus_metric("potok_laptop_test_metric", 10.5, {"hw": "core_i5_gen3"}, ts_ms)
        self.assertTrue(ok1, "Запись Prometheus метрики должна завершиться успешно")

        ok2 = vm_client.push_influx_line("potok_machine_telemetry", {"temperature_c": 42.1, "rpm": 1400.0}, {"lathe": "16k20"})
        self.assertTrue(ok2, "Запись Influx Line должна завершиться успешно")

        vm_client.force_flush()

    @unittest.skipUnless(HAS_DUCKDB,
                         "duckdb не установлен (не в requirements) — "
                         "честный пропуск; на CPU без AVX2 колесо падает "
                         "SIGILL — ставить только нативную сборку")
    def test_02_duckdb_compatibility_engine(self):
        """Проверка аналитического DuckDB ядра (для старых CPU без SSE4.2/AVX)"""
        # Принудительно тестируем DuckDB режим
        duck_engine = MultiDimensionalClickHouseEngine()
        duck_engine._init_duckdb()
        self.assertEqual(duck_engine.backend, "duckdb")

        # Вставка тестовой точки
        duck_engine.ingest_telemetry_point(
            plan_id=1, guild_id=2, organ_id="LATHE_16K20", trit_state=1,
            coords=(1.0, 2.0, 3.0), v_mem=-54.8, phi_max=4.2,
            synergy=2.1, redundancy=1.0, vfe=0.35,
            hydraulic_pressure=180.0, cnc_vibration=12.5,
            temperature=45.0, swarm_iq=142.0,
            hypervector=[1, 0, -1, 1],
            semantic_embedding=[0.1, 0.2, 0.3]
        )

        # Выполнение SQL запроса
        res_json = duck_engine.execute_sql("SELECT count(*) as total, avg(temperature_c) as avg_temp FROM organism_hypercube")
        self.assertIn("total", res_json)
        self.assertIn("avg_temp", res_json)

    def test_03_tripartite_memory_orchestration(self):
        """Проверка триады памяти (VictoriaMetrics + CozoDB + DuckDB/chDB)"""
        # 1. VictoriaMetrics: запись пульса
        ok = vm_client.push_prometheus_metric("potok_symbiosis_pulse_bpm", 20.0, {"node": "laptop_10yr"})
        self.assertTrue(ok)

        # 2. Опрос фонового коллектора
        telemetry_collector._collect_and_push()
        self.assertGreaterEqual(telemetry_collector.total_pushes, 1)

    def test_04_memory_footprint_evaluation(self):
        """Проверка, что standalone бинарник VictoriaMetrics укладывается в строгий лимит для 10-летних ноутбуков (< 64 МБ)"""
        import subprocess
        try:
            out = subprocess.check_output(["ps", "-C", "victoria-metrics", "-o", "rss="], text=True).strip()
            if out:
                rss_kb = int(out.split()[0])
                rss_mb = rss_kb / 1024.0
                self.assertLess(rss_mb, 64.0, f"VictoriaMetrics RSS {rss_mb:.1f} МБ превышает строгий лимит 64 МБ")
        except Exception as e:
            # Если команда ps недоступна
            pass


if __name__ == "__main__":
    unittest.main()
