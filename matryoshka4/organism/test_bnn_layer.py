#!/usr/bin/env python3
"""Тесты очереди: BNN (XNOR + popcount, точная ±1-голова)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism.bnn_layer import (  # noqa: E402
    TASKS,
    bnn_bp,
    train_bnn,
    xnor_popcount,
)


class TestForward(unittest.TestCase):
    def test_xnor_popcount_known(self):
        bits = np.array([1, 0, 1], np.uint8)
        w = np.array([1, 1, 0], np.uint8)      # совпадения: 1 из3 → 2*1=2 ≤3
        self.assertEqual(xnor_popcount(bits, w), -1)
        w2 = np.array([1, 0, 0], np.uint8)     # совпадения: 2 из3 → 5 > 3
        self.assertEqual(xnor_popcount(bits, w2), 1)
        w3 = np.array([1, 0, 1], np.uint8)     # полное совпадение
        self.assertEqual(xnor_popcount(bits, w3), 1)


class TestTrain(unittest.TestCase):
    def test_xor_learned_and_deploy_exact(self):
        for seed in (0, 13, 26):
            r = train_bnn("xor", seed=seed)
            self.assertEqual(r["status"], "ok")
            self.assertEqual(r["acc"], 1.0)
            self.assertTrue(r["deploy_match"])   # XNOR-popcount = обучение

    def test_and_or(self):
        for task in ("and", "or"):
            r = train_bnn(task, hidden=8, seed=3)
            self.assertEqual(r["status"], "ok", msg=task)
            self.assertEqual(r["acc"], 1.0, msg=task)
            self.assertTrue(r["deploy_match"], msg=task)

    def test_parity3(self):
        r = train_bnn("parity3", seed=1)
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["acc"], 1.0)
        self.assertTrue(r["deploy_match"])

    def test_deterministic(self):
        a = train_bnn("xor", seed=7)
        b = train_bnn("xor", seed=7)
        self.assertEqual(a["pred"], b["pred"])
        self.assertEqual(a["seed"], b["seed"])
        self.assertEqual(a["solutions"], b["solutions"])

    def test_weights_binary(self):
        r = train_bnn("xor", seed=0)
        self.assertGreater(r["weights_bits"], 0)
        self.assertIn("1", "".join(map(str, r["pred"])))   # бинарные метки
        self.assertEqual(set(r["pred"]) | set(r["y"]), {0, 1})

    def test_unknown_task(self):
        r = train_bnn("нет-такой")
        self.assertEqual(r["status"], "unknown_task")
        self.assertIn("xor", r["tasks"])


class TestEndpoints(unittest.TestCase):
    def setUp(self):
        from flask import Flask
        app = Flask(__name__)
        app.register_blueprint(bnn_bp)
        self.c = app.test_client()

    def test_bnn_route(self):
        res = self.c.post("/api/nano/bnn", json={"task": "xor", "seed": 0})
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["acc"], 1.0)
        self.assertTrue(data["deploy_match"])

    def test_status_route(self):
        res = self.c.get("/api/nano/bnn/status")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("xor", data["tasks"])
        self.assertEqual(len(TASKS), 4)


if __name__ == "__main__":
    unittest.main()
