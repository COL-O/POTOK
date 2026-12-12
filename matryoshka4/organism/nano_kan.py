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
  локальный градиент по узлам φ — шляпный базис локален).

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


def run_all() -> dict:
    return {"formula": demo_formula(), "composition": demo_composition()}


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
           "composition": demo_composition(seed=seed, epochs=epochs)}
    return jsonify({"ok": True, "architecture": "KAN (Kolmogorov-Arnold)",
                    "framework": "numpy only", **res})
