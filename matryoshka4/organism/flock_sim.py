#!/usr/bin/env python3
"""
flock_sim.py — ускоренный симулятор роя (Sim-to-Real, текст 6).

Три правила Бойда ВШИТЫ в архитектуру каждого агента — как законы
физики в PINN (текст 6, Ж1): агент не «учится» им, они заданы:

- separation  — отталкивание: чем ближе сосед, тем сильнее распор (Ж1);
- alignment   — выравнивание: подстроить курс под ближайших соседей;
- cohesion    — сплочение: держаться к центру локального скопления.

Симулятор ускоренный (текст 6, Ж2): сотни агентов × сотни шагов за
миллисекунды — «миллионы падений за одну ночь». Рандомизация реальности
(текст 6, Ж2): при randomize параметры правил джиттерятся ±20% между
прогонами — агенты запоминают принцип, а не конкретные числа.

Честная находка темы 2 закрывается здесь: separation/alignment/cohesion
теперь РЕАЛИЗОВАНЫ (раньше в коде не было нигде).

Метрики «рождения поведения»:
- alignment_order — 0 = случайные направления, 1 = строй (стая);
- radius          — средний радиус от центра (сплочение тянет вниз);
- collisions      — случаи, когда агенты подошли ближе полудистанции
                    separation (защита сработала не всегда).
"""

import threading

import numpy as np
from flask import Blueprint, jsonify, request

flock_bp = Blueprint("flock", __name__)

_LOCK = threading.Lock()

# параметры мира (могут джиттериться при randomize)
SEP_R = 30.0        # радиус отталкивания, условных единиц
ALI_R = 120.0       # радиус выравнивания (шире — консенсус устойчивее к смене соседей)
COH_R = 60.0        # радиус сплочения
DT = 0.1            # шаг времени
# W_ALI: коэффициент консенсуса K = dt*w_ali должен быть < 0.5,
# иначе дискретный консенсус осциллирует и стая не выстраивается.
W_SEP, W_ALI, W_COH = 1.6, 4.5, 1.0
V_MIN, V_MAX = 5.0, 40.0


def _alignment_order(vel: np.ndarray) -> float:
    """0 = случайные направления, 1 = полностью строй."""
    speeds = np.linalg.norm(vel, axis=1, keepdims=True)
    speeds[speeds == 0] = 1.0
    unit = vel / speeds
    return float(np.linalg.norm(unit.mean(axis=0)))


def flock(n: int = 100, steps: int = 300, seed: int = 0,
          randomize: bool = False) -> dict:
    """Прогон роя: вшитые законы + ускоренное время.

    Возвращает метрики ДО (случайный старт) и ПОСЛЕ (стая сложилась).
    При randomize — 5 прогонов с параметрами ±20% (domain randomization).
    """
    if not (2 <= n <= 300):
        raise ValueError("n должно быть от 2 до 300")
    if not (1 <= steps <= 2000):
        raise ValueError("steps должно быть от 1 до 2000")

    def one_run(p: dict, sd: int) -> dict:
        rng = np.random.default_rng(sd)
        pos = rng.uniform(-500, 500, (n, 2))
        vel = rng.uniform(-1, 1, (n, 2))
        vel *= (V_MIN + V_MAX) / 2 / np.maximum(
            np.linalg.norm(vel, axis=1, keepdims=True), 1e-9)

        order0 = _alignment_order(vel)
        radius0 = float(np.linalg.norm(
            pos - pos.mean(axis=0), axis=1).mean())
        collisions = 0
        sep_r = p["sep_r"]

        for _ in range(steps):
            delta = pos[:, None, :] - pos[None, :, :]   # i - j
            dist = np.linalg.norm(delta, axis=-1)
            np.fill_diagonal(dist, np.inf)
            not_me = ~np.eye(n, dtype=bool)

            sep_m = (dist < sep_r) & not_me
            ali_m = (dist < p["ali_r"]) & not_me
            coh_m = (dist < p["coh_r"]) & not_me
            collisions += int(((dist < sep_r * 0.5) & not_me).sum()) // 2

            n_sep = sep_m.sum(axis=1, keepdims=True)
            n_ali = ali_m.sum(axis=1, keepdims=True)
            n_coh = coh_m.sum(axis=1, keepdims=True)

            # separation: толкнуться ВПРАВО от каждого соседа (delta = i-j)
            sep = (delta * sep_m[..., None]).sum(axis=1) / np.maximum(n_sep, 1)
            # alignment: курс в среднем как у соседей
            ali = ((vel[None, :, :] * ali_m[..., None]).sum(axis=1)
                   / np.maximum(n_ali, 1) - vel)
            # cohesion: к центру соседей
            coh = ((pos[None, :, :] * coh_m[..., None]).sum(axis=1)
                   / np.maximum(n_coh, 1) - pos)

            # позиционные силы (sep/coh) масштабируются к скорости,
            # ali — консенсусный прирост с K = dt*w_ali < 0.5 (стабильно)
            acc = (100.0 * (p["w_sep"] * sep / sep_r
                            + p["w_coh"] * coh / p["coh_r"])
                   + p["w_ali"] * ali)
            vel = vel + p["dt"] * acc
            speed = np.linalg.norm(vel, axis=1, keepdims=True)
            speed = np.clip(speed, V_MIN, V_MAX)
            vel = vel / np.maximum(np.linalg.norm(vel, axis=1,
                                                  keepdims=True), 1e-9) * speed
            pos = pos + p["dt"] * vel

        order1 = _alignment_order(vel)
        radius1 = float(np.linalg.norm(
            pos - pos.mean(axis=0), axis=1).mean())
        return {"order_before": round(order0, 3),
                "order_after": round(order1, 3),
                "radius_before": round(radius0, 1),
                "radius_after": round(radius1, 1),
                "collisions": collisions}

    base = {"sep_r": SEP_R, "ali_r": ALI_R, "coh_r": COH_R, "dt": DT,
            "w_sep": W_SEP, "w_ali": W_ALI, "w_coh": W_COH}

    if not randomize:
        res = one_run(base, seed)
        res.update(n=n, steps=steps, seed=seed, runs=1, randomized=False)
        return res

    # domain randomization: параметры ±20%, 5 прогонов
    runs = []
    for k in range(5):
        rng = np.random.default_rng(seed * 100 + k)
        p = {key: (val * float(rng.uniform(0.8, 1.2))
                   if key != "dt" else val)
             for key, val in base.items()}
        r = one_run(p, seed + 1000 + k)
        r["params_jitter"] = {key: round(val, 3) for key, val in p.items()
                              if key != "dt"}
        runs.append(r)
    orders = [r["order_after"] for r in runs]
    radii = [r["radius_after"] for r in runs]
    return {"n": n, "steps": steps, "seed": seed, "runs": 5,
            "randomized": True,
            "order_after_mean": round(float(np.mean(orders)), 3),
            "order_after_min": round(float(np.min(orders)), 3),
            "order_after_max": round(float(np.max(orders)), 3),
            "radius_after_mean": round(float(np.mean(radii)), 1),
            "collisions_total": sum(r["collisions"] for r in runs),
            "details": runs}


# ------------------------------------------------------------------ маршруты
@flock_bp.route("/api/swarm/flock", methods=["GET", "POST"])
def swarm_flock():
    """Ускоренный симулятор роя: вшитые законы Бойда, метрики стаи."""
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        n = int(data.get("n", 100))
        steps = int(data.get("steps", 300))
        seed = int(data.get("seed", 0))
        randomize = bool(data.get("randomize", False))
    else:
        n = int(request.args.get("n", 100))
        steps = int(request.args.get("steps", 300))
        seed = int(request.args.get("seed", 0))
        randomize = request.args.get("randomize") == "1"
    try:
        with _LOCK:
            res = flock(n=n, steps=steps, seed=seed, randomize=randomize)
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    return jsonify({"ok": True, "laws": ["separation", "alignment",
                                         "cohesion"], **res})
