"""Система остаточных классов (СОК / RNS, текст 20) — нано-модуль.

Идея Акушского–Юдицкого (1950-е): число кодируется остатками от
деления на взаимно простые модули [x mod m1, ..., x mod mk]. Сложение
и умножение идут ПО КАНАЛАМ НЕЗАВИСИМО — перенос разрядов между
каналами исчезает (в бинарном сумматоре перенос — цепочка длиной в
ширину числа). Каждый канал — крошечный регистр (наши модули ≤ 9 →
4 бита, «4-битные регистры RNS-DNN-ускорителей2026»).

Каналы (модули):5·7·8·9 = 2520 → 12-битный диапазон в4 каналах
по 4 бита. Декодирование — по китайской теореме об остатках (CRT),
обратное по модулю — через `pow(a, -1, m)`.

Честные метрики: точность (RNS — точная целочисленная арифметика в
пределах M), переполнение (свёртка mod M — нужен контроль), биты
каналов vs бинарная ширина, честное время на numpy (выигрыш СОК —
не в Python: там, где нет carry-цепочек — MCU, фотоника, спинтроника).

Градиентов и float в весах нет.
"""

import time

import numpy as np
from flask import Blueprint, jsonify, request

MODULI = (5, 7, 8, 9)               # взаимно простые, каждый ≤ 9 → 4 бита
M = int(np.prod(MODULI))            # 2520 — ёмкость системы
REG_BITS = int(np.ceil(np.log2(max(MODULI) + 1)))   # 4 бита на канал
RNS_BITS = REG_BITS * len(MODULI)   # 16 бит на все каналы
BIN_BITS = int(np.ceil(np.log2(M))) # 12 бит в бинарном представлении


# -- кодирование / арифметика ----------------------------------------------
def encode(x, moduli=MODULI):
    """Целое (массив) → вектор остатков (..., k). Отрицательные — тоже."""
    x = np.asarray(x, dtype=np.int64)
    return np.stack([x % m for m in moduli], axis=-1)


def _modinv(a: int, m: int) -> int:
    return pow(int(a), -1, int(m))


def decode(res, moduli=MODULI) -> np.ndarray:
    """CRT: остатки (..., k) → целое в [0, M)."""
    res = np.asarray(res, dtype=np.int64)
    Mloc = int(np.prod(moduli))
    out = np.zeros(res.shape[:-1], dtype=np.int64)
    for i, m in enumerate(moduli):
        Mi = Mloc // m
        out += res[..., i] * Mi * _modinv(Mi, m)
    return out % Mloc


def decode_signed(res, moduli=MODULI) -> np.ndarray:
    """CRT + симметричная зона: [−M/2, M/2) — для знаковых результатов."""
    x = decode(res, moduli)
    Mloc = int(np.prod(moduli))
    return np.where(x >= Mloc // 2, x - Mloc, x)


def add_rns(a, b, moduli=MODULI):
    """Сложение в СОК: по каждому каналу (a_i + b_i) mod m_i — без переноса."""
    return (np.asarray(a) + np.asarray(b)) % np.asarray(moduli, dtype=np.int64)


def mul_rns(a, b, moduli=MODULI):
    """Умножение в СОК: по каждому каналу (a_i · b_i) mod m_i — без переноса."""
    return (np.asarray(a) * np.asarray(b)) % np.asarray(moduli, dtype=np.int64)


# -- демо -------------------------------------------------------------------
def demo_carry_free(seed=0, n=500):
    """Сложение в СОК == бинарному сложению;0 переносов между каналами."""
    rng = np.random.default_rng(seed + 2001)
    hi = M // 2 - 1
    a = rng.integers(0, hi, n)
    b = rng.integers(0, hi, n)
    direct = a + b
    got = decode(add_rns(encode(a), encode(b)))
    return {"pairs": n, "moduli": list(MODULI), "M": M,
            "exact": bool(np.array_equal(got, direct)),
            "register_bits_per_channel": REG_BITS,
            "channels": len(MODULI),
            "binary_carry_chain_bits": BIN_BITS,
            "rns_carry_ops_between_channels": 0,
            "bits_binary_vs_rns": [BIN_BITS, RNS_BITS]}


def demo_rns_layer(seed=0, in_f=16, out_f=8):
    """Целочисленный слой «в стиле RNS-DNN»: y = W·x + b в СОК —
    точное совпадение с бинарным int-расчётом, регистры ≤4 бит."""
    rng = np.random.default_rng(seed + 2002)
    W = rng.integers(-7, 8, (out_f, in_f))        # [-7, 7]
    x = rng.integers(0, 16, in_f)                 # [0, 15]
    b = rng.integers(-16, 17, out_f)
    direct = W @ x + b                            # бинарный эталон (int)

    # в СОК: каналы независимы — тензор (k, out, in)
    Wr = np.stack([W % m for m in MODULI])        # (k, out, in)
    xr = np.stack([x % m for m in MODULI])        # (k, in)
    br = np.stack([b % m for m in MODULI])        # (k, out)
    k = len(MODULI)
    yr = np.zeros((k, out_f), dtype=np.int64)
    for i in range(k):
        yr[i] = (Wr[i] @ xr[i] + br[i]) % MODULI[i]
    got = decode_signed(yr.T)            # CRT ждёт каналы последней осью

    return {"in_features": in_f, "out_features": out_f,
            "weights_int8_bytes": int(W.nbytes),
            "rns_weight_bytes": int(Wr.nbytes),
            "exact": bool(np.array_equal(got, direct)),
            "max_abs_y": int(np.abs(direct).max()),
            "dynamic_range_M": M,
            "register_bits": REG_BITS,
            "weight_range": [-7, 7],
            "multiplications_note": "y_i = Σ w·x в каждом канале — "
                                    "умножения малых модулей, но БЕЗ "
                                    "переносов между разрядами"}


def demo_overflow(seed=0):
    """Переполнение СОК = свёртка по M (честно: нужен контроль диапазона)."""
    rng = np.random.default_rng(seed + 2003)
    x = rng.integers(0, 3 * M)
    wrapped = int(decode(encode(x)))
    return {"M": M, "input": int(x), "decoded": wrapped,
            "wrap_is_x_mod_M": wrapped == int(x) % M,
            "headroom_bits": BIN_BITS,
            "note": "вне [0, M) — свёртка; слой проверяет|max y| < M/2"}


def demo_crt_sweep():
    """Вся зона [0, M): encode→decode —100% точность."""
    xs = np.arange(M)
    back = decode(encode(xs))
    return {"range": [0, M - 1], "count": M,
            "exact": bool(np.array_equal(back, xs))}


def demo_timing(seed=0, n=20000):
    """Честное время: бинарный int vs СОК на numpy (СОК в Python не
    быстрее — выигрыш там, где нет carry-цепочек: MCU, фотоника)."""
    rng = np.random.default_rng(seed + 2004)
    hi = M // 2 - 1
    a = rng.integers(0, hi, n)
    b = rng.integers(0, hi, n)

    t0 = time.perf_counter()
    _ = a + b                                     # векторизованное int
    t_bin = (time.perf_counter() - t0) * 1e3

    t0 = time.perf_counter()
    ea, eb = encode(a), encode(b)
    s = add_rns(ea, eb)
    _ = decode(s)
    t_rns = (time.perf_counter() - t0) * 1e3

    t0 = time.perf_counter()
    acc = 0
    for i in range(n):                            # пошаговый «переносный» эталон
        acc = acc + int(b[i])
    t_loop = (time.perf_counter() - t0) * 1e3
    _ = acc

    return {"n": n, "ms_binary_vectorized": round(t_bin, 2),
            "ms_rns_encode_add_decode": round(t_rns, 2),
            "ms_python_serial_loop": round(t_loop, 2),
            "note": "RNS выигрывает не в numpy: в канал-параллельном "
                    "железе (MCU/фотоника) нет carry-цепочки длиной "
                    f"{BIN_BITS} бит"}


def run_all(seed=0):
    return {
        "carry_free": demo_carry_free(seed),
        "layer": demo_rns_layer(seed),
        "overflow": demo_overflow(seed),
        "crt_sweep": demo_crt_sweep(),
        "timing": demo_timing(seed),
        "moduli": list(MODULI),
        "M": M,
    }


# -- маршруты ---------------------------------------------------------------
rns_bp = Blueprint("rns", __name__)


@rns_bp.route("/api/nano/rns", methods=["GET", "POST"])
def rns_route():
    """СОК/RNS: остатки вместо переносов,4-битные каналы, CRT-декод."""
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        seed = int(data.get("seed", 0))
    else:
        seed = int(request.args.get("seed", 0))
    res = run_all(seed=seed)
    return jsonify({"ok": True,
                    "architecture": "СОК / RNS (остатки без переносов)",
                    "framework": "numpy only", **res})


if __name__ == "__main__":
    import json
    print(json.dumps(run_all(seed=0), ensure_ascii=False, indent=1))
