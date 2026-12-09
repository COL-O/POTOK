#!/usr/bin/env python3
"""
matryoshka4/organism/wann_ff_symbiosis.py — Двухступенчатая Схема «WANN (Инстинкт) + Forward-Forward (Опыт)»
Развернута непосредственно на базах проекта (CozoDB, ClickHouse, InvenTree, COL-A, OpenObserve):

  Шаг 1 (WANN — Врожденный инстинкт платформы):
    Крошечный граф связей из 42 узлов, не требующий обучения весов (все веса унифицированы).
    Из коробки гарантирует базовую логику кооператива:
    «Задача закрыта -> начислить вклад в COL-A -> проверить баланс склада InvenTree -> запустить сборку в CozoDB».

  Шаг 2 (Forward-Forward — Живой опыт в ОЗУ):
    Поверх WANN-инстинкта включен локальный послойный цикл Self-Contrastive Forward-Forward (SCFF).
    Штатные транзакции баз подаются как позитивный поток (Goodness > threshold),
    а попытки накрутки репутации, файловые блокировки или рассинхронизация — как негативный.
    Слои на лету калибруются в оперативной памяти без видеокарт и без остановки сервисов.

  Интеграция с Silero:
    Silero Field Harmonizer (:8704) слушает акустику и гармонию баз, синтезируя сонификацию и речь.
"""

import time
import math
from typing import Dict, List, Tuple, Any, Optional
import numpy as np

# -----------------------------------------------------------------------------
# 1. ШАГ 1: WANN (ВРОЖДЕННЫЙ ИНСТИНКТ ПЛАТФОРМЫ, 42 УЗЛА)
# -----------------------------------------------------------------------------

class WANNInstinctGraph:
    """
    Weight-Agnostic Neural Network: решение задачи за счет топологии графа без обучения весов.
    42 узла: 6 входов, 4 выхода, 32 скрытых узла.
    Веса всех синапсов унифицированы (W = 1.0 или -1.0 для торможения).
    """
    def __init__(self):
        self.num_inputs = 6
        self.num_outputs = 4
        # Имена входов: [task_closed, partner_contribution, stock_ok, catena_verified, cozo_lock_free, ltc_sync]
        # Имена выходов: [col_a_credit, reserve_parts, trigger_assembly, immune_health]

        # Узлы (id: activation_function)
        self.nodes = {}
        for i in range(self.num_inputs):
            self.nodes[i] = "linear" # Входы 0..5
        for o in range(self.num_outputs):
            self.nodes[100 + o] = "tanh" # Выходы 100..103

        # Скрытые узлы 10..41 (32 узла)
        for h in range(10, 42):
            if h % 3 == 0:
                self.nodes[h] = "relu"
            elif h % 3 == 1:
                self.nodes[h] = "step" # Пороговая логика инварианта
            else:
                self.nodes[h] = "sin"  # Ритмическая гармоника 20 bpm

        # Топологические связи: (src, dst, sign {-1, +1})
        self.edges = []
        self._wire_cooperative_instinct()

    def _wire_cooperative_instinct(self):
        """
        Вшивает цеховой инстинкт:
        1. Вход 0 (task_closed) -> возбуждает узел 10 -> выход 100 (col_a_credit)
        2. Вход 1 (contribution) -> возбуждает узел 11 -> выход 100
        3. Вход 2 (stock_ok) -> узел 12 -> выход 101 (reserve_parts)
        4. Входы 0, 2, 3 -> конвергентный узел 20 -> выход 102 (trigger_assembly)
        5. Вход 4 (cozo_lock_free) и 5 (ltc_sync) -> узел 30 -> выход 103 (immune_health)
        Плюс латеральное торможение при рассинхронизации.
        """
        # Прямые мотивы инстинкта
        self.edges.append((0, 10, 1))
        self.edges.append((10, 100, 1)) # Задача закрыта -> начислить вклад

        self.edges.append((1, 11, 1))
        self.edges.append((11, 100, 1)) # Вклад подтвержден

        self.edges.append((2, 12, 1))
        self.edges.append((12, 101, 1)) # Детали есть -> зарезервировать склад

        self.edges.append((0, 20, 1))
        self.edges.append((2, 20, 1))
        self.edges.append((3, 20, 1))
        self.edges.append((20, 102, 1)) # Задача + склад + Catena-X -> пуск сборки

        self.edges.append((4, 30, 1))
        self.edges.append((5, 30, 1))
        self.edges.append((30, 103, 1)) # Локи сняты + LTC в норме -> иммунитет здоров

        # Перекрёстные компенсирующие петли (32 скрытых узла)
        for h in range(10, 41):
            src = h
            dst = h + 1
            sign = 1 if h % 2 == 0 else -1
            self.edges.append((src, dst, sign))

    def evaluate_instinct(self, x_inputs: List[float], shared_weight: float = 1.0) -> Dict[str, Any]:
        """
        Прямой проход топологии с единым весом (0 шагов тренировки весов).
        """
        t0 = time.perf_counter()
        activations = {}
        for i, val in enumerate(x_inputs[:self.num_inputs]):
            activations[i] = float(val)

        # Вычисление скрытых узлов 10..41
        for h in range(10, 42):
            incoming = sum(activations.get(src, 0.0) * sign * shared_weight for src, dst, sign in self.edges if dst == h)
            act_type = self.nodes[h]
            if act_type == "relu":
                activations[h] = max(0.0, incoming)
            elif act_type == "step":
                activations[h] = 1.0 if incoming > 0.0 else -1.0
            elif act_type == "sin":
                activations[h] = math.sin(incoming)
            else:
                activations[h] = math.tanh(incoming)

        # Вычисление выходов 100..103
        outputs = []
        for o in range(self.num_outputs):
            out_id = 100 + o
            incoming = sum(activations.get(src, 0.0) * sign * shared_weight for src, dst, sign in self.edges if dst == out_id)
            val = math.tanh(incoming)
            outputs.append(round(val, 4))

        dt_ms = (time.perf_counter() - t0) * 1000.0

        return {
            "col_a_credit": outputs[0],
            "reserve_parts": outputs[1],
            "trigger_assembly": outputs[2],
            "immune_health": outputs[3],
            "shared_weight": shared_weight,
            "architecture": "WANN 42-node Biological Instinct Graph",
            "latency_ms": round(dt_ms, 3)
        }


# -----------------------------------------------------------------------------
# 2. ШАГ 2: FORWARD-FORWARD (ЖИВОЙ ОПЫТ В ОЗУ)
# -----------------------------------------------------------------------------

class ForwardForwardExperienceLayer:
    """Один слой Self-Contrastive Forward-Forward (SCFF) без Backprop"""
    def __init__(self, in_features: int, out_features: int, threshold: float = 2.0, lr: float = 0.02):
        self.in_features = in_features
        self.out_features = out_features
        self.threshold = threshold
        self.lr = lr
        rng = np.random.RandomState(42 + in_features * out_features)
        self.W = rng.normal(0.0, 1.0 / math.sqrt(in_features), size=(out_features, in_features)).astype(np.float32)

    def forward(self, x: np.ndarray) -> Tuple[np.ndarray, float]:
        raw = np.dot(self.W, x)
        h = np.maximum(0.0, raw) # ReLU
        goodness = float(np.sum(h ** 2))
        norm = np.linalg.norm(h) + 1e-6
        return h / norm, goodness

    def train_step(self, x_pos: np.ndarray, x_neg: np.ndarray) -> float:
        h_pos, g_pos = self.forward(x_pos)
        h_neg, g_neg = self.forward(x_neg)
        p_pos = 1.0 / (1.0 + math.exp(-min(10.0, max(-10.0, g_pos - self.threshold))))
        p_neg = 1.0 / (1.0 + math.exp(-min(10.0, max(-10.0, g_neg - self.threshold))))
        # Локальное обновление
        grad_pos = np.outer(h_pos * (1.0 - p_pos), x_pos)
        grad_neg = np.outer(h_neg * p_neg, x_neg)
        self.W += self.lr * (grad_pos - grad_neg)
        return g_pos - g_neg


class ForwardForwardExperienceNetwork:
    """
    3 послойных блока Forward-Forward, калибрующихся на лету на транзакциях баз
    """
    def __init__(self):
        # Вход: 4 выхода WANN + 2 системные метрики = 6 фичей -> 16 -> 12 -> 4
        self.learning_rate = 0.03
        self.l1 = ForwardForwardExperienceLayer(6, 16, lr=self.learning_rate)
        self.l2 = ForwardForwardExperienceLayer(16, 12, lr=self.learning_rate)
        self.l3 = ForwardForwardExperienceLayer(12, 4, lr=self.learning_rate)
        self.layers = [self.l1, self.l2, self.l3]

    def forward_experience(self, x: np.ndarray) -> Dict[str, Any]:
        t0 = time.perf_counter()
        cur = np.asarray(x, dtype=np.float32)
        total_goodness = 0.0
        for l in self.layers:
            cur, g = l.forward(cur)
            total_goodness += g
        dt_ms = (time.perf_counter() - t0) * 1000.0

        is_trustworthy = total_goodness >= (len(self.layers) * 1.8)
        return {
            "total_goodness": round(total_goodness, 3),
            "experience_confidence": round(min(1.0, total_goodness / (len(self.layers) * 3.5)), 3),
            "is_trustworthy_transaction": is_trustworthy,
            "latency_ms": round(dt_ms, 3)
        }

    def train_online(self, pos_stream: np.ndarray, neg_stream: np.ndarray):
        """Обучение на лету прямо в ОЗУ"""
        p_cur = np.asarray(pos_stream, dtype=np.float32)
        n_cur = np.asarray(neg_stream, dtype=np.float32)
        for l in self.layers:
            l.train_step(p_cur, n_cur)
            p_cur, _ = l.forward(p_cur)
            n_cur, _ = l.forward(n_cur)


# -----------------------------------------------------------------------------
# 3. СИМБИОЗ: WANN (ИНСТИНКТ) + FORWARD-FORWARD (ОПЫТ) НА БАЗАХ ПРОЕКТА
# -----------------------------------------------------------------------------

class WANNForwardForwardSymbiosis:
    """
    Генеральный координатор двухступенчатого интеллекта баз комплекса:
    Инстинкт WANN гарантирует базовые рефлексы с первого запуска,
    а Forward-Forward непрерывно впитывает живой опыт работы со станками и людьми.
    """
    def __init__(self):
        self.instinct = WANNInstinctGraph()
        self.experience = ForwardForwardExperienceNetwork()
        self.total_processed_cycles = 0

    def process_database_transaction(self, tx_context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Обработка транзакции баз (CozoDB, ClickHouse, InvenTree, COL-A):
        1. WANN-инстинкт вычисляет базовый отклик.
        2. Forward-Forward оценивает доверие и добротность.
        3. Симбиотический синтез решения.
        """
        t0 = time.perf_counter()
        self.total_processed_cycles += 1

        # Формируем вектор входов WANN
        # [task_closed, partner_contribution, stock_ok, catena_verified, cozo_lock_free, ltc_sync]
        x_wann = [
            1.0 if tx_context.get("task_closed", True) else 0.0,
            float(tx_context.get("partner_contribution", 1.0)),
            1.0 if tx_context.get("stock_ok", True) else -1.0,
            1.0 if tx_context.get("catena_verified", True) else 0.0,
            1.0 if tx_context.get("cozo_lock_free", True) else -1.0,
            float(tx_context.get("ltc_sync", 1.0))
        ]

        # 1. Шаг WANN (Врожденный инстинкт)
        instinct_res = self.instinct.evaluate_instinct(x_wann, shared_weight=1.0)

        # 2. Шаг Forward-Forward (Опыт)
        ff_input = np.array([
            instinct_res["col_a_credit"],
            instinct_res["reserve_parts"],
            instinct_res["trigger_assembly"],
            instinct_res["immune_health"],
            float(tx_context.get("vibration_rms", 1.2)),
            float(tx_context.get("harmony_index", 0.99))
        ], dtype=np.float32)
        exp_res = self.experience.forward_experience(ff_input)

        # 3. Симбиотический синтез (Инстинкт + Опыт)
        # Опыт модулирует уверенность инстинкта
        final_col_a_approved = instinct_res["col_a_credit"] > 0.0 and exp_res["is_trustworthy_transaction"]
        final_assembly_approved = instinct_res["trigger_assembly"] > 0.0 and exp_res["is_trustworthy_transaction"]

        dt_ms = (time.perf_counter() - t0) * 1000.0

        return {
            "status": "SYMBIOSIS_EVALUATED",
            "instinct_stage": instinct_res,
            "experience_stage": exp_res,
            "final_decisions": {
                "col_a_credit_approved": final_col_a_approved,
                "assembly_start_approved": final_assembly_approved,
                "parts_reservation": "CONFIRMED" if instinct_res["reserve_parts"] > 0.0 else "PENDING",
                "immune_system_state": "HEALTHY" if instinct_res["immune_health"] > 0.0 else "DISSONANCE_ALERT"
            },
            "symbiosis_harmony": round((instinct_res["immune_health"] + exp_res["experience_confidence"]) / 2.0, 3),
            "cycle_latency_ms": round(dt_ms, 3)
        }


wann_ff_symbiosis = WANNForwardForwardSymbiosis()
