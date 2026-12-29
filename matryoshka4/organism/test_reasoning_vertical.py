# -*- coding: utf-8 -*-
"""Регрессии вертикального среза «рассуждение из явных данных».

Главное — не только формула/клависулы, но и честность стыка: данные берутся
из JSON, проверка — на holdout, а при нехватке данных не включается демо.
"""
from __future__ import annotations

import unittest

import numpy as np
from flask import Flask

try:
    from .reasoning_vertical import answer_from_data
    from .nature_bridge import synthesize_answer
    from .book_parser import book_bp
except ImportError:  # pragma: no cover — flat invocation
    from reasoning_vertical import answer_from_data
    from nature_bridge import synthesize_answer
    from book_parser import book_bp


def _numeric_payload(n: int = 48) -> dict:
    """Своя тестовая выборка, а не make_sensor_data/demo_gmdh."""
    rng = np.random.default_rng(4)
    x1 = rng.uniform(-1.0, 1.0, n)
    x2 = rng.uniform(-1.0, 1.0, n)
    y = 1.0 + 2.0 * x1 + 0.5 * x2 + 0.3 * x1 * x2
    return {
        "kind": "numeric",
        "seed": 0,
        "observations": [
            {"x1": float(a), "x2": float(b), "y": float(c)}
            for a, b, c in zip(x1, x2, y)
        ],
    }


def _rule_payload(n: int = 60) -> dict:
    """AND(x1,x3): обе метки присутствуют, majority-базис не идеален."""
    rng = np.random.default_rng(2)
    X = rng.integers(0, 2, size=(n, 3))
    y = ((X[:, 0] == 1) & (X[:, 2] == 1)).astype(int)
    return {
        "kind": "rule",
        "seed": 0,
        "feature_names": ["a", "b", "c"],
        "examples": [
            {"features": [int(v) for v in row], "label": int(label)}
            for row, label in zip(X, y)
        ],
    }


class TestNumericVertical(unittest.TestCase):
    def test_gmdh_uses_supplied_data_and_holdout(self):
        out = synthesize_answer("Как по моим замерам построить формулу?",
                                data=_numeric_payload())
        self.assertEqual(out["status"], "numeric", out.get("answer"))
        self.assertEqual(out["operator"]["name"], "gmdh")
        self.assertTrue(out["operator"]["called"])
        self.assertEqual(out["metrics"]["data_source"], "user-supplied")
        self.assertGreater(out["metrics"]["n_validation"], 0)
        self.assertTrue(out["metrics"]["supported_on_holdout"])
        self.assertLess(out["metrics"]["mse_validation"],
                        out["metrics"]["mse_linear_baseline"])
        self.assertIn("x1", out["answer"])
        self.assertIn("не доказанный", out["answer"])
        self.assertIn("пользовательские замеры",
                      out["contract"]["provenance"])
        # Это не внешняя валидация и не демонстрационный true_law.
        self.assertIsNone(out["contract"]["verification"]["tier1"])
        self.assertNotIn("true_law", out)

    def test_explicit_validation_is_not_mixed_with_training(self):
        payload = _numeric_payload(40)
        validation = _numeric_payload(8)
        payload["validation"] = validation["observations"]
        out = answer_from_data("Проверь на Separate data", payload)
        self.assertEqual(out["metrics"]["n_train"], 40)
        self.assertEqual(out["metrics"]["n_validation"], 8)

    def test_columnar_numeric_input_is_supported(self):
        rows = _numeric_payload()["observations"]
        payload = {
            "kind": "numeric",
            "x1": [r["x1"] for r in rows],
            "x2": [r["x2"] for r in rows],
            "y": [r["y"] for r in rows],
        }
        out = answer_from_data("Колонки", payload)
        self.assertEqual(out["status"], "numeric", out.get("metrics"))
        self.assertEqual(out["metrics"]["n_train"] +
                         out["metrics"]["n_validation"], len(rows))

    def test_too_few_rows_is_honest_zero_not_demo(self):
        payload = _numeric_payload(4)
        out = answer_from_data("Считай", payload)
        self.assertEqual(out["status"], "hypothesis")
        self.assertFalse(out["operator"]["called"])
        self.assertIn("Статус 0", out["answer"])
        self.assertIn("Демонстрационные данные не подставляются",
                      out["answer"])
        self.assertEqual(out["contract"]["confidence"], 0.0)

    def test_non_finite_value_is_rejected(self):
        payload = _numeric_payload(12)
        payload["observations"][0]["y"] = float("nan")
        out = answer_from_data("Считай", payload)
        self.assertEqual(out["status"], "hypothesis")
        self.assertIn("конечным", out["metrics"]["error"])


class TestRuleVertical(unittest.TestCase):
    def test_tsetlin_extracts_readable_rule_from_examples(self):
        out = synthesize_answer("Какое правило по моим примерам?",
                                data=_rule_payload())
        self.assertEqual(out["status"], "rule", out.get("answer"))
        self.assertEqual(out["operator"]["name"], "tsetlin")
        self.assertTrue(out["operator"]["called"])
        self.assertEqual(out["metrics"]["feature_names"], ["a", "b", "c"])
        self.assertGreater(out["metrics"]["accuracy_validation"],
                           out["metrics"]["baseline_accuracy"])
        self.assertIn("a", out["answer"])
        self.assertIn("класс", out["answer"])
        self.assertIn("пользовательские примеры",
                      out["contract"]["provenance"])
        self.assertIsNone(out["contract"]["verification"]["tier1"])

    def test_columnar_rule_input_is_supported(self):
        rows = _rule_payload()["examples"]
        payload = {
            "kind": "rule",
            "feature_names": ["a", "b", "c"],
            "features": [r["features"] for r in rows],
            "labels": [r["label"] for r in rows],
        }
        out = answer_from_data("Колонки правил", payload)
        self.assertEqual(out["status"], "rule", out.get("metrics"))
        self.assertEqual(out["metrics"]["feature_names"], ["a", "b", "c"])

    def test_single_class_cannot_invent_a_rule(self):
        payload = {
            "kind": "rule",
            "examples": [
                {"features": [i % 2, (i // 2) % 2], "label": 0}
                for i in range(8)
            ],
        }
        out = answer_from_data("Какое правило?", payload)
        self.assertEqual(out["status"], "hypothesis")
        self.assertFalse(out["operator"]["called"])
        self.assertIn("оба класса", out["metrics"]["error"])

    def test_explicit_rule_validation_uses_same_feature_names(self):
        payload = _rule_payload(40)
        payload["validation_examples"] = [
            {"features": [0, 0, 0], "label": 0},
            {"features": [1, 0, 1], "label": 1},
        ]
        out = answer_from_data("Какое правило?", payload)
        self.assertNotIn("error", out["metrics"])
        self.assertEqual(out["metrics"]["n_train"], 40)
        self.assertEqual(out["metrics"]["n_validation"], 2)

    def test_validation_feature_names_must_match(self):
        payload = _rule_payload(40)
        payload["validation_examples"] = [
            {"features": [0, 1], "label": 0},
            {"features": [1, 0], "label": 1},
        ]
        # Исходные имена a,b,c не совпадают с двумерными validation.
        out = answer_from_data("Какое правило?", payload)
        self.assertEqual(out["status"], "hypothesis")
        self.assertIn("feature", out["metrics"]["error"])


class TestExplanationAndHttp(unittest.TestCase):
    def test_explain_is_opt_in_and_uses_registry(self):
        plain = synthesize_answer("Который час?")
        self.assertNotIn("Как ответ собран", plain["answer"])
        explained = synthesize_answer("Который час?", explain=True)
        self.assertEqual(explained["reasoning"]["knowledge_type"], "clock")
        self.assertIn("method_registry", {
            step.get("module") for step in explained["reasoning"]["steps"]
        })
        self.assertIn("Как ответ собран", explained["answer"])

    def test_bridge_accepts_explicit_numeric_data(self):
        app = Flask(__name__)
        app.register_blueprint(book_bp)
        client = app.test_client()
        response = client.post("/api/nano/bridge/answer", json={
            "question": "Как по данным?",
            "data": _numeric_payload(),
        })
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["status"], "numeric")
        self.assertEqual(body["operator"]["name"], "gmdh")
        self.assertEqual(body["metrics"]["data_source"], "user-supplied")

    def test_service_fields_do_not_switch_ordinary_chat_to_data_mode(self):
        app = Flask(__name__)
        app.register_blueprint(book_bp)
        client = app.test_client()
        response = client.post("/api/nano/bridge/answer", json={
            "question": "Который час?", "seed": 7, "type": "clock",
        })
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["status"], "fact")
        self.assertEqual(body["operator"]["name"], "system_clock")

    def test_chat_does_not_reuse_data_from_session_history(self):
        app = Flask(__name__)
        app.register_blueprint(book_bp)
        client = app.test_client()
        first = client.post("/api/nano/chat", json={
            "message": "Как по данным?", "data": _numeric_payload(12),
            "session_id": "reasoning-test",
        })
        self.assertEqual(first.status_code, 200)
        second = client.post("/api/nano/chat", json={
            "message": "Абракадабра дзынь-фьююю",
            "session_id": "reasoning-test",
        })
        self.assertEqual(second.status_code, 200)
        self.assertNotEqual(second.get_json().get("status"), "numeric")
        self.assertNotIn("Формула: n", second.get_json().get("answer", ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)
