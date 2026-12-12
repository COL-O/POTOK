#!/usr/bin/env python3
"""Тесты картографической системы (cartograph): карта, план, логистика."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import networkx as nx
from flask import Flask

import cartograph
from cartograph import (cartograph_bp, build_map, plan, logistics,
                        map_card, stitch)


class TestCartograph(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.register_blueprint(cartograph_bp)
        self.client = app.test_client()

    def test_map_is_connected(self):
        """Карта связна: есть узлы, рёбра и мосты между компонентами."""
        g = build_map()
        self.assertGreaterEqual(g.number_of_nodes(), 8)   # посев space4d
        self.assertGreater(g.number_of_edges(), 0)
        self.assertTrue(nx.is_connected(g))

    def test_plan_uses_graph_not_straight_line(self):
        """План organism → hub идёт через узлы карты (прямого ребра нет)."""
        res = plan("organism", "hub")
        self.assertEqual(res["path"][0], "organism")
        self.assertEqual(res["path"][-1], "hub")
        self.assertGreater(res["hops"], 1)
        self.assertGreater(res["distance"], 0)
        self.assertEqual(len(res["waypoints"]), res["hops"] + 1)

    def test_plan_unknown_node(self):
        with self.assertRaises(KeyError):
            plan("organism", "нет_такого")

    def test_logistics_visits_all_stops_once(self):
        stops = ["organism", "hub", "cozodb", "silero"]
        res = logistics(stops)
        self.assertEqual(sorted(res["order"]), sorted(stops))
        self.assertEqual(len(res["order"]), len(stops))
        self.assertGreater(res["total_distance"], 0)
        self.assertIn(res["solver"], ("OR-Tools", "nearest-neighbor"))
        # матрица расстояний симметрична и нулевая на диагонали
        m = res["matrix"]
        self.assertEqual(len(m), len(stops))
        for i in range(len(stops)):
            self.assertEqual(m[i][i], 0)

    def test_route_endpoints(self):
        r = self.client.get("/api/route/map")
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertEqual(d["engine"], "networkx+ortools")
        self.assertTrue(d["connected"])

        r = self.client.post("/api/route/plan", json={
            "from": "organism", "to": "hub"})
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertTrue(d["ok"])
        self.assertEqual(d["path"][0], "organism")

        r = self.client.post("/api/route/plan", json={
            "from": "organism", "to": "нет_такого"})
        self.assertEqual(r.status_code, 404)

        r = self.client.post("/api/route/logistics", json={
            "stops": ["sfera", "cola", "hub"]})
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertTrue(d["ok"])
        self.assertEqual(sorted(d["order"]), ["cola", "hub", "sfera"])

        r = self.client.post("/api/route/logistics", json={"stops": []})
        self.assertEqual(r.status_code, 400)


class TestMapCardAndStitch(unittest.TestCase):
    """Текст 5: карта-карточка (сжатие) и стыковка (loop closure)."""

    def test_map_card_compact_and_fingerprint(self):
        c1 = map_card()
        c2 = map_card()
        # отпечаток в нано-коде: 64 трита -> 32 hex, детерминированный
        self.assertEqual(c1["card_bytes"], 32)
        self.assertEqual(c1["card"], c2["card"])
        # компактный JSON легче полного
        self.assertLess(c1["json_compact_bytes"], c1["json_full_bytes"])

    def test_stitch_recovers_transform(self):
        # локальная комната второго дрона: поворот 90° + сдвиг
        loc = [[0, 0, 0], [1000, 0, 0], [1000, 800, 0], [0, 800, 0]]
        Rz = [[0, -1, 0], [1, 0, 0], [0, 0, 1]]
        t = [50000, -20000, 300]

        def to_global(p):
            return [Rz[i][0] * p[0] + Rz[i][1] * p[1] + Rz[i][2] * p[2] + t[i]
                    for i in range(3)]

        pairs = [{"local": loc[i], "global": to_global(loc[i])}
                 for i in range(3)]
        res = stitch(pairs)
        self.assertLess(res["rms"], 1.0)
        self.assertEqual(res["inliers"], 3)
        self.assertEqual(res["translation"], [50000.0, -20000.0, 300.0])
        # 4-я точка фрагмента после сшивки попадает в глобальную систему
        import numpy as np
        R = np.array(res["rotation"])
        tt = np.array(res["translation"])
        got = (np.array([loc[3]]) @ R.T + tt)[0]
        self.assertTrue(np.allclose(got, to_global(loc[3]), atol=1.0))

    def test_stitch_rejects_few_points(self):
        with self.assertRaises(ValueError):
            stitch([{"local": [0, 0, 0], "global": [0, 0, 0]},
                    {"local": [1, 0, 0], "global": [2, 0, 0]}])

    def test_stitch_rejects_hallucination(self):
        # местa не совпадают: геометрия не сходится -> отказ
        pairs = [
            {"local": [0, 0, 0], "global": [1000, 500, 0]},
            {"local": [100, 0, 0], "global": [0, 900, 0]},
            {"local": [0, 100, 0], "global": [700, 0, 400]},
            {"local": [100, 100, 0], "global": [10, 20, 900]},
        ]
        with self.assertRaises(ValueError):
            stitch(pairs, tol=5.0)

    def test_stitch_endpoint(self):
        app = Flask(__name__)
        app.register_blueprint(cartograph_bp)
        client = app.test_client()
        r = client.post("/api/route/stitch", json={"pairs": [
            {"local": [0, 0, 0], "global": [0, 0, 0]}]})
        self.assertEqual(r.status_code, 422)
        r = client.get("/api/route/map-card")
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertTrue(d["ok"])
        self.assertEqual(d["card_bytes"], 32)
        self.assertGreater(d["compression_ratio"], 1.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
