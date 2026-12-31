# -*- coding: utf-8 -*-
"""Проверки сличения Cozo и Python, а не доказательство смысла ответов.

Маленький JSON-граф здесь нужен только как ручной computational oracle:
ожидаемые пары посчитаны вручную. Он не заменяет реальные данные, holdout
или семантическую валидацию.
"""
from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

try:
    from .. import agent_brain
except ImportError:  # flat invocation from matryoshka4/
    import agent_brain

try:
    import pycozo  # noqa: F401
except ImportError:  # pragma: no cover — optional dependency in minimal env
    pycozo = None


def _small_scheme():
    """Ручной oracle: A↔B два ребра, A→C одно; A→A и FAM_A→A исключаем."""
    return {
        "nodes": [
            {"id": 1, "type": "module", "program": "a", "branch": "FAM_A"},
            {"id": 2, "type": "module", "program": "b", "branch": "FAM_B"},
            {"id": 3, "type": "module", "program": "c", "branch": "FAM_A"},
            {"id": 4, "type": "module", "program": "d", "branch": "FAM_C"},
            {"id": 5, "type": "service", "program": "svc"},
            {"id": 6, "type": "module", "program": "a_alias", "branch": "A"},
        ],
        "edges": [
            {"source": 1, "target": 2},
            {"source": 2, "target": 1},
            {"source": 1, "target": 3},
            {"source": 3, "target": 4},
            {"source": 4, "target": 5},
            {"source": 1, "target": 999},
            {"source": 1, "target": 6},  # FAM_A ↔ A: same family after norm
        ],
    }


class TestCrossFamilyReconciliation(unittest.TestCase):
    def test_directed_rows_are_combined_before_comparison(self):
        rows = [
            ["FAM_A", "FAM_B", 2],
            ["FAM_B", "FAM_A", 3],
            ["FAM_A", "FAM_C", 1],
            ["FAM_A", "A", 4],  # same family after normalization
        ]
        self.assertEqual(agent_brain.normalize_cross_rows(rows), {
            ("A", "B"): 5,
            ("A", "C"): 1,
        })

    def test_python_oracle_matches_hand_count(self):
        self.assertEqual(agent_brain.python_cross_families(_small_scheme()), {
            ("A", "B"): 2,
            ("A", "C"): 1,
        })

    @unittest.skipIf(pycozo is None, "pycozo is not installed")
    def test_cozo_and_python_match_hand_oracle_in_memory(self):
        result = agent_brain.compare_cross_families(_small_scheme())
        self.assertTrue(result["same"], result["diff"])
        self.assertEqual(result["python"], {("A", "B"): 2, ("A", "C"): 1})
        self.assertEqual(result["cozo"], result["python"])
        self.assertEqual(result["pairs"], 2)
        self.assertEqual(result["edges"], 3)
        self.assertEqual(result["cozo_raw_rows"], 4)
        self.assertEqual(result["validation_scope"],
                         "same-snapshot computational comparison only")

    @unittest.skipIf(pycozo is None, "pycozo is not installed")
    def test_mismatch_is_visible_instead_of_being_hidden(self):
        with patch.object(agent_brain, "python_cross_families",
                          return_value={("A", "B"): 99}):
            result = agent_brain.compare_cross_families(_small_scheme())
        self.assertFalse(result["same"])
        self.assertEqual(result["diff"][("A", "B")], (2, 99))
        self.assertIn(("A", "C"), result["diff"])

    @unittest.skipIf(pycozo is None, "pycozo is not installed")
    def test_empty_snapshot_is_not_a_passing_comparison(self):
        with self.assertRaisesRegex(ValueError, "пуст"):
            agent_brain.compare_cross_families({"nodes": [], "edges": []})

    def test_failed_computation_returns_honest_zero(self):
        output = io.StringIO()
        with patch.object(agent_brain, "compare_cross_families",
                          side_effect=RuntimeError("test failure")):
            with redirect_stdout(output):
                passed = agent_brain.bench()
        self.assertFalse(passed)
        self.assertIn("СТАТУС 0", output.getvalue())
        self.assertIn("Демонстрационный результат не подставляется",
                      output.getvalue())

    def test_cli_returns_failure_when_bench_fails(self):
        with patch.object(agent_brain, "bench", return_value=False):
            self.assertEqual(agent_brain.main(["bench"]), 1)

    @unittest.skipIf(pycozo is None, "pycozo is not installed")
    def test_committed_scheme_has_explicit_expected_result(self):
        # Canonical snapshot in this branch. If the scheme is intentionally
        # regenerated, update this oracle together with the comparison report.
        scheme = json.loads(agent_brain.SCHEME.read_text(encoding="utf-8"))
        result = agent_brain.compare_cross_families(scheme)
        self.assertTrue(result["same"], result["diff"])
        self.assertEqual(result["pairs"], 27)
        self.assertEqual(result["edges"], 238)
        self.assertEqual(result["cozo_edges"], 238)
        self.assertEqual(result["diff"], {})
        self.assertEqual(result["python"][("СЛУЖБЫ", "ХОЛОБИОНТ")], 24)
        self.assertEqual(result["python"][("КОНВЕЙЕР-КНИГА", "ЯДРО")], 15)


if __name__ == "__main__":
    unittest.main(verbosity=2)
