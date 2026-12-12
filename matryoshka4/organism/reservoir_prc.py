"""Резервуарные вычисления: ESN и физический RC-резервуар (текст 19).

Принцип «кругов на воде»: вход запускает в среде сложную рябь, а
выход считывается ОДНОЙ линейной формулой. Резервуар не обучается —
вся тяжёлая математика (разделение сигналов) достаётся динамике среды.

Три части (все — numpy, без градиентов):

1. **Программный ESN**: разреженный случайный W_res (плотность 0.1),
   замороженные веса, спектральный радиус отмасштабирован под ρ=0.95
   («эхо» старых сигналов затухает, а не уходит в разнос), tanh-шаг
   x(t+1) = tanh(W_res·x + W_in·u + b); считывание — lstsq.
   Задача: предсказание одного шага вперёд хаотического сигнала Лоренца.
2. **Физический резервуар (цифровой близнец RC-цепочки)**: 4 ступени
   R–C с диодами (полуволновое выпрямление) перед «АЦП» — аналог той
   самой схемы на паре деталей перед входом ESP32/STM32. Состояние =
   напряжения на конденсаторах; физика необучаема, считывает lstsq.
3. **Считыватель: линейный vs «KAN-стиль»**: текст заявляет связку
   «резервуар → слой KAN/CfC вместо линейной регрессии». Проверяем:
   полиномиальные базисы по состояниям (x, x²) против чистого lstsq.

Честные метрики: NRMSE против базы «наследие» (u(t)→u(t+1)),
спектральный радиус, время обучения (заявлено ~0.01 с), байты весов.
"""

import time

import numpy as np
from flask import Blueprint, jsonify, request

# -- сигнал: аттрактор Лоренца ---------------------------------------------
SIGMA, RHO, BETA = 10.0, 28.0, 8.0 / 3.0


def lorenz_x(n_steps=20000, dt=0.01, transient=5000, seed=0):
    """Координата x(t) хаотического Лоренца (RK4), сэмплы с шагом 0.1."""
    rng = np.random.default_rng(seed + 1901)
    s = np.array([1.0, 1.0, 1.0]) + rng.normal(0, 0.1, 3)
    xs = []
    for i in range(n_steps + transient):
        def f(v):
            return np.array([SIGMA * (v[1] - v[0]),
                             v[0] * (RHO - v[2]) - v[1],
                             v[0] * v[1] - BETA * v[2]])
        k1 = f(s)
        k2 = f(s + 0.5 * dt * k1)
        k3 = f(s + 0.5 * dt * k2)
        k4 = f(s + dt * k3)
        s = s + dt * (k1 + 2 * k2 + 2 * k3 + k4) / 6.0
        if i >= transient and i % 10 == 0:
            xs.append(s[0])
    return np.asarray(xs)


# -- 1. программный ESN -----------------------------------------------------
class EchoStateNetwork:
    """Классический ESN: замороженный разреженный резервуар, ρ<1."""

    def __init__(self, n=64, density=0.1, spectral_radius=0.95, seed=0):
        rng = np.random.default_rng(seed + 1902)
        self.n = n
        # разреженный случайный W_res
        mask = rng.random((n, n)) < density
        w = rng.uniform(-1.0, 1.0, (n, n)) * mask
        # отмасштабировать спектральный радиус
        eig = np.abs(np.linalg.eigvals(w))
        self.rho_raw = float(eig.max()) if eig.size else 0.0
        self.W_res = w / (self.rho_raw / spectral_radius + 1e-12)
        self.rho = float(np.abs(np.linalg.eigvals(self.W_res)).max())
        self.W_in = rng.uniform(-0.5, 0.5, n)
        self.bias = np.full(n, 0.1)
        self.x = np.zeros(n)

    def reset(self):
        self.x = np.zeros(self.n)

    def step(self, u: float) -> np.ndarray:
        self.x = np.tanh(self.W_res @ self.x + self.W_in * u + self.bias)
        return self.x

    @property
    def nnz(self) -> int:
        return int((self.W_res != 0).sum())

    def reservoir_bytes(self) -> int:
        """W_res в CSR (value f32 + col u8) + W_in + bias."""
        return self.nnz * 5 + self.n * 4 + self.n * 4


def _run_esn(esn, u):
    """Прогнать сигнал, вернуть матрицу состояний (washout отрезан)."""
    washout = 200
    esn.reset()
    states = []
    for i, ui in enumerate(u):
        x = esn.step(float(ui))
        if i >= washout:
            states.append(x.copy())
    return np.asarray(states)


def _train_test_split(u, states, train_frac=0.6):
    """Состояния, сдвинутые на один шаг вперёд: x(t) → u(t+1)."""
    # states[i] соответствует u[washout + i]; целевой — u[washout + i + 1]
    y = u[200 + 1: 200 + 1 + len(states)]
    X = states[:len(y)]
    cut = int(len(X) * train_frac)
    return X[:cut], y[:cut], X[cut:], y[cut:]


def _nrmse(pred, true):
    return float(np.sqrt(np.mean((pred - true) ** 2)) / (np.std(true) + 1e-12))


def _readout_linear(X, y):
    A = np.hstack([X, np.ones((len(X), 1))])
    w, *_ = np.linalg.lstsq(A, y, rcond=None)
    return lambda Z: np.hstack([Z, np.ones((len(Z), 1))]) @ w, len(w)


def _readout_poly(X, y):
    """«KAN-стиль»: базис [x_i, x_i²] на каждом состоянии + bias."""
    def feats(Z):
        return np.hstack([Z, Z ** 2, np.ones((len(Z), 1))])
    w, *_ = np.linalg.lstsq(feats(X), y, rcond=None)
    return lambda Z: feats(Z) @ w, len(w)


def demo_esn(seed=0):
    """ESN предсказывает шаг хаоса Лоренца; сравнение считывателей."""
    u = lorenz_x(seed=seed)
    u = (u - u.mean()) / u.std()                 # нормировка
    esn = EchoStateNetwork(n=64, density=0.1,
                           spectral_radius=0.95, seed=seed)
    t0 = time.perf_counter()
    states = _run_esn(esn, u)
    Xtr, ytr, Xte, yte = _train_test_split(u, states)
    fit_lin, n_lin = _readout_linear(Xtr, ytr)
    fit_poly, n_poly = _readout_poly(Xtr, ytr)
    train_ms = (time.perf_counter() - t0) * 1e3

    nrmse_lin = _nrmse(fit_lin(Xte), yte)
    nrmse_poly = _nrmse(fit_poly(Xte), yte)
    persistence = _nrmse(yte[:-1], yte[1:])      # база «наследие»
    return {
        "signal": "Lorenz x(t), шаг 0.1",
        "samples": int(len(u)),
        "reservoir": int(esn.n), "nnz": esn.nnz,
        "spectral_radius": round(esn.rho, 4),
        "rho_raw_before_scale": round(esn.rho_raw, 4),
        "train_ms": round(train_ms, 2),
        "test_samples": int(len(yte)),
        "nrmse_linear": round(nrmse_lin, 4),
        "nrmse_poly_kan": round(nrmse_poly, 4),
        "nrmse_persistence": round(persistence, 4),
        "readout_linear_params": int(n_lin),
        "readout_poly_params": int(n_poly),
        "reservoir_bytes": esn.reservoir_bytes(),
        "readout_bytes": int(n_lin * 4),
        "poly_readout_bytes": int(n_poly * 4),
        "beats_persistence": bool(nrmse_lin < persistence),
    }


def demo_echo_decay(seed=0):
    """Fading memory: два разных начальных состояния при одном входе
    сходятся — «эхо» затухает (ρ<1)."""
    # честная проверка: две независимые цепи с одинаковым нулевым входом
    rng = np.random.default_rng(seed + 1903)
    e1 = EchoStateNetwork(seed=seed)
    e2 = EchoStateNetwork(seed=seed)
    e1.x = rng.uniform(-1, 1, e1.n)
    e2.x = rng.uniform(-1, 1, e2.n)
    for _ in range(100):
        e1.step(0.0)
        e2.step(0.0)
    dist = float(np.linalg.norm(e1.x - e2.x))
    return {"steps": 100, "final_distance": round(dist, 6),
            "converged": bool(dist < 0.05)}


# -- 2. физический RC-резервуар (цифровой близнец) --------------------------
class RCReservoir:
    """4 ступени R–C + диоды (полуволновое выпрямление) перед АЦП.

    Дискретизация точная для кусочно-постоянного входа:
        v_i += (v_{i-1} − v_i) · α_i,  α_i = 1 − exp(−dt/τ_i),
    после каждой ступени — диод: v = max(v, 0). Ступени РАЗНОРОДНЫЕ
    (геометрический ряд τ — многочастотная «рябь», как в реальной
    схеме, где у каждой ступени свой R·C).
    Схема для MCU (см. Блок Ф): 8 ступеней, R=10 кОм каждый,
    C = 10 нФ … 2.2 мкФ (геометрический ряд), диод 1N4148 на ступень,
    АЦП 10 кГц (dt = 100 мкс).
    """

    def __init__(self, stages=8, tau=None, dt=0.1, seed=0):
        self.k = stages
        if tau is None:
            tau = np.logspace(-1.5, 0.9, stages)   # разнородные τ
        tau = np.broadcast_to(np.asarray(tau, dtype=float), (stages,))
        self.tau = tau
        self.alphas = 1.0 - np.exp(-dt / tau)
        self.v = np.zeros(stages)

    def reset(self):
        self.v[:] = 0.0

    def step(self, u: float) -> np.ndarray:
        prev = u
        for i in range(self.k):
            self.v[i] += (prev - self.v[i]) * self.alphas[i]
            self.v[i] = max(self.v[i], 0.0)      # диод
            prev = self.v[i]
        return self.v.copy()


def demo_rc(seed=0):
    """Цифровой близнец RC-цепочки: та же задача предсказания шага."""
    u = lorenz_x(seed=seed)
    u = (u - u.min()) / (u.max() - u.min() + 1e-12)   # [0,1] под диод
    rc = RCReservoir(stages=8, dt=0.1, seed=seed)
    washout = 200
    states = []
    for i, ui in enumerate(u):
        v = rc.step(float(ui))
        if i >= washout:
            states.append(v.copy())
    states = np.asarray(states)
    y = u[200 + 1: 200 + 1 + len(states)]
    X = states[:len(y)]
    cut = int(len(X) * 0.6)
    Xtr, ytr, Xte, yte = X[:cut], y[:cut], X[cut:], y[cut:]

    t0 = time.perf_counter()
    fit_lin, n_lin = _readout_linear(Xtr, ytr)
    fit_poly, n_poly = _readout_poly(Xtr, ytr)
    train_ms = (time.perf_counter() - t0) * 1e3

    nrmse_lin = _nrmse(fit_lin(Xte), yte)
    nrmse_poly = _nrmse(fit_poly(Xte), yte)
    persistence = _nrmse(yte[:-1], yte[1:])
    return {
        "stages": rc.k,
        "alphas": [round(float(a), 4) for a in rc.alphas],
        "tau_range": [round(float(rc.tau.min()), 3),
                      round(float(rc.tau.max()), 3)],
        "train_ms": round(train_ms, 3),
        "nrmse_linear": round(nrmse_lin, 4),
        "nrmse_poly_kan": round(nrmse_poly, 4),
        "nrmse_persistence": round(persistence, 4),
        "state_bytes": int(rc.k * 4),
        "readout_bytes": int(n_lin * 4),
        "beats_persistence": bool(nrmse_lin < persistence),
        "scheme": "8x(R=10k, C=10nF..2.2uF, diode 1N4148), ADC 10kHz",
    }


def run_all(seed=0):
    esn = demo_esn(seed)
    rc = demo_rc(seed)
    return {
        "esn": esn,
        "echo": demo_echo_decay(seed),
        "rc_physical": rc,
        "kan_readout_gain": round(esn["nrmse_linear"] /
                                  max(esn["nrmse_poly_kan"], 1e-9), 2),
        "dim": 64,
    }


# -- маршруты ---------------------------------------------------------------
reservoir_bp = Blueprint("reservoir", __name__)


@reservoir_bp.route("/api/nano/reservoir", methods=["GET", "POST"])
def reservoir_route():
    """ESN + физический RC-резервуар: хаос Лоренца, lstsq-считывание."""
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        seed = int(data.get("seed", 0))
    else:
        seed = int(request.args.get("seed", 0))
    res = run_all(seed=seed)
    return jsonify({"ok": True,
                    "architecture": "Reservoir Computing (ESN + PRC)",
                    "framework": "numpy only", **res})


if __name__ == "__main__":
    import json
    print(json.dumps(run_all(seed=0), ensure_ascii=False, indent=1))
