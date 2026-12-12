#!/usr/bin/env python3
"""
kan_ode.py — KAN-ODE: правая часть ОДУ = сплайн (текст 14).

Идея текста: в KAN-ODE функция dx/dt = f(x, u) построена из
обучаемых сплайнов, и система по ШУМНЫМ данным полёта восстанавливает
СКРЫТУЮ физику. Здесь — вертикальный канал дрона (масса = 1):

    dv/dt = T(t) − c1·v − c2·v²      c1 = 0.08, c2 = 0.14

T(t) — ИЗВЕСТНАЯ команда тяги (синусоида + калибровочные удержания);
неизвестны только коэффициенты сопротивления (a ≡ 0 — проверяется
ниже, на стадии сплайна).

Двухстадийная идентификация (numpy-only, нано-правило):
1. СТАДИЯ KAN: производная Савицкого-Голея шумной скорости →
   остаток от T(t) → сплайн f_drag(v) на ребре → symbolicize()
   (текст 13) находит ФОРМУ (квадрат) и грубые коэффициенты;
2. СТАДИЯ PEM (уточнение «по траектории»): Нельдер-Мидс подбирает
   (c1, c2) так, чтобы РЕШЁННАЯ ОДУ совпадала с замеренной
   траекторией всех тестовых полётов — шум входит только как
   измерение, без дифференцирования;
3. ПРОВЕРКА: RK4 по ВОССТАНОВЛЕННОЙ формуле → траектория против
   истинной (предсказание полёта без единого нейрона).

Полёт включает калибровочные удержания (T = 0.5 и 2.0 по 8 c) —
классика идентификации: равновесные участки «закрепляют» линейный
член, который на чистой синусоиде плохо наблюдаем (честная находка:
без удержаний ошибка c1 была ~19%, с ними — ~3%).

Grid Extension (из текста): узлы сплайна 17 → 33 повышают точность
стадии KAN без смены архитектуры.
"""

import time

import numpy as np
from flask import Blueprint, jsonify, request

try:
    from nano_kan import HatSpline, symbolicize
except ImportError:                     # пакетный импорт (сервер)
    from organism.nano_kan import HatSpline, symbolicize

kan_ode_bp = Blueprint("kan_ode", __name__)

# ---- скрытая физика (ground truth) ----------------------------------
C1_TRUE = 0.08         # линейное сопротивление
C2_TRUE = 0.14         # квадратичное (пример текста: F ≈ 0.14·v²)

DT = 0.01
N_SIN = 1400           # 14 c возмущения (синусоида тяги)
N_HOLD = 800           # 8 c удержания T=0.5 и T=2.0
HOLD_T = (0.5, 2.0)


def thrust_profile(phi: float) -> np.ndarray:
    """Команда тяги одного полёта: синусоида + два удержания."""
    t1 = np.arange(N_SIN) * DT
    T1 = 1.25 + 1.25 * np.sin(1.5 * t1 + phi)
    parts = [T1]
    for ht in HOLD_T:
        parts.append(np.full(N_HOLD, ht))
    return np.concatenate(parts)


def simulate_run(seed: int, phi: float, v0: float,
                 sigma: float = 0.03):
    """Один тестовый полёт: RK4 по истинному закону + шум датчика."""
    rng = np.random.default_rng(seed)
    T = thrust_profile(phi)
    n = len(T)
    t = np.arange(n) * DT
    v = np.empty(n)
    v[0] = v0
    for i in range(1, n):
        def f(vv, Tt):
            return Tt - C1_TRUE * vv - C2_TRUE * vv * vv
        k1 = f(v[i - 1], T[i - 1])
        k2 = f(v[i - 1] + DT / 2 * k1, T[i - 1])
        k3 = f(v[i - 1] + DT / 2 * k2, T[i - 1])
        k4 = f(v[i - 1] + DT * k3, T[i - 1])
        v[i] = v[i - 1] + DT / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
    v_noisy = v + rng.normal(0.0, sigma, n)
    return t, v, v_noisy, T


def make_flights(seed: int = 0, sigma: float = 0.03,
                 n_flights: int = 6):
    """Флот тестовых полётов: разные фазы тяги и начальные скорости."""
    v0s = (0.0, 1.5, 3.0, 0.5, 2.5, 1.0, 0.2, 3.3)
    flights = []
    for r in range(n_flights):
        flights.append(simulate_run(seed * 100 + 3100 + r,
                                    r * np.pi / 3,
                                    v0s[r % len(v0s)],
                                    sigma=sigma))
    return flights


# ---- стадия 1: KAN (сплайн + символизация формы) --------------------
_SG_CACHE = {}


def _savgol_weights(win: int, poly: int):
    key = (win, poly)
    if key not in _SG_CACHE:
        half = win // 2
        xs = np.arange(-half, half + 1) * DT
        A = np.vander(xs, poly + 1)             # x^p .. x^0
        deriv = np.zeros(poly + 1)
        deriv[poly - 1] = 1.0                   # d/dx |_{x=0} → x^1
        _SG_CACHE[key] = deriv @ np.linalg.pinv(A)
    return _SG_CACHE[key]


def savgol_deriv(y: np.ndarray, win: int = 61, poly: int = 3):
    """Производная Савицкого-Голея: локальный полином, без «лесенки»."""
    w = _savgol_weights(win, poly)
    half = win // 2
    n = len(y)
    d = np.empty(n)
    for i in range(n):
        if i < half:
            seg = y[0:win]
        elif i >= n - half:
            seg = y[n - win:n]
        else:
            seg = y[i - half:i + half + 1]
        d[i] = w @ seg
    return d


def stage_kan(flights, n_knots: int = 17):
    """Стадия KAN: шумные полёты → сплайн f_drag(v) + symbolicize."""
    vs_all, r_all = [], []
    for t, v, vn, T in flights:
        dv = savgol_deriv(vn)
        r = dv - T
        vs_all.append(vn)
        r_all.append(r)
    vs = np.concatenate(vs_all)
    r = np.concatenate(r_all)
    spl = HatSpline(float(vs.min()), float(vs.max()), n_knots=n_knots)
    spl.fit(vs, r)
    fit_mae = float(np.mean(np.abs(spl(vs) - r)))
    sym = symbolicize(spl, vs)
    return spl, sym, fit_mae


# ---- стадия 2: PEM (уточнение коэффициентов по траектории) ----------
def _simulate_with(t, T, b, c, v0):
    n = len(t)
    v = np.empty(n)
    v[0] = v0
    for i in range(1, n):
        def f(vv, Tt):
            return Tt + b * vv + c * vv * vv
        k1 = f(v[i - 1], T[i - 1])
        k2 = f(v[i - 1] + DT / 2 * k1, T[i - 1])
        k3 = f(v[i - 1] + DT / 2 * k2, T[i - 1])
        k4 = f(v[i - 1] + DT * k3, T[i - 1])
        v[i] = v[i - 1] + DT / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
    return v


def _nelder_mead(f, x0, steps=150, tol=1e-13):
    """Минимальный Нельдер-Мидс (2 параметра, без зависимостей)."""
    pts = [np.array(x0, dtype=float)]
    for i in range(len(x0)):
        p = np.array(x0, dtype=float)
        p[i] += 0.03
        pts.append(p)
    fs = [f(p) for p in pts]
    for _ in range(steps):
        idx = np.argsort(fs)
        pts = [pts[i] for i in idx]
        fs = [fs[i] for i in idx]
        if abs(fs[-1] - fs[0]) < tol:
            break
        cen = np.mean(pts[:-1], axis=0)
        xr = cen + (cen - pts[-1])
        fr = f(xr)
        if fr < fs[0]:
            xe = cen + 2.0 * (xr - cen)
            fe = f(xe)
            pts[-1], fs[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < fs[-2]:
            pts[-1], fs[-1] = xr, fr
        else:
            xc = cen + 0.5 * (pts[-1] - cen)
            fc = f(xc)
            if fc < fs[-1]:
                pts[-1], fs[-1] = xc, fc
            else:
                for i in range(1, len(pts)):
                    pts[i] = pts[0] + 0.5 * (pts[i] - pts[0])
                    fs[i] = f(pts[i])
    idx = np.argsort(fs)
    return pts[idx[0]], fs[idx[0]]


def stage_pem(flights, b0: float, c0: float):
    """PEM: (c1, c2) при a ≡ 0 — минимизация расхождения траекторий."""
    def obj(p):
        b, c = float(p[0]), float(p[1])
        total = 0.0
        for t, v, vn, T in flights:
            vs = _simulate_with(t, T, b, c, float(vn[0]))
            if not np.all(np.isfinite(vs)):
                return 1e6
            total += float(np.mean((vs - vn) ** 2))
        return total / len(flights)
    (b, c), fbest = _nelder_mead(obj, (b0, c0))
    return -b, -c, fbest          # → c1, c2, obj


# ---- полный цикл -----------------------------------------------------
def run_demo(seed: int = 0, sigma: float = 0.03) -> dict:
    """KAN-ODE: шумной полёт → скрытая формула → уточнение → предсказание."""
    t0 = time.perf_counter()
    flights = make_flights(seed=seed, sigma=sigma)
    t0f, v_true0, vn0, T0 = flights[0]

    # стадия 1 — KAN: форма и грубые коэффициенты
    s1 = {}
    for nk in (17, 33):
        _, sym, fit_mae = stage_kan(flights, n_knots=nk)
        entry = {"knots": nk, "found": sym.get("found"),
                 "formula": sym.get("formula"),
                 "c_code": sym.get("c_code"),
                 "fit_mae": round(fit_mae, 5)}
        if sym.get("found") == "quadratic" and sym.get("coef"):
            a_r, b_r, c_r = sym["coef"]
            entry["c1_rec"] = round(-b_r, 5)
            entry["c2_rec"] = round(-c_r, 5)
            entry["c1_rel_err"] = round(abs(-b_r - C1_TRUE) / C1_TRUE, 4)
            entry["c2_rel_err"] = round(abs(-c_r - C2_TRUE) / C2_TRUE, 4)
            entry["a_rec"] = round(a_r, 5)     # ≈0 — проверка модели
        s1[nk] = entry

    stage1 = s1[17]
    # стадия 2 — PEM: уточнение по траекториям (инициализация из стадии 1)
    if stage1.get("found") == "quadratic":
        b0, c0 = -stage1["c1_rec"], -stage1["c2_rec"]
    else:
        b0, c0 = -0.05, -0.15
    c1_pem, c2_pem, obj = stage_pem(flights, b0, c0)

    # проверка: RK4 по итоговой (PEM) формуле на первом полёте
    v_pred = _simulate_with(t0f, T0, -c1_pem, -c2_pem, float(vn0[0]))
    traj_mae = float(np.mean(np.abs(v_pred - v_true0)))
    traj_mae_noisy = float(np.mean(np.abs(v_pred - vn0)))

    elapsed = (time.perf_counter() - t0) * 1000.0
    c1_err = abs(c1_pem - C1_TRUE) / C1_TRUE
    c2_err = abs(c2_pem - C2_TRUE) / C2_TRUE
    return {
        "true_law": "dv/dt = T(t) − 0.08·v − 0.14·v²",
        "hidden_c1": C1_TRUE,
        "hidden_c2": C2_TRUE,
        "sigma": sigma,
        "n_flights": len(flights),
        "stage1_kan": stage1,
        "stage1_grid33": s1[33],
        "c1_pem": round(c1_pem, 5),
        "c2_pem": round(c2_pem, 5),
        "c1_rel_err": round(c1_err, 4),
        "c2_rel_err": round(c2_err, 4),
        "pem_obj": round(obj, 6),
        "traj_mae_vs_true": round(traj_mae, 5),
        "traj_mae_vs_noisy": round(traj_mae_noisy, 5),
        "c_code": (f"// dv/dt = thrust(t) - {c1_pem:.4f}*v "
                   f"- {c2_pem:.4f}*v*v;"),
        "params_deploy": 2,          # c1, c2 — формула, не сеть
        "train_ms": round(elapsed, 1),
        "recovered": bool(c1_err < 0.10 and c2_err < 0.05),
    }


# ------------------------------------------------------------------ маршруты
@kan_ode_bp.route("/api/nano/kan-ode", methods=["GET", "POST"])
def kan_ode_route():
    """KAN-ODE: скрытая физика из шумного полёта → формула + C."""
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        seed = int(data.get("seed", 0))
        sigma = float(data.get("sigma", 0.03))
    else:
        seed = int(request.args.get("seed", 0))
        sigma = float(request.args.get("sigma", 0.03))
    if not (0.005 <= sigma <= 0.1):
        return jsonify({"ok": False, "error": "sigma 0.005–0.1"}), 400
    res = run_demo(seed=seed, sigma=sigma)
    return jsonify({"ok": True,
                    "architecture": "KAN-ODE (сплайн на ребре ОДУ)",
                    "framework": "numpy only", **res})
