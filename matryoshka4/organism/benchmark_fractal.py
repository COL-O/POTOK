#!/usr/bin/env python3
"""
matryoshka4/organism/benchmark_fractal.py — «плоскость против фрактала».

Отвечает на проектный вопрос: что быстрее находит ответ — плоский список
моделей или многоуровневая «Матрёшка»? Три пути к одному вопросу на одном
корпусе:

1. **flat**  — точный Жаккард по всем N (numpy, чанки) — «миллион в лоб»;
2. **mrl**   — прогрессивная воронка срезов 64 → 256 → 512 бит
               (``hamming_packed`` и пороги ``mrl_slices`` — боевые);
3. **fractal3** — 3-уровневая схема «шапка → мезо → база» с beam-3:
               скан «шапки» срезом 64 бит (в L3-кэш по замыслу консультанта),
               на каждом шагу вниз — топ-3 ветки, внизу — точный Жаккард.
               Сравнений: N/100 + 30 + 30 (для 480 000: 4800+30+30 = 4860).

Корпус — иерархические кластеры, которые складывает «ночной сон»:
соседние ветки Ж ≥ 0.75 (проверяется и печатается), шум мал, чтобы
у запроса был один истинный ближайший лист. Дерево строится тем же
правилом, что fold/fold_fractal, — пары «родитель ⊕ маска».

Метрики на каждый размер: ms (best-of-5), число сравнений, parity с flat
(скорость Ж совпадает с плоским эталоном), RAM-индекс. Это наши замеры
на этой машине — не обещания «0,05 мс на 10-летнем CPU».

Запуск:  python3 benchmark_fractal.py [N ...]     (по умолчанию 100000 480000 1000000)
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mrl_slices import hamming_packed  # noqa: E402  (боевой слой воронки)

_POP = np.array([bin(i).count("1") for i in range(256)], dtype=np.int32)

# пороги воронки — как в mrl_slices.MrlIndex.search (боевые defaults)
T1, T2, KEEP1, KEEP2, K = 10, 30, 128, 32, 5
F_MACRO_MESO = 32   # бит маски на переходе шапка → мезо (Ж сосед ≥ 0.75)
F_MESO_BASE = 16    # бит маски на переходе мезо → база
NOISE_BITS = 6      # шум запроса относительно истинного листа
BEAM = 3            # ширина луча (топ-3 ветки)


# ── генерация корпуса ────────────────────────────────────────────────────
def _bit_masks(rng: np.random.Generator, m: int, f: int) -> np.ndarray:
    """m масок по 64 байта ровно с f установленными битами (по f итераций)."""
    masks = np.zeros((m, 64), dtype=np.uint8)
    rows = np.arange(m)
    for _ in range(f):
        pos = rng.integers(0, 512, size=m)
        masks[rows, pos >> 3] |= np.left_shift(1, pos & 7).astype(np.uint8)
    return masks


def build_corpus(n_base: int, seed: int = 7):
    """Иерархический корпус: шапка (n/100) → мезо (n/10) → база (n)."""
    assert n_base % 100 == 0, "N кратно 100 (100 мезо-групп по 10 базовых)"
    rng = np.random.default_rng(seed)
    n_mid, n_top = n_base // 10, n_base // 100
    top = rng.integers(0, 256, size=(n_top, 64), dtype=np.uint8)
    mid = np.bitwise_xor(top[np.arange(n_mid) // 10],
                         _bit_masks(rng, n_mid, F_MACRO_MESO))
    base = np.bitwise_xor(mid[np.arange(n_base) // 10],
                          _bit_masks(rng, n_base, F_MESO_BASE))
    planted = int(rng.integers(0, n_base))
    q = np.bitwise_xor(base[planted],
                       _bit_masks(rng, 1, NOISE_BITS)[0])
    return top, mid, base, planted, q


def sibling_jac_min(a: np.ndarray, group: int, samples: int = 400,
                    seed: int = 3) -> float:
    """Минимальный Ж среди соседей по группе — проверка правила «ночи»."""
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(a), size=samples)
    worst = 1.0
    for i in idx:
        g0 = (i // group) * group
        j = (i - g0 + 1) % group          # сосед внутри группы
        pa, pb = a[i], a[g0 + j]
        inter = _POP[np.bitwise_and(pa, pb)].sum()
        union = _POP[pa].sum() + _POP[pb].sum() - inter
        worst = min(worst, float(inter) / float(union))
    return worst


# ── путь 1: плоский скан ─────────────────────────────────────────────────
def flat_top1(base: np.ndarray, q: np.ndarray, chunk: int = 1 << 17):
    pc_q = int(_POP[q].sum())
    best_j, best_i = -1.0, -1
    for s in range(0, base.shape[0], chunk):
        c = base[s:s + chunk]
        inter = _POP[np.bitwise_and(c, q[None, :])].sum(axis=1)
        union = _POP[c].sum(axis=1) + pc_q - inter
        j = inter / np.maximum(union, 1)
        i = int(np.argmax(j))
        if j[i] > best_j:
            best_j, best_i = float(j[i]), s + i
    return best_i, best_j, base.shape[0]


# ── путь 2: воронка срезов (боевые пороги mrl_slices) ───────────────────
def mrl_top1(base: np.ndarray, q: np.ndarray):
    d1 = hamming_packed(base[:, :8], q[None, :8])
    cand = np.flatnonzero(d1 <= T1)
    if cand.size < K:
        cand = np.unique(np.concatenate([cand, np.argsort(d1)[:KEEP1]]))
    elif cand.size > KEEP1:
        cand = np.argsort(d1)[:KEEP1]
    d2 = hamming_packed(base[cand, :32], q[None, :32])
    keep = np.flatnonzero(d2 <= T2)
    if keep.size < K:
        keep = np.unique(np.concatenate([keep, np.argsort(d2)[:KEEP2]]))
    elif keep.size > KEEP2:
        keep = np.argsort(d2)[:KEEP2]
    cand2 = cand[keep]
    sub = base[cand2]
    inter = _POP[np.bitwise_and(sub, q[None, :])].sum(axis=1)
    union = _POP[sub].sum(axis=1) + int(_POP[q].sum()) - inter
    j = inter / np.maximum(union, 1)
    i = int(np.argmax(j))
    return int(cand2[i]), float(j[i]), \
        f"{base.shape[0]}→{cand.size}→{cand2.size}→1"


# ── путь 3: фрактальный спуск beam-3 ────────────────────────────────────
def fractal_top1(top: np.ndarray, mid: np.ndarray, base: np.ndarray,
                 q: np.ndarray):
    # уровень 1: скан «шапки» срезом 64 бита (помещается в L3)
    d_top = hamming_packed(top[:, :8], q[None, :8])
    beam = np.argsort(d_top)[:BEAM]
    comparisons = int(top.shape[0])
    # уровень 2: дети трёх макро-узлов (3 × 10 мезо), срез 256 бит
    mid_ids = np.concatenate([np.arange(m * 10, m * 10 + 10) for m in beam])
    d_mid = hamming_packed(mid[mid_ids, :32], q[None, :32])
    beam_mid = mid_ids[np.argsort(d_mid)[:BEAM]]
    comparisons += int(mid_ids.size)
    # уровень 3: дети трёх мезо (3 × 10 базовых), точный Жаккард
    base_ids = np.concatenate([np.arange(m * 10, m * 10 + 10)
                               for m in beam_mid])
    sub = base[base_ids]
    inter = _POP[np.bitwise_and(sub, q[None, :])].sum(axis=1)
    union = _POP[sub].sum(axis=1) + int(_POP[q].sum()) - inter
    j = inter / np.maximum(union, 1)
    i = int(np.argmax(j))
    comparisons += int(base_ids.size)
    return int(base_ids[i]), float(j[i]), comparisons


# ── прогон ───────────────────────────────────────────────────────────────
def best_of_5(fn, *args):
    times, out = [], None
    for _ in range(5):
        t0 = time.perf_counter()
        out = fn(*args)
        times.append(time.perf_counter() - t0)
    return out, min(times)


def run_size(n_base: int) -> dict:
    t0 = time.perf_counter()
    top, mid, base, planted, q = build_corpus(n_base)
    build_ms = (time.perf_counter() - t0) * 1000

    (fi, fj, fn), t_flat = best_of_5(flat_top1, base, q)
    (mi, mj, mf), t_mrl = best_of_5(mrl_top1, base, q)
    (xi, xj, xc), t_frac = best_of_5(fractal_top1, top, mid, base, q)

    row = {
        "n": n_base,
        "build_ms": round(build_ms, 1),
        "flat": {"ms": round(t_flat * 1000, 2),
                 "par": fi == fi, "j": round(fj, 4),
                 "ram_mb": round(base.nbytes / 1e6, 1)},
        "mrl": {"ms": round(t_mrl * 1000, 2),
                "par": mj >= fj - 1e-9, "j": round(mj, 4),
                "funnel": mf,
                "ram_mb": round(base.nbytes * 72 / 64 / 1e6, 1)},
        "fractal3": {"ms": round(t_frac * 1000, 3),
                     "par": xj >= fj - 1e-9, "j": round(xj, 4),
                     "cmp": xc,
                     "ram_mb": round((top[:, :8].nbytes + mid.nbytes
                                      + base.nbytes) / 1e6, 1)},
        "sib_mid": round(sibling_jac_min(mid, 10), 3),
        "sib_base": round(sibling_jac_min(base, 10), 3),
        "planted_found": {"flat": fi == planted, "mrl": mi == planted,
                          "fractal": xi == planted},
    }
    row["speedup_flat_over_frac"] = round(t_flat / max(t_frac, 1e-9), 1)
    return row


def main():
    sizes = [int(a) for a in sys.argv[1:]] or [100_000, 480_000, 1_000_000]
    print("Плоскость vs 3-уровневый фрактал (beam-3), "
          "best-of-5, наша машина")
    print(f"правило корпуса: маски {F_MACRO_MESO}/{F_MESO_BASE} бит, "
          f"шум запроса {NOISE_BITS} бит, beam={BEAM}\n")
    hdr = (f"{'N':>10} {'метод':>9} {'мс':>9} {'сравн.':>9} "
           f"{'parity':>8} {'Ж':>7} {'RAM МБ':>8} {'найден':>7}")
    print(hdr)
    print("-" * len(hdr))
    results = []
    for n in sizes:
        r = run_size(n)
        results.append(r)
        for name, key in (("flat", "flat"), ("mrl", "mrl"),
                          ("fractal3", "fractal3")):
            m = r[key]
            if key == "flat":
                cmps, par = f"{r['n']:,}", "эталон"
            elif key == "mrl":
                cmps, par = m["funnel"], ("OK" if m["par"] else "МИМО")
            else:
                cmps, par = f"{m['cmp']:,}", ("OK" if m["par"] else "МИМО")
            pf = "fractal" if key == "fractal3" else key
            found = "✓" if r["planted_found"][pf] else "—"
            print(f"{r['n']:>10,} {name:>9} {m['ms']:>9} {cmps:>9} "
                  f"{par:>8} {m['j']:>7} {m['ram_mb']:>8} {found:>7}"
                  .replace(",", " "))
        print(f"{r['n']:>10} {'Ж сосед':>9} мезо≥{r['sib_mid']} "
              f"база≥{r['sib_base']}  (правило ночи ≥0.75)  "
              f"ускорение flat/фрактал: ×{r['speedup_flat_over_frac']}")
        print()
    # сводка для документации
    for r in results:
        print(f"SUMMARY n={r['n']}: flat={r['flat']['ms']}ms "
              f"mrl={r['mrl']['ms']}ms fractal3={r['fractal3']['ms']}ms "
              f"cmp={r['fractal3']['cmp']} "
              f"parity flat/mrl/frac="
              f"{r['flat']['par']}/{r['mrl']['par']}/{r['fractal3']['par']} "
              f"speedup=×{r['speedup_flat_over_frac']}")


if __name__ == "__main__":
    main()
