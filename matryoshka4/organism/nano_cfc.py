#!/usr/bin/env python3
"""
nano_cfc.py — ячейка CfC в закрытой форме (текст 15).

Суть текста: LNN/KAN-ODE на каждом шаге решают ОДУ численным
солвером (десятки подшагов) — медленно для MCU. CfC (Hasani,
Lechner et al., MIT) даёт АНАЛИТИЧЕСКОЕ решение замкнутой формы:
за один проход, без итераций, для любого Δt (включая плавающие
задержки кадров и асинхронные пакеты роя).

ОДУ утечайшего нейрона (наша модель):

    τ(u,h)·dh/dt = −h + tanh(W_h·[h,u] + b)

Если заморозить правую часть на шаге Δt, решение ТОЧНОЕ:

    h(t+Δt) = α·h + (1−α)·f,   α = e^(−Δt/τ(u,h)),   f = tanh(...)

— одна формула с экспонентой и нелинейностью; τ зависит от входа
(сигмоидная параметризация), поэтому ячейка «быстро реагирует»
на активный сигнал и «медленно» в покое. Никаких подшагов.

Демо (numpy-only, нано-правило):
1. `demo_closed_form` — нелинейный нейрон на частой сетке:
   замкнутая форма vs явный Эйлер того же шага vs эталонный RK4
   (много подшагов) — точность и СКОРОСТЬ (ускорение замеряется);
2. `demo_async` — нерегулярные интервалы Δt ∈ [5, 150] мс (кадры
   с задержкой, асинхронные маяки роя): CfC подставляет истинный
   Δt в формулу; Эйлер с «средним» шагом расходится на малых τ —
   честная демонстрация секции «рои» текста;
3. C-код шага ячейки — для MCU без солвера.
"""

import time

import numpy as np
from flask import Blueprint, jsonify, request

cfc_bp = Blueprint("cfc", __name__)


class CfcCell:
    """Ячейка CfC: закрытая форма, Δt — вход формулы (не солвер)."""

    def __init__(self, n_in: int = 8, n_h: int = 32, seed: int = 0):
        rng = np.random.default_rng(seed + 5500)
        self.n_in, self.n_h = n_in, n_h
        s_in, s_h = np.sqrt(1.0 / n_in), np.sqrt(1.0 / n_h)
        self.Wx = rng.normal(0, s_in, (n_in, n_h))
        self.Wh = rng.normal(0, s_h, (n_h, n_h))
        self.b = np.zeros(n_h)
        # τ = 0.006 + 0.8·sigmoid(Wτ·[u,h]+bτ) — входозависимая
        # постоянная времени; ДВЕ популяции: быстрые нейроны
        # (bτ=−6 → τ≈0.008 < Δt/2 — у явного Эйлера на шаге0.02
        # ВЗРЫВ, у замкнутой формы α=e^(−Δt/τ)>0 всегда) и медленные
        self.Wtau = rng.normal(0, 0.1, (n_in + n_h, n_h))
        self.btau = np.where(np.arange(n_h) < n_h // 2, -6.0, 1.0)

    @property
    def n_params(self) -> int:
        return (self.Wx.size + self.Wh.size + self.b.size
                + self.Wtau.size + self.btau.size)

    def size_bytes_f32(self) -> int:
        return self.n_params * 4

    def step(self, h: np.ndarray, u: np.ndarray, dt: float):
        """Один шаг закрытой формы: без итераций, за один проход."""
        x = np.concatenate([u, h])
        f = np.tanh(x[:self.n_in] @ self.Wx + h @ self.Wh + self.b)
        z = x @ self.Wtau + self.btau
        tau = 0.006 + 0.8 / (1.0 + np.exp(-z))       # sigmoid-τ
        alpha = np.exp(-dt / tau)
        return alpha * h + (1.0 - alpha) * f, tau

    def run(self, U: np.ndarray, dts: np.ndarray,
            h0: np.ndarray | None = None):
        """Последовательность: U (T, n_in), dts (T,) — свои Δt на шаг."""
        T = len(U)
        h = np.zeros(self.n_h) if h0 is None else h0.copy()
        H = np.empty((T, self.n_h))
        for i in range(T):
            h, _ = self.step(h, U[i], float(dts[i]))
            H[i] = h
        return H

    def c_step_code(self) -> str:
        return (
            "// CfC step — без солвера ОДУ, один проход:\n"
            "for (int i = 0; i < NH; i++) {\n"
            "  float z = dot(Wtau[i], x) + btau[i];\n"
            "  float tau = 0.006f + 0.8f/(1.f + expf(-z));\n"
            "  float a = expf(-dt / tau);            // экспонента\n"
            "  float f = tanhf(dot(Wh[i], h) + "
            "dot(Wx[i], u) + b[i]);\n"
            "  h[i] = a * h[i] + (1.f - a) * f;      // замкнутая форма\n"
            "}"
        )


# ---- эталон: настоящая ОДУ численно (много подшагов) -----------------
def _rhs(h, u, cell: CfcCell):
    f = np.tanh(u @ cell.Wx + h @ cell.Wh + cell.b)
    z = np.concatenate([u, h]) @ cell.Wtau + cell.btau
    tau = 0.006 + 0.8 / (1.0 + np.exp(-z))
    return (-h + f) / tau


def rk4_ref(h, u, cell: CfcCell, dt: float, sub: int):
    """Эталонное решение ОДУ: RK4, sub подшагов на интервал dt."""
    sh = dt / sub
    for _ in range(sub):
        k1 = _rhs(h, u, cell)
        k2 = _rhs(h + sh / 2 * k1, u, cell)
        k3 = _rhs(h + sh / 2 * k2, u, cell)
        k4 = _rhs(h + sh * k3, u, cell)
        h = h + sh / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
    return h


def _input_sequence(T: int, seed: int, n_in: int):
    """Вход: сумма синусов + меандр — нелинейность имеет что делать."""
    rng = np.random.default_rng(seed + 7700)
    t = np.arange(T) * 0.02
    U = np.empty((T, n_in))
    for j in range(n_in):
        w = rng.uniform(0.5, 4.0)
        ph = rng.uniform(0, 2 * np.pi)
        U[:, j] = np.sin(w * t + ph)
    U[:, 0] += np.sign(np.sin(2 * np.pi * 0.5 * t)) * 0.7   # меандр
    return U, t


# ---- демо 1: точность и скорость -------------------------------------
def demo_closed_form(seed: int = 0, T: int = 1500) -> dict:
    """Замкнутая форма vs Эйлер vs эталонный RK4 (по шагу 0.02 с)."""
    cell = CfcCell(seed=seed)
    U, _ = _input_sequence(T, seed, cell.n_in)
    dt = 0.02
    h_c = np.zeros(cell.n_h)
    h_e = np.zeros(cell.n_h)
    h_r = np.zeros(cell.n_h)

    t0 = time.perf_counter()
    for i in range(T):
        h_c, _ = cell.step(h_c, U[i], dt)
    t_closed = (time.perf_counter() - t0) * 1000.0

    t0 = time.perf_counter()
    with np.errstate(over="ignore", invalid="ignore"):
        for i in range(T):
            h_e = h_e + dt * _rhs(h_e, U[i], cell)  # явный Эйлер
    t_euler = (time.perf_counter() - t0) * 1000.0

    t0 = time.perf_counter()
    for i in range(T):
        h_r = rk4_ref(h_r, U[i], cell, dt, sub=40)  # эталон
    t_rk4 = (time.perf_counter() - t0) * 1000.0

    # скорость «боевого» RK4 с разумным числом подшагов
    t0 = time.perf_counter()
    h_s = np.zeros(cell.n_h)
    for i in range(T):
        h_s = rk4_ref(h_s, U[i], cell, dt, sub=10)
    t_sub10 = (time.perf_counter() - t0) * 1000.0

    mse_closed = float(np.mean((h_c - h_r) ** 2))
    mse_euler = float(np.mean((h_e - h_r) ** 2))
    # жёсткая задача (τ быстрых нейронов < Δt/2): явный Эйлер
    # на шаге 0.02 расходится до NaN — честный флаг вместо nan×
    blew = not np.isfinite(mse_euler)
    return {
        "steps": T,
        "dt": dt,
        "params": int(cell.n_params),
        "weights_f32_bytes": int(cell.size_bytes_f32()),
        "mse_closed_vs_rk4": mse_closed,
        "mse_euler_vs_rk4": None if blew else mse_euler,
        "euler_blew_up": bool(blew),
        "times_better_than_euler": (None if blew else
                                    round(mse_euler
                                          / max(mse_closed, 1e-15), 1)),
        "ms_closed": round(t_closed, 1),
        "ms_euler": round(t_euler, 1),
        "ms_rk4_sub10": round(t_sub10, 1),
        "ms_rk4_sub40": round(t_rk4, 1),
        "speedup_vs_rk4_sub10": round(t_sub10 / max(t_closed, 1e-9), 1),
        "speedup_vs_rk4_sub40": round(t_rk4 / max(t_closed, 1e-9), 1),
        "c_code": cell.c_step_code(),
    }


# ---- демо 2: асинхронные Δt (рои и задержки кадров) ------------------
def demo_async(seed: int = 0, T: int = 800) -> dict:
    """Нерегулярные интервалы: CfC с истинным Δt vs Эйлер со
    «средним» шагом (как ломается обычный пайплайн при задержках)."""
    cell = CfcCell(seed=seed)
    rng = np.random.default_rng(seed + 8800)
    U, _ = _input_sequence(T, seed, cell.n_in)
    # плавающие задержки: 5…150 мс (кадр с задержкой, маяк роя)
    dts = rng.uniform(0.005, 0.15, T)
    dt_mean = float(dts.mean())

    # эталон: та же ОДУ, RK4 с мелким шагом внутри каждого интервала
    h_r = np.zeros(cell.n_h)
    h_c = np.zeros(cell.n_h)
    h_e = np.zeros(cell.n_h)
    t0 = time.perf_counter()
    with np.errstate(over="ignore", invalid="ignore"):
        for i in range(T):
            h_r = rk4_ref(h_r, U[i], cell, float(dts[i]), sub=60)
            h_c, _ = cell.step(h_c, U[i], float(dts[i]))  # Δt → формула
            h_e = h_e + dt_mean * _rhs(h_e, U[i], cell)   # «средний» Δt
    ms = (time.perf_counter() - t0) * 1000.0

    mse_closed = float(np.mean((h_c - h_r) ** 2))
    mse_euler = float(np.mean((h_e - h_r) ** 2))
    blew = not np.isfinite(mse_euler)
    return {
        "gaps_ms": [round(float(dts.min() * 1000), 1),
                    round(float(dts.mean() * 1000), 1),
                    round(float(dts.max() * 1000), 1)],
        "dt_mean": round(dt_mean, 4),
        "mse_closed_true_dt": mse_closed,
        "mse_euler_mean_dt": None if blew else mse_euler,
        "euler_blew_up": bool(blew),
        "times_better": (None if blew else
                         round(mse_euler / max(mse_closed, 1e-15), 1)),
        "bounded": bool(np.all(np.isfinite(h_c))
                        and float(np.abs(h_c).max()) < 10.0),
        "ms_total": round(ms, 1),
    }


def run_all(seed: int = 0) -> dict:
    t0 = time.perf_counter()
    closed = demo_closed_form(seed=seed)
    async_ = demo_async(seed=seed)
    return {"closed_form": closed, "async": async_,
            "formula": "h(t+dt) = a*h + (1-a)*f, a = exp(-dt/tau(u,h))",
            "train_ms": round((time.perf_counter() - t0) * 1000.0, 1)}


# ------------------------------------------------------------------ маршруты
@cfc_bp.route("/api/nano/cfc", methods=["GET", "POST"])
def cfc_route():
    """CfC: закрытая форма без солвера — точность, скорость, Δt."""
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        seed = int(data.get("seed", 0))
    else:
        seed = int(request.args.get("seed", 0))
    res = run_all(seed=seed)
    return jsonify({"ok": True,
                    "architecture": "CfC (Closed-form Continuous-time)",
                    "framework": "numpy only", **res})
