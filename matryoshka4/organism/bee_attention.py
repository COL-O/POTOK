#!/usr/bin/env python3
"""
bee_attention.py — многомасштабность + внимание для открытого поля
(текст 12: Attention Inception Network Bee-Nav, 10 820 параметров).

Ключевые идеи оригинала и их перенос в наш мир (камер нет):

1. **Многомасштабность (Inception)**: ДАЛЬНИЕ ориентиры (кольцо
   140–160) дают КУРС (параллакс ~0), БЛИЗКИЕ (90–120) — РАССТОЯНИЕ
   (торможение). Две параллельные ветки сети читают их раздельно.
2. **Пространственное внимание = измерение стабильности за облёт**:
   во время ознакомительного полёта сеть берёт K повторных снимков
   каждой зоны; дисперсия наблюдения → вес g_i (трава у близких
   дрожит от ветра — g→0; далёкие деревья стабильны — g→1). По тексту
   облет ВЫЧИСЛЯЕТ стабильность — поэтому g_i не обучается, а
   измеряется, и подаётся сети как есть.
3. **Ветер**: шум наблюдений σ_i растёт к близким (трава колышется
   сильнее) — компактная сеть (обученная в тишине) на ветру сбоит,
   attention-сеть (обученная на ветряных снимках с весами g) держит
   посадку.

Сеть: внимание-гейты (измеренные) → две ветки (far/near) → head →
(hx, hy). Ручной backprop, numpy-only (правило проекта).
"""

import time

import numpy as np
from flask import Blueprint, jsonify, request

bee_att_bp = Blueprint("bee_attention", __name__)

N_NEAR = 6
N_FAR = 6
N_ALL = N_NEAR + N_FAR
K_STABILITY = 5            # повторных снимков зоны за облёт
FEAT = 4                   # ux, uy, logd, gate — на ориентир
HID_BRANCH = 16
HID_HEAD = 16


def make_landmarks2(seed: int = 0) -> np.ndarray:
    """Два масштаба: близкое кольцо (трава/детали) и дальнее (горизонт)."""
    rng = np.random.default_rng(seed + 2000)
    ang_n = rng.uniform(0, 2 * np.pi, N_NEAR)
    ang_f = rng.uniform(0, 2 * np.pi, N_FAR)
    near = np.stack([rng.uniform(90, 120, N_NEAR) * np.cos(ang_n),
                     rng.uniform(90, 120, N_NEAR) * np.sin(ang_n)], axis=1)
    far = np.stack([rng.uniform(140, 160, N_FAR) * np.cos(ang_f),
                    rng.uniform(140, 160, N_FAR) * np.sin(ang_f)], axis=1)
    return np.concatenate([near, far], axis=0)     # 0..5 near, 6..11 far


def _sigma_i(p: np.ndarray, lm: np.ndarray, wind: float) -> np.ndarray:
    """Шум направления на ориентир: близкие дрожат сильнее (трава)."""
    d = np.linalg.norm(lm - p[None, :], axis=1)
    return wind * (80.0 / np.maximum(d, 40.0)) * 0.30


def _rotate_bearings(feat: np.ndarray, tilt: float) -> np.ndarray:
    """Крен: горизонт на панораме повёрнут на tilt (рад) — текст 12."""
    if tilt == 0.0:
        return feat
    c, s = np.cos(tilt), np.sin(tilt)
    f = feat.copy()
    ux, uy = f[:N_ALL].copy(), f[N_ALL:2 * N_ALL].copy()
    f[:N_ALL] = c * ux - s * uy
    f[N_ALL:2 * N_ALL] = s * ux + c * uy
    return f


def panorama_att(p: np.ndarray, lm: np.ndarray, wind: float = 0.0,
                 rng: np.random.Generator | None = None,
                 tilt: float = 0.0) -> np.ndarray:
    """Панорама [ux, uy, logd] × 12: крен + шум ветра (если заданы)."""
    d = lm - p[None, :]
    dist = np.linalg.norm(d, axis=1)
    dist = np.maximum(dist, 1e-6)
    unit = d / dist[:, None]
    feat = np.concatenate([unit[:, 0], unit[:, 1],
                           np.log1p(dist) / 5.0])
    feat = _rotate_bearings(feat, tilt)
    if wind > 0 and rng is not None:
        sig = np.concatenate([_sigma_i(p, lm, wind)] * 2
                             + [np.full(N_ALL, wind * 0.04)])
        feat = feat + rng.normal(0, 1, len(feat)) * sig
    return feat


def orientation_flight(lm: np.ndarray, wind: float, seed: int = 0,
                       n_points: int = 24) -> np.ndarray:
    """Шаг 1–2: облёт — K снимков зоны → дисперсия → вес g_i."""
    rng = np.random.default_rng(seed + 3000)
    acc = np.zeros(N_ALL)
    for _ in range(n_points):
        ang = rng.uniform(0, 2 * np.pi)
        r = rng.uniform(10.0, 60.0)
        p = r * np.array([np.cos(ang), np.sin(ang)])
        samples = [panorama_att(p, lm, wind=wind, rng=rng)
                   for _ in range(K_STABILITY)]
        var = np.var(np.array(samples), axis=0)
        # дисперсия блоков ux/uy по ориентиру → стабильность зоны
        var_lm = var[:N_ALL] ** 2 + var[N_ALL:2 * N_ALL] ** 2
        acc += var_lm
    var_mean = acc / n_points
    stab = 1.0 / (1.0 + 40.0 * var_mean)
    # относительное внимание (текст): стабильные зоны выкручиваются
    # к 1.0, дрожащие — прижимаются; абсолютный масштаб шторма не важен
    stab = stab / max(float(stab.max()), 1e-9)
    return np.clip(stab, 0.05, 1.0)


def gated_features(feat3: np.ndarray, stab: np.ndarray) -> np.ndarray:
    """Внимание: вес зоны умножает её признаки (трава → 0).

    Раскладка — блоками ПО ОРИЕНТИРУ: [ux*g, uy*g, logd*g, g] × 12,
    близкие (0..5) первыми, дальше дальние — ветки сети режут ровно.
    """
    ux, uy, ld = feat3[:N_ALL], feat3[N_ALL:2 * N_ALL], feat3[2 * N_ALL:]
    per_lm = np.stack([ux * stab, uy * stab, ld * stab, stab], axis=1)
    return per_lm.ravel()


class AttentionNet:
    """Две ветки (far/near) + измеренные гейты → head → (hx, hy)."""

    def __init__(self, seed: int = 0):
        rng = np.random.default_rng(seed)
        def w(a, b):
            return rng.normal(0, np.sqrt(2.0 / a), (a, b))
        self.near_in = N_NEAR * FEAT               # 24
        self.far_in = N_FAR * FEAT                 # 24
        self.Wn, self.bn = w(self.near_in, HID_BRANCH), np.zeros(HID_BRANCH)
        self.Wf, self.bf = w(self.far_in, HID_BRANCH), np.zeros(HID_BRANCH)
        self.Wh, self.bh = w(2 * HID_BRANCH, HID_HEAD), np.zeros(HID_HEAD)
        self.Wo, self.bo = w(HID_HEAD, 2), np.zeros(2)

    def forward(self, X: np.ndarray):
        """X: (n, FEAT*N_ALL) — гейтированные признаки, near первыми."""
        near = X[:, :self.near_in]
        far = X[:, self.near_in:]
        hn = np.tanh(near @ self.Wn + self.bn)
        hf = np.tanh(far @ self.Wf + self.bf)
        h = np.concatenate([hn, hf], axis=1)
        hh = np.tanh(h @ self.Wh + self.bh)
        return hh @ self.Wo + self.bo, (X, hn, hf, hh)

    def train(self, X: np.ndarray, Y: np.ndarray, epochs: int = 700,
              lr: float = 0.02) -> float:
        t0 = time.perf_counter()
        n = len(X)
        for _ in range(epochs):
            Yh, (X0, hn, hf, hh) = self.forward(X)
            dY = 2.0 * (Yh - Y) / n
            dWo = hh.T @ dY
            dbo = dY.sum(axis=0)
            dHH = (dY @ self.Wo.T) * (1.0 - hh * hh)
            dWh = np.concatenate([hn, hf], axis=1).T @ dHH
            dbh = dHH.sum(axis=0)
            dH = dHH @ self.Wh.T
            dHn, dHf = dH[:, :HID_BRANCH], dH[:, HID_BRANCH:]
            dWn = X0[:, :self.near_in].T @ (dHn * (1.0 - hn * hn))
            dbn = (dHn * (1.0 - hn * hn)).sum(axis=0)
            dWf = X0[:, self.near_in:].T @ (dHf * (1.0 - hf * hf))
            dbf = (dHf * (1.0 - hf * hf)).sum(axis=0)
            self.Wn -= lr * dWn; self.bn -= lr * dbn
            self.Wf -= lr * dWf; self.bf -= lr * dbf
            self.Wh -= lr * dWh; self.bh -= lr * dbh
            self.Wo -= lr * dWo; self.bo -= lr * dbo
        return (time.perf_counter() - t0) * 1000.0

    def predict(self, X: np.ndarray) -> np.ndarray:
        return self.forward(X)[0]

    @property
    def n_params(self) -> int:
        return (self.Wn.size + self.bn.size + self.Wf.size + self.bf.size
                + self.Wh.size + self.bh.size + self.Wo.size + self.bo.size)

    def size_bytes_f32(self) -> int:
        return self.n_params * 4


def make_set_att(lm: np.ndarray, wind: float, seed: int = 0,
                 n: int = 900, odo_noise: float = 0.8):
    """Облёт-точки: ветряная панорама → гейты → (вектор домой | шум)."""
    rng = np.random.default_rng(seed + 4000)
    stab = orientation_flight(lm, wind, seed=seed)
    X, Y = [], []
    for _ in range(n):
        ang = rng.uniform(0, 2 * np.pi)
        # зона обучения — от самого дома (r=4) до границы захвата:
        # иначе посадка в r<10 — экстраполяция с систематическим сдвигом
        r = rng.uniform(4.0, 60.0)
        p = r * np.array([np.cos(ang), np.sin(ang)])
        # аугментация креном — ВСЕГДА при обучении (как циклический
        # сдвиг 1–5° в оригинале): даже в тишине сдвигаем горизонт
        tilt = rng.normal(0.0, max(wind, 0.5) * 0.07)
        # визуальный шум есть ВСЕГДА (блики, тени, микродрожание):
        # ветер добавляет к нему снос и крен, но пол зрения не исчезает
        jw = max(wind, 0.8)
        feat = panorama_att(p, lm, wind=jw, rng=rng, tilt=tilt)
        X.append(gated_features(feat, stab))
        Y.append((-p + rng.normal(0, odo_noise, 2)) / 100.0)
    return np.array(X), np.array(Y), stab


def homing_att(net: AttentionNet, lm: np.ndarray, stab: np.ndarray,
               seed: int, wind: float, dist0: float = 300.0,
               speed: float = 6.0, drift_sigma: float = 3.0,
               r_capture: float = 60.0, eps: float = 2.0,
               max_steps: int = 500) -> dict:
    """Хоминг в ветру: одометрия до захвата, затем attention-сеть."""
    rng = np.random.default_rng(seed + 5500)
    ang = rng.uniform(0, 2 * np.pi)
    p = dist0 * np.array([np.cos(ang), np.sin(ang)])
    drift = np.zeros(2)
    tilt_run = rng.uniform(-1, 1) * wind * 0.07 if wind > 0 else 0.0
    steps = 0
    mode = "odometry"
    while steps < max_steps:
        err = float(np.linalg.norm(p))
        if err <= eps:
            break
        if mode == "odometry":
            est = p + drift
            d_est = float(np.linalg.norm(est))
            if d_est <= r_capture:
                mode = "homing"
                continue
            p = p + speed * (-est / max(d_est, 1e-6))
            drift = drift + rng.normal(0, drift_sigma, 2)
        else:
            feat = panorama_att(p, lm, wind=max(wind, 0.8),
                            rng=rng, tilt=tilt_run)
            v = net.predict(gated_features(feat, stab)[None, :])[0] * 100.0
            d = float(np.linalg.norm(v))
            if d < 1e-6:
                break
            s = float(np.clip(0.13 * d + 0.4, 0.4, speed))
            p = p + s * (v / d)
        steps += 1
    return {"final_error": round(float(np.linalg.norm(p)), 3),
            "steps": steps, "mode": mode}


def run_demo(seed: int = 0, wind: float = 1.0) -> dict:
    """Сравнение в ветру: компактная сеть (тихая) против attention."""
    lm = make_landmarks2(seed)

    # attention-сеть: обучена на ВЕТРЯНЫХ снимках с весами облёта
    X, Y, stab = make_set_att(lm, wind, seed=seed)
    att = AttentionNet(seed=seed)
    train_ms = att.train(X, Y, epochs=900, lr=0.02)

    # компактная сеть как в bee_nav: обучена В ПОМЕЩЕНИИ (ближние
    # стены r=15..45, тихо) — по тексту ей «в теплице хватает»
    from bee_nav import TinyHomingNet, make_training_set
    rng_ind = np.random.default_rng(seed + 6000)
    ang = rng_ind.uniform(0, 2 * np.pi, N_ALL)
    rad = rng_ind.uniform(15, 45, N_ALL)
    lm_indoor = np.stack([rad * np.cos(ang), rad * np.sin(ang)], axis=1)
    Xc, Yc = make_training_set(lm_indoor, seed=seed, r_max=40.0)
    compact = TinyHomingNet(seed=seed)
    compact_ms = compact.train(Xc, Yc, epochs=800, lr=0.02)

    def att_errors(w):
        return [homing_att(att, lm, stab, seed=s, wind=w)["final_error"]
                for s in range(5)]

    def compact_errors(w):
        from bee_nav import homing_run
        import bee_nav as bn
        errs = []
        for s in range(5):
            rng_run = np.random.default_rng(7000 + s)
            tilt_run = (rng_run.uniform(-1, 1) * w * 0.07
                        if w > 0 else 0.0)
            orig = bn.panorama

            def noisy_panorama(p, landmarks, _w=w, _rng=rng_run,
                               _tilt=tilt_run):
                f = _rotate_bearings(orig(p, landmarks), _tilt)
                if _w <= 0:
                    return f
                sig = np.concatenate([_sigma_i(p, landmarks, _w)] * 2
                                     + [np.full(N_ALL, _w * 0.04)])
                return f + _rng.normal(0, 1, len(f)) * sig

            bn.panorama = noisy_panorama
            try:
                errs.append(homing_run(compact, landmarks=lm, seed=s,
                                       use_net=True)["final_error"])
            finally:
                bn.panorama = orig
        return errs

    att_wind = att_errors(wind)
    compact_wind = compact_errors(wind)
    att_calm = att_errors(0.0)

    return {
        "wind": wind,
        "params_attention": int(att.n_params),
        "weights_attention_f32": int(att.size_bytes_f32()),
        "train_attention_ms": round(train_ms, 1),
        "train_compact_ms": round(compact_ms, 1),
        "stability_gates": [round(float(g), 3) for g in stab],
        "homing_attention_in_wind": att_wind,
        "success_attention_wind": int(sum(e <= 2.0 for e in att_wind)),
        "homing_compact_in_wind": compact_wind,
        "success_compact_wind": int(sum(e <= 2.0 for e in compact_wind)),
        "homing_attention_calm": att_calm,
        "success_attention_calm": int(sum(e <= 2.0 for e in att_calm)),
        "runs": 5,
    }


# ------------------------------------------------------------------ маршруты
@bee_att_bp.route("/api/nav/bee-attention", methods=["GET", "POST"])
def bee_att_route():
    """Открытые поля: многомасштабность + внимание по стабильности."""
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        seed = int(data.get("seed", 0))
        wind = float(data.get("wind", 1.0))
    else:
        seed = int(request.args.get("seed", 0))
        wind = float(request.args.get("wind", 1.0))
    if not (0.0 <= wind <= 3.0):
        return jsonify({"ok": False, "error": "wind 0–3"}), 400
    res = run_demo(seed=seed, wind=wind)
    return jsonify({"ok": True, "system": "Attention Inception-аналог",
                    **res})
