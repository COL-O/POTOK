#!/usr/bin/env python3
"""
matryoshka4/organism/test_clickhouse_multidimensional.py — Тесты многомерного аналитического ядра ClickHouse (chdb)
Проверяет создание OLAP гиперкуба, вставку телеметрии, агрегаты, срез (slicing) и векторный поиск SIMD.
"""

import unittest
import json
from pathlib import Path
import sys

_M4_DIR = Path(__file__).resolve().parent.parent
if str(_M4_DIR) not in sys.path:
    sys.path.insert(0, str(_M4_DIR))
_ORG_DIR = Path(__file__).resolve().parent
if str(_ORG_DIR) not in sys.path:
    sys.path.insert(0, str(_ORG_DIR))

from organism.clickhouse_multidimensional import clickhouse_engine


class TestClickHouseMultidimensional(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = clickhouse_engine

    def test_hypercube_ingestion_and_count(self):
        """Проверка вставки многомерной точки телеметрии в ClickHouse MergeTree.

        Считаем только строки ЭТОЙ вставки: общий count() ловит чужие
        параллельные записи живого контура (телеметрия идёт в ту же таблицу)
        — на машине сборщика и в рабочей копии это давало флейк ±1.
        """
        marker = ("SELECT count() FROM potok.organism_hypercube "
                  "WHERE organ_id = 'BIOELECTRIC_CORTEX' "
                  "AND phi_max = 5.25 AND v_mem = -55.0")
        initial_count = json.loads(
            self.engine.execute_sql(marker, "JSON"))["data"][0]["count()"]

        self.engine.ingest_telemetry_point(
            plan_id=3,
            guild_id=2,
            organ_id="BIOELECTRIC_CORTEX",
            trit_state=1,
            coords=(1.5, 2.5, 3.5),
            v_mem=-55.0,
            phi_max=5.25,
            synergy=2.45,
            redundancy=1.10,
            vfe=0.38,
            hydraulic_pressure=180.2,
            cnc_vibration=31.4,
            temperature=36.6,
            swarm_iq=155.0,
            hypervector=[1, 0, -1, 1],
            semantic_embedding=[0.1111, 0.2222, 0.3333, 0.4444, 0.5555, 0.6666, 0.7777, 0.8888]
        )
        new_count = json.loads(
            self.engine.execute_sql(marker, "JSON"))["data"][0]["count()"]
        self.assertEqual(new_count, initial_count + 1)

    def test_multidimensional_slicing(self):
        """Проверка среза (Slice & Dice) по осям Plan и Guild."""
        self.engine.ingest_telemetry_point(
            plan_id=7, guild_id=4, organ_id="COMMONS_CORE", trit_state=0,
            coords=(0.0, 0.0, 10.0), v_mem=-54.8, phi_max=6.10, synergy=3.0, redundancy=1.0,
            vfe=0.30, hydraulic_pressure=179.8, cnc_vibration=28.0, temperature=37.0, swarm_iq=160.0,
            hypervector=[0, 1, 1, -1], semantic_embedding=[0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1]
        )

        slice_p7 = self.engine.query_multidimensional_slice(plan_id=7, limit=10)
        self.assertIn("data", slice_p7)
        self.assertGreaterEqual(len(slice_p7["data"]), 1)
        self.assertEqual(slice_p7["data"][0]["plan_id"], 7)

    def test_olap_rollups_aggregation(self):
        """Проверка группировки и вычисления средних по гиперкубу."""
        aggs = self.engine.query_hypercube_aggregations()
        self.assertIn("data", aggs)
        self.assertGreaterEqual(len(aggs["data"]), 1)
        sample = aggs["data"][0]
        self.assertIn("avg_v_mem", sample)
        self.assertIn("avg_phi", sample)
        self.assertIn("grokking_ratio", sample)

    def test_simd_vector_distance_search(self):
        """Проверка векторного поиска по cosineDistance в ClickHouse."""
        target_vec = [0.1111, 0.2222, 0.3333, 0.4444, 0.5555, 0.6666, 0.7777, 0.8888]
        search_res = self.engine.vector_semantic_similarity_search(target_vec, top_k=3)
        self.assertIn("data", search_res)
        self.assertGreaterEqual(len(search_res["data"]), 1)
        # Ближайший вектор должен иметь минимальное косинусное расстояние ~ 0.0
        best_match = search_res["data"][0]
        self.assertLess(best_match["cosine_distance"], 0.05)


if __name__ == "__main__":
    unittest.main()
