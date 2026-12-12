"""МГУА / GMDH: рост формулы из шумных замеров датчика (текст 22).

Настоящий алгоритм Ивахненко (1968) — в отличие от заготовки
`IvakhnenkoGMDHNetwork` в polyphonic_biocenosis (там фиксированные
веса), здесь модель РАСТЁТ из данных:

1. Слой0 — входы (x1, x2).
2. Каждый слой: из всех пар текущих выходов строятся квадратичные
   полиномы Колмогорова–Габора
       y = a0 + a1·p + a2·q + a3·p² + a4·q² + a5·p·q
   коэффициенты — lstsq на обучающей доле.
3. ВНЕШНИЙ критерий регулярности: MSE на НЕВИДЕННОЙ доле (комплементарный
   принцип) — отбираются top-K узлов; слой останавливается, когда
   улучшение прекращается (или достигнут уровень шума σ²).
4. Лучшая цепочка раскрывается в строку формулы — готовую для прошивки.

Честные метрики: формула (символы), байты цепочки, MSE на свежих
бесшумных данных (приближение истинного закона), остановка по шуму,
сравнение с линейной базой, время роста.

Заявления текста:50–200 замеров, формула в сотни байт, стоп на уровне
шума, «прямой предшественник KAN/NAS». Внешний bauman-team/GMDH —
ссылка, не ставим (своя numpy-реализация, nano-подход).
"""

import time

import numpy as np
from flask import Blueprint, jsonify, request

# -- данные: шумный «датчик» с известным физическим законом -----------------
def make_sensor_data(seed=0, n=150, noise=0.15):
    """Замеры датчика: y = 1.4·x1·x2 − 0.6·x1² + 0.8·x2 + 0.5 + шум."""
    rng = np.random.default_rng(seed + 2201)
    x1 = rng.uniform(-1.0, 1.0, n)
    x2 = rng.uniform(-1.0, 1.0, n)
    true = 1.4 * x1 * x2 - 0.6 * x1 ** 2 + 0.8 * x2 + 0.5
    y = true + rng.normal(0.0, noise, n)
    return x1, x2, y, true


def _poly6(a, b):
    """Базис Колмогорова–Габора: [1, a, b, a², b², a·b]."""
    return np.stack([np.ones_like(a), a, b, a * a, b * b, a * b], axis=1)


# -- узел/цепочка -----------------------------------------------------------
class _Node:
    __slots__ = ("parents", "coef", "val_mse")

    def __init__(self, parents, coef, val_mse):
        self.parents = parents       # (id_p, id_q) или None для входов
        self.coef = coef             # (6,)
        self.val_mse = val_mse


class GMDH:
    """Каскадный МГУА: рост слоёв, внешний критерий, остановка по шуму."""

    def __init__(self, top_k=8, max_layers=4, noise_var=0.15 ** 2,
                 seed=0):
        self.top_k = top_k
        self.max_layers = max_layers
        self.noise_var = noise_var
        self.rng = np.random.default_rng(seed + 2202)
        self.nodes = {}              # id → _Node (входы: id 0,1 без узла)
        self.next_id = 2
        self.history = []            # mse по слоям
        self.n_candidates = 0

    # -- входы --------------------------------------------------------------
    @staticmethod
    def _raw(i, x1, x2):
        return x1 if i == 0 else x2

    def _expand(self, nid, x1, x2):
        """Значение узла (входы — сырые, узлы — полином от родителей)."""
        if nid < 2:
            return self._raw(nid, x1, x2)
        node = self.nodes[nid]
        p = self._expand(node.parents[0], x1, x2)
        q = self._expand(node.parents[1], x1, x2)
        return _poly6(p, q) @ node.coef

    def fit(self, x1, x2, y):
        n = len(y)
        perm = self.rng.permutation(n)
        n_tr = int(n * 0.7)
        tr, va = perm[:n_tr], perm[n_tr:]
        y_tr, y_va = y[tr], y[va]

        layer_ids = [0, 1]                     # входы
        best_val = np.inf
        self.history = []
        self.n_candidates = 0

        for layer in range(1, self.max_layers + 1):
            cands = []
            for i in range(len(layer_ids)):
                for j in range(i, len(layer_ids)):
                    a = self._expand(layer_ids[i], x1[tr], x2[tr])
                    b = self._expand(layer_ids[j], x1[tr], x2[tr])
                    A = _poly6(a, b)
                    coef, *_ = np.linalg.lstsq(A, y_tr, rcond=None)
                    av = self._expand(layer_ids[i], x1[va], x2[va])
                    bv = self._expand(layer_ids[j], x1[va], x2[va])
                    pred = _poly6(av, bv) @ coef
                    mse = float(np.mean((pred - y_va) ** 2))
                    self.n_candidates += 1
                    cands.append((mse, layer_ids[i], layer_ids[j], coef))
            if not cands:
                break
            cands.sort(key=lambda c: c[0])
            layer_best = cands[0][0]

            # остановка: улучшения нет или достигнут уровень шума
            if layer_best >= best_val:
                self.history.append({"layer": layer, "best_val": round(best_val, 6),
                                     "stopped": "no_improvement"})
                break
            if layer_best <= self.noise_var * 1.1:
                best_val = layer_best
                self.history.append({"layer": layer, "best_val": round(best_val, 6),
                                     "stopped": "noise_floor"})
                # узел всё равно добавляем — он и есть итоговая модель
                mse, p, q, coef = cands[0]
                nid = self.next_id
                self.nodes[nid] = _Node((p, q), coef, mse)
                self.best_id = nid
                break

            best_val = layer_best
            new_ids = []
            for mse, p, q, coef in cands[: self.top_k]:
                nid = self.next_id
                self.nodes[nid] = _Node((p, q), coef, mse)
                new_ids.append(nid)
                self.next_id += 1
            self.history.append({"layer": layer,
                                 "best_val": round(layer_best, 6),
                                 "kept": len(new_ids)})
            layer_ids = new_ids
            self.best_id = new_ids[0] if new_ids else getattr(self, "best_id", None)

        if not hasattr(self, "best_id"):
            self.best_id = None
        return self

    # -- формула ------------------------------------------------------------
    def _chain_nodes(self, nid, acc=None):
        if acc is None:
            acc = []
        if nid is None or nid < 2 or nid in acc:
            return acc
        acc.append(nid)
        node = self.nodes[nid]
        self._chain_nodes(node.parents[0], acc)
        self._chain_nodes(node.parents[1], acc)
        return acc

    @staticmethod
    def _fmt(v):
        return f"{v:.4g}"

    def _formula(self, nid):
        if nid < 2:
            return "x1" if nid == 0 else "x2"
        node = self.nodes[nid]
        p = self._formula(node.parents[0])
        q = self._formula(node.parents[1])
        a = node.coef
        return (f"({self._fmt(a[0])} + {self._fmt(a[1])}·{p} + "
                f"{self._fmt(a[2])}·{q} + {self._fmt(a[3])}·{p}² + "
                f"{self._fmt(a[4])}·{q}² + {self._fmt(a[5])}·{p}·{q})")

    def predict(self, x1, x2):
        return self._expand(self.best_id, x1, x2)

    def formula(self):
        """Компактная таблица узлов (топологический порядок цепочки):
        n_id = ... от родителей n_p / n_q или x1,x2. Размер линейный
        по числу узлов, без взрывной вложенности."""
        if self.best_id is None:
            return ""
        chain = sorted(self._chain_nodes(self.best_id))

        def ref(nid):
            if nid < 2:
                return "x1" if nid == 0 else "x2"
            return f"n{nid}"

        lines = []
        for nid in chain:
            node = self.nodes[nid]
            p, q = ref(node.parents[0]), ref(node.parents[1])
            a = node.coef
            if p == q:
                # одинаковые родители: сложить подобные слагаемые
                lines.append(
                    f"n{nid} = {self._fmt(a[0])} + "
                    f"{self._fmt(a[1] + a[2])}·{p} + "
                    f"{self._fmt(a[3] + a[4] + a[5])}·{p}²")
            else:
                lines.append(
                    f"n{nid} = {self._fmt(a[0])} + {self._fmt(a[1])}·{p} + "
                    f"{self._fmt(a[2])}·{q} + {self._fmt(a[3])}·{p}² + "
                    f"{self._fmt(a[4])}·{q}² + {self._fmt(a[5])}·{p}·{q}")
        return " ; ".join(lines)

    def deploy_bytes(self):
        """Цепочка для MCU: id родителей (u8×2) + 6×f32 на узел."""
        return len(self._chain_nodes(self.best_id)) * (2 + 6 * 4)


# -- демо -------------------------------------------------------------------
def demo_gmdh(seed=0, n=150, noise=0.15):
    x1, x2, y, true = make_sensor_data(seed=seed, n=n, noise=noise)
    t0 = time.perf_counter()
    model = GMDH(top_k=8, max_layers=4, noise_var=noise ** 2,
                 seed=seed).fit(x1, x2, y)
    grow_ms = (time.perf_counter() - t0) * 1e3

    # свежая бесшумная выборка: насколько формула близка к истинному закону
    xs1, xs2, ys_true, _ = make_sensor_data(seed=seed + 999, n=400,
                                            noise=0.0)
    pred = model.predict(xs1, xs2)
    mse_true = float(np.mean((pred - ys_true) ** 2))

    # тест на СВЕЖИХ шумных замерах (не участвовали в росте)
    xt1, xt2, yt, _ = make_sensor_data(seed=seed + 555, n=300,
                                       noise=noise)
    mse_test = float(np.mean((model.predict(xt1, xt2) - yt) ** 2))

    # базы: линейный полином и среднее
    A = np.stack([np.ones_like(x1), x1, x2], axis=1)
    w, *_ = np.linalg.lstsq(A, y, rcond=None)
    mse_linear = float(np.mean((np.stack([np.ones_like(xt1), xt1, xt2],
                                         axis=1) @ w - yt) ** 2))
    mse_mean = float(np.mean((yt - y.mean()) ** 2))

    formula = model.formula()
    chain = len(model._chain_nodes(model.best_id))
    final_val = model.history[-1]["best_val"] if model.history else None
    return {
        "n_samples": n, "noise_sigma": noise,
        "true_law": "1.4·x1·x2 − 0.6·x1² + 0.8·x2 + 0.5",
        "formula": formula,
        "layers_grown": len(model.history),
        "candidates": model.n_candidates,
        "chain_nodes": chain,
        "formula_chars": len(formula),
        "deploy_bytes": model.deploy_bytes(),
        "mse_vs_true_law": round(mse_true, 5),
        "mse_test_noisy": round(mse_test, 5),
        "mse_linear_baseline": round(mse_linear, 5),
        "mse_mean_baseline": round(mse_mean, 5),
        "noise_var": round(noise ** 2, 5),
        "final_val_mse": final_val,
        "noise_reached": bool(final_val is not None and
                              final_val <= noise ** 2 * 1.5),
        "grow_ms": round(grow_ms, 2),
        "history": model.history,
        "beats_linear": bool(mse_test < mse_linear),
    }


def run_all(seed=0):
    return {"gmdh": demo_gmdh(seed), "dim": 2}


# -- маршруты ---------------------------------------------------------------
gmdh_bp = Blueprint("gmdh", __name__)


@gmdh_bp.route("/api/nano/gmdh", methods=["GET", "POST"])
def gmdh_route():
    """МГУА: рост полиномиальной формулы из шумных замеров датчика."""
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        seed = int(data.get("seed", 0))
    else:
        seed = int(request.args.get("seed", 0))
    res = run_all(seed=seed)
    return jsonify({"ok": True,
                    "architecture": "МГУА / GMDH (Ивахненко, 1968)",
                    "framework": "numpy only", **res})


if __name__ == "__main__":
    import json
    print(json.dumps(run_all(seed=0), ensure_ascii=False, indent=1))
