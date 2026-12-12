#!/usr/bin/env python3
"""
matryoshka4/organism/mrl_slices.py — «Матрёшка»: прогрессивная воронка
поиска по битовым срезам паспорта (MRL / bit-slicing) поверх «холодного улья».

Концепт предлагал слои 64/512/4096 бит при паспорте 4096 бит. Наша реальность:
паспорт = 512 бит (64 Б, формат ``nano_model_store``), поэтому срезы
пропорционально ужаты: **64 / 256 / 512 бит** — те же три ступени
(грубая → тематическая → точная), наша математика, наши замеры.

Три слоя воронки (слой дешевле — режет больше):

1. **Срез 64 бит** (8 Б = «один регистр»): попарный XOR + POPCOUNT по
   numpy-матрице префиксов ВСЕЙ базы (горячий индекс в RAM: n×8 Б).
   Порог ``t1`` + страховка «топ-``keep1`` по расстоянию», чтобы не
   потерять пограничные Ж≈0.75 кандидатов.
2. **Срез 256 бит** (32 Б): то же для выживших, порог ``t2`` + «топ-``keep2``».
3. **Полные 512 бит**: точный Жаккард (``store.jaccard``) + фильтр
   confidence → топ-k.

Отчёт слоёв (``n_total → n_l1 → n_l2 → n_final`` и тайминги каждого слоя)
— это и есть доказательство работы воронки, а не обещание «отсекаем 99%».

Интеграция: индекс строится поверх ``NanoModelStore`` (scan паспортов одной
выборкой + RAM-буфер), автоматически перестраивается при смене числа моделей.
Это и есть «горячий индекс» из концепта: n×72 Б RAM (префикс+тело) —
20 тыс. ≈ 1,4 МБ, 480 тыс. ≈ 35 МБ (замеры честные, без «0,05 мс на 480 тыс.» —
меряем на своих числах).

Соседи: ``nano_model_store`` (источник паспортов, LSH-путь — второй поиск
для сверки), ``chamomile.py`` (паспорт ядра — тот же формат 512 бит,
индексируется этим же модулем на следующем шаге).
"""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

_M4_DIR = str(Path(__file__).resolve().parent.parent)
if _M4_DIR not in sys.path:
    sys.path.insert(0, _M4_DIR)

from organism.nano_model_store import NanoModelStore  # noqa: E402

PASSPORT_BYTES = 64               # 512 бит — формат «холодного улья»
SLICE_BITS = (64, 256, 512)       # срезы: грубый / тематический / точный

# POPCOUNT-таблица: 256 значений байта → число единиц
_POP = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)


def hamming_packed(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Попарное расстояние Хэмминга двух матриц упакованных байтов (n, L)."""
    return _POP[np.bitwise_xor(a, b)].sum(axis=1).astype(np.int32)


class MrlIndex:
    """Горячий индекс срезов поверх NanoModelStore."""

    def __init__(self):
        self._store_obj: Optional[NanoModelStore] = None
        self.n = 0
        self._ids: List[str] = []
        self._packed: np.ndarray = np.zeros((0, PASSPORT_BYTES), dtype=np.uint8)
        self._conf: np.ndarray = np.zeros(0, dtype=np.float64)
        self._built_count = -1

    # ── построение / синхронизация ──────────────────────────────────────
    def bind(self, store: NanoModelStore) -> "MrlIndex":
        self._store_obj = store
        return self

    def _source(self) -> NanoModelStore:
        if self._store_obj is not None:
            return self._store_obj
        from organism.nano_model_store import get_store
        self._store_obj = get_store()
        return self._store_obj

    def rebuild(self) -> int:
        """Одна выборка всех паспортов (scan) + RAM-буфер → матрица."""
        store = self._source()
        with store._lock:
            res = store.client.run(
                "?[model_id, hdc_passport, confidence] := "
                "*nano_models{model_id, hdc_passport, confidence}"
            )
            ids = [r[0] for r in res["rows"]]
            passports = [r[1] for r in res["rows"]]
            confs = [float(r[2]) for r in res["rows"]]
            for mid, rec in store._pending.items():
                ids.append(mid)
                passports.append(rec["hdc_passport"])
                confs.append(float(rec["confidence"]))
        if passports:
            packed = np.frombuffer(b"".join(passports), dtype=np.uint8)
            packed = packed.reshape(len(passports), PASSPORT_BYTES).copy()
        else:
            packed = np.zeros((0, PASSPORT_BYTES), dtype=np.uint8)
        self._ids = ids
        self._packed = packed
        self._conf = np.array(confs, dtype=np.float64)
        self.n = len(ids)
        self._built_count = store.count()
        return self.n

    def sync(self) -> None:
        """Автоперестройка, если база изменилась (суммарно O(1) проверка)."""
        if self._source().count() != self._built_count:
            self.rebuild()

    # ── воронка ─────────────────────────────────────────────────────────
    def search(
        self,
        query_passport: bytes,
        k: int = 5,
        t1: int = 10,          # порог среза64 (бита)
        t2: int = 30,          # порог среза256 (бита)
        keep1: int = 128,      # страховка: топ-N по слою1
        keep2: int = 32,       # страховка: топ-N по слою2
        min_jaccard: float = 0.75,
        min_confidence: float = 0.5,
    ) -> Dict[str, Any]:
        """Воронка трёх срезов. Возвращает {hits, report} — счётчики и
        тайминги каждого слоя (доказательство отсева, не обещание)."""
        q = np.frombuffer(query_passport, dtype=np.uint8)
        if q.size != PASSPORT_BYTES:
            raise ValueError(f"паспорт {PASSPORT_BYTES} Б, получено {q.size}")
        self.sync()
        t_all = time.perf_counter()
        report: Dict[str, Any] = {"n_total": self.n, "slice_bits": SLICE_BITS}
        if self.n == 0:
            return {"hits": [], "report": {**report, "n_l1": 0, "n_l2": 0,
                                           "n_final": 0, "ms": 0.0}}

        # слой 1: 64 бита — XOR+POPCOUNT по всей базе (broadcasting по строкам)
        t0 = time.perf_counter()
        d1 = hamming_packed(self._packed[:, :8], q[None, :8])
        cand = np.flatnonzero(d1 <= t1)
        if cand.size < k:
            extra = np.argsort(d1)[:keep1]
            cand = np.unique(np.concatenate([cand, extra]))
        elif cand.size > keep1:
            cand = np.argsort(d1)[:keep1]
        report["n_l1"] = int(cand.size)
        report["ms_l1"] = round((time.perf_counter() - t0) * 1000, 3)

        # слой 2: 256 бит — только по кандидатам
        t0 = time.perf_counter()
        sub = self._packed[cand, :32]
        d2 = hamming_packed(sub, q[None, :32])
        keep = np.flatnonzero(d2 <= t2)
        if keep.size < k:
            extra = np.argsort(d2)[:keep2]
            keep = np.unique(np.concatenate([keep, extra]))
        elif keep.size > keep2:
            keep = np.argsort(d2)[:keep2]
        cand2 = cand[keep]
        report["n_l2"] = int(cand2.size)
        report["ms_l2"] = round((time.perf_counter() - t0) * 1000, 3)

        # слой 3: полные 512 бит — точный Жаккард + confidence
        t0 = time.perf_counter()
        from organism.nano_model_store import NanoModelStore as _S
        scored: List[tuple] = []
        for i in cand2:
            mid = self._ids[i]
            if self._conf[i] < min_confidence:
                continue
            jac = _S.jaccard(query_passport, self._packed[i].tobytes())
            if jac >= min_jaccard:
                scored.append((jac, mid, int(self._conf[i] * 100) / 100))
        scored.sort(key=lambda t: -t[0])
        report["n_final"] = len(scored)
        report["ms_l3"] = round((time.perf_counter() - t0) * 1000, 3)

        hits = [{"model_id": mid, "jaccard": round(jac, 4), "confidence": c}
                for jac, mid, c in scored[:k]]
        report["ms"] = round((time.perf_counter() - t_all) * 1000, 3)
        report["funnel"] = f"{self.n} → {report['n_l1']} → " \
                           f"{report['n_l2']} → {report['n_final']}"
        return {"hits": hits, "report": report}


_index: Optional[MrlIndex] = None


def get_index() -> MrlIndex:
    global _index
    if _index is None:
        _index = MrlIndex()
    return _index


# ── HTTP: живой бенчмарк воронки на временной базе ─────────────────────
from flask import Blueprint, jsonify, request  # noqa: E402

mrl_bp = Blueprint("nano_mrl", __name__)


@mrl_bp.route("/api/nano/mrl/benchmark", methods=["GET"])
def mrl_benchmark():
    """Синтетическая база во временном файле: воронка срезов vs LSH-путь.
    Нашу реальную базу не трогает."""
    n = min(int(request.args.get("n", 3000)), 30000)
    st = NanoModelStore(db_path=tempfile.mktemp(suffix=".db"), ring_cap=5000)
    rng = np.random.default_rng(7)
    target = None
    for i in range(n):
        pas = rng.integers(0, 256, size=64, dtype=np.uint8).tobytes()
        st.register("LUT_KAN", pas, b"w" * 400, confidence=0.6)
        if i == n // 2:
            target = pas
    st.flush()
    q = bytearray(target)
    q[0] ^= 0b00000111          # ~3 бита из 512 → Ж ≈ 0.99
    qb = bytes(q)

    idx = MrlIndex().bind(st)
    idx.rebuild()
    idx.search(qb)              # прогрев
    best_mrl = min(
        (lambda t0: (idx.search(qb), time.perf_counter() - t0)[1])(time.perf_counter())
        for _ in range(5)
    )
    res_mrl = idx.search(qb)
    st.top_k(qb)                # прогрев плана LSH
    best_lsh = min(
        (lambda t0: (st.top_k(qb), time.perf_counter() - t0)[1])(time.perf_counter())
        for _ in range(5)
    )
    res_lsh = st.top_k(qb)
    hit_ids_mrl = [h["model_id"] for h in res_mrl["hits"]]
    hit_ids_lsh = [h["model_id"] for h in res_lsh]  # top_k возвращает список
    return jsonify({
        "n": n,
        "mrl": {**res_mrl["report"], "ms_best_of_5": round(best_mrl * 1000, 2)},
        "lsh": {"ms_best_of_5": round(best_lsh * 1000, 2),
                "found": len(res_lsh)},
        "parity_top1": bool(hit_ids_mrl and hit_ids_lsh and
                            hit_ids_mrl[0] == hit_ids_lsh[0]),
        "mrl_top1": hit_ids_mrl[:1],
        "lsh_top1": hit_ids_lsh[:1],
    })


if __name__ == "__main__":
    st = NanoModelStore(db_path=tempfile.mktemp(suffix=".db"), ring_cap=5000)
    rng = np.random.default_rng(7)
    target = None
    for i in range(5000):
        pas = rng.integers(0, 256, size=64, dtype=np.uint8).tobytes()
        st.register("LUT_KAN", pas, b"w" * 400, confidence=0.6)
        if i == 2500:
            target = pas
    st.flush()
    q = bytearray(target)
    q[0] ^= 0b00000111
    idx = MrlIndex().bind(st)
    idx.rebuild()
    out = idx.search(bytes(q))
    print("воронка:", out["report"]["funnel"], "| мс:", out["report"]["ms"])
    print("найден:", out["hits"][0] if out["hits"] else "-")
    print("индекс в RAM:", round(idx._packed.nbytes / 1024, 1), "КБ +",
          round(idx.n * 8 / 1024, 1), "КБ префиксы")
