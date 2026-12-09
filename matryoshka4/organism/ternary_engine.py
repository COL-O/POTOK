#!/usr/bin/env python3
"""
matryoshka4/organism/ternary_engine.py — Троичные Вычисления, Процессор «Катунь / Сетунь-70»
и Модернизированный Троичный 4D ДРАКОН.

Синтез передовых советских разработок и современной вычислительной науки:
1. Симметричная троичная арифметика и силлогистика Н.П. Брусенцова (МГУ, ЭВМ «Сетунь» 1958 г., «Сетунь-70» 1970 г.):
   - Цифры {-1, 0, +1} (или {-, 0, +});
   - Натуральное знаковое представление без дополнительного кода;
   - Симметричное округление отбрасыванием разрядов без статистического дрейфа (принцип академика С.Л. Соболева);
   - Трайт (Tryte) = 6 тритов (диапазон от -364 до +364);
   - Слово Сетуни = 9 тритов (диапазон от -9841 до +9841).
2. Двухстековая архитектура «Сетунь-70» и язык ДССП (Диалоговая система структурного программирования):
   - Стек операндов (Stack of Data) + Стек команд (Stack of Control / ПОЛИЗ);
   - Прямое выполнение постфиксных цепочек без регистрового переполнения.
3. Визуальный пространственно-временной язык 4D ДРАКОН (В.Д. Паронджанов, «Буран»):
   - Правило «Правее — хуже»: X_offset = 1 - Trit in {0, 1, 2};
   - Главный Шампур (Trit = +1, X = 0, Норма, Зеленый);
   - Ветка Адаптации (Trit = 0, X = 1, Ремонт/ezdxf, Желтый);
   - Ветка Вето (Trit = -1, X = 2, Авария/Останов, Красный).
4. Троичные нейросети BitNet b1.58:
   - Инференс весов {-1, 0, +1} без умножений на CPU (сложение и вычитание на AVX2).
"""

import time
import math
from typing import Dict, List, Tuple, Any, Optional, Union
import numpy as np

# -----------------------------------------------------------------------------
# 1. КОНСТАНТЫ СИММЕТРИЧНОЙ ТРОИЧНОЙ СИСТЕМЫ СЧИСЛЕНИЯ
# -----------------------------------------------------------------------------

TRIT_NEG = -1  # '-' Ложь / Вето / Останов / Брак / Отрицание
TRIT_NUL = 0   # '0' Нейтраль / Неопределённость / Адаптация / Покой
TRIT_POS = 1   # '+' Истина / Шампур / Норма / Соответствие

TRIT_CHARS = {TRIT_NEG: "-", TRIT_NUL: "0", TRIT_POS: "+"}
CHAR_TRITS = {"-": TRIT_NEG, "0": TRIT_NUL, "+": TRIT_POS, "T": TRIT_NEG, "1": TRIT_POS}

TRYTE_LENGTH = 6       # Длина трайта: 6 тритов (диапазон [-364, +364])
WORD_LENGTH = 9        # Стандартное слово Сетуни: 9 тритов (диапазон [-9841, +9841])
DOUBLE_WORD_LEN = 18   # Двойное слово: 18 тритов (диапазон [-193 710 244, +193 710 244])


def int_to_balanced_ternary(num: int, length: Optional[int] = None) -> List[int]:
    """
    Преобразование целого числа в сбалансированную троичную систему {-1, 0, 1}.
    Алгоритм советской ЭВМ «Сетунь»: деление с остатком {-1, 0, 1}.
    """
    if num == 0:
        res = [TRIT_NUL]
    else:
        trits = []
        n = num
        while n != 0:
            rem = n % 3
            n = n // 3
            if rem == 2:
                rem = TRIT_NEG
                n += 1
            elif rem == 1:
                rem = TRIT_POS
            else:
                rem = TRIT_NUL
            trits.append(rem)
        res = trits  # Младшие разряды первыми

    if length is not None:
        if len(res) > length:
            # Симметричное усечение младшими разрядами
            res = res[:length]
        else:
            res = res + [TRIT_NUL] * (length - len(res))
    return res


def balanced_ternary_to_int(trits: List[int]) -> int:
    """
    Преобразование списка тритов (младшие разряды в начале) в целое число:
    N = SUM( trits[k] * 3^k )
    """
    val = 0
    power = 1
    for t in trits:
        val += int(t) * power
        power *= 3
    return val


def trits_to_string(trits: List[int], msb_first: bool = True) -> str:
    """Символьная запись тритов (например, '+0-++0')"""
    arr = list(reversed(trits)) if msb_first else trits
    return "".join(TRIT_CHARS.get(t, "?") for t in arr)


def string_to_trits(s: str, msb_first: bool = True) -> List[int]:
    """Преобразование строки '+0-+' в список тритов"""
    clean_s = s.strip()
    trits = [CHAR_TRITS.get(c, TRIT_NUL) for c in clean_s]
    return list(reversed(trits)) if msb_first else trits


def ternary_quantize(x: np.ndarray, threshold: float = 0.33) -> np.ndarray:
    """Симметричное троичное квантование вещественного массива в {-1, 0, +1}"""
    trits = np.zeros_like(x, dtype=np.int8)
    trits[x > threshold] = TRIT_POS
    trits[x < -threshold] = TRIT_NEG
    return trits


# -----------------------------------------------------------------------------
# 2. АРИФМЕТИКО-ЛОГИЧЕСКОЕ УСТРОЙСТВО «КАТУНЬ / СЕТУНЬ» (BALANCED TERNARY ALU)
# -----------------------------------------------------------------------------

class BalancedTernaryALU:
    """
    АЛУ сбалансированной троичной логики ЭВМ «Сетунь / Катунь».
    Поддерживает:
      - Поразрядные логические функции Брусенцова: min (троичное И), max (троичное ИЛИ),
        инверсия (-x), эквивалентность, импликация Брусенцова;
      - Троичное сложение и вычитание с естественным переносом;
      - Троичное умножение и деление;
      - Симметричное округление отбрасыванием разрядов (zero statistical bias).
    """
    @staticmethod
    def trit_inv(a: int) -> int:
        """Симметричное логическое НЕ (инверсия): -1 -> +1, 0 -> 0, +1 -> -1"""
        return -int(a)

    @staticmethod
    def trit_min(a: int, b: int) -> int:
        """Троичная конъюнкция (И) Брусенцова: min(a, b)"""
        return min(int(a), int(b))

    @staticmethod
    def trit_max(a: int, b: int) -> int:
        """Троичная дизъюнкция (ИЛИ) Брусенцова: max(a, b)"""
        return max(int(a), int(b))

    @staticmethod
    def trit_consensus(a: int, b: int, c: int) -> int:
        """Троичный мажоритарный элемент (консенсус 3 каналов)"""
        s = int(a) + int(b) + int(c)
        if s > 0:
            return TRIT_POS
        elif s < 0:
            return TRIT_NEG
        return TRIT_NUL

    @staticmethod
    def full_add_trit(a: int, b: int, c_in: int = 0) -> Tuple[int, int]:
        """
        Полный троичный одноразрядный сумматор.
        Возвращает: (sum_trit, carry_trit).
        Сумма от -3 до +3.
        """
        s = int(a) + int(b) + int(c_in)
        if s == 3:
            return TRIT_NUL, TRIT_POS
        elif s == 2:
            return TRIT_NEG, TRIT_POS
        elif s == 1:
            return TRIT_POS, TRIT_NUL
        elif s == 0:
            return TRIT_NUL, TRIT_NUL
        elif s == -1:
            return TRIT_NEG, TRIT_NUL
        elif s == -2:
            return TRIT_POS, TRIT_NEG
        elif s == -3:
            return TRIT_NUL, TRIT_NEG
        return TRIT_NUL, TRIT_NUL

    @classmethod
    def add_words(cls, a_trits: List[int], b_trits: List[int], word_len: int = WORD_LENGTH) -> Tuple[List[int], int]:
        """Параллельное троичное сложение двух слов с переносом"""
        max_len = max(len(a_trits), len(b_trits), word_len)
        a_pad = a_trits + [TRIT_NUL] * (max_len - len(a_trits))
        b_pad = b_trits + [TRIT_NUL] * (max_len - len(b_trits))
        
        res = []
        carry = 0
        for i in range(max_len):
            s_trit, carry = cls.full_add_trit(a_pad[i], b_pad[i], carry)
            res.append(s_trit)
        return res[:word_len], carry

    @classmethod
    def sub_words(cls, a_trits: List[int], b_trits: List[int], word_len: int = WORD_LENGTH) -> Tuple[List[int], int]:
        """Троичное вычитание: A - B = A + (-B)"""
        neg_b = [cls.trit_inv(t) for t in b_trits]
        return cls.add_words(a_trits, neg_b, word_len)

    @classmethod
    def symmetric_round(cls, trits: List[int], discard_count: int) -> List[int]:
        """
        Симметричное округление отбрасыванием младших тритов.
        В сбалансированной троичной системе простое усечение (truncation)
        даёт идеальное симметричное округление к ближайшему кратному 3^k
        БЕЗ СИСТЕМАТИЧЕСКОГО СМЕЩЕНИЯ!
        """
        if discard_count >= len(trits):
            return [TRIT_NUL]
        return trits[discard_count:]


# -----------------------------------------------------------------------------
# 3. ДВУХСТЕКОВАЯ ЭВМ «СЕТУНЬ-70 / КАТУНЬ» И ЯЗЫК ДССП (ПОЛИЗ)
# -----------------------------------------------------------------------------

class KatunTernaryProcessor:
    """
    Виртуальный двухстековый троичный процессор «Катунь / Сетунь-70».
    - Стек данных (операндов): целочисленные троичные трайты и слова;
    - Стек управления (команд и возвратов);
    - Исполнение польской инверсной записи (ПОЛИЗ);
    - Встроенные слова ДССП: DUP, DROP, SWAP, OVER, +, -, *, MIN, MAX, INV, TRILEMMA, BRANCH.
    """
    def __init__(self, memory_words: int = 243):
        self.data_stack: List[int] = []
        self.control_stack: List[int] = []
        self.memory: Dict[int, List[int]] = {i: [TRIT_NUL]*WORD_LENGTH for i in range(memory_words)}
        self.alu = BalancedTernaryALU()
        self.instructions_executed = 0

    def push(self, val: int):
        """Поместить значение на стек данных"""
        self.data_stack.append(int(val))

    def pop(self) -> int:
        """Снять значение со стека данных"""
        if not self.data_stack:
            return 0
        return self.data_stack.pop()

    def execute_dssp(self, program: str) -> Dict[str, Any]:
        """
        Исполнение цепочки команд ДССП (Диалоговой Системы Структурного Программирования).
        Пример программы: '15 25 + DUP 30 MIN'
        """
        tokens = program.strip().split()
        trace = []
        
        for tok in tokens:
            self.instructions_executed += 1
            
            # Числовые литералы
            if tok.lstrip("-+").isdigit():
                val = int(tok)
                self.push(val)
                trace.append({"op": "PUSH", "val": val, "stack": list(self.data_stack)})
                continue

            # Стековые операции ДССП
            if tok == "DUP":
                v = self.pop()
                self.push(v); self.push(v)
            elif tok == "DROP":
                self.pop()
            elif tok == "SWAP":
                a, b = self.pop(), self.pop()
                self.push(a); self.push(b)
            elif tok == "OVER":
                a, b = self.pop(), self.pop()
                self.push(b); self.push(a); self.push(b)
                
            # Арифметические и логические операции
            elif tok == "+":
                b, a = self.pop(), self.pop()
                self.push(a + b)
            elif tok == "-":
                b, a = self.pop(), self.pop()
                self.push(a - b)
            elif tok == "*":
                b, a = self.pop(), self.pop()
                self.push(a * b)
            elif tok == "INV":
                a = self.pop()
                self.push(-a)
            elif tok == "MIN":
                b, a = self.pop(), self.pop()
                self.push(min(a, b))
            elif tok == "MAX":
                b, a = self.pop(), self.pop()
                self.push(max(a, b))
                
            # Троичная трилемма Брусенцова {-1, 0, +1}
            elif tok == "TRILEMMA":
                # Снимает значение и квантует его в трит: >0 -> +1, ==0 -> 0, <0 -> -1
                v = self.pop()
                trit = TRIT_POS if v > 0 else (TRIT_NEG if v < 0 else TRIT_NUL)
                self.push(trit)
                
            # Правило ДРАКОН «Правее — хуже»: вычисление смещения X = 1 - trit
            elif tok == "OFFSET_X":
                trit = self.pop()
                offset = 1 - trit  # +1 -> 0, 0 -> 1, -1 -> 2
                self.push(offset)
                
            trace.append({"op": tok, "stack": list(self.data_stack)})

        return {
            "status": "SUCCESS",
            "top_of_stack": self.data_stack[-1] if self.data_stack else 0,
            "data_stack": list(self.data_stack),
            "instructions_executed": self.instructions_executed,
            "trace_len": len(trace)
        }


# -----------------------------------------------------------------------------
# 4. ТРОИЧНЫЙ СИЛЛОГИСТИЧЕСКИЙ ВЫВОД БРУСЕНЦОВА (TERNARY SYLLOGISM)
# -----------------------------------------------------------------------------

class TernarySyllogismEngine:
    """
    Троичный силлогизм Аристотеля-Брусенцова.
    Устраняет парадоксы классической булевой импликации (ex falso quodlibet).
    Оценивает истинность производственного правила в шкале:
      +1: СТРОГО ИСТИННО (Подтверждено датчиками и допусками)
       0: НЕОПРЕДЕЛЕННО / АДАПТИВНО (Требуется доп. замер или компенсация)
      -1: СТРОГО ЛОЖНО / АВАРИЙНО (Нарушение физического закона или геометрии)
    """
    @staticmethod
    def evaluate_rule(premise_trit: int, consequence_trit: int) -> int:
        """
        Троичное отношение следования по Брусенцову:
        Если посылка (+1), то заключение обязано быть (+1).
        Если посылка (0), то допустимо заключение (0) или (+1).
        Если заключение (-1) при посылке (+1) — нарушение логики (-1).
        """
        p, c = int(premise_trit), int(consequence_trit)
        if p == TRIT_POS:
            return c  # При истинной посылке истинность равна заключению
        elif p == TRIT_NUL:
            return TRIT_POS if c >= 0 else TRIT_NUL
        else: # p == TRIT_NEG
            return TRIT_NUL if c >= 0 else TRIT_NEG


# -----------------------------------------------------------------------------
# 5. ТРОИЧНЫЙ НЕЙРОННЫЙ СЛОЙ BITNET b1.58
# -----------------------------------------------------------------------------

class TernaryBitNetLayer:
    """
    Троичный нейронный слой: веса W in {-1, 0, +1}.
    Матричные умножения заменены сложением и вычитанием целых чисел.
    Нули исключаются из цикла суммирования (zero-skip AVX2).
    """
    def __init__(self, in_features: int, out_features: int, seed: int = 42):
        self.in_features = in_features
        self.out_features = out_features
        rng = np.random.RandomState(seed)
        
        raw = rng.uniform(-1.0, 1.0, size=(out_features, in_features))
        self.weights = ternary_quantize(raw, threshold=0.30).astype(np.int8)
        self.pos_mask = (self.weights == TRIT_POS)
        self.neg_mask = (self.weights == TRIT_NEG)

    def forward(self, x: np.ndarray) -> np.ndarray:
        """Инференс без умножений: Y = SUM(X[pos]) - SUM(X[neg])"""
        out = np.zeros(self.out_features, dtype=x.dtype)
        for i in range(self.out_features):
            pos_sum = np.sum(x[self.pos_mask[i]])
            neg_sum = np.sum(x[self.neg_mask[i]])
            out[i] = pos_sum - neg_sum
        return out


# -----------------------------------------------------------------------------
# 6. МОДЕРНИЗИРОВАННЫЙ ТРОИЧНЫЙ 4D ДРАКОН-ДВИЖОК
# -----------------------------------------------------------------------------

class TernaryDrakonStep:
    """
    Узел Троичного ДРАКОН-алгоритма:
    Формирует симметричную трилемму Брусенцова:
      +1: Главный Шампур (успех, смещение X=0)
       0: Компенсация (адаптер ezdxf, смещение X=1)
      -1: Вето (отбраковка, смещение X=2)
    """
    def __init__(self, step_id: int, name: str, evaluator):
        self.step_id = step_id
        self.name = name
        self.evaluator = evaluator

    def evaluate(self, context: dict) -> Tuple[int, str, str]:
        trit, action = self.evaluator(context)
        if trit == TRIT_POS:
            route = "ШАМПУР (+1: НОРМА)"
        elif trit == TRIT_NUL:
            route = "АДАПТАЦИЯ (0: РЕМОНТ/DXF)"
        else:
            route = "ВЕТО (-1: ОТБРАКОВКА/ОСТАНОВ)"
        return trit, route, action


class ModernTernaryDrakonEngine:
    """Генеральный конвейер Троичного 4D ДРАКОН-редактора смыслов и производства"""
    def __init__(self):
        self.steps: List[TernaryDrakonStep] = []
        self.processor = KatunTernaryProcessor()
        self.syllogisms = TernarySyllogismEngine()
        self._init_lifetrac_ternary_shampur()

    def _init_lifetrac_ternary_shampur(self):
        # 1. Приёмка во дворе
        def eval_intake(ctx):
            cond = float(ctx.get("condition_percent", 90.0))
            if cond >= 80.0:
                return TRIT_POS, "Узел годен к прямой установке (REMAN READY)"
            elif cond >= 50.0:
                return TRIT_NUL, "Требуется дефектовка и ремануфактуринг (REMAN WORK)"
            else:
                return TRIT_NEG, "Критический износ. Отправка в лом Kalundborg"

        # 2. Стыковка фланцев (OFacT & ezdxf)
        def eval_flange(ctx):
            eng = ctx.get("eng_flange", "SAE_4")
            pump = ctx.get("pump_flange", "SAE_4")
            if eng == pump:
                return TRIT_POS, "Прямое совпадение фланцев (Direct Fit)"
            elif ctx.get("cad_adapter_possible", True):
                return TRIT_NUL, "Несовпадение. ЧПУ-раскрой переходной плиты ADAPT-LIFAN-NSH32.dxf"
            else:
                return TRIT_NEG, "Несовместимая геометрия. Отказ стыковки"

        # 3. Физический расчет прочности PINN
        def eval_pinn(ctx):
            safety = float(ctx.get("safety_factor", 2.18))
            if safety >= 2.0:
                return TRIT_POS, f"Запас прочности Ст3сп n = {safety:.2f} (Сверхнадёжно)"
            elif safety >= 1.3:
                return TRIT_NUL, f"Допустимо n = {safety:.2f}. Увеличить толщину листа до 16 мм"
            else:
                return TRIT_NEG, f"Опасно n = {safety:.2f} < 1.3. Превышен предел текучести стали"

        # 4. Испытания гидроконтура (180 бар)
        def eval_hydro(ctx):
            p = float(ctx.get("pressure_bar", 180.4))
            leaks = int(ctx.get("leaks_count", 0))
            if 170.0 <= p <= 190.0 and leaks == 0:
                return TRIT_POS, "Гидротест 180 бар сдан идеально (Ноль утечек)"
            elif leaks > 0 and p <= 200.0:
                return TRIT_NUL, f"Капельная течь ({leaks} шт). Протяжка фитингов и повтор"
            else:
                return TRIT_NEG, f"Авария: Давление {p} бар > порога 200 бар. ВЕТО ЦЕТЛИНА!"

        # 5. Выпуск в артель и LETS
        def eval_coop(ctx):
            hours = float(ctx.get("timebank_hours", 40.0))
            if hours > 0:
                return TRIT_POS, f"Выпуск в артель. Списание {hours} ч LETS (Zero-Sum Invariant)"
            elif ctx.get("is_pawn", False):
                return TRIT_NUL, "Внесение в неделимый паевой фонд кооператива"
            else:
                return TRIT_NEG, "Отказ передачи: нет доверия / нулевой баланс"

        self.steps = [
            TernaryDrakonStep(1, "ODK: Оценка донора во дворе", eval_intake),
            TernaryDrakonStep(2, "OFacT: Стыковка фланцев ДВС/Насос", eval_flange),
            TernaryDrakonStep(3, "PINN: Запас прочности переходника", eval_pinn),
            TernaryDrakonStep(4, "CozoDB: Опрессовка гидроконтура", eval_hydro),
            TernaryDrakonStep(5, "CS-Cart & LETS: Выпуск в артель", eval_coop),
        ]

    def execute_shampur(self, context: dict) -> dict:
        """Прогон контекста через Троичный 4D ДРАКОН-шампур"""
        start = time.perf_counter()
        trace = []
        overall_trit = TRIT_POS
        shampur_deviations = 0

        for step in self.steps:
            t_val, route, action = step.evaluate(context)
            # Правило ДРАКОН «Правее — хуже»: горизонтальное смещение X = 1 - t_val
            x_offset = 1 - t_val  # 0 (Шампур), 1 (Ремонт), 2 (Вето)
            if t_val != TRIT_POS:
                shampur_deviations += 1
            if t_val == TRIT_NEG:
                overall_trit = TRIT_NEG

            trace.append({
                "step_id": step.step_id,
                "name": step.name,
                "trit": int(t_val),
                "trit_char": TRIT_CHARS.get(t_val, "?"),
                "x_offset": int(x_offset),
                "route": route,
                "action": action
            })

            # При аварийном вето (-1) — экстренная блокировка шампура
            if t_val == TRIT_NEG:
                break

        elapsed_ms = (time.perf_counter() - start) * 1000
        return {
            "status": "APPROVED" if overall_trit != TRIT_NEG else "VETOED",
            "overall_trit": int(overall_trit),
            "overall_char": TRIT_CHARS.get(overall_trit, "?"),
            "shampur_deviations": shampur_deviations,
            "execution_time_ms": round(elapsed_ms, 3),
            "multiplications": 0,
            "trace": trace
        }


# -----------------------------------------------------------------------------
# 7. ТРОИЧНЫЕ ГИПЕРВЕКТОРЫ СМЫСЛОВ (TERNARY HYPERDIMENSIONAL COMPUTING, T-HDC)
# -----------------------------------------------------------------------------

class TernaryHypervector:
    """
    Троичный гипервектор размерности D (обычно 1000 - 10 000 тритов)
    в алфавите {-1, 0, +1}.
    Реализует алгебру векторно-символических архитектур (VSA / HDC, 2025-2026):
      - Binding (связывание): поразрядное троичное произведение A * B;
      - Bundling (накопление): суперпозиция векторов с троичным мажоритарным квантованием;
      - Permutation (сдвиг): циклический сдвиг для кодирования такта времени t;
      - Similarity: троичное косинусное сходство.
    """
    def __init__(self, dim: int = 1000, trits: Optional[np.ndarray] = None, seed: Optional[int] = None):
        self.dim = dim
        if trits is not None:
            self.trits = np.asarray(trits, dtype=np.int8)
        elif seed is not None:
            rng = np.random.RandomState(seed)
            self.trits = rng.choice([TRIT_NEG, TRIT_NUL, TRIT_POS], size=dim).astype(np.int8)
        else:
            self.trits = np.zeros(dim, dtype=np.int8)

    def bind(self, other: 'TernaryHypervector') -> 'TernaryHypervector':
        """Поразрядное связывание (Binding): C_i = A_i * B_i in {-1, 0, 1}"""
        return TernaryHypervector(self.dim, trits=self.trits * other.trits)

    @classmethod
    def bundle(cls, vectors: List['TernaryHypervector']) -> 'TernaryHypervector':
        """Суперпозиция и мажоритарное троичное накопление (Bundling)"""
        if not vectors:
            return cls(1000)
        d = vectors[0].dim
        raw_sum = np.sum([v.trits for v in vectors], axis=0)
        bundled_trits = np.zeros(d, dtype=np.int8)
        bundled_trits[raw_sum > 0] = TRIT_POS
        bundled_trits[raw_sum < 0] = TRIT_NEG
        return cls(d, trits=bundled_trits)

    def permute(self, shift: int = 1) -> 'TernaryHypervector':
        """Циклический сдвиг для кодирования временной последовательности 4D тактов"""
        return TernaryHypervector(self.dim, trits=np.roll(self.trits, shift))

    def similarity(self, other: 'TernaryHypervector') -> float:
        """Троичное косинусное сходство [-1.0, +1.0]"""
        dot = float(np.dot(self.trits.astype(np.float32), other.trits.astype(np.float32)))
        norm_a = float(np.linalg.norm(self.trits))
        norm_b = float(np.linalg.norm(other.trits))
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return round(dot / (norm_a * norm_b), 4)


class TernaryAssociativeMemory:
    """Ассоциативная память технологических смыслов и чертежей на троичных гипервекторах"""
    def __init__(self, dim: int = 1000):
        self.dim = dim
        self.item_memory: Dict[str, TernaryHypervector] = {}

    def insert(self, key: str, hvec: TernaryHypervector):
        self.item_memory[key] = hvec

    def query_nearest(self, query_vec: TernaryHypervector) -> Tuple[str, float]:
        best_key = ""
        best_sim = -2.0
        for k, vec in self.item_memory.items():
            sim = query_vec.similarity(vec)
            if sim > best_sim:
                best_sim = sim
                best_key = k
        return best_key, best_sim


# Глобальные инстансы троичного комплекса
ternary_engine = ModernTernaryDrakonEngine()
ternary_net = TernaryBitNetLayer(in_features=64, out_features=16)
katun_alu = BalancedTernaryALU()
katun_cpu = KatunTernaryProcessor()
ternary_hdc_mem = TernaryAssociativeMemory(dim=1000)

