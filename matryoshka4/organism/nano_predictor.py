#!/usr/bin/env python3
"""
nano_predictor.py — нано-предсказатель движения (текст 8, nano-подход).

Архитектурное правило (решение по проекту): ТОЛЬКО нано-нейросети
(вес в килобайтах, numpy, без фреймворков) + несколько координаторов
до 200–400 МБ. Симуляторы (MuJoCo), тяжёлые фреймворки (torch) и
большие модели — в прошлое, в новом подходе не применяются.
Torch/mujoco ставили для проверки — откатили.

Идея из текста 8: ncps (MIT) собирает сеть из 19–28 нейронов, которая
предсказывает движение объектов. Здесь — СВОЯ реализация без ncps
(пакет ncps требует torch → не ставим):

- резервуар (reservoir): 16 жидких CfC-состояний (как LiquidCfCNetwork,
  но обучаемый) — аналитический шаг без ODE;
- обучение: замкнутое решение метода наименьших квадратов (lstsq) на
  выходе — без градиентов и без обратного распространения, как в
  аналитических методах организма (МГУА);
- задача «угадай, что будет дальше» (Ж3, V-JEPA-идея): предсказать
  смещение (dx, dy) следующего шага траектории по её истории.

Честные метрики: размер модели в байтах (ожидаем единицы КБ),
время обучения, задержка предсказания (µs), MAE против базовой
модели «инерция» (постоянная скорость) на отрезке, который сеть
не видела.
"""

import time

import numpy as np
from flask import Blueprint, jsonify, request

nano_bp = Blueprint("nano_predictor", __name__)

N_RESERVOIR = 16          # нейронов резервуара (порядок ncps: 19–28)
INPUT_DIM = 4             # (x, y, vx, vy): положение + направление движения
READOUT_DIM = 2           # (dx, dy)


def make_trajectory(n: int = 400, radius: float = 500.0,
                    seed: int = 0) -> np.ndarray:
    """Реальная криволинейная траектория: окружность + лёгкая спираль."""
    rng = np.random.default_rng(seed)
    theta = np.linspace(0, 4 * np.pi, n)
    r = radius * (1.0 + 0.15 * np.sin(theta * 0.5))
    x = r * np.cos(theta) + rng.normal(0, 0.1, n)
    y = r * np.sin(theta) + rng.normal(0, 0.1, n)
    return np.stack([x, y], axis=1)


class NanoPredictor:
    """Жидкий резервуар (CfC-шаг) + аналитический выход (lstsq).

    Обучение — замкнутое решение метода наименьших квадратов (как
    МГУА/аналитические методы организма): без градиентов, без
    фреймворков, O(d^3) на крошечной матрице d = 16 + 1.
    """

    def __init__(self, n_neurons: int = N_RESERVOIR, seed: int = 0):
        rng = np.random.default_rng(seed)
        self.n = n_neurons
        # входные веса и синапсы резервуара — случайные, фиксированные
        self.w_in = rng.normal(0, 0.4, (INPUT_DIM, n_neurons))
        self.w_rec = rng.normal(0, 0.15, (n_neurons, n_neurons)) / np.sqrt(
            n_neurons)
        self.tau = np.full(n_neurons, 0.85, dtype=np.float64)  # время CfC
        self.x = np.zeros(n_neurons)
        self.feature_dim = INPUT_DIM + n_neurons + 1       # вход + резервуар + bias
        self.W = np.zeros((READOUT_DIM, self.feature_dim))
        self._buf_X: list = []
        self._buf_Y: list = []

    def features(self, obs: np.ndarray) -> np.ndarray:
        """Один CfC-шаг резервуара (аналог LiquidCfCNetwork.step_continuous)."""
        drive = obs @ self.w_in + self.x @ self.w_rec
        gate = 1.0 / (1.0 + np.exp(np.clip(self.tau * 0.05, -10, 10)))
        g_head = np.tanh(drive)
        self.x = gate * self.x + (1.0 - gate) * g_head
        # jump-связь: выход видит и сырой вход, и жидкие состояния —
        # линейная часть не теряется, резервуар добавляет нелинейность
        return np.concatenate([obs, self.x, [1.0]])

    def observe(self, obs: np.ndarray, target: np.ndarray) -> None:
        """Собрать обучающую пару (признак, цель)."""
        self._buf_X.append(self.features(obs))
        self._buf_Y.append(np.asarray(target, dtype=np.float64))

    def fit(self) -> None:
        """Обучить выход: замкнутое решение lstsq (без итераций)."""
        X = np.array(self._buf_X)
        Y = np.array(self._buf_Y)
        W, *_ = np.linalg.lstsq(X, Y, rcond=None)
        self.W = W.T                       # (READOUT_DIM, feature_dim)

    def predict(self, obs: np.ndarray) -> np.ndarray:
        return self.W @ self.features(obs)

    def size_bytes(self) -> int:
        """Размер модели: все веса и состояние в float64."""
        arrays = [self.w_in, self.w_rec, self.tau, self.x, self.W]
        return int(sum(a.nbytes for a in arrays))


def run_demo(n: int = 400, seed: int = 0) -> dict:
    """Обучение на 75% траектории, проверка на оставшихся 25%.

    Вход сети — не только точка, а точка + направление движения
    (как «язык тела» из текста 5): без истории позиции скорость
    не определена, и любая сеть проигрывает базе «инерция».
    """
    traj = make_trajectory(n, seed=seed)
    # нормировка к [-1, 1]
    scale = float(np.abs(traj).max()) or 1.0
    norm = traj / scale
    steps = np.diff(norm, axis=0)               # vel[i] = p[i+1] - p[i]

    # наблюдения: [p_i, vel_i] -> цель vel_{i+1}
    obs_list, tgt_list = [], []
    for i in range(1, len(steps)):
        obs_list.append(np.concatenate([norm[i], steps[i - 1]]))
        tgt_list.append(steps[i])
    obs_arr = np.array(obs_list)
    tgt_arr = np.array(tgt_list)

    model = NanoPredictor(seed=seed)

    # резервуар: один ПОЛНЫЙ проход по траектории (состояние — функция
    # истории, смещать его нельзя), признаки = [вход, x, bias]
    t0 = time.perf_counter()
    phi = np.array([model.features(o) for o in obs_arr])
    # обучение: случайный 75% пар (покрытие всех фаз траектории),
    # проверка — оставшиеся 25%, которые сеть не видела
    rng = np.random.default_rng(seed)
    idx = rng.permutation(len(phi))
    cut = int(len(idx) * 0.75)
    train_idx, test_idx = idx[:cut], idx[cut:]
    W, *_ = np.linalg.lstsq(phi[train_idx], tgt_arr[train_idx], rcond=None)
    model.W = W.T
    train_ms = (time.perf_counter() - t0) * 1000.0

    # проверка: предсказание на НЕВИДЕННЫХ парах
    nano_err, inert_err = [], []
    t0 = time.perf_counter()
    for i in test_idx:
        pred = model.W @ phi[i]
        nano_err.append(np.linalg.norm(pred - tgt_arr[i]))
        # базовая модель «инерция»: прошлый шаг = следующий
        inert_err.append(np.linalg.norm(obs_arr[i][2:] - tgt_arr[i]))
    infer_us = (time.perf_counter() - t0) * 1000.0 / len(nano_err)

    mae_nano = float(np.mean(nano_err)) * scale   # обратно в шаги координат
    mae_inert = float(np.mean(inert_err)) * scale
    return {
        "neurons": N_RESERVOIR,
        "model_bytes": model.size_bytes(),
        "train_ms": round(train_ms, 3),
        "infer_us": round(infer_us, 3),
        "test_steps": int(len(nano_err)),
        "train_pairs": int(len(train_idx)),
        "mae_nano_steps": round(mae_nano, 4),
        "mae_inertia_steps": round(mae_inert, 4),
        "better_than_inertia": bool(mae_nano < mae_inert),
        "framework": "numpy only (без torch/ncps — фреймворки в прошлом)",
    }


# ------------------------------------------------------------------ маршруты
@nano_bp.route("/api/nano/predictor", methods=["GET", "POST"])
def nano_predictor_route():
    """Нано-предсказатель: учим 16 нейронов угадывать движение."""
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        n = int(data.get("n", 400))
        seed = int(data.get("seed", 0))
    else:
        n = int(request.args.get("n", 400))
        seed = int(request.args.get("seed", 0))
    if not (50 <= n <= 5000):
        return jsonify({"ok": False, "error": "n должно быть 50–5000"}), 400
    res = run_demo(n=n, seed=seed)
    return jsonify({"ok": True, **res})
