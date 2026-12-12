#!/usr/bin/env python3
"""Тесты иерархии уровней (hierarchy, текст 7)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask

from hierarchy import hierarchy_bp, run_level, status_table


class TestHierarchy(unittest.TestCase):
    def test_level1_reflex_measured(self):
        res = run_level(1, "мокрый стакан скользит")
        self.assertEqual(res["level"], 1)
        self.assertGreater(res["latency_ms"], 0)
        self.assertEqual(res["summary"]["module"], "nano_transductor")
        self.assertIn(res["verdict"], ("в пределах бюджета",
                                       res["verdict"]))

    def test_level2_space_measured(self):
        res = run_level(2, "стакан")
        self.assertEqual(res["summary"]["module"], "hdc.build_context")
        self.assertGreater(res["latency_ms"], 0)

    def test_level3_swarm_measured(self):
        res = run_level(3)
        self.assertEqual(res["summary"]["module"], "swarm_colony.deliberate")
        self.assertIsNotNone(res["summary"]["chosen"])
        self.assertGreater(res["latency_ms"], 0)

    def test_bad_level_rejected(self):
        with self.assertRaises(ValueError):
            run_level(4)

    def test_status_table_three_levels(self):
        table = status_table()
        self.assertEqual(len(table), 3)
        self.assertEqual([t["level"] for t in table], [1, 2, 3])
        for row in table:
            self.assertGreater(row["latency_median_ms"], 0)
            self.assertIn("budget_ms", row)
            self.assertIn(row["verdict"],
                          ("в пределах бюджета", row["verdict"]))

    def test_endpoints(self):
        app = Flask(__name__)
        app.register_blueprint(hierarchy_bp)
        client = app.test_client()

        r = client.post("/api/hierarchy/impulse",
                        json={"level": 1, "text": "скольжение"})
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertTrue(d["ok"])
        self.assertEqual(d["level"], 1)

        r = client.post("/api/hierarchy/impulse", json={"level": 9})
        self.assertEqual(r.status_code, 400)

        r = client.get("/api/hierarchy/status")
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertTrue(d["ok"])
        self.assertEqual(len(d["levels"]), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
