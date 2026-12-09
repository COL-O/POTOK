#!/usr/bin/env python3
"""
matryoshka4/organism/fractal_matryoshka.py — Фрактальность Вычислений: 10 Вложенных Матрёшек
Синтез космической философии Вернадского (биосфера и ноосфера), тектологии Богданова,
троичной кибернетики Соболева-Брусенцова (степени тройки 3^k) и биоэлектрической мультимасштабности Левина.

Принцип:
  «Матрёшка в матрёшке — по смыслу одно общее.
   Как в природе всё объединено в общее, фрактал малого и большого — одно целое».

10 Вложенных Масштабов (от кванта смысла до космического КОНа):
  M1:  Квант Смысла / Трит Брусенцова {-1, 0, +1} (Масштаб 3^0 = 1)
  M2:  Трайт и Гипервектор Смыслов T-HDC (Масштаб 3^1 = 3)
  M3:  Нейро-Сенсор / Сплайн GoKAN / Liquid CfC (Масштаб 3^2 = 9)
  M4:  Исполнительный Привод / Моторный Примитив (Масштаб 3^3 = 27)
  M5:  Станок / Робо-Ячейка Tesla Unboxed CozoDB (Масштаб 3^4 = 81)
  M6:  Технологический Маршрут / Цех ДРАКОН-4D (Масштаб 3^5 = 243)
  M7:  Цифровой Организм Изделия / LifeTrac AAS (Масштаб 3^6 = 729)
  M8:  Робо-Фабрика / Производственная Артель LETS (Масштаб 3^7 = 2187)
  M9:  Биоценоз / Ноосферное Поле Вернадского (Масштаб 3^8 = 6561)
  M10: КОН Единства / Абсолютный Смысловой Инвариант (Масштаб 3^9 = 19683)

Каждая матрёшка Mk является автономным гомеостатическим организмом,
содержит в себе меньшую Mk-1 и вложена в большую Mk+1.
Сверху вниз транслируется Смысл (КОН), снизу вверх поднимается Факт (Бытие).
"""

import time
import math
from typing import Dict, List, Tuple, Any, Optional
import numpy as np

# Троичные константы
TRIT_NEG = -1  # Вето / Энтропия / Останов
TRIT_NUL = 0   # Покой / Адаптация / Трансформация
TRIT_POS = 1   # Истина / Норма / Гармония


class NestedMatryoshkaLevel:
    """
    Один уровень фрактальной Матрёшки.
    Обладает фрактальным масштабом lambda_k = 3^(k-1),
    собственным именем, назначением, троичным состоянием и гомеостатической энергией.
    """
    def __init__(self, 
                 level_idx: int, 
                 name: str, 
                 category: str, 
                 purpose: str, 
                 fractal_dimension: float):
        self.level_idx = level_idx
        self.name = name
        self.category = category
        self.purpose = purpose
        self.scale = 3 ** (level_idx - 1)  # Степени тройки: 1, 3, 9, 27, 81, 243, 729, 2187, 6561, 19683
        self.fractal_dimension = fractal_dimension
        
        # Состояние уровня
        self.trit = TRIT_POS
        self.vfe_free_energy = 0.05  # Вариационная свободная энергия Фристона
        self.harmony_index = 0.99
        self.local_trace = ""

    def evaluate_state(self, input_val: float, context: Dict[str, Any]) -> int:
        """
        Троичная оценка состояния на данном масштабе.
        Правило «Правее — хуже»:
          +1: Норма/Гармония (X_offset = 0)
           0: Адаптация/Компенсация (X_offset = 1)
          -1: Вето/Критический дисбаланс (X_offset = 2)
        """
        # Порог чувствительности масштабируется фрактально
        threshold_norm = 0.85 - (0.01 * self.level_idx)
        threshold_veto = 0.35 - (0.01 * self.level_idx)

        val_norm = float(np.clip(input_val, 0.0, 1.0))
        if val_norm >= threshold_norm:
            self.trit = TRIT_POS
            self.harmony_index = val_norm
            self.vfe_free_energy = (1.0 - val_norm) * 0.1
            self.local_trace = f"Уровень {self.level_idx} [{self.name}]: Шампур (+1). Гармония={self.harmony_index:.3f}"
        elif val_norm >= threshold_veto:
            self.trit = TRIT_NUL
            self.harmony_index = val_norm
            self.vfe_free_energy = (1.0 - val_norm) * 0.3
            self.local_trace = f"Уровень {self.level_idx} [{self.name}]: Адаптация (0). Требуется подстройка."
        else:
            self.trit = TRIT_NEG
            self.harmony_index = val_norm
            self.vfe_free_energy = 0.85
            self.local_trace = f"Уровень {self.level_idx} [{self.name}]: ВЕТО (-1). Нарушение инварианта!"
        
        return self.trit

    def to_dict(self) -> Dict[str, Any]:
        return {
            "level": self.level_idx,
            "name": self.name,
            "category": self.category,
            "purpose": self.purpose,
            "scale_3k": self.scale,
            "fractal_dimension": round(self.fractal_dimension, 3),
            "trit": self.trit,
            "trit_symbol": "+" if self.trit == 1 else ("-" if self.trit == -1 else "0"),
            "x_offset": 1 - self.trit,
            "harmony_index": round(self.harmony_index, 3),
            "free_energy": round(self.vfe_free_energy, 4),
            "trace": self.local_trace
        }


class FractalMatryoshkaHierarchy:
    """
    10 Вложенных Матрёшек Фрактальных Вычислений.
    Реализует голографический принцип: «Каждая часть содержит образ целого».
    
    Двунаправленное дыхание фрактала:
      1. Сверху-вниз (Top-Down Проекция КОНа): инвариант цели транслируется от M10 до M1.
      2. Снизу-вверх (Bottom-Up Агрегация Бытия): телеметрия от M1 квантов собирается в M10 Единство.
    """
    def __init__(self):
        self.levels: List[NestedMatryoshkaLevel] = self._build_10_matryoshkas()
        self.last_resonance_score = 1.0

    def _build_10_matryoshkas(self) -> List[NestedMatryoshkaLevel]:
        definitions = [
            (1, "КВАНТ СМЫСЛА (ТРИТ)", "Квантовый микро-уровень", "Базовый троичный спин {-1,0,+1}, элементарный квант решения", 2.05),
            (2, "ТРАЙТ И ГИПЕРВЕКТОР (T-HDC)", "Символьно-векторный уровень", "6-тритный трайт Сетуни, 1000-мерное связывание смыслов", 2.10),
            (3, "НАНО-НЕЙРОН (GoKAN & CfC)", "Нейродинамический уровень", "Микромодели без умножений, сплайны Колмагорова-Арнольда, 19 нейронов NCP", 2.15),
            (4, "ИСПОЛНИТЕЛЬНЫЙ ПРИВОД (MOTOR)", "Электромеханический уровень", "Моторные примитивы: дроссель, подача сварки, Poka-Yoke зажим", 2.20),
            (5, "РОБО-ЯЧЕЙКА (UNBOXED COZO)", "Технологический уровень", "CELL-01..05: плазма, робо-сварка KUKA, агрегатирование, опрессовка 180 бар", 2.25),
            (6, "ЦЕХ И МАРШРУТ (ДРАКОН-4D)", "Пространственно-временной уровень", "4D шампур технологической карты, AGV-маршруты, InvenTree BOM", 2.30),
            (7, "ИЗДЕЛИЕ (LIFETRAC & AAS)", "Уровень готового организма", "Цифровой паспорт AAS v3.0, трактор GVCS LifeTrac V1, силовой PowerCube", 2.35),
            (8, "РОБО-ФАБРИКА И АРТЕЛЬ (LETS)", "Социально-производственный уровень", "Нулевой баланс трудочасов LETS, циркулярная экономика Калундборга", 2.40),
            (9, "БИОЦЕНОЗ (ПОЛЕ ВЕРНАДСКОГО)", "Когнитивно-биосферный уровень", "220 000 нано-моделей в ноосферном равновесии, автомат Цетлина", 2.45),
            (10, "КОН ЕДИНСТВА (ВСЕЛЕНСКИЙ АБСОЛЮТ)", "Мета-философский уровень", "Единый закон самоподобия: малое равно великому, абсолютное единство бытия", 2.50)
        ]

        matryoshkas = []
        for idx, name, cat, purp, fd in definitions:
            matryoshkas.append(NestedMatryoshkaLevel(idx, name, cat, purp, fd))
        return matryoshkas

    def evaluate_fractal_breathing(self, 
                                   sensory_inputs: Optional[List[float]] = None,
                                   context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Полный фрактальный цикл («Дыхание 10 Матрёшек»):
        Прогоняет сигнал через все 10 вложенных уровней.
        """
        start_t = time.perf_counter()
        ctx = context or {}
        
        # Если входные значения не переданы, формируем гармоничный физический профиль
        if not sensory_inputs or len(sensory_inputs) < 10:
            # 10 уровней получают скоординированные сигналы
            base_cond = float(ctx.get("condition_percent", 92.0)) / 100.0
            sensory_inputs = [base_cond + (0.01 * math.sin(i)) for i in range(10)]

        level_results = []
        all_trits = []
        total_vfe = 0.0

        for i, lvl in enumerate(self.levels):
            raw_val = sensory_inputs[i] if i < len(sensory_inputs) else 0.90
            t_res = lvl.evaluate_state(raw_val, ctx)
            all_trits.append(t_res)
            total_vfe += lvl.vfe_free_energy
            level_results.append(lvl.to_dict())

        # Расчет фрактального резонанса малого и большого (Resonance Coherence)
        # Если все уровни синхронны (+1), резонанс = 1.0 (Абсолютное Единое)
        positive_trits = sum(1 for t in all_trits if t == TRIT_POS)
        zero_trits = sum(1 for t in all_trits if t == TRIT_NUL)
        negative_trits = sum(1 for t in all_trits if t == TRIT_NEG)

        resonance = (positive_trits * 1.0 + zero_trits * 0.5) / 10.0
        self.last_resonance_score = resonance

        # Троичный вердикт Единого
        if negative_trits > 0:
            grand_trit = TRIT_NEG
            grand_status = "ВЕТО ЦЕТЛИНА: Разрыв фрактальной когерентности"
        elif zero_trits > 0:
            grand_trit = TRIT_NUL
            grand_status = "АДАПТАЦИЯ: Динамическая подстройка промежуточных матрёшек"
        else:
            grand_trit = TRIT_POS
            grand_status = "ПОЛНАЯ ФРАКТАЛЬНАЯ ГАРМОНИЯ: Малое и Великое — Одно Целое"

        elapsed_ms = (time.perf_counter() - start_t) * 1000.0

        return {
            "status": "COMPLETED",
            "grand_status": grand_status,
            "grand_trit": grand_trit,
            "grand_trit_symbol": "+" if grand_trit == 1 else ("-" if grand_trit == -1 else "0"),
            "resonance_coherence": round(resonance, 3),
            "fractal_dimension_mean": round(float(np.mean([lvl.fractal_dimension for lvl in self.levels])), 3),
            "total_free_energy": round(total_vfe, 4),
            "levels_count": 10,
            "elapsed_ms": round(elapsed_ms, 3),
            "matryoshkas": level_results
        }


# Глобальный инстанс фрактальной иерархии
fractal_hierarchy = FractalMatryoshkaHierarchy()


if __name__ == "__main__":
    print("=== ТЕСТ ФРАКТАЛЬНЫХ ВЫЧИСЛЕНИЙ: 10 ВЛОЖЕННЫХ МАТРЁШЕК ===")
    res = fractal_hierarchy.evaluate_fractal_breathing()
    print(f"Статус Целого: {res['grand_status']} (Трит {res['grand_trit_symbol']})")
    print(f"Фрактальный резонанс: {res['resonance_coherence'] * 100:.1f}% | Время: {res['elapsed_ms']} мс")
    print("\n10 Вложенных Матрёшек (Малое -> Великое):")
    for m in res["matryoshkas"]:
        print(f"  [M{m['level']:2d} | Масштаб 3^{m['level']-1:d}={m['scale_3k']:5d}] Трит {m['trit_symbol']}: {m['name']:32s} (Гармония={m['harmony_index']})")
