"""Машина Цетлина (Tsetlin Machine, text 17) — нано-правило, без градиентов.

Бинарный TM (буквально по эталону pyTsetlinMachine 0.6.6, C-цикл обучения):

  • Вход — вектор из 2n ЛИТЕРАЛОВ: [x_1..x_n, ¬x_1..¬x_n] (append_negated).
  • Автомат на литерал: счётчик уверенности uint8 (лестница 1..2N, N=128,
    init 127): состояние 1..N = «исключить», N+1..2N = «включить» — литерал
    ВКЛЮЧЁН в клависулю, если старший бит установлен (≥128). Клависуля = И;
    на MCU проверка — одна инструкция (input & include_mask) == include_mask;
    магазин = uint8 матрица (J, 2n). Никаких float в обучении и весах.
  • Команды — чётные клависули = класс 1, нечётные = класс 0 (паритет j&1).
    class_sum = (чётные − нечётные), обрезан ±T; predict = class_sum > 0.
  • Фидбэк на пример (x, y), вероятность таргетинга клависули
    p = (T + (1−2y)·class_sum) / (2T): своих больше при низком своём отступе,
    чужих — при высоком (bandit-формула эталона):
      Type I (своя команда): случайный поток литералов p_stream=1/(s+1);
        клависуля сработала и включено ≤ max_inc → INC по ВЫПОЛНЕННЫМ
        литералам (включаем), DEC по невыполненным из потока (исключаем);
        иначе (не сработала / переполнена) → DEC по потоку (упрощаем).
      Type II (чужая команда, сработала на чужом примере — ложная тревога):
        признаки, равные 0 в этом примере, толкаются в Include — добавляется
        жёсткое условие ¬x_k, блокирующее ложное срабатывание впредь.
  • s управляет плотностью потока: s↑ → DEC реже → больше литералов.

Политика — упрощённый numpy-порт (пошаговый ±1 вместо битового инкремента
с переносом; поток — бернуллиевские испытания вместо normal-приближения).
Градиентов нет: только ±1 по лестнице. Детерминировано по seed.

Демонстрация (задача 36): скрытое правило (x2∧x5)∨(¬x9∧x12), шум 5%,
проверка на ВСЕЙ таблице истинности 2^16 против бесшумной истины,
извлечение правил строками и Jaccard с истинными термами.
"""

import numpy as np
from flask import Blueprint, jsonify, request

# ---- скрытое правило демо (n=16) ------------------------------------------
TRUE_TERMS = ((2, 5), (-9, 12))     # (x2∧x5) ∨ (¬x9∧x12)


def make_data(seed=0, n=16, terms=TRUE_TERMS, train_n=600, test_n=2000,
              noise=0.05):
    rng = np.random.default_rng(seed + 7700)
    X = rng.integers(0, 2, size=(train_n + test_n, n)).astype(np.uint8)

    def rule(Xb):
        y = np.zeros(len(Xb), dtype=np.uint8)
        for term in terms:
            m = np.ones(len(Xb), dtype=bool)
            for lit in term:
                k = abs(lit) - 1
                m &= (Xb[:, k] == 1) if lit > 0 else (Xb[:, k] == 0)
            y |= m.astype(np.uint8)
        return y

    y = rule(X)
    flip = rng.random(len(X)) < noise          # шум битов
    X = X.copy()
    X[flip] ^= 1
    y = (y ^ flip.astype(np.uint8))            # шум меток синхронно битам X
    return (X[:train_n], y[:train_n],
            X[train_n:], rule(X[train_n:]),      # тест: чистые X, истинные y
            rule(X[:train_n]))                   # (для отчёта)


def true_term_sets():
    """Истинные термы как множества литералов (+k = x_k, −k = ¬x_k)."""
    out = []
    for term in TRUE_TERMS:
        lits = set()
        for lit in term:
            k = abs(lit) - 1
            lits.add(("x%d" % (k + 1)) if lit > 0 else ("¬x%d" % (k + 1)))
        out.append(frozenset(lits))
    return out


class TsetlinMachine:
    """Бинарный TM: состояние (J, 2n) uint8, порог включения ≥128."""

    def __init__(self, n_bits=16, n_clauses=8, s=3.0, T=4.0,
                 max_included_literals=None, seed=0):
        self.n_bits = int(n_bits)
        self.J = int(n_clauses)
        self.s = float(s)
        self.T = float(T)
        self.n_lit = 2 * self.n_bits                  # [x, ¬x]
        self.max_inc = (self.n_lit if max_included_literals is None
                        else int(max_included_literals))
        self.rng = np.random.default_rng(seed + 7800)
        self.st = np.full((self.J, self.n_lit), 127, dtype=np.uint8)

    # -- вспомогательные ----------------------------------------------------
    def _features(self, x):
        """[x, ¬x] как uint8 вектор литералов."""
        xi = np.empty(self.n_lit, dtype=np.uint8)
        xi[:self.n_bits] = x
        xi[self.n_bits:] = 1 - x
        return xi

    def _included(self, j):
        return self.st[j] >= 128

    def clause_outputs(self, X):
        """(len(X), J): И по включённым литералам."""
        out = np.ones((len(X), self.J), dtype=np.uint8)
        for j in range(self.J):
            inc = self._included(j)
            if not inc.any():
                continue                              # пустая клависуля = 1
            xi = np.concatenate([X, 1 - X], axis=1)   # (m, 2n)
            out[:, j] = (xi[:, inc] == 1).all(axis=1).astype(np.uint8)
        return out

    def predict(self, X):
        outs = self.clause_outputs(X)
        even = outs[:, 0::2].sum(axis=1)
        odd = outs[:, 1::2].sum(axis=1)
        return (even > odd).astype(np.uint8)

    def _stream(self):
        """Случайный поток литералов: бернулли p=1/(s+1) (упрощение эталона)."""
        return self.rng.random(self.n_lit) < (1.0 / (self.s + 1.0))

    def _inc(self, j, mask):
        row = self.st[j]
        row[mask] = np.minimum(row[mask].astype(np.int16) + 1,
                               255).astype(np.uint8)

    def _dec(self, j, mask):
        row = self.st[j]
        row[mask] = np.maximum(row[mask].astype(np.int16) - 1,
                               0).astype(np.uint8)

    # -- обучение -----------------------------------------------------------
    def partial_fit(self, X, y, epochs=10):
        X = np.asarray(X, dtype=np.uint8)
        y = np.asarray(y, dtype=np.uint8)
        n = len(X)
        for _ in range(epochs):
            for i in self.rng.permutation(n):
                xi = self._features(X[i])
                outs = self.clause_outputs(X[i:i + 1])[0]
                target = int(y[i])
                class_sum = int(outs[0::2].sum()) - int(outs[1::2].sum())
                class_sum = max(-self.T, min(self.T, class_sum))
                p = (self.T + (1 - 2 * target) * class_sum) / (2 * self.T)
                for j in range(self.J):
                    if self.rng.random() >= p:
                        continue
                    ours = ((target == 1) == (j % 2 == 0))   # чёт→класс1
                    fired = bool(outs[j])
                    stream = self._stream()
                    if ours:
                        n_inc = int(self._included(j).sum())
                        if fired and n_inc <= self.max_inc:
                            # Type Ia: включаем выполненные, исключаем
                            # невыполненные из случайного потока
                            self._inc(j, xi == 1)
                            self._dec(j, (xi == 0) & stream)
                        else:
                            # Type Ib: упрощаем случайный поток
                            self._dec(j, stream)
                    elif fired:
                        # Type II: включаем невыполненный литерал-нарушитель
                        self._inc(j, (xi == 0) & (~self._included(j)))
        return self

    # -- интерпретируемость -------------------------------------------------
    def clause_strings(self, team=None):
        """Строки включённых литералов: «x2 ∧ ¬x9».

        team — класс: 1 = чётные клависули (прогноз class_sum>0), 0 = нечётные.
        """
        out = []
        for j in range(self.J):
            if team is not None and (j % 2) != (0 if team == 1 else 1):
                continue
            inc = self._included(j)
            lits = []
            for f in np.nonzero(inc)[0]:
                if f < self.n_bits:
                    lits.append("x%d" % (f + 1))
                else:
                    k = f - self.n_bits
                    if inc[k]:                          # x ∧ ¬x = ⊥
                        lits.append("⊥")
                    else:
                        lits.append("¬x%d" % (k + 1))
            out.append(" ∧ ".join(lits) if lits else "⊤")
        return out

    @property
    def state_bytes(self):
        return int(self.st.nbytes)


# -- демо: восстановление правила -------------------------------------------
def demo_rule_recovery(seed=0):
    Xtr, ytr, Xte, yte_true, ytr_true = make_data(seed=seed)
    tm = TsetlinMachine(n_bits=16, n_clauses=16, s=2.0, T=8.0, seed=seed)
    tm.partial_fit(Xtr, ytr, epochs=60)

    acc_noisy = float((tm.predict(Xte) == yte_true).mean())
    # исчерпывающая проверка: ВСЯ таблица истинности против бесшумной истины
    all_x = np.array([[int(b) for b in format(i, "016b")]
                      for i in range(2 ** 16)], dtype=np.uint8)
    truth = np.zeros(len(all_x), dtype=np.uint8)
    for term in TRUE_TERMS:
        m = np.ones(len(all_x), dtype=bool)
        for lit in term:
            m &= (all_x[:, abs(lit) - 1] == (1 if lit > 0 else 0))
        truth |= m.astype(np.uint8)
    acc_exh = float((tm.predict(all_x) == truth).mean())
    acc_majority = float(max(truth.mean(), 1 - truth.mean()))

    clauses = tm.clause_strings()          # все16 для отчёта
    learned_terms = set()                  # для правил — класс1 (сторона истины)
    for s in tm.clause_strings(team=1):
        if s == "⊤" or "⊥" in s:
            continue
        learned_terms.add(frozenset(s.split(" ∧ ")))
    true_terms = true_term_sets()
    jac = [len(lt & rt) / len(lt | rt) for lt in learned_terms
           for rt in true_terms if (lt & rt)]
    best_j = max([len(lt & rt) / len(lt | rt) for lt in learned_terms
                  for rt in true_terms] or [0.0])
    mean_j = float(np.mean(jac)) if jac else 0.0

    return {
        "seed": seed, "n_clauses": tm.J, "s": tm.s, "T": tm.T,
        "epochs": 60,
        "true_rule": "(x2 ∧ x5) ∨ (¬x9 ∧ x12)",
        "acc_noisy_test": round(acc_noisy, 4),
        "acc_exhaustive_vs_truth": round(acc_exh, 4),
        "acc_majority_baseline": round(acc_majority, 4),
        "clauses_learned": clauses,
        "jaccard_with_true_terms": [round(x, 3) for x in
                                    sorted([len(lt & rt) / len(lt | rt)
                                            for lt in learned_terms
                                            for rt in true_terms], reverse=True)[:4]],
        "best_jaccard": round(best_j, 3),
        "mean_jaccard": round(mean_j, 3),
        "state_bytes": tm.state_bytes,
        "recovered": bool(acc_exh >= 0.97 and best_j >= 0.7),
    }


def run_all(seed=0):
    res = {"rule": demo_rule_recovery(seed)}
    return res


# -- маршруты ---------------------------------------------------------------
tsetlin_bp = Blueprint("tsetlin", __name__)

_RUN_CACHE: dict = {}  # seed → run_all (№151, кэш прогрева)


@tsetlin_bp.route("/api/nano/tsetlin", methods=["GET", "POST"])
def tsetlin_route():
    """Машина Цетлина: лестничные автоматы, логические правила из битов."""
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        seed = int(data.get("seed", 0))
    else:
        seed = int(request.args.get("seed", 0))
    # №151: прогрев/кэш — прогон детерминирован по seed, повторные
    # запросы мгновенные (первый вызов ~7с не блокирует остальных)
    global _RUN_CACHE
    if seed not in _RUN_CACHE:
        _RUN_CACHE[seed] = run_all(seed=seed)
        if len(_RUN_CACHE) > 8:
            _RUN_CACHE.pop(next(iter(_RUN_CACHE)))
    res = _RUN_CACHE[seed]
    return jsonify({"ok": True,
                    "architecture": "Tsetlin Machine (лестничные автоматы)",
                    "framework": "numpy only", **res})


if __name__ == "__main__":
    import json
    print(json.dumps(run_all(seed=0), ensure_ascii=False, indent=1))
