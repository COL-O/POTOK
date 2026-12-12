#!/usr/bin/env python3
"""Тесты машины Цетлина (tsetlin_machine, текст 17).

Лестничные автоматы (счётчики 1..2N), голосование клауз И/ИЛИ/НЕ
без градиентов и float в весах; проверка — вся таблица истинности 2^16
против скрытого правила (x2∧x5)∨(¬x9∧x12); извлечение правил строками.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np
from flask import Flask

from tsetlin_machine import (tsetlin_bp, run_all, TsetlinMachine,
                             make_data, true_term_sets)


class TestRuleRecovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = {s: run_all(seed=s)["rule"] for s in (0, 1, 2)}

    def test_recovers_hidden_rule_seed0(self):
        """Скрытое правило восстановлено: исчерпывающая точность ≥0.97
        против ВСЕЙ таблицы истинности и Jaccard ≥0.7."""
        r = self.res[0]
        self.assertTrue(r["recovered"], r)
        self.assertGreaterEqual(r["acc_exhaustive_vs_truth"], 0.97)
        self.assertGreaterEqual(r["best_jaccard"], 0.7)

    def test_beats_majority_all_seeds(self):
        """Сиды0–2: точность на всей таблице на35 п.п. выше majority."""
        maj = self.res[0]["acc_majority_baseline"]
        self.assertAlmostEqual(maj, 0.5625, places=3)
        for s in (0, 1, 2):
            self.assertGreater(self.res[s]["acc_exhaustive_vs_truth"],
                               maj + 0.35, f"seed={s}")

    def test_exact_clause_term2(self):
        """Из клауз класса1 извлекается точный терм ¬x9∧x12 (Jaccard1.0)."""
        self.assertGreaterEqual(self.res[0]["best_jaccard"], 1.0)
        self.assertEqual(self.res[0]["true_rule"], "(x2 ∧ x5) ∨ (¬x9 ∧ x12)")

    def test_interpretable_strings(self):
        """Правила — строки литералов «x12 ∧ ¬x9», без чисел с плавающей точкой."""
        r = self.res[0]
        for s in r["clauses_learned"]:
            self.assertNotIn(".", s)              # нет дробных весов
            self.assertNotIn("e", s.replace("x", ""))
            self.assertTrue(set(s.replace(" ∧ ", "")) <= set("¬x0123456789"),
                            s)

    def test_nano_bytes_no_floats(self):
        """Магазин — uint8, ровно512 Б (16 клауз ×32 литерала), ≤1 КБ."""
        r = self.res[0]
        self.assertEqual(r["state_bytes"], 512)
        self.assertLessEqual(r["state_bytes"], 1024)
        tm = TsetlinMachine(n_bits=16, n_clauses=16, s=2.0, T=8.0, seed=0)
        self.assertEqual(tm.st.dtype, np.uint8)
        self.assertFalse(np.issubdtype(tm.st.dtype, np.floating))


class TestMechanics(unittest.TestCase):
    def test_predict_binary(self):
        """Прогноз — бинарный вектор нужной длины."""
        Xtr, ytr, Xte, yte, _ = make_data(seed=3)
        tm = TsetlinMachine(n_bits=16, n_clauses=8, seed=3)
        tm.partial_fit(Xtr, ytr, epochs=2)
        p = tm.predict(Xte)
        self.assertEqual(p.shape, (len(Xte),))
        self.assertTrue(set(np.unique(p)) <= {0, 1})

    def test_deterministic_by_seed(self):
        """Одинаковый seed → одинаковые состояния (без случайности вне rng)."""
        Xtr, ytr, _, _, _ = make_data(seed=5)
        a = TsetlinMachine(n_bits=16, n_clauses=8, seed=5)
        b = TsetlinMachine(n_bits=16, n_clauses=8, seed=5)
        a.partial_fit(Xtr, ytr, epochs=2)
        b.partial_fit(Xtr, ytr, epochs=2)
        np.testing.assert_array_equal(a.st, b.st)

    def test_type2_blocks_false_alarm(self):
        """После обучения ложные срабатывания клауз класса1 на чужих
        примерах редки: точность на шумном тесте ≥0.9 (механика Типа II)."""
        r = run_all(seed=0)["rule"]
        self.assertGreaterEqual(r["acc_noisy_test"], 0.9)


class TestEndpoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app = Flask(__name__)
        app.register_blueprint(tsetlin_bp)
        cls.client = app.test_client()

    def test_get(self):
        resp = self.client.get("/api/nano/tsetlin?seed=0")
        self.assertEqual(resp.status_code, 200)
        j = resp.get_json()
        self.assertTrue(j["ok"])
        self.assertIn("Tsetlin", j["architecture"])
        self.assertTrue(j["rule"]["recovered"])

    def test_post(self):
        resp = self.client.post("/api/nano/tsetlin",
                                json={"seed": 0})
        self.assertEqual(resp.status_code, 200)
        j = resp.get_json()
        self.assertTrue(j["ok"])
        self.assertGreaterEqual(j["rule"]["acc_exhaustive_vs_truth"], 0.97)


if __name__ == "__main__":
    unittest.main(verbosity=2)
