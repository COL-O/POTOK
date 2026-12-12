"""Бинарный HDC — гиперразмерные вычисления (текст 18), нано-модуль.

Любой образ/сигнал → один битовый гипервектор D = 10 000 (1 250 Б
упакованных). Три операции голографической математики (Канерва):

  • связывание  bind(A, B)   = A XOR B        — обратимо: (A⊕B)⊕B = A;
  • накопление bundle([...]) = мажоритарная сумма («где больше единиц — 1»);
  • перестановка permute(V,k)= циклический сдвиг ρ^k — порядок во времени.

Распознавание — расстояние Хэмминга:
    d(A, B) = POPCOUNT(A XOR B)      (np.bitwise_count, один проход).

«Благословение высокой размерности»: два случайных вектора пересекаются
на ~50% бит (σ ≈ 1/(2√D) = 0.5%); до ±500 бит от эталона шум не мешает —
поэтому система переживает переворот 30–40% бит и учится с одного примера
(one-shot: эталон класса = bundle нескольких примеров).

Связка с Bee-Nav: отпечаток комнаты = один гипервектор (1 250 Б) —
второй «дрон» узнаёт локацию XOR+POPCOUNT, даже если взгляд с другого
ракурса перевернул 40% бит.

Градиентов нет, float в весах нет — только биты.
"""

import numpy as np
from flask import Blueprint, jsonify, request

D = 10_000                      # размерность гипервектора (бит)


# -- три операции -----------------------------------------------------------
def bind(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Связывание: XOR. Обратимо: bind(bind(v, k), k) == v."""
    return np.bitwise_xor(a, b)


def bundle(vecs) -> np.ndarray:
    """Накопление: мажоритарное сложение, порог «строго больше половины»."""
    st = np.stack([np.asarray(v, dtype=np.uint8) for v in vecs])
    s = st.sum(axis=0, dtype=np.int32)
    return (2 * s > len(vecs)).astype(np.uint8)


def permute(v: np.ndarray, shift: int = 1) -> np.ndarray:
    """Перестановка: циклический сдвиг ρ^shift (порядок/траектория)."""
    return np.roll(v, shift)


def hamming(a: np.ndarray, b: np.ndarray) -> int:
    """POPCOUNT(A XOR B) — расстояние Хэмминга."""
    return int(np.bitwise_count(np.bitwise_xor(a, b)).sum())


def similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Доля совпадающих битов (для случайных ≈ 0.5)."""
    return 1.0 - hamming(a, b) / D


def flip_bits(v: np.ndarray, p: float, rng) -> np.ndarray:
    """Переворот каждой биты с вероятностью p (шум канала/помехи)."""
    return np.bitwise_xor(v, (rng.random(D) < p).astype(np.uint8))


def packed_bytes(v: np.ndarray) -> int:
    """Размер упакованного вектора: D бит → 1 250 Б."""
    return int(np.packbits(v).nbytes)


# -- демо -------------------------------------------------------------------
def demo_blessing(seed=0, pairs=100):
    """Благословение высокой размерности: попарная близость ≈ 50% ± 0.5%."""
    rng = np.random.default_rng(seed + 1801)
    sims = []
    for _ in range(pairs):
        a = rng.integers(0, 2, D).astype(np.uint8)
        b = rng.integers(0, 2, D).astype(np.uint8)
        sims.append(similarity(a, b))
    sims = np.array(sims)
    return {"pairs": pairs,
            "mean_sim": round(float(sims.mean()), 4),
            "std_sim": round(float(sims.std()), 4),
            "theory_sigma": round(1.0 / (2 * np.sqrt(D)), 4)}


def demo_binding(seed=0):
    """XOR-связывание обратимо, результат «похож на шум»."""
    rng = np.random.default_rng(seed + 1802)
    v = rng.integers(0, 2, D).astype(np.uint8)
    key = rng.integers(0, 2, D).astype(np.uint8)
    bound = bind(v, key)
    back = bind(bound, key)
    return {"invertible": bool(np.array_equal(back, v)),
            "sim_bound_to_v": round(similarity(bound, v), 4),
            "bits": D, "packed_bytes": packed_bytes(bound)}


def demo_one_shot(seed=0, n_classes=6, views=3, view_noise=0.15,
                  trials=60):
    """One-shot: эталон класса = bundle(views); запросы с шумом 0/30/40%."""
    rng = np.random.default_rng(seed + 1803)
    bases = rng.integers(0, 2, (n_classes, D)).astype(np.uint8)
    protos = np.stack([bundle([flip_bits(b, view_noise, rng)
                               for _ in range(views)]) for b in bases])
    acc = {}
    for noise in (0.0, 0.30, 0.40):
        ok = 0
        for t in range(trials):
            c = t % n_classes
            q = flip_bits(bases[c], noise, rng)
            d = [hamming(q, p) for p in protos]
            ok += int(int(np.argmin(d)) == c)
        acc[noise] = round(ok / trials, 4)
    return {"classes": n_classes, "views_per_class": views,
            "view_noise": view_noise, "trials_per_level": trials,
            "acc_by_noise": {f"{int(k * 100)}%": v for k, v in acc.items()},
            "prototype_packed_bytes": packed_bytes(protos[0]),
            "bank_packed_bytes": packed_bytes(protos[0]) * n_classes}


def demo_sequence(seed=0, n_frames=3, shift_step=1000):
    """Перестановка ρ кодирует порядок кадров; порядок восстанавливается."""
    rng = np.random.default_rng(seed + 1804)
    frames = [rng.integers(0, 2, D).astype(np.uint8)
              for _ in range(n_frames)]
    stored = bundle([permute(f, i * shift_step)
                     for i, f in enumerate(frames)])
    recovered = []
    for i in range(n_frames):
        cand = permute(stored, -i * shift_step)
        d = [hamming(cand, f) for f in frames]
        recovered.append(int(np.argmin(d)))
    reversed_code = bundle([permute(f, (n_frames - 1 - i) * shift_step)
                            for i, f in enumerate(frames)])
    return {"frames": n_frames, "shift_step": shift_step,
            "recovered_order": recovered,
            "expected_order": list(range(n_frames)),
            "order_ok": recovered == list(range(n_frames)),
            "code_vs_reversed_hamming": hamming(stored, reversed_code)}


def demo_bee_link(seed=0, n_rooms=10, noise=0.40, trials=20):
    """Связка с Bee-Nav: отпечаток комнаты — 1 250 Б; «второй дрон»
    узнаёт локацию, когда с другой точки перевёрнуто 40% бит."""
    rng = np.random.default_rng(seed + 1805)
    rooms = rng.integers(0, 2, (n_rooms, D)).astype(np.uint8)
    ok, margins = 0, []
    target = n_rooms // 2
    for _ in range(trials):
        q = flip_bits(rooms[target], noise, rng)
        d = [hamming(q, r) for r in rooms]
        own = d[target]
        other = min(v for i, v in enumerate(d) if i != target)
        ok += int(int(np.argmin(d)) == target)
        margins.append(other - own)
    return {"rooms": n_rooms, "noise": noise, "trials": trials,
            "accuracy": round(ok / trials, 4),
            "mean_margin_bits": int(np.mean(margins)),
            "fingerprint_packed_bytes": packed_bytes(rooms[0]),
            "bank_packed_bytes": packed_bytes(rooms[0]) * n_rooms}


def demo_timing(seed=0, n=1000):
    """XOR + POPCOUNT на 10 000 бит: время одного сравнения."""
    import time
    rng = np.random.default_rng(seed + 1806)
    a = rng.integers(0, 2, D).astype(np.uint8)
    b = rng.integers(0, 2, D).astype(np.uint8)
    hamming(a, b)                       # прогрев
    t0 = time.perf_counter()
    for _ in range(n):
        hamming(a, b)
    dt = time.perf_counter() - t0
    return {"comparisons": n,
            "us_per_compare": round(dt / n * 1e6, 2),
            "ms_per_1000": round(dt * 1e3, 2),
            "note": "numpy-оверхед; в упакованном C — 64×POPCOUNT"}


def run_all(seed=0):
    return {
        "blessing": demo_blessing(seed),
        "binding": demo_binding(seed),
        "one_shot": demo_one_shot(seed),
        "sequence": demo_sequence(seed),
        "bee_link": demo_bee_link(seed),
        "timing": demo_timing(seed),
        "dim": D,
    }


# -- маршруты ---------------------------------------------------------------
hdc_binary_bp = Blueprint("hdc_binary", __name__)


@hdc_binary_bp.route("/api/nano/hdc-binary", methods=["GET", "POST"])
def hdc_binary_route():
    """Бинарный HDC: XOR + POPCOUNT, шум 30–40%, one-shot, отпечаток 1.25 КБ."""
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        seed = int(data.get("seed", 0))
    else:
        seed = int(request.args.get("seed", 0))
    res = run_all(seed=seed)
    return jsonify({"ok": True,
                    "architecture": "HDC бинарный (XOR + POPCOUNT)",
                    "framework": "numpy only", **res})


if __name__ == "__main__":
    import json
    print(json.dumps(run_all(seed=0), ensure_ascii=False, indent=1))
