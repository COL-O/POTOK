#!/usr/bin/env python3
"""
matryoshka4/organism/nano_model_store.py — «Холодный улей»:
хранилище битовых паспортов нано-моделей в CozoDB + bit-sampling LSH.

Контур из спецификации «4,8 млн микро-моделей для 10-летнего ноутбука»:

* таблица ``nano_models``: ключ — model_id; паспорт HDC (биты), «холодное тело»
  весов (300–500 Б), usage_count / confidence / last_used / frozen;
* индекс ``lsh_bands``: корзины LSH (16 полос × 16 бит = 256 сэмпл-позиций)
  хранятся КАК ТАБЛИЦА CozoDB с ключом (band, sig_hash, model_id) —
  точечные seek-выборки, память индекса в RAM = 0;
* кольцевой буфер: новые/изменённые записи копятся в RAM (``_pending``) и
  сбрасываются на диск ОДНОЙ пакетной транзакцией :put (защита SSD);
* ``top_k``:16 seek-выборок по корзинам → кандидаты → точный пересчёт
  Жаккара по битам → топ-k с фильтром confidence.

Почему bit-sampling, а не MinHash (важно для отчёта):

1. ``::lsh`` в CozoDB НЕ существует (проверено на pycozo 0.7.6 — ошибка
   парсера) — индекс реализован здесь, на numpy;
2. обычный MinHash на ПЛОТНЫХ битовых векторах (50% единиц) даёт хеши в
   крошечном диапазоне (минимум из ~256 сэмплов ≈ 0..10) — коллизии корзин
   и ложные кандидаты;
3. ``:put`` по ключу (band, hash) БЕЗ model_id перезаписывает чужие корзины
   (проверено: модель теряла все16 строк) — поэтому model_id входит в ключ;
4. bit-sampling (16 случайных позиций × 16 полос) для наших задач:
   поиск близнецов с Жаккард ≥ 0.75 (доля различий d ≤ 0.2) — вероятность
   совпадения полосы (1-d)^16, у случайной пары (d ≈ 0.5) — 1.5e-5:
   на 20 тыс. моделей ~5 ложных кандидатов вместо тысяч.

Все запросы используют биндинг параметров прямо в паттерне
(``*tab{key: $p}``) — это индексный seek (~0.06 мс); без двоеточий
планировщик CozoDB сканирует таблицу (замерено: 83 мс на 200 тыс. строк).
"""

from __future__ import annotations

import threading
import time
import uuid
from collections import deque
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pycozo

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
COZO_DATA_DIR = WORKSPACE_ROOT / "matryoshka4" / "data" / "cozo"
COZO_DATA_DIR.mkdir(parents=True, exist_ok=True)
HIVE_DB_PATH = str(COZO_DATA_DIR / "nano_models.db")

# Bit-sampling LSH:16 полос ×16 бит на полосу = 256 сэмпл-позиций из 512.
N_BANDS = 16
BITS_PER_BAND = 16
DEFAULT_RING_CAP = 2000      # авто-flush, чтобы RAM не росла
RECENT_WINDOW = 500          # окно «моделей дня» для «сна»


class NanoModelStore:
    """Однонитевое безопасное хранилище (pycozo не потокобезопасен)."""

    def __init__(self, db_path: str = HIVE_DB_PATH, ring_cap: int = DEFAULT_RING_CAP):
        self.db_path = db_path
        self.client = pycozo.Client("sqlite", db_path, dataframe=False)
        self._lock = threading.RLock()
        self._pending: Dict[str, Dict[str, Any]] = {}
        self._ring_cap = ring_cap
        self._last_flush = time.time()
        self._last_activity = time.time()
        self.recent: deque = deque(maxlen=RECENT_WINDOW)
        # фиксированные сэмпл-позиции (одинаковы у всех процессов)
        rng = np.random.default_rng(20261212)
        self._band_pos = rng.integers(
            0, 512, size=(N_BANDS, BITS_PER_BAND), dtype=np.int64
        )
        self._init_schema()

    # ── схема ────────────────────────────────────────────────────────────
    def _init_schema(self) -> None:
        with self._lock:
            try:
                self.client.run(
                    ":create nano_models {model_id: String => arch_type: String, "
                    "hdc_passport: Bytes, weights_blob: Bytes, usage_count: Int, "
                    "confidence: Float, last_used: Float, frozen: Bool}"
                )
            except Exception:
                pass
            try:
                # ключ включает model_id: иначе :put перезаписывает чужие корзины
                self.client.run(
                    ":create lsh_bands {band: Int, sig_hash: Int, "
                    "model_id: String => hit: Int}"
                )
            except Exception:
                pass
            # мета-счётчики: в этой сборке CozoDB нет :group/count,
            # поэтому статистика — O(1) через ключи, а не скан миллионов строк
            try:
                self.client.run(":create hive_meta {k: String => v: Int}")
            except Exception:
                pass
            self._ensure_counts()
            self._warm_recent()

    def _warm_recent(self) -> None:
        """Холодный старт: окно «моделей дня» восстанавливается из БД
        (топ-500 по last_used) — «сон» помнит и перезапуски."""
        if self.recent or self._meta_all().get("total", 0) == 0:
            return
        for q in (
            "?[model_id, last_used] := *nano_models{model_id, last_used} "
            ":sort -last_used :limit 500",
            "?[model_id, last_used] := *nano_models{model_id, last_used} "
            ":sort last_used :limit 500",
        ):
            try:
                res = self.client.run(q)
                for row in res["rows"]:
                    self.recent.append(row[0])
                if self.recent:
                    return
            except Exception:
                continue

    # ── LSH: битовый сэмплинг ────────────────────────────────────────────
    @staticmethod
    def _bits(passport: bytes) -> np.ndarray:
        return np.unpackbits(np.frombuffer(passport, dtype=np.uint8))

    def _band_hashes(self, passport: bytes) -> List[int]:
        """16-битное значение каждой полосы: биты паспорта на сэмпл-позициях."""
        bits = self._bits(passport)
        out = []
        for b in range(N_BANDS):
            sample = bits[self._band_pos[b]]
            h = int(np.packbits(sample).tobytes().hex(), 16)
            out.append(h)
        return out

    @staticmethod
    def jaccard(pa: bytes, pb: bytes) -> float:
        """Жаккард по множествам установленных бит (точный пересчёт)."""
        a = np.unpackbits(np.frombuffer(pa, dtype=np.uint8))
        b = np.unpackbits(np.frombuffer(pb, dtype=np.uint8))
        n = min(a.size, b.size)
        a, b = a[:n], b[:n]
        inter = np.logical_and(a, b).sum()
        union = np.logical_or(a, b).sum()
        return float(inter) / float(union) if union else 0.0

    # ── мета-счётчики (O(1) статистика) ─────────────────────────────────
    def _meta_all(self) -> Dict[str, int]:
        res = self.client.run("?[k, v] := *hive_meta{k, v}")
        return {r[0]: int(r[1]) for r in res["rows"]}

    def bump_counts(self, delta: Dict[str, int]) -> None:
        """Точечная коррекция счётчиков (flush / prune / merge)."""
        with self._lock:
            cur = self._meta_all()
            for k, d in delta.items():
                if not k.startswith(("total", "arch:")):
                    k = "arch:" + k
                cur[k] = cur.get(k, 0) + int(d)
            rows = [[k, v] for k, v in cur.items() if v != 0]
            for k in list(cur):
                if cur[k] == 0 and k != "total":
                    self.client.run("?[k] <- $data :rm hive_meta {k}", {"data": [[k]]})
            if rows:
                self.client.run(
                    "?[k, v] <- $data :put hive_meta {k, v}", {"data": rows}
                )

    def _ensure_counts(self) -> None:
        """Холодный старт: если меты нет, но таблица не пуста — один раз лениво."""
        cur = self._meta_all()
        if "total" in cur:
            return
        res = self.client.run(
            "?[model_id, arch_type] := *nano_models{model_id, arch_type}"
        )
        delta: Dict[str, int] = {}
        for _, arch in res["rows"]:
            delta[arch] = delta.get(arch, 0) + 1
        delta["total"] = len(res["rows"])
        if delta:
            self.bump_counts(delta)

    # ── запись (через кольцевой буфер) ───────────────────────────────────
    def register(
        self,
        arch_type: str,
        passport: bytes,
        weights: bytes,
        confidence: float = 0.5,
        frozen: bool = False,
        model_id: Optional[str] = None,
    ) -> str:
        """Поставить модель в кольцевой буфер RAM (диск не трогаем)."""
        if len(passport) == 0:
            raise ValueError("пустой паспорт")
        mid = model_id or f"MM-{uuid.uuid4().hex[:12]}"
        row = {
            "model_id": mid,
            "arch_type": arch_type,
            "hdc_passport": bytes(passport),
            "weights_blob": bytes(weights),
            "usage_count": 0,
            "confidence": float(confidence),
            "last_used": time.time(),
            "frozen": bool(frozen),
            "in_db": False,  # не считается в мета-счётчиках до flush
        }
        with self._lock:
            self._pending[mid] = row
            self.recent.append(mid)
            self._last_activity = time.time()
            if len(self._pending) >= self._ring_cap:
                self.flush()  # защита RAM; защита SSD — пакетная запись
        return mid

    def touch(self, model_id: str) -> None:
        """Отметить вызов модели (usage_count + last_used) — буферно."""
        with self._lock:
            self._last_activity = time.time()
            rec = self._pending.get(model_id)
            if rec is None:
                rec = self._get_db_record(model_id)
                if rec is None:
                    return
            rec["usage_count"] = int(rec["usage_count"]) + 1
            rec["last_used"] = time.time()
            self._pending[model_id] = rec
            self.recent.append(model_id)

    def freeze(self, model_id: str, frozen: bool = True) -> bool:
        """Защита ключевого знания: «сон» никогда его не удалит."""
        with self._lock:
            rec = self._pending.get(model_id) or self._get_db_record(model_id)
            if rec is None:
                return False
            rec["frozen"] = bool(frozen)
            self._pending[model_id] = rec
            return True

    def delete(self, model_ids: List[str]) -> int:
        """Пакетное удаление записей и их корзин LSH (одна транзакция на блок).
        Возвращает число фактически удалённых моделей."""
        if not model_ids:
            return 0
        with self._lock:
            band_rows: List[List[Any]] = []
            arch_delta: Dict[str, int] = {}
            removed = 0
            for m in model_ids:
                rec = self._pending.pop(m, None) or self._get_db_record(m)
                if rec is None:
                    continue
                removed += 1
                if rec.get("in_db"):  # счётчик минусуем только если строка была в БД
                    arch_delta[rec["arch_type"]] = arch_delta.get(rec["arch_type"], 0) - 1
                for b, h in enumerate(self._band_hashes(rec["hdc_passport"])):
                    band_rows.append([b, h, m, 1])
            for i in range(0, len(band_rows), 512):
                self.client.run(
                    "?[band, sig_hash, model_id, hit] <- $data :rm lsh_bands "
                    "{band, sig_hash, model_id, hit}",
                    {"data": band_rows[i:i + 512]},
                )
            for i in range(0, len(model_ids), 64):
                chunk = model_ids[i:i + 64]
                self.client.run(
                    "?[model_id] <- $data :rm nano_models {model_id}",
                    {"data": [[m] for m in chunk]},
                )
            if arch_delta:
                arch_delta["total"] = sum(v for k, v in arch_delta.items()
                                          if k != "total")
                self.bump_counts(arch_delta)
            return removed

    def flush(self) -> int:
        """Одна пакетная транзакция :put — весь буфер разом (бережём SSD)."""
        with self._lock:
            if not self._pending:
                self._last_flush = time.time()
                return 0
            rows = [
                [
                    r["model_id"], r["arch_type"], r["hdc_passport"],
                    r["weights_blob"], int(r["usage_count"]),
                    float(r["confidence"]), float(r["last_used"]), bool(r["frozen"]),
                ]
                for r in self._pending.values()
            ]  # in_db — служебный флаг, в БД не пишется
            self.client.run(
                "?[model_id, arch_type, hdc_passport, weights_blob, usage_count, "
                "confidence, last_used, frozen] <- $data :put nano_models "
                "{model_id, arch_type, hdc_passport, weights_blob, usage_count, "
                "confidence, last_used, frozen}",
                {"data": rows},
            )
            # корзины LSH — тоже одним куском; ключ с model_id (без перезаписей!)
            band_rows: List[List[Any]] = []
            for r in self._pending.values():
                for b, h in enumerate(self._band_hashes(r["hdc_passport"])):
                    band_rows.append([b, h, r["model_id"], 1])
            self.client.run(
                "?[band, sig_hash, model_id, hit] <- $data :put lsh_bands "
                "{band, sig_hash, model_id, hit}",
                {"data": band_rows},
            )
            n = len(self._pending)
            delta: Dict[str, int] = {}
            for r in self._pending.values():
                if not r.get("in_db"):  # только реально новые строки
                    delta[r["arch_type"]] = delta.get(r["arch_type"], 0) + 1
                    delta["total"] = delta.get("total", 0) + 1
            self._pending.clear()
            self.bump_counts(delta)
            self._last_flush = time.time()
            return n

    # ── чтение ───────────────────────────────────────────────────────────
    def _get_db_record(self, model_id: str) -> Optional[Dict[str, Any]]:
        recs = self._get_db_records([model_id])
        return recs.get(model_id)

    _REC_COLS = ("arch_type, hdc_passport, weights_blob, usage_count, "
                 "confidence, last_used, frozen")

    def _get_db_records(self, ids: List[str]) -> Dict[str, Dict[str, Any]]:
        """Выборка записей по ключам.

        Важно (замерено на pycozo 0.7.6): key-колонка НЕ ДОЛЖНА стоять в head
        при биндинге параметра в паттерне — иначе либо «unbound», либо скан
        всей таблицы. Поэтому: head только из value-колонок (seek ~0.12 мс),
        а model_id приклеиваем сами. Если seek внезапно вернёт не одну строку —
        fallback на явный скан с фильтром (редко и медленно, но честно).
        """
        if not ids:
            return {}
        out: Dict[str, Dict[str, Any]] = {}
        seek_q = (
            f"?[{self._REC_COLS}] := *nano_models{{model_id: $m0, "
            "arch_type, hdc_passport, weights_blob, usage_count, confidence, "
            "last_used, frozen}"
        )
        scan_q = (
            f"?[model_id, {self._REC_COLS}] := *nano_models{{model_id, "
            "arch_type, hdc_passport, weights_blob, usage_count, confidence, "
            "last_used, frozen}, model_id == $m0"
        )
        for mid in ids[:64]:  # кандидатов всегда мало
            res = self.client.run(seek_q, {"m0": mid})
            rows = res["rows"]
            if len(rows) != 1:
                res = self.client.run(scan_q, {"m0": mid})
                rows = [r for r in res["rows"] if r[0] == mid]
                if len(rows) != 1:
                    continue
                a, p, w, u, c, l, f = rows[0][1:]
            else:
                a, p, w, u, c, l, f = rows[0]
            out[mid] = {
                "model_id": mid, "arch_type": a, "hdc_passport": p,
                "weights_blob": w, "usage_count": u, "confidence": c,
                "last_used": l, "frozen": f, "in_db": True,
            }
        return out

    def get(self, model_id: str) -> Optional[Dict[str, Any]]:
        """Чтение без отметки активности (иначе «сон» сам себя будит)."""
        with self._lock:
            return self._pending.get(model_id) or self._get_db_record(model_id)

    def _lsh_candidates(self, passport: bytes) -> set:
        """Все16 корзин ОДНИМ запросом: union-правила + seek-биндинг."""
        hashes = self._band_hashes(passport)
        params: Dict[str, Any] = {}
        rules = []
        for b, h in enumerate(hashes):
            params[f"b{b}"] = b
            params[f"h{b}"] = h
            rules.append(
                f"?[model_id] := *lsh_bands{{band: $b{b}, sig_hash: $h{b}, "
                'model_id, hit}'
            )
        res = self.client.run("\n".join(rules), params)
        return {r[0] for r in res["rows"]}

    def top_k(
        self, query_passport: bytes, k: int = 5, min_jaccard: float = 0.75,
        min_confidence: float = 0.5,
    ) -> List[Dict[str, Any]]:
        """Воронка: 16 seek-выборок LSH → точный Жаккард → топ-k."""
        with self._lock:
            self._last_activity = time.time()
            cands = self._lsh_candidates(query_passport)
            pool: Dict[str, Dict[str, Any]] = {}
            db_ids = []
            for mid in cands:
                if mid in self._pending:
                    pool[mid] = self._pending[mid]
                else:
                    db_ids.append(mid)
            pool.update(self._get_db_records(db_ids))
            # непрошедшие LSH модели из RAM-буфера (мал — перебор дешёвый)
            for mid, rec in self._pending.items():
                pool.setdefault(mid, rec)
        scored = []
        for mid, rec in pool.items():
            if float(rec["confidence"]) < min_confidence:
                continue
            jac = self.jaccard(query_passport, rec["hdc_passport"])
            if jac >= min_jaccard:
                scored.append((jac, mid, rec))
        scored.sort(key=lambda t: (-t[0], -float(t[2]["confidence"])))
        out = []
        for jac, mid, rec in scored[:k]:
            out.append({
                "model_id": mid, "arch_type": rec["arch_type"],
                "jaccard": round(jac, 4), "confidence": rec["confidence"],
                "usage_count": rec["usage_count"], "last_used": rec["last_used"],
                "frozen": rec["frozen"], "weights": rec["weights_blob"],
            })
        return out

    def count(self) -> int:
        with self._lock:
            meta = self._meta_all()
            return int(meta.get("total", 0)) + len(self._pending)

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            meta = self._meta_all()
            by_arch = {k[5:]: v for k, v in meta.items() if k.startswith("arch:")}
            return {
                "db_path": self.db_path,
                "models_in_db": int(meta.get("total", 0)),
                "buffered_pending": len(self._pending),
                "by_arch": by_arch,
                "recent_window": len(self.recent),
                "ring_cap": self._ring_cap,
                "seconds_since_flush": round(time.time() - self._last_flush, 1),
                "seconds_since_activity": round(time.time() - self._last_activity, 1),
                "lsh": {"bands": N_BANDS, "bits_per_band": BITS_PER_BAND,
                        "sampled_positions": int(N_BANDS * BITS_PER_BAND)},
            }


_store: Optional[NanoModelStore] = None
_store_lock = threading.Lock()


def get_store() -> NanoModelStore:
    global _store
    with _store_lock:
        if _store is None:
            _store = NanoModelStore()
        return _store


# ── HTTP-контур ─────────────────────────────────────────────────────────
from flask import Blueprint, request  # noqa: E402

store_bp = Blueprint("nano_store", __name__)


@store_bp.route("/api/nano/store/stats", methods=["GET"])
def store_stats():
    from flask import jsonify

    return jsonify(get_store().stats())


@store_bp.route("/api/nano/store/freeze", methods=["POST"])
def store_freeze():
    from flask import jsonify

    data = request.get_json(silent=True) or {}
    mid = data.get("model_id", "")
    ok = get_store().freeze(mid, bool(data.get("frozen", True)))
    return jsonify({"model_id": mid, "frozen_ok": ok})


if __name__ == "__main__":
    # микро-бенчмарк воронки на синтетике (для отчёта, не для прода)
    import argparse
    import tempfile as _tf

    ap = argparse.ArgumentParser()
    ap.add_argument("-n", type=int, default=20000)
    args = ap.parse_args()
    st = NanoModelStore(db_path=_tf.mktemp(suffix=".db"))
    rng = np.random.default_rng(7)
    target = None
    for i in range(args.n):
        pass_bytes = rng.integers(0, 256, size=64, dtype=np.uint8).tobytes()
        st.register("LUT_KAN", pass_bytes, b"w" * 400, confidence=0.6)
        if i == args.n // 2:
            target = pass_bytes
    st.flush()
    q = np.frombuffer(target, dtype=np.uint8).copy()
    q[:8] ^= 0b00000101  # ~7% бит инвертировано
    st.top_k(q.tobytes(), k=5)  # прогрев плана
    best = min(
        (lambda t0: (st.top_k(q.tobytes(), k=5), time.perf_counter() - t0)[1])(
            time.perf_counter()
        )
        for _ in range(10)
    )
    hits = st.top_k(q.tobytes(), k=5)
    print(f"n={args.n}: top_k {best * 1000:.1f} мс (лучший из10), "
          f"найдено {len(hits)}, лучший Жаккард "
          f"{hits[0]['jaccard'] if hits else '-'}")
