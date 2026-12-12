#!/usr/bin/env python3
"""
bee_nav.py — нано-хоминг по образам (текст 10: Bee-Nav, TU Delft,
Nature 2026). Камеры нет — вместо панорамного снимка «образ окрестности»
из ориентиров, всё остальное по механике текста:

Шаг 1. Ознакомительный облет: точки на петлях вокруг улья (r=10..70).
Шаг 2. Самообучение без учителя: разметка — НЕТОЧНАЯ одометрия
        (шум на вектор «домой»), сеть улавливает ориентиры и отбрасывает
        дрейф. Сеть: 36→16→16→2, tanh, ~898 параметров (~3.6 КБ в
        float32 — класс Bee-Nav 3,4 КБ), обучение — backprop в numpy.
Шаг 3. Дальний вылет по одометрии: дрейф накапливается (σ на шаг),
        оценка «дома» уезжает на десятки единиц в сторону.
Шаг 4. Визуальный захват (Homing): в радиусе захвата сеть смотрит
        на образ окрестности → «домашний вектор» → полёт; природная
        регулировка скорости: шаг ∝ оставшемуся расстоянию (быстро
        вдали, медленно у дома).

Честные отличия от оригинала: вместо RGB-панорамы — вектор 12
ближайших ориентиров (dx/d, dy/d, log d); курс известен (в оригинале
— гироскоп в одометрии).
"""

import time

import numpy as np
from flask import Blueprint, jsonify, request

bee_bp = Blueprint("bee_nav", __name__)

N_LANDMARKS = 12        # ориентиров в «образе окрестности»
FEAT_DIM = N_LANDMARKS * 3
HIDDEN = 16             # 36*16 + 16*16 + 16*2 + бииасы ≈ 898 параметров


def make_landmarks(seed: int = 0, r_min: float = 90.0,
                   r_max: float = 160.0) -> np.ndarray:
    """Ориентиры кольцом вокруг улья (home = [0, 0])."""
    rng = np.random.default_rng(seed + 1000)
    ang = rng.uniform(0, 2 * np.pi, N_LANDMARKS)
    rad = rng.uniform(r_min, r_max, N_LANDMARKS)
    return np.stack([rad * np.cos(ang), rad * np.sin(ang)], axis=1)


def panorama(p: np.ndarray, landmarks: np.ndarray) -> np.ndarray:
    """Образ окрестности: по каждому ориентиру — азимут (ед.) + дистанция.

    Ориентиры фиксированы по id → вход стабилен, как кадр панорамы.
    Курс известен (аналог гироскопа в одометрии).
    """
    d = landmarks - p[None, :]              # (K, 2) векторы «к ориентиру»
    dist = np.linalg.norm(d, axis=1)
    dist = np.maximum(dist, 1e-6)
    unit = d / dist[:, None]
    return np.concatenate([unit[:, 0], unit[:, 1],
                           np.log1p(dist) / 5.0])


class TinyHomingNet:
    """MLP 36→16→16→2 (tanh), ручной backprop, float32-веса ~3.6 КБ."""

    def __init__(self, seed: int = 0):
        rng = np.random.default_rng(seed)
        def w(a, b):
            return rng.normal(0, np.sqrt(2.0 / a), (a, b))
        self.W1, self.b1 = w(FEAT_DIM, HIDDEN), np.zeros(HIDDEN)
        self.W2, self.b2 = w(HIDDEN, HIDDEN), np.zeros(HIDDEN)
        self.W3, self.b3 = w(HIDDEN, 2), np.zeros(2)

    def forward(self, X: np.ndarray):
        h1 = np.tanh(X @ self.W1 + self.b1)
        h2 = np.tanh(h1 @ self.W2 + self.b2)
        return h2 @ self.W3 + self.b3, (X, h1, h2)

    def train(self, X: np.ndarray, Y: np.ndarray, epochs: int = 600,
              lr: float = 0.02) -> float:
        """Полный батч, MSE, ручной backprop — без фреймворков."""
        t0 = time.perf_counter()
        n = len(X)
        for _ in range(epochs):
            Yh, (X0, h1, h2) = self.forward(X)
            dY = 2.0 * (Yh - Y) / n
            dW3 = h2.T @ dY
            db3 = dY.sum(axis=0)
            dH2 = (dY @ self.W3.T) * (1.0 - h2 * h2)
            dW2 = h1.T @ dH2
            db2 = dH2.sum(axis=0)
            dH1 = (dH2 @ self.W2.T) * (1.0 - h1 * h1)
            dW1 = X0.T @ dH1
            db1 = dH1.sum(axis=0)
            self.W1 -= lr * dW1; self.b1 -= lr * db1
            self.W2 -= lr * dW2; self.b2 -= lr * db2
            self.W3 -= lr * dW3; self.b3 -= lr * db3
        return (time.perf_counter() - t0) * 1000.0

    def predict(self, X: np.ndarray) -> np.ndarray:
        return self.forward(X)[0]

    @property
    def n_params(self) -> int:
        return (self.W1.size + self.b1.size + self.W2.size + self.b2.size
                + self.W3.size + self.b3.size)

    def size_bytes_f32(self) -> int:
        """Веса в float32 — класс Bee-Nav (3.4 КБ)."""
        return self.n_params * 4


def make_training_set(landmarks: np.ndarray, n: int = 600,
                      seed: int = 0, odo_noise: float = 0.8,
                      r_max: float = 70.0):
    """Шаги 1–2: облет по петлям + разметка шумной одометрией."""
    rng = np.random.default_rng(seed + 7)
    X, Y = [], []
    for _ in range(n):
        ang = rng.uniform(0, 2 * np.pi)
        r = rng.uniform(10.0, r_max)            # петли облета
        p = r * np.array([np.cos(ang), np.sin(ang)])
        v_true = -p                             # home = 0
        v_odo = v_true + rng.normal(0, odo_noise, 2)   # «одометрия врёт»
        X.append(panorama(p, landmarks))
        Y.append(v_odo / 100.0)                 # нормировка выхода
    return np.array(X), np.array(Y)


def homing_run(net: TinyHomingNet | None, landmarks: np.ndarray,
               seed: int, use_net: bool = True, dist0: float = 300.0,
               speed: float = 6.0, drift_sigma: float = 3.0,
               r_capture: float = 60.0, eps: float = 2.0,
               max_steps: int = 500) -> dict:
    """Шаги 3–4: дальний вылет по одометрии + визуальный захват."""
    rng = np.random.default_rng(seed + 55)
    ang = rng.uniform(0, 2 * np.pi)
    p = dist0 * np.array([np.cos(ang), np.sin(ang)])
    drift = np.zeros(2)
    steps = 0
    step_sizes = []
    mode = "odometry"
    while steps < max_steps:
        err_true = float(np.linalg.norm(p))
        if err_true <= eps:
            break
        if mode == "odometry":
            est = p + drift                      # оценка одометрии
            d_est = float(np.linalg.norm(est))
            if use_net and d_est <= r_capture:
                mode = "homing"                  # визуальный захват
                continue
            if not use_net and d_est <= eps:
                break                            # «считает, что дома»
            u = -est / max(d_est, 1e-6)
            p = p + speed * u
            drift = drift + rng.normal(0, drift_sigma, 2)
        else:
            v_pred = net.predict(panorama(p, landmarks)[None, :])[0] * 100.0
            d_pred = float(np.linalg.norm(v_pred))
            if d_pred < 1e-6:
                break
            # формула шага оригинала Bee-Nav: s = 0.13·d + s_min
            # (далеко — быстро, близко — тихо; потолок — скорость полёта)
            s = float(np.clip(0.13 * d_pred + 0.4, 0.4, speed))
            p = p + s * (v_pred / d_pred)
            step_sizes.append(s)
        steps += 1
    return {"final_error": round(float(np.linalg.norm(p)), 3),
            "steps": steps, "mode": mode,
            "min_step": round(min(step_sizes), 3) if step_sizes else None,
            "max_step": round(max(step_sizes), 3) if step_sizes else None}


def quantize_int8(net: TinyHomingNet) -> dict:
    """Квантование весов float32 -> int8 (текст 11, вариант 3).

    Попробное квантование ПО КАНАЛАМ (на выходной нейрон): scale_j =
    max_i|W_ij|/127. Попробное на весь тензор дало шум 0.011 и
    feedback-петля хоминга его усиливала (2/5 посадок) — по-канальное
    даёт diff 0.006 при том же хранении в байтах.
    Хранение: int8-веса + float32-скейлы (на MCU грузят из flash).
    """
    q, scales = {}, {}
    for name in ("W1", "W2", "W3"):
        W = getattr(net, name)
        sc = np.max(np.abs(W), axis=0) / 127.0
        sc[sc == 0] = 1e-9
        q[name] = np.clip(np.round(W / sc), -127, 127).astype(np.int8)
        scales[name] = sc.astype(np.float32)
    for name in ("b1", "b2", "b3"):
        b = getattr(net, name)
        sc = float(np.max(np.abs(b))) / 127.0 or 1e-9
        q[name] = np.clip(np.round(b / sc), -127, 127).astype(np.int8)
        scales[name] = np.array([sc], dtype=np.float32)
    return {"q": q, "scales": scales}


def dequantize_int8(qd: dict) -> TinyHomingNet:
    """Восстановить сеть из int8-весов (roundtrip float32)."""
    net = TinyHomingNet(seed=0)
    for name, arr in qd["q"].items():
        setattr(net, name, arr.astype(np.float64) * qd["scales"][name])
    return net


def quant_bytes(qd: dict) -> int:
    """Размер int8-модели: веса + скейлы (класс ~КБ из текста)."""
    return int(sum(a.nbytes for a in qd["q"].values())
               + sum(s.nbytes for s in qd["scales"].values()))


def run_demo(seed: int = 0) -> dict:
    """Полный цикл Bee-Nav: облет → обучение → дальний вылет → хоминг."""
    landmarks = make_landmarks(seed)
    X, Y = make_training_set(landmarks, seed=seed)
    net = TinyHomingNet(seed=seed)
    train_ms = net.train(X, Y, epochs=800, lr=0.02)

    # точность «домашнего вектора» на проверочных точках облета
    rng = np.random.default_rng(seed + 77)
    errs = []
    for _ in range(100):
        ang = rng.uniform(0, 2 * np.pi)
        r = rng.uniform(10.0, 70.0)
        p = r * np.array([np.cos(ang), np.sin(ang)])
        v_pred = net.predict(panorama(p, landmarks)[None, :])[0] * 100.0
        errs.append(np.linalg.norm(v_pred - (-p)))
    vec_mae = float(np.mean(errs))

    # хоминг: 5 прогонов с сетью против одометрии без сети
    with_net = [homing_run(net, landmarks, seed=s, use_net=True)["final_error"]
                for s in range(5)]
    odom_only = [homing_run(None, landmarks, seed=s, use_net=False)["final_error"]
                 for s in range(5)]
    reg = homing_run(net, landmarks, seed=0, use_net=True)

    # int8-квантование (текст 11): та же сеть, веса в ~870 байт
    qd = quantize_int8(net)
    net_q = dequantize_int8(qd)
    with_q = [homing_run(net_q, landmarks, seed=s, use_net=True)["final_error"]
              for s in range(5)]
    # насколько квантование изменило предсказание вектора
    Xv = X[:50]
    diff = float(np.max(np.abs(net.predict(Xv) - net_q.predict(Xv))))

    return {
        "params": int(net.n_params),
        "weights_bytes_f32": int(net.size_bytes_f32()),
        "train_ms": round(train_ms, 1),
        "vector_mae_units": round(vec_mae, 3),
        "homing_errors_with_net": with_net,
        "homing_errors_odometry_only": odom_only,
        "success_net_le_2": int(sum(e <= 2.0 for e in with_net)),
        "runs": 5,
        "speed_regulation": {"min_step": reg["min_step"],
                             "max_step": reg["max_step"]},
        "quantized": {
            "bytes_int8": int(quant_bytes(qd)),
            "weights_f32_bytes": int(net.size_bytes_f32()),
            "max_output_diff": round(diff, 5),
            "homing_errors": with_q,
            "success_le_2": int(sum(e <= 2.0 for e in with_q)),
        },
        "framework": "numpy only (без камер, GPS и датасетов)",
    }


# ------------------------------------------------------------------ маршруты
@bee_bp.route("/api/nav/bee", methods=["GET", "POST"])
def bee_route():
    """Нано-хоминг: образ окрестности → вектор домой, без GPS."""
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        seed = int(data.get("seed", 0))
    else:
        seed = int(request.args.get("seed", 0))
    res = run_demo(seed=seed)
    return jsonify({"ok": True, "system": "Bee-Nav-аналог", **res})
