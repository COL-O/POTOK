#!/usr/bin/env python3
"""
matryoshka4/organism/test_fractal_matryoshka.py — Модульные тесты 10 Вложенных Матрёшек Фрактальных Вычислений.

Проверяет:
1. 10 уровней фрактальной иерархии (от кванта смысла M1 до КОНа Единства M10);
2. Степени тройки масштабирования: lambda_k = 3^(k-1) (1..19683);
3. Фрактальное дыхание (Top-Down проекция смысла и Bottom-Up агрегация бытия);
4. Расчёт фрактального резонанса когерентности целого;
5. Троичные вердикты трилеммы Брусенцова на всех 10 масштабах;
6. REST API эндпоинты drakon4d_runtime.
"""

import sys
import unittest
from pathlib import Path
from flask import Flask

ORGANISM_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = ORGANISM_DIR.parent.parent
sys.path.insert(0, str(ORGANISM_DIR))

from fractal_matryoshka import (
    FractalMatryoshkaHierarchy, NestedMatryoshkaLevel,
    TRIT_NEG, TRIT_NUL, TRIT_POS
)
from drakon4d_runtime import drakon4d_bp


class TestFractalMatryoshka(unittest.TestCase):

    def setUp(self):
        self.hierarchy = FractalMatryoshkaHierarchy()
        app = Flask(__name__)
        app.register_blueprint(drakon4d_bp)
        self.client = app.test_client()

    def test_01_ten_nested_levels_structure(self):
        """Проверка структуры 10 вложенных матрёшек и степеней тройки 3^k"""
        levels = self.hierarchy.levels
        self.assertEqual(len(levels), 10)

        expected_scales = [1, 3, 9, 27, 81, 243, 729, 2187, 6561, 19683]
        for idx, lvl in enumerate(levels):
            k = idx + 1
            self.assertEqual(lvl.level_idx, k)
            self.assertEqual(lvl.scale, 3 ** (k - 1))
            self.assertEqual(lvl.scale, expected_scales[idx])
            self.assertGreaterEqual(lvl.fractal_dimension, 2.0)
            self.assertLessEqual(lvl.fractal_dimension, 2.6)

    def test_02_full_harmony_fractal_breathing(self):
        """Проверка режима полной фрактальной гармонии (все 10 тритов = +1)"""
        # Высокие показатели телеметрии (> 0.85 на всех уровнях)
        high_telemetry = [0.92] * 10
        res = self.hierarchy.evaluate_fractal_breathing(sensory_inputs=high_telemetry)
        
        self.assertEqual(res["status"], "COMPLETED")
        self.assertEqual(res["grand_trit"], TRIT_POS)
        self.assertEqual(res["grand_trit_symbol"], "+")
        self.assertAlmostEqual(res["resonance_coherence"], 1.0, places=2)
        self.assertIn("ПОЛНАЯ ФРАКТАЛЬНАЯ ГАРМОНИЯ", res["grand_status"])
        self.assertEqual(len(res["matryoshkas"]), 10)
        
        for m in res["matryoshkas"]:
            self.assertEqual(m["trit"], TRIT_POS)
            self.assertEqual(m["x_offset"], 0)

    def test_03_adaptation_matryoshka_flow(self):
        """Проверка режима адаптации (промежуточные значения 0.5 - 0.7 -> трит = 0)"""
        # Уровень M5 (станок) требует адаптера, остальные в норме
        telemetry = [0.92] * 10
        telemetry[4] = 0.60  # Уровень M5: Робо-ячейка
        
        res = self.hierarchy.evaluate_fractal_breathing(sensory_inputs=telemetry)
        self.assertEqual(res["grand_trit"], TRIT_NUL)
        self.assertEqual(res["grand_trit_symbol"], "0")
        self.assertIn("АДАПТАЦИЯ", res["grand_status"])
        self.assertEqual(res["matryoshkas"][4]["trit"], TRIT_NUL)
        self.assertEqual(res["matryoshkas"][4]["x_offset"], 1)

    def test_04_veto_fractal_interlock(self):
        """Проверка режима вето при критическом сбое на микро-уровне (M1 = -1)"""
        # Квантовый сбой на микро-уровне M1
        telemetry = [0.92] * 10
        telemetry[0] = 0.15  # Критический срыв трита M1
        
        res = self.hierarchy.evaluate_fractal_breathing(sensory_inputs=telemetry)
        self.assertEqual(res["grand_trit"], TRIT_NEG)
        self.assertEqual(res["grand_trit_symbol"], "-")
        self.assertIn("ВЕТО ЦЕТЛИНА", res["grand_status"])
        self.assertEqual(res["matryoshkas"][0]["trit"], TRIT_NEG)
        self.assertEqual(res["matryoshkas"][0]["x_offset"], 2)

    def test_05_api_matryoshka_levels(self):
        """Проверка REST API эндпоинта /api/drakon4d/matryoshka/levels"""
        resp = self.client.get("/api/drakon4d/matryoshka/levels")
        self.assertEqual(resp.status_code, 200)
        d = resp.get_json()
        self.assertEqual(d["status"], "OK")
        self.assertEqual(len(d["levels"]), 10)
        self.assertEqual(d["levels"][0]["level"], 1)
        self.assertEqual(d["levels"][9]["level"], 10)

    def test_06_api_matryoshka_evaluate(self):
        """Проверка REST API эндпоинта /api/drakon4d/matryoshka/evaluate"""
        resp = self.client.post("/api/drakon4d/matryoshka/evaluate", json={
            "sensory_inputs": [0.95] * 10,
            "context": {"test": True}
        })
        self.assertEqual(resp.status_code, 200)
        d = resp.get_json()
        self.assertEqual(d["status"], "COMPLETED")
        self.assertEqual(d["grand_trit"], 1)
        self.assertIn("resonance_coherence", d)

    def test_07_api_matryoshka_resonance(self):
        """Проверка REST API эндпоинта /api/drakon4d/matryoshka/resonance"""
        resp = self.client.get("/api/drakon4d/matryoshka/resonance")
        self.assertEqual(resp.status_code, 200)
        d = resp.get_json()
        self.assertEqual(d["status"], "OK")
        self.assertIn("resonance_coherence", d)
        self.assertEqual(d["levels_count"], 10)


if __name__ == "__main__":
    unittest.main()
