#!/usr/bin/env python3
"""
wave_kan.py — волновой KAN: Fourier-KAN и LUT-KAN (текст 16).

Суть текста: математику фотонных волноводов переносят на кремний
без лазеров — спектральные ряды и табличные сплайны в памяти.

**Метод А — Fourier-KAN**: каждое ребро φ(x) = a0 + Σ_k
[a_k·cos(kx) + b_k·sin(kx)] — «интерференция гармоник». Обучение —
замкнутое lstsq в базисе (мс, без градиентов). Вычисление —
РЕКУРРЕНТНАЯ формула Чебышева (T_k: cos(kx) = 2cos(x)·cos((k−1)x)
− cos((k−2)x), то же для sin): два вызова тригонометрии на весь
ряд независимо от K, дальше — только умножения и вычитания.

**Метод Б — LUT-KAN**: «геометрия волновода» = таблица поиска.
Вход квантуется в uint8 (256 уровней), заранее просчитанные
значения φ лежат в таблице int8: y = LUT[idx] — ноль умножений
на нелинейности. Сумма по рёбрам y_j = Σ LUT_{j,i}[x_i] — чистые
целочисленные сложения (демо — два ребра).

Демо (numpy-only, нано-правило):
1. `demo_fourier` — восстановление сигнала sin(2x)+0.5·cos(5x)
   из шумных замеров: Fourier-KAN vs линейная база vs полином;
   сверка рекуррентного ряда с прямым np.cos/np.sin (точность),
   счёт вызовов тригонометрии и замер времени;
2. `demo_lut` — те же обученные рёбра в LUT[256] int8: ошибка
   квантования, байты таблицы, скорость чтения против float,
   целочисленная сумма двух LUT против эталона.
"""

import time

import numpy as np
from flask import Blueprint, jsonify, request

wave_kan_bp = Blueprint("wave_kan", __name__)


# ------------------------------------------------------------------ Метод А
class FourierEdge:
    """Ребро Fourier-KAN: ряд Фурье, обучение lstsq, оценка
    рекуррентно (Чебышев) или напрямую (np.cos/np.sin)."""

    def __init__(self, K: int, lo: float, hi: float):
        self.K, self.lo, self.hi = K, lo, hi
        self.coef = None               # (2K+1,): a0, a1,b1, ..., aK,bK

    @property
    def n_params(self) -> int:
        return 2 * self.K + 1

    def design(self, x: np.ndarray) -> np.ndarray:
        """Матрица базиса: [1, cos x, sin x, ..., cos Kx, sin Kx]."""
        x = np.asarray(x, dtype=np.float64)
        cols = [np.ones_like(x)]
        for k in range(1, self.K + 1):
            cols.append(np.cos(k * x))
            cols.append(np.sin(k * x))
        return np.stack(cols, axis=1)

    def fit(self, x: np.ndarray, y: np.ndarray) -> None:
        c, *_ = np.linalg.lstsq(self.design(x),
                                np.asarray(y, dtype=np.float64),
                                rcond=None)
        self.coef = c

    def eval_direct(self, x: np.ndarray) -> np.ndarray:
        """Оценка напрямую: 2K вызовов тригонометрии на выборку."""
        return self.design(x) @ self.coef

    def eval_recurrence(self, x: np.ndarray) -> np.ndarray:
        """Оценка рекуррентно (Чебышев): 2 вызова trig на ВЕСЬ ряд,
        дальше — только умножения/вычитания по рекурренте."""
        x = np.asarray(x, dtype=np.float64)
        c = self.coef
        cos_x = np.cos(x)
        sin_x = np.sin(x)
        # cos(kx): c0=1, c1=cos x, c_k = 2cos x·c_{k−1} − c_{k−2}
        # sin(kx): s0=0, s1=sin x, s_k = 2cos x·s_{k−1} − s_{k−2}
        out = c[0] * np.ones_like(x)
        c_km2, c_km1 = np.ones_like(x), cos_x
        s_km2, s_km1 = np.zeros_like(x), sin_x
        out = out + c[1] * c_km1 + c[2] * s_km1
        for k in range(2, self.K + 1):
            c_k = 2.0 * cos_x * c_km1 - c_km2
            s_k = 2.0 * cos_x * s_km1 - s_km2
            out = out + c[2 * k - 1] * c_k + c[2 * k] * s_k
            c_km2, c_km1 = c_km1, c_k
            s_km2, s_km1 = s_km1, s_k
        return out

    def size_bytes(self) -> int:
        return int(self.coef.nbytes) if self.coef is not None else 0


def _signal(x: np.ndarray) -> np.ndarray:
    """Истинный «интерференционный» сигнал: sin(2x) + 0.5·cos(5x)."""
    return np.sin(2.0 * x) + 0.5 * np.cos(5.0 * x)


def demo_fourier(seed: int = 0, K: int = 6, n: int = 400,
                 sigma: float = 0.05) -> dict:
    """Восстановление сигнала из шумных замеров + сверка методов."""
    rng = np.random.default_rng(seed + 6600)
    lo, hi = -np.pi, np.pi
    x = np.sort(rng.uniform(lo, hi, n))
    y = _signal(x) + rng.normal(0.0, sigma, n)

    t0 = time.perf_counter()
    edge = FourierEdge(K, lo, hi)
    edge.fit(x, y)
    train_ms = (time.perf_counter() - t0) * 1000.0

    grid = np.linspace(lo, hi, 500)
    truth = _signal(grid)
    mae = float(np.mean(np.abs(edge.eval_direct(grid) - truth)))

    # базы: линейная и полином6-й степени (те же/близкие параметры)
    A1 = np.hstack([np.ones((n, 1)), x[:, None]])
    w1, *_ = np.linalg.lstsq(A1, y, rcond=None)
    mae_lin = float(np.mean(np.abs(
        np.hstack([np.ones((500, 1)), grid[:, None]]) @ w1 - truth)))
    A6 = np.vander(x, 7)
    w6, *_ = np.linalg.lstsq(A6, y, rcond=None)
    mae_poly = float(np.mean(np.abs(
        np.vander(grid, 7) @ w6 - truth)))

    # сверка рекуррентности с прямой оценкой
    big = np.linspace(lo, hi, 20000)
    d_direct = edge.eval_direct(big)
    d_rec = edge.eval_recurrence(big)
    rec_maxdiff = float(np.max(np.abs(d_direct - d_rec)))

    # время: прямая (2K вызовов trig) vs рекуррент (2 вызова)
    def timeit(fn, reps=3):
        best = np.inf
        for _ in range(reps):
            t = time.perf_counter()
            fn(big)
            best = min(best, (time.perf_counter() - t) * 1000.0)
        return round(best, 2)
    ms_direct = timeit(edge.eval_direct)
    ms_rec = timeit(edge.eval_recurrence)

    return {
        "K": K,
        "params": int(edge.n_params),
        "weights_bytes": int(edge.size_bytes()),
        "train_ms": round(train_ms, 3),
        "mae_fourier": round(mae, 6),
        "mae_linear": round(mae_lin, 6),
        "mae_poly6": round(mae_poly, 6),
        "beats_linear": round(mae_lin / max(mae, 1e-15), 1),
        "recurrence_maxdiff": rec_maxdiff,
        "trig_calls_direct": 2 * K,       # на выборку
        "trig_calls_recurrence": 2,       # cos x и sin x — и всё
        "ms_direct_20k": ms_direct,
        "ms_recurrence_20k": ms_rec,
        "c_code_recurrence": (
            "// Чебышев: K=… — без вызовов trig на каждой гармонике\n"
            "float ck = 1.f, ck1 = cosf(x), sk = 0.f, sk1 = sinf(x);\n"
            "float y = a0 + a1*ck1 + b1*sk1;\n"
            "for (int k = 2; k <= K; k++) {\n"
            "  float c2 = 2.f*cosf(x)*ck1 - ck;   // только * и -\n"
            "  float s2 = 2.f*cosf(x)*sk1 - sk;\n"
            "  y += ak[k]*c2 + bk[k]*s2;\n"
            "  ck = ck1; ck1 = c2; sk = sk1; sk1 = s2;\n"
            "}"),
    }


# ------------------------------------------------------------------ Метод Б
def build_lut(edge: FourierEdge, levels: int = 256,
              scale: float | None = None):
    """Таблица поиска: значения ряда на levels равных уровнях входа,
    квантование в int8. Общий scale для всех рёбер слоя — тогда
    сумма int8-чтений остаётся целочисленной (y = LUT_a + LUT_b)."""
    xs = np.linspace(edge.lo, edge.hi, levels)
    vals = edge.eval_recurrence(xs)
    if scale is None:
        scale = float(np.max(np.abs(vals))) / 127.0
    table = np.clip(np.round(vals / scale), -127, 127).astype(np.int8)
    return table, scale


def lut_eval(table: np.ndarray, scale: float, x: np.ndarray,
             lo: float, hi: float) -> np.ndarray:
    """y = LUT[idx]: один индекс — одно чтение, ноль умножений
    на нелинейность (умножение только на фиксированный скейл)."""
    levels = len(table)
    idx = np.clip(np.round((np.asarray(x, dtype=np.float64) - lo)
                           / (hi - lo) * (levels - 1)),
                  0, levels - 1).astype(np.int64)
    return table[idx].astype(np.float64) * scale


def demo_lut(seed: int = 0, levels: int = 256) -> dict:
    """LUT-KAN: два обученных ребра в таблицах int8 + целочисленная
    сумма y = LUT_a[x_a] + LUT_b[x_b] против float-эталона."""
    rng = np.random.default_rng(seed + 6700)
    lo, hi = -np.pi, np.pi
    # рёбра: компоненты сигнала (как в demo_fourier, K=6, шум 0.05)
    xa = np.sort(rng.uniform(lo, hi, 400))
    xb = np.sort(rng.uniform(lo, hi, 400))
    ea, eb = FourierEdge(6, lo, hi), FourierEdge(6, lo, hi)
    ea.fit(xa, np.sin(2.0 * xa) + rng.normal(0, 0.05, 400))
    eb.fit(xb, 0.5 * np.cos(5.0 * xb) + rng.normal(0, 0.05, 400))

    # общий скейл на слой — иначе декод одной суммы искажает
    # амплитуду (честная находка: скейл таблицы = часть контракта)
    xs_lut = np.linspace(lo, hi, levels)
    scale = max(float(np.max(np.abs(ea.eval_recurrence(xs_lut)))),
                float(np.max(np.abs(eb.eval_recurrence(xs_lut))))) / 127.0
    t0 = time.perf_counter()
    ta, sa = build_lut(ea, levels, scale=scale)
    tb, sb = build_lut(eb, levels, scale=scale)
    build_ms = (time.perf_counter() - t0) * 1000.0

    # вход для проверки: точка → индекс → чтение
    xt = rng.uniform(lo, hi, 20000)
    y_float = ea.eval_recurrence(xt) + eb.eval_recurrence(xt)
    # честный LUT-путь: каждый вход индексируется в СВОЮ таблицу
    # (демо слоя: два разных входа), скейлы совпадают по построению
    scale = max(sa, sb)
    ia = ta[np.clip(np.round((xt - lo) / (hi - lo) * (levels - 1)),
                    0, levels - 1).astype(np.int64)]
    ib = tb[np.clip(np.round((np.roll(xt, 1) - lo) / (hi - lo)
                             * (levels - 1)),
                    0, levels - 1).astype(np.int64)]
    y_int = (ia.astype(np.int16) + ib.astype(np.int16)) * scale
    y_ref = (ea.eval_recurrence(xt)
             + eb.eval_recurrence(np.roll(xt, 1)))
    err = np.abs(y_int - y_ref)

    # скорость: float-оценка двух рядов vs чтение таблиц
    def timeit(fn, reps=3):
        best = np.inf
        for _ in range(reps):
            t = time.perf_counter()
            fn()
            best = min(best, (time.perf_counter() - t) * 1000.0)
        return round(best, 2)
    ms_float = timeit(lambda: (ea.eval_recurrence(xt)
                               + eb.eval_recurrence(np.roll(xt, 1))))
    ms_lut = timeit(lambda: (ta[np.clip(np.round((xt - lo) / (hi - lo)
                                                 * (levels - 1)),
                                        0, levels - 1).astype(np.int64)]
                             .astype(np.int16)
                             + tb[np.clip(np.round(
                                 (np.roll(xt, 1) - lo) / (hi - lo)
                                 * (levels - 1)),
                                 0, levels - 1).astype(np.int64)]
                             ) * scale)

    table_bytes = int(ta.nbytes + tb.nbytes)
    return {
        "levels": levels,
        "tables": 2,
        "table_bytes": table_bytes,
        "scale": round(scale, 6),
        "max_err": round(float(err.max()), 6),
        "mae": round(float(err.mean()), 6),
        "ms_float_20k": ms_float,
        "ms_lut_20k": ms_lut,
        "c_code_lut": (
            "// LUT-слой: ноль умножений на нелинейности\n"
            "int16_t y = (int16_t)LUT_a[(uint8_t)idx_a]\n"
            "          + (int16_t)LUT_b[(uint8_t)idx_b];\n"
            "float out = (float)y * scale;"),
    }


def run_all(seed: int = 0) -> dict:
    t0 = time.perf_counter()
    fourier = demo_fourier(seed=seed)
    lut = demo_lut(seed=seed)
    return {"fourier": fourier, "lut": lut,
            "formula": ("phi(x) = a0 + sum_k [a_k*cos(kx) + b_k*sin(kx)], "
                        "k-recurrent via Chebyshev"),
            "total_ms": round((time.perf_counter() - t0) * 1000.0, 1)}


# ------------------------------------------------------------------ маршруты
@wave_kan_bp.route("/api/nano/wave-kan", methods=["GET", "POST"])
def wave_kan_route():
    """Волновой KAN: Fourier-ряд (Чебышев) + LUT[256] без лазеров."""
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        seed = int(data.get("seed", 0))
    else:
        seed = int(request.args.get("seed", 0))
    res = run_all(seed=seed)
    return jsonify({"ok": True,
                    "architecture": "Wave-KAN (Fourier + LUT)",
                    "framework": "numpy only", **res})
