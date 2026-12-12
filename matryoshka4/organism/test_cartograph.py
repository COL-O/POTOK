#!/usr/bin/env python3
"""Тесты картографической системы (cartograph): карта, план, логистика."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import networkx as nx
from flask import Flask

import cartograph
from cartograph import cartograph_bp, build_map, plan, logistics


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
