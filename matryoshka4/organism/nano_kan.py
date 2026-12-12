#!/usr/bin/env python3
"""
nano_kan.py — нано-сеть Колмогорова — Арнольда (KAN), текст 9.

Идея текста: в KAN на каждой связи стоит не фиксированное число, а
ОБУЧАЕМАЯ функция (сплайн) — «сеть из нескольких десятков узлов
находит точные физические формулы». Реализация своя, numpy-only,
без фреймворков (правило проекта: только нано, КБ-веса):

- HatSpline — сплайн-функция на связи: равномерные узлы, «шляпные»
  (hat) базисные функции, коэффициенты — замкнутое решение lstsq
  (обучение за миллисекунды, без градиентов);
- Демо 1 «формула»: период маятника T(L) = 2π·√(L/g) из 100 замеров —
  сплайн находит √, линейная регрессия проваливается;
- Демо 2 «композиция»: f(x,y) = (x+y)² — узел-сумма + сплайн Φ,
  внутренние сплайны φx, φy дообучаются чередованием (lstsq для Φ,
  локальный градиент по узлам φ — шляпный базис локален);
- Демо 3 «авто-символизация» (текст 13): обученный сплайн на
  ЗАШУМЛЁННЫХ данных датчиков сворачивается в элементарную формулу
  (auto_symbolic по-нашему, numpy): библиотека {linear, quadratic,
  power A·x^b, exp A·e^(bx), sin+cos} → лучший кандидат по MSE →
  строка формулы + готовый C-код; из формулы восстанавливаются
  физические константы (g маятника, коэффициент сопротивления, τ RC).

Вес моделей — десятки узлов (единицы КБ), «на лету» — train в мс.
"""

import time

import numpy as np
from flask import Blueprint, jsonify, request

nano_kan_bp = Blueprint("nano_kan", __name__)

N_KNOTS = 17          # узлов сплайна (16 интервалов) — «десятки узлов»


class HatSpline:
    """Одномерный сплайн: обучаемая функция на связи KAN."""

    def __init__(self, lo: float, hi: float, n_knots: int = N_KNOTS):
        self.knots = np.linspace(lo, hi, n_knots)
        self.coef = self.knots.copy()      # инициализация: тождество

    def basis(self, x: np.ndarray) -> np.ndarray:
        """Матрица «шляпных» функций: (len(x), n_knots)."""
        x = np.asarray(x, dtype=np.float64)
        h = self.knots[1] - self.knots[0]
        d = np.abs(x[:, None] - self.knots[None, :]) / h
        return np.clip(1.0 - d, 0.0, 1.0)

    def fit(self, x: np.ndarray, y: np.ndarray) -> None:
        """Обучение за замкнутым решением lstsq (мс, без градиентов)."""
        X = self.basis(x)
        c, *_ = np.linalg.lstsq(X, np.asarray(y, dtype=np.float64),
                                rcond=None)
        self.coef = c

    def __call__(self, x: np.ndarray) -> np.ndarray:
        return self.basis(x) @ self.coef

    def derivative(self, x: np.ndarray, eps: float = 1e-4) -> np.ndarray:
        return (self(x + eps) - self(x - eps)) / (2 * eps)

    def size_bytes(self) -> int:
        return int(self.knots.nbytes + self.coef.nbytes)


def demo_formula(n: int = 100, seed: int = 0) -> dict:
    """Демо 1: найти T(L) = 2π√(L/g) по 100 замерам."""
    rng = np.random.default_rng(seed)
    g = 9.81
    L = np.sort(rng.uniform(0.5, 2.0, n))
    T = 2 * np.pi * np.sqrt(L / g) + rng.normal(0, 0.002, n)  # шум замера

    t0 = time.perf_counter()
    kan = HatSpline(float(L.min()), float(L.max()))
    kan.fit(L, T)
    train_ms = (time.perf_counter() - t0) * 1000.0

    # проверка на плотной сетке против ТОЧНОЙ формулы
    Ls = np.linspace(0.5, 2.0, 200)
    exact = 2 * np.pi * np.sqrt(Ls / g)
    kan_pred = kan(Ls)
    kan_mae = float(np.mean(np.abs(kan_pred - exact)))

    # база: линейная регрессия T ≈ a·L + b
    A = np.hstack([L[:, None], np.ones((n, 1))])
    w, *_ = np.linalg.lstsq(A, T, rcond=None)
    lin_pred = np.hstack([Ls[:, None], np.ones((200, 1))]) @ w
    lin_mae = float(np.mean(np.abs(lin_pred - exact)))

    return {
        "task": "T(L) = 2π√(L/g) — период маятника",
        "params_kan": int(len(kan.coef)),
        "model_bytes": kan.size_bytes(),
        "train_ms": round(train_ms, 3),
        "mae_kan": round(kan_mae, 5),
        "mae_linear": round(lin_mae, 5),
        "times_better": round(lin_mae / max(kan_mae, 1e-12), 1),
        "found_sqrt": bool(kan_mae < 0.02 * float(exact.max())),
    }


def demo_composition(n: int = 300, seed: int = 0, epochs: int = 30) -> dict:
    """Демо 2: f(x,y) = (x+y)² — узел-сумма + сплайн + обучаемые φ."""
    rng = np.random.default_rng(seed)
    x = rng.uniform(-1, 1, n)
    y = rng.uniform(-1, 1, n)
    f = (x + y) ** 2

    split = int(n * 0.75)
    xt, yt, ft = x[:split], y[:split], f[:split]
    xv, yv, fv = x[split:], y[split:], f[split:]

    phi_x = HatSpline(-1, 1)     # стартуют как тождество
    phi_y = HatSpline(-1, 1)
    Phi = HatSpline(-2, 2)       # выход: u = φx(x)+φy(y) ∈ [-2, 2]

    t0 = time.perf_counter()
    lr = 0.15
    for _ in range(epochs):
        u = phi_x(xt) + phi_y(yt)
        Phi.fit(u, ft)                       # Φ — lstsq при данных φ
        # локальный градиент узлов φ: шляпный базис локален
        r = Phi(u) - ft
        dL_du = 2.0 * r * Phi.derivative(u)
        for spl, xs in ((phi_x, xt), (phi_y, yt)):
            B = spl.basis(xs)
            grad = (B * dL_du[:, None]).mean(axis=0)
            spl.coef = spl.coef - lr * grad
            spl.coef = np.clip(spl.coef, -4.0, 4.0)
    train_ms = (time.perf_counter() - t0) * 1000.0

    u_v = phi_x(xv) + phi_y(yv)
    kan_pred = Phi(u_v)
    kan_mae = float(np.mean(np.abs(kan_pred - fv)))

    # база: линейная по (x, y)
    A = np.hstack([xv[:, None], yv[:, None], np.ones((len(xv), 1))])
    w, *_ = np.linalg.lstsq(A, fv, rcond=None)
    lin_mae = float(np.mean(np.abs(A @ w - fv)))

    params = (len(phi_x.coef) + len(phi_y.coef) + len(Phi.coef))
    return {
        "task": "f(x,y) = (x+y)² — узел-сумма + сплайн",
        "params_kan": int(params),
        "epochs": epochs,
        "train_ms": round(train_ms, 3),
        "mae_kan": round(kan_mae, 5),
        "mae_linear": round(lin_mae, 5),
        "times_better": round(lin_mae / max(kan_mae, 1e-12), 1),
        "formula_found": bool(kan_mae < 0.02),
    }


# ------------------------------------------- авто-символизация (текст 13)
def _fit_linear(xs: np.ndarray, ys: np.ndarray):
    D = np.hstack([np.ones((len(xs), 1)), xs[:, None]])
    c, *_ = np.linalg.lstsq(D, ys, rcond=None)
    return (c, D @ c,
            f"{c[0]:.4g} + {c[1]:.4g}*x",
            f"return {c[0]:.6g}f + {c[1]:.6g}f*x;")


def _fit_quadratic(xs: np.ndarray, ys: np.ndarray):
    D = np.hstack([np.ones((len(xs), 1)), xs[:, None], (xs ** 2)[:, None]])
    c, *_ = np.linalg.lstsq(D, ys, rcond=None)
    return (c, D @ c,
            f"{c[0]:.4g} + {c[1]:.4g}*x + {c[2]:.4g}*x^2",
            f"return {c[0]:.6g}f + {c[1]:.6g}f*x + {c[2]:.6g}f*x*x;")


def _fit_power(xs: np.ndarray, ys: np.ndarray):
    """Степень: ln y = ln A + b·ln x (log-log), затем уточнение
    (A, b) в исходном пространстве — иначе кусочно-линейный сплайн
    выигрывает у честной степени за счёт «лесенки»."""
    if np.any(xs <= 0):
        return None
    pos = ys > 0
    if int(pos.sum()) < 10:
        return None
    b0, lnA = np.polyfit(np.log(xs[pos]), np.log(ys[pos]), 1)
    best_mse, A, b = np.inf, 1.0, float(b0)
    for bb in np.linspace(b0 - 0.3, b0 + 0.3, 61):
        xb = xs ** bb
        aa = float(xb @ ys / (xb @ xb))       # A — замкнуто при фикс. b
        mse = float(np.mean((aa * xb - ys) ** 2))
        if mse < best_mse:
            best_mse, A, b = mse, aa, float(bb)
    pred = A * xs ** b
    # «ближайшая школьная функция» — округление показателя
    simple = None
    for p, name in ((0.5, "sqrt"), (1.0, "x"), (2.0, "x^2"), (3.0, "x^3")):
        if abs(b - p) < 0.03:
            simple = name
    return (np.array([A, b]), pred,
            f"{A:.4g} * x^{b:.4g}" + (f"  ~ {A:.4g}*{simple}"
                                      if simple else ""),
            f"return {A:.6g}f * powf(x, {b:.6g}f);")


def _fit_exp(xs: np.ndarray, ys: np.ndarray):
    """Показатель: ln y = ln A + b·x (log-linear lstsq)."""
    if np.any(ys <= 0):
        return None
    b, lnA = np.polyfit(xs, np.log(ys), 1)
    A = float(np.exp(lnA))
    pred = A * np.exp(b * xs)
    return (np.array([A, b]), pred,
            f"{A:.4g} * exp({b:.4g}*x)",
            f"return {A:.6g}f * expf({b:.6g}f*x);")


def _fit_sincos(xs: np.ndarray, ys: np.ndarray):
    D = np.hstack([np.ones((len(xs), 1)), np.sin(xs)[:, None],
                   np.cos(xs)[:, None]])
    c, *_ = np.linalg.lstsq(D, ys, rcond=None)
    return (c, D @ c,
            f"{c[0]:.4g} + {c[1]:.4g}*sin(x) + {c[2]:.4g}*cos(x)",
            f"return {c[0]:.6g}f + {c[1]:.6g}f*sinf(x) "
            f"+ {c[2]:.6g}f*cosf(x);")


_LIB = (("linear", _fit_linear, 2), ("quadratic", _fit_quadratic, 3),
        ("power", _fit_power, 2), ("exp", _fit_exp, 2),
        ("sin_cos", _fit_sincos, 3))


def symbolicize(spl: "HatSpline", x: np.ndarray) -> dict:
    """auto_symbolic: ближайшая элементарная формула к обученному сплайну.

    По плотной сетке сплайн сравнивается с кандидатами библиотеки
    (MSE), выигрывает минимальная ошибка (перебор ≤5 кандидатов,
    ms). На выходе — строка формулы и готовый C-код.
    """
    # сетка оценки — квантили ДАННЫХ, а не равномерный min..max:
    # иначе редкие зоны (быстрый транзиент) весят как густонаселённые
    # и «тянут» формулу на себя (честная находка стадии KAN)
    x = np.asarray(x, dtype=np.float64)
    xs = np.unique(np.quantile(x, np.linspace(0.0, 1.0, 400)))
    ys = spl(xs)
    results = []
    for name, fitter, n_par in _LIB:
        out = fitter(xs, ys)
        if out is None:
            continue
        coef, pred, formula, c_code = out
        mse = float(np.mean((pred - ys) ** 2))
        results.append((mse, n_par, name, formula, c_code, coef))
    if not results:
        return {"found": None}
    # «ближайшая школьная функция»: в пределах 10% от лучшего MSE
    # побеждает ПРОСТОЙ кандидат (меньше параметров) — как auto_symbolic
    best_mse = min(r[0] for r in results)
    near = [r for r in results if r[0] <= 1.10 * best_mse]
    _, _, name, formula, c_code, coef = min(near, key=lambda r: (r[1], r[0]))
    chosen = next(r for r in results if r[2] == name)
    return {"found": name, "formula": formula, "c_code": c_code,
            "mse_formula": round(chosen[0], 12),
            "coef": [round(float(c), 6) for c in coef]}


def demo_symbolic(n: int = 120, seed: int = 0) -> dict:
    """Авто-символизация трёх физических законов по шумным датчикам.

    1. маятник  T(L) = 2π·√(L/g)     → восстановить g = 9.81;
    2. сопротивление F(v) = c·v²     → восстановить c = ½ρCdA;
    3. разряд RC  V(t) = V0·e^(−t/τ)  → восстановить τ = 2.0 с.
    """
    rng = np.random.default_rng(seed + 900)
    g_true, tau_true, v0 = 9.81, 2.0, 5.0
    c_true = 0.5 * 1.225 * 0.47 * 0.01       # ½·ρ·Cd·A

    laws = []

    def one_law(name, xs, ys_noisy, y_exact_fn, recover_fn):
        spl = HatSpline(float(xs.min()), float(xs.max()))
        spl.fit(xs, ys_noisy)
        sym = symbolicize(spl, xs)
        grid = np.linspace(float(xs.min()), float(xs.max()), 300)
        exact = y_exact_fn(grid)
        mae_spline = float(np.mean(np.abs(spl(grid) - exact)))
        rec = recover_fn(sym.get("coef"))
        laws.append({
            "law": name,
            "found": sym.get("found"),
            "formula": sym.get("formula"),
            "c_code": sym.get("c_code"),
            "mae_spline": round(mae_spline, 6),
            "mae_formula": None,
            **rec,
        })
        # MAE формулы против точного закона
        c = sym.get("coef")
        if c is None:
            return
        fn = {"linear": lambda g: c[0] + c[1] * g,
              "quadratic": lambda g: c[0] + c[1] * g + c[2] * g ** 2,
              "power": lambda g: c[0] * g ** c[1],
              "exp": lambda g: c[0] * np.exp(c[1] * g),
              "sin_cos": lambda g: (c[0] + c[1] * np.sin(g)
                                    + c[2] * np.cos(g))}[sym["found"]]
        laws[-1]["mae_formula"] = round(
            float(np.mean(np.abs(fn(grid) - exact))), 6)

    # 1) маятник: T = 2π√(L/g) + шум
    L = np.sort(rng.uniform(0.5, 2.0, n))
    T = 2 * np.pi * np.sqrt(L / g_true) + rng.normal(0, 0.002, n)
    one_law(
        "маятник T(L)=2π√(L/g)", L, T,
        lambda g: 2 * np.pi * np.sqrt(g / g_true),
        lambda c: ({"param_name": "g", "param_true": g_true,
                    "param_rec": round((2 * np.pi / c[0]) ** 2, 4),
                    "param_rel_err": round(abs((2 * np.pi / c[0]) ** 2
                                               - g_true) / g_true, 5)}
                   if c is not None and len(c) == 2 else {}))

    # 2) сопротивление: F = c·v² + шум
    v = np.sort(rng.uniform(0.5, 15.0, n))
    F = c_true * v ** 2 + rng.normal(0, 0.004, n)
    def recover_drag(c):
        # power (A, b≈2) → A; quadratic (a, b, c₂) → коэффициент x²
        if c is None:
            return {}
        rec = (float(c[0]) if len(c) == 2 else float(c[2]))
        return {"param_name": "c", "param_true": round(c_true, 6),
                "param_rec": round(rec, 6),
                "param_rel_err": round(abs(rec - c_true) / c_true, 5)}
    one_law(
        "сопротивление F(v)=c·v²", v, F,
        lambda vv: c_true * vv ** 2,
        recover_drag)

    # 3) разряд RC: V = V0·e^(−t/τ) + шум
    t = np.sort(rng.uniform(0.0, 6.0, n))
    V = v0 * np.exp(-t / tau_true) + rng.normal(0, 0.02, n)
    one_law(
        "разряд RC V(t)=V0·e^(−t/τ)", t, V,
        lambda tt: v0 * np.exp(-tt / tau_true),
        lambda c: ({"param_name": "tau", "param_true": tau_true,
                    "param_rec": round(float(-1.0 / c[1]), 4),
                    "param_rel_err": round(abs(-1.0 / c[1] - tau_true)
                                           / tau_true, 5)}
                   if c is not None and len(c) == 2 else {}))

    ok = sum(1 for w in laws
             if w.get("param_rel_err") is not None
             and w["param_rel_err"] < 0.05)
    return {"tasks": laws, "recovered": f"{ok}/3",
            "all_recovered": bool(ok == 3)}


def run_all() -> dict:
    return {"formula": demo_formula(), "composition": demo_composition(),
            "symbolic": demo_symbolic()}


# ------------------------------------------------------------------ маршруты
@nano_kan_bp.route("/api/nano/kan", methods=["GET", "POST"])
def nano_kan_route():
    """Нано-KAN: обучаемые функции на связях, точные формулы, КБ-вес."""
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        seed = int(data.get("seed", 0))
        epochs = int(data.get("epochs", 30))
    else:
        seed = int(request.args.get("seed", 0))
        epochs = int(request.args.get("epochs", 30))
    if not (1 <= epochs <= 200):
        return jsonify({"ok": False, "error": "epochs должно быть 1–200"}), 400
    res = {"formula": demo_formula(seed=seed),
           "composition": demo_composition(seed=seed, epochs=epochs),
           "symbolic": demo_symbolic(seed=seed)}
    return jsonify({"ok": True, "architecture": "KAN (Kolmogorov-Arnold)",
                    "framework": "numpy only", **res})
