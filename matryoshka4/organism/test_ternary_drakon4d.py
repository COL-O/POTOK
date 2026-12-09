#!/usr/bin/env python3
"""
matryoshka4/organism/test_ternary_drakon4d.py — Модульные тесты Троичного Ядра «Сетунь / Катунь»
и Модернизированного 4D ДРАКОН-Редактора Смыслов и Производства.

Проверяет:
1. Симметричную троичную арифметику Брусенцова {-1, 0, +1};
2. Трайты (6 тритов, [-364, +364]) и слова Сетуни (9 тритов, [-9841, +9841]);
3. Симметричное округление отбрасыванием разрядов без статистического сдвига;
4. Двухстековый троичный процессор «Катунь / Сетунь-70» (ПОЛИЗ, ДССП);
5. Троичный силлогизм Аристотеля-Брусенцова;
6. BitNet b1.58 троичный слой (0 операций умножения);
7. 4D ДРАКОН-шампур (правило «Правее — хуже»: X_offset = 1 - trit);
8. REST API эндпоинты drakon4d_runtime.
"""

import sys
import unittest
import numpy as np
from pathlib import Path
from flask import Flask

ORGANISM_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = ORGANISM_DIR.parent.parent
sys.path.insert(0, str(ORGANISM_DIR))

from ternary_engine import (
    int_to_balanced_ternary, balanced_ternary_to_int,
    trits_to_string, string_to_trits,
    BalancedTernaryALU, KatunTernaryProcessor,
    TernarySyllogismEngine, TernaryBitNetLayer,
    ModernTernaryDrakonEngine,
    TRIT_NEG, TRIT_NUL, TRIT_POS,
    TRYTE_LENGTH, WORD_LENGTH
)
from drakon4d_runtime import drakon4d_bp


class TestTernaryDrakon4D(unittest.TestCase):

    def setUp(self):
        self.alu = BalancedTernaryALU()
        self.cpu = KatunTernaryProcessor()
        self.drakon = ModernTernaryDrakonEngine()
        
        # Тестовый Flask-клиент
        app = Flask(__name__)
        app.register_blueprint(drakon4d_bp)
        self.client = app.test_client()

    def test_01_balanced_ternary_conversion(self):
        """Проверка конвертации чисел в сбалансированную троичную систему и обратно"""
        test_numbers = [0, 1, -1, 4, -4, 13, -13, 40, -40, 121, -121, 364, -364]
        for num in test_numbers:
            trits = int_to_balanced_ternary(num)
            recovered = balanced_ternary_to_int(trits)
            self.assertEqual(num, recovered, f"Ошибка восстановления числа {num}")

        # Проверка знака числа по старшему значащему разряду
        trits_pos = int_to_balanced_ternary(42)
        trits_neg = int_to_balanced_ternary(-42)
        self.assertEqual(trits_pos[-1], TRIT_POS, "У положительного числа старший трит должен быть +1")
        self.assertEqual(trits_neg[-1], TRIT_NEG, "У отрицательного числа старший трит должен быть -1")

    def test_02_tryte_and_word_representation(self):
        """Проверка трайтов (6 тритов) и слов Сетуни (9 тритов)"""
        # Трайт: 3^0 + 3^1 + 3^2 + 3^3 + 3^4 + 3^5 = (3^6 - 1) / 2 = 728 / 2 = 364
        max_tryte = (3**TRYTE_LENGTH - 1) // 2
        min_tryte = -max_tryte
        
        t_max = int_to_balanced_ternary(max_tryte, length=TRYTE_LENGTH)
        t_min = int_to_balanced_ternary(min_tryte, length=TRYTE_LENGTH)
        
        self.assertEqual(len(t_max), TRYTE_LENGTH)
        self.assertEqual(len(t_min), TRYTE_LENGTH)
        self.assertEqual(trits_to_string(t_max), "++++++")
        self.assertEqual(trits_to_string(t_min), "------")
        self.assertEqual(balanced_ternary_to_int(t_max), 364)
        self.assertEqual(balanced_ternary_to_int(t_min), -364)

        # Слово Сетуни: 9 тритов (макс = 9841)
        max_word = (3**WORD_LENGTH - 1) // 2
        w_max = int_to_balanced_ternary(max_word, length=WORD_LENGTH)
        self.assertEqual(trits_to_string(w_max), "+++++++++")
        self.assertEqual(balanced_ternary_to_int(w_max), 9841)

    def test_03_alu_addition_and_subtraction(self):
        """Проверка сложения и вычитания на троичном АЛУ «Катунь»"""
        pairs = [(15, 25), (-10, 45), (100, -200), (364, -364), (0, -42)]
        for a, b in pairs:
            trits_a = int_to_balanced_ternary(a, length=WORD_LENGTH)
            trits_b = int_to_balanced_ternary(b, length=WORD_LENGTH)
            
            # Сложение
            sum_trits, carry = self.alu.add_words(trits_a, trits_b, word_len=WORD_LENGTH)
            res_sum = balanced_ternary_to_int(sum_trits)
            self.assertEqual(res_sum, a + b, f"Ошибка троичного сложения {a} + {b}")

            # Вычитание
            sub_trits, carry = self.alu.sub_words(trits_a, trits_b, word_len=WORD_LENGTH)
            res_sub = balanced_ternary_to_int(sub_trits)
            self.assertEqual(res_sub, a - b, f"Ошибка троичного вычитания {a} - {b}")

    def test_04_symmetric_rounding_zero_bias(self):
        """
        Проверка советского принципа Соболева: симметричное округление отбрасыванием
        разрядов имеет строго нулевое математическое ожидание систематической ошибки.
        """
        errors = []
        for x in range(-50, 51):
            trits = int_to_balanced_ternary(x, length=WORD_LENGTH)
            discard_k = 2  # Округление до кратных 3^2 = 9
            rounded_trits = self.alu.symmetric_round(trits, discard_k)
            rounded_val = balanced_ternary_to_int(rounded_trits) * (3 ** discard_k)
            errors.append(rounded_val - x)
            
        mean_error = sum(errors) / len(errors)
        self.assertAlmostEqual(mean_error, 0.0, places=5, 
                               msg="Симметричное троичное округление обязано иметь 0 систематического дрейфа!")

    def test_05_katun_two_stack_dssp_processor(self):
        """Проверка двухстекового процессора Катунь/Сетунь-70 и языка ДССП"""
        # 1. Арифметика в ПОЛИЗ: 15 + 25 = 40
        res1 = self.cpu.execute_dssp("15 25 +")
        self.assertEqual(res1["top_of_stack"], 40)

        # 2. Стековые операторы ДССП: DUP 30 MIN
        res2 = self.cpu.execute_dssp("40 DUP 30 MIN")
        self.assertEqual(res2["top_of_stack"], 30)

        # 3. Троичная трилемма: 30 > 0 -> +1 (Шампур)
        res3 = self.cpu.execute_dssp("30 TRILEMMA")
        self.assertEqual(res3["top_of_stack"], TRIT_POS)

        # 4. Правило ДРАКОН OFFSET_X: 1 - trit = 1 - 1 = 0
        res4 = self.cpu.execute_dssp("1 OFFSET_X")
        self.assertEqual(res4["top_of_stack"], 0)

        res5 = self.cpu.execute_dssp("0 OFFSET_X")
        self.assertEqual(res5["top_of_stack"], 1)

        res6 = self.cpu.execute_dssp("-1 OFFSET_X")
        self.assertEqual(res6["top_of_stack"], 2)

    def test_06_ternary_syllogism_engine(self):
        """Проверка троичного силлогистического вывода Брусенцова"""
        # Истина -> Истина = Истина (+1)
        self.assertEqual(TernarySyllogismEngine.evaluate_rule(TRIT_POS, TRIT_POS), TRIT_POS)
        # Истина -> Ложь = Ложь / Вето (-1)
        self.assertEqual(TernarySyllogismEngine.evaluate_rule(TRIT_POS, TRIT_NEG), TRIT_NEG)
        # Неопределенность -> Истина = Истина (+1)
        self.assertEqual(TernarySyllogismEngine.evaluate_rule(TRIT_NUL, TRIT_POS), TRIT_POS)
        # Неопределенность -> Неопределенность = Истина (+1)
        self.assertEqual(TernarySyllogismEngine.evaluate_rule(TRIT_NUL, TRIT_NUL), TRIT_POS)
        # Неопределенность -> Ложь = Неопределенность (0)
        self.assertEqual(TernarySyllogismEngine.evaluate_rule(TRIT_NUL, TRIT_NEG), TRIT_NUL)

    def test_07_bitnet_b158_layer_zero_multiplications(self):
        """Проверка троичного слоя BitNet b1.58 без умножений"""
        layer = TernaryBitNetLayer(in_features=32, out_features=8, seed=123)
        # Веса строго в {-1, 0, +1}
        unique_weights = set(np.unique(layer.weights))
        self.assertTrue(unique_weights.issubset({-1, 0, 1}))

        x = np.ones(32, dtype=np.float32)
        y = layer.forward(x)
        self.assertEqual(y.shape[0], 8)
        self.assertIsInstance(float(y[0]), float)

    def test_08_modern_drakon_4d_shampur(self):
        """Проверка исполнения технологического шампура 4D ДРАКОН"""
        # 1. Штатный прогон (Шампур, трит = +1, X=0)
        ctx_normal = {
            "condition_percent": 92.0,
            "eng_flange": "SAE_4",
            "pump_flange": "SAE_4",
            "safety_factor": 2.25,
            "pressure_bar": 180.2,
            "leaks_count": 0,
            "timebank_hours": 40.0
        }
        res_norm = self.drakon.execute_shampur(ctx_normal)
        self.assertEqual(res_norm["status"], "APPROVED")
        self.assertEqual(res_norm["overall_trit"], TRIT_POS)
        self.assertEqual(res_norm["shampur_deviations"], 0)
        self.assertEqual(res_norm["multiplications"], 0)

        # 2. Адаптационный прогон (Трит = 0, переходная плита, X=1)
        ctx_adapt = dict(ctx_normal)
        ctx_adapt["pump_flange"] = "GOST_NSH32"
        res_adapt = self.drakon.execute_shampur(ctx_adapt)
        self.assertEqual(res_adapt["status"], "APPROVED")
        self.assertEqual(res_adapt["shampur_deviations"], 1)
        # Узел 2 имеет X=1
        self.assertEqual(res_adapt["trace"][1]["x_offset"], 1)

        # 3. Аварийный прогон (Трит = -1, Вето Цетлина, X=2)
        ctx_burst = dict(ctx_normal)
        ctx_burst["pressure_bar"] = 240.0
        res_burst = self.drakon.execute_shampur(ctx_burst)
        self.assertEqual(res_burst["status"], "VETOED")
        self.assertEqual(res_burst["overall_trit"], TRIT_NEG)

    def test_09_api_ternary_endpoints(self):
        """Проверка REST API эндпоинтов троичной среды"""
        # 1. ДССП рантайм
        r1 = self.client.post("/api/drakon4d/ternary/dssp-run", json={"program": "25 15 + DUP 35 MIN TRILEMMA"})
        self.assertEqual(r1.status_code, 200)
        d1 = r1.get_json()
        self.assertEqual(d1["status"], "SUCCESS")
        self.assertEqual(d1["top_of_stack"], TRIT_POS)
        self.assertIn("top_tryte_string", d1)

        # 2. АЛУ вычисления
        r2 = self.client.post("/api/drakon4d/ternary/alu-calc", json={"op": "add", "a": 18, "b": 9})
        self.assertEqual(r2.status_code, 200)
        d2 = r2.get_json()
        self.assertEqual(d2["result_int"], 27)
        self.assertEqual(d2["multiplications"], 0)

        # 3. Силлогистический вывод
        r3 = self.client.post("/api/drakon4d/ternary/syllogism", json={"premise_trit": 1, "consequence_trit": 1})
        self.assertEqual(r3.status_code, 200)
        d3 = r3.get_json()
        self.assertEqual(d3["inference_trit"], 1)

        # 4. Метрики троичной системы
        r4 = self.client.get("/api/drakon4d/ternary/metrics")
        self.assertEqual(r4.status_code, 200)
        d4 = r4.get_json()
        self.assertIn("tryte_bits_equivalent", d4)
        self.assertEqual(d4["total_multiplications_in_alu"], 0)


if __name__ == "__main__":
    unittest.main()
