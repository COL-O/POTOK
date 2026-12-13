#!/usr/bin/env python3
"""matryoshka4/organism/popcount_c.py — очередь: POPCOUNT-C.

Упакованный XOR+POPCOUNT по 64 битам (концепт-очередь; «для реальных
объёмов нужен упакованный POPCOUNT-C» — ПРОГРАММА, текст20/24):

  * **C-ядро** — один проход ``pc_hamming``: XOR запроса с каждой строкой
    базы по 64-битным словам + SWAR-popcount (с компиляцией ``gcc -O2
    -march=native`` в .so, лениво, кэш в tmp; без gcc — тихий фолбэк);
  * **numpy-фолбэк** — ``np.bitwise_count(np.bitwise_xor(...)).sum(axis)``
    (hdc_binary, тот же принцип): работает всегда, это база честности;
  * **паритет** — C обязан выдавать БИТ-В-БИТ те же расстояния, что и
    numpy (проверяется в benchmark и в тестах).

Нано-правило: C — только ускоритель одного POPCOUNT из очереди; все
вычисления организма остаются на numpy/КБ, фолбэк — обязательный.

REST (blueprint `popcount_bp`, зарегистрирован в neural_mesh):
  POST /api/nano/popcount/benchmark {rows?, words?} → {impl, c_ms, np_ms,
      speedup, parity}
  GET  /api/nano/popcount/status
"""

from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np
from flask import Blueprint, jsonify, request

popcount_bp = Blueprint("popcount", __name__)

C_SRC = r"""
#include <stdint.h>
#include <stddef.h>

/* Упакованный XOR+POPCOUNT: расстояние Хэммина query против n_rows строк.
   Один проход по 64-битным словам, __builtin_popcountll (при -march=native
   — инструкция POPCNT), без аллокаций. */
void pc_hamming(const uint64_t *q, const uint64_t *db,
                size_t n_words, size_t n_rows, uint32_t *out) {
    for (size_t r = 0; r < n_rows; ++r) {
        uint32_t acc = 0;
        const uint64_t *row = db + r * n_words;
        for (size_t i = 0; i < n_words; ++i) {
            acc += (uint32_t)__builtin_popcountll(q[i] ^ row[i]);
        }
        out[r] = acc;
    }
}
"""

_SO: Optional[ctypes.CDLL] = None
_SO_TRIED = False


def _compile() -> Optional[ctypes.CDLL]:
    """Ленивая сборка .so (кэш по хешу исходника); None — нет gcc/ошибки."""
    global _SO, _SO_TRIED
    if _SO_TRIED:
        return _SO
    _SO_TRIED = True
    gcc = shutil.which("gcc")
    if gcc is None:
        return None
    cache = Path(tempfile.gettempdir()) / "potok_popcount"
    cache.mkdir(exist_ok=True)
    import hashlib
    tag = hashlib.sha256(C_SRC.encode()).hexdigest()[:16]
    so = cache / f"popcount_{tag}.so"
    src = cache / "popcount_c.c"
    if not so.exists():
        src.write_text(C_SRC, encoding="utf-8")
        for flags in (["-O2", "-march=native"], ["-O2"]):
            try:
                r = subprocess.run(
                    [gcc, *flags, "-shared", "-fPIC", str(src), "-o", str(so)],
                    capture_output=True, timeout=30)
                if r.returncode == 0:
                    break
            except (subprocess.TimeoutExpired, OSError):
                so.unlink(missing_ok=True)
        else:
            return None
    if not so.exists():
        return None
    try:
        lib = ctypes.CDLL(str(so))
        lib.pc_hamming.argtypes = [
            ctypes.POINTER(ctypes.c_uint64),
            ctypes.POINTER(ctypes.c_uint64),
            ctypes.c_size_t, ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_uint32)]
        lib.pc_hamming.restype = None
        _SO = lib
    except OSError:
        _SO = None
    return _SO


def impl() -> str:
    """Текущая реализация: "c" (собралось) или "numpy" (фолбэк)."""
    return "c" if _compile() is not None else "numpy"


def hamming_c(query: np.ndarray, db: np.ndarray) -> np.ndarray:
    """C-путь: query (w,) uint64, db (n,w) uint64 → (n,) uint32."""
    lib = _compile()
    if lib is None:
        raise RuntimeError("POPCOUNT-C не собран (нет gcc?) — см. numpy")
    q = np.ascontiguousarray(query, dtype=np.uint64)
    d = np.ascontiguousarray(db, dtype=np.uint64)
    out = np.empty(d.shape[0], dtype=np.uint32)
    lib.pc_hamming(
        q.ctypes.data_as(ctypes.POINTER(ctypes.c_uint64)),
        d.ctypes.data_as(ctypes.POINTER(ctypes.c_uint64)),
        ctypes.c_size_t(q.size), ctypes.c_size_t(d.shape[0]),
        out.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)))
    return out


def hamming_np(query: np.ndarray, db: np.ndarray) -> np.ndarray:
    """numpy-путь (hdc_binary): XOR + bitwise_count за один проход."""
    q = np.ascontiguousarray(query, dtype=np.uint64)
    d = np.ascontiguousarray(db, dtype=np.uint64)
    return np.bitwise_count(np.bitwise_xor(d, q)).sum(axis=1).astype(np.uint32)


def hamming(query: np.ndarray, db: np.ndarray,
            use: Optional[str] = None) -> np.ndarray:
    """Расстояния Хэммина: use="c"|"numpy"|"auto" (по умолчанию)."""
    path = use or "auto"
    if path == "auto":
        path = impl()
    if path == "c":
        return hamming_c(query, db)
    return hamming_np(query, db)


def parity(query: np.ndarray, db: np.ndarray) -> bool:
    """C и numpy обязаны совпадать бит-в-бит (или C нет)."""
    if impl() != "c":
        return True
    return bool(np.array_equal(hamming_c(query, db), hamming_np(query, db)))


# ── REST ────────────────────────────────────────────────────────────────
@popcount_bp.route("/api/nano/popcount/status", methods=["GET"])
def _status():
    return jsonify({
        "concept": ("POPCOUNT-C: упакованный XOR+POPCOUNT по64 битам "
                    "(gcc -O2, фолбэк numpy bitwise_count)"),
        "impl": impl(),
        "gcc": shutil.which("gcc") is not None,
        "source_bytes": len(C_SRC),
        "numpy": f"bitwise_count (numpy {np.__version__})",
    })


@popcount_bp.route("/api/nano/popcount/benchmark", methods=["POST"])
def _benchmark():
    d = request.get_json(force=True, silent=True) or {}
    rows = int(d.get("rows", 20000))
    words = int(d.get("words", 8))          # 8×64 = 512 бит (fold512)
    rng = np.random.default_rng(int(d.get("seed", 0)))
    db = rng.integers(0, 2**63, size=(rows, words),
                      dtype=np.uint64)
    q = db[rows // 2]

    t0 = time.perf_counter()
    ref = hamming_np(q, db)
    np_ms = round((time.perf_counter() - t0) * 1000, 3)

    c_ms: Optional[float] = None
    ok = True
    if impl() == "c":
        t0 = time.perf_counter()
        got = hamming_c(q, db)
        c_ms = round((time.perf_counter() - t0) * 1000, 3)
        ok = bool(np.array_equal(got, ref))
    return jsonify({
        "impl": impl(), "rows": rows, "words": words,
        "bits": words * 64,
        "np_ms": np_ms, "c_ms": c_ms,
        "speedup": (round(np_ms / c_ms, 2)
                    if c_ms and c_ms > 0 else None),
        "parity": ok,
        "d_min": int(ref.min()), "d_max": int(ref.max()),
    })
