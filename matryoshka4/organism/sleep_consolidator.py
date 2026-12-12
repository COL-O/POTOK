#!/usr/bin/env python3
"""
matryoshka4/organism/sleep_consolidator.py — «Ночной сон»:
консолидация памяти нано-моделей в простое (по образу гиппокампа).

Контур из спецификации «4,8 млн микро-моделей для 10-летнего ноутбука»,
шаги которой выполняются ОДНИМ циклом (``consolidate_cycle``):

1. **Кластеризация близнецов** — берётся окно «моделей дня» (``store.recent``,
   ≤500), для каждой модели ищутся кандидаты её же корзинами LSH
   (``store._lsh_candidates``) с Жаккард ≥ 0.85 — пары склеиваются
   в кластеры (union-find). O(окно), не O(n²) по всей базе.
2. **Слияние** (по типу архитектуры):
   * TSETLIN — битовые маски клауз через И (остаются сработавшие во всех);
   * MGU / LUT_KAN — пересечение термов + среднее коэффициентов
     (внешний критерий МГУА: лишние степени отсекаются);
   * HDC-паспорт — мажоритарное голосование (побитовая сумма > n/2);
   * остальные — веса победителя по confidence (документированное исключение).
   Метаданные: usage = сумма, confidence = максимум, frozen = «любой заморожил».
3. **Синаптическая обрезка** — удаление моделей с confidence < 0.4,
   не вызывавшихся ``max_age_days`` (30 дней) и НЕ помеченных ``frozen``
   (защита ключевых знаний — опция «никогда не удалять»).
4. **Пакетная запись** — все изменения одним flush (кольцевой буфер :put/:rm),
   бережём SSD старого ноутбука.

Запуск: ``POST /api/nano/sleep/run`` — вручную/по расписанию;
``GET /api/nano/sleep/status`` — пороги (простой ≥15 мин, loadavg <10%).
Сам цикл ограничивает себя по времени (``time_budget_s``) —1 ядро, не греет.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

# путь «organism.*» работает и из matryoshka4/, и из корня (как в benchmark_*)
_M4_DIR = str(Path(__file__).resolve().parent.parent)
if _M4_DIR not in sys.path:
    sys.path.insert(0, _M4_DIR)

from organism.nano_model_store import NanoModelStore, get_store  # noqa: E402


def _union_find_pairs(pairs: List[Tuple[str, str]]) -> Dict[str, List[str]]:
    """Слияние пар в кластеры (union-find, без рекурсии)."""
    parent: Dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in pairs:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    clusters: Dict[str, List[str]] = {}
    for node in list(parent):
        clusters.setdefault(find(node), []).append(node)
    return {k: sorted(v) for k, v in clusters.items() if len(v) >= 2}


class SleepConsolidator:
    def __init__(self, store: Optional[NanoModelStore] = None):
        self.store = store or get_store()

    # ── пороги «сна» ─────────────────────────────────────────────────────
    @staticmethod
    def should_sleep(idle_for_s: float, min_idle_s: float = 900,
                     max_load_frac: float = 0.10) -> Dict[str, Any]:
        """Простой ≥15 мин И загрузка CPU < 10% (loadavg/ядра)."""
        try:
            load1 = os.getloadavg()[0]
            cores = os.cpu_count() or 1
            load_frac = load1 / cores
        except OSError:
            load_frac = 0.0
        ok = idle_for_s >= min_idle_s and load_frac <= max_load_frac
        return {
            "should_sleep": bool(ok),
            "idle_for_s": round(idle_for_s, 1),
            "load_frac": round(load_frac, 4),
            "min_idle_s": min_idle_s,
            "max_load_frac": max_load_frac,
        }

    # ── шаг 1: близнецы через корзины LSH ───────────────────────────────
    def find_twins(self, min_jaccard: float = 0.85) -> List[Tuple[str, str]]:
        store = self.store
        window: List[str] = []
        seen = set()
        for mid in list(store.recent):
            if mid in seen:
                continue
            rec = store.get(mid)
            if rec is None:
                continue
            seen.add(mid)
            window.append(mid)
        pairs: List[Tuple[str, str]] = []
        for mid in window:
            rec = store.get(mid)
            if rec is None:
                continue
            for cand in store._lsh_candidates(rec["hdc_passport"]):
                if cand == mid or cand not in seen or cand <= mid:
                    continue  # пару считаем один раз (сортировка id)
                crec = store.get(cand)
                if crec is None or crec["arch_type"] != rec["arch_type"]:
                    continue  # слияем только одинаковые архитектуры
                if store.jaccard(rec["hdc_passport"], crec["hdc_passport"]) >= min_jaccard:
                    pairs.append((mid, cand))
        return pairs

    # ── шаг 2: слияние кластера ─────────────────────────────────────────
    @staticmethod
    def merge_weights(arch_type: str, recs: List[Dict[str, Any]]) -> bytes:
        """Слияние весов по типу архитектуры (см. докстринг модуля)."""
        if arch_type == "TSETLIN":
            masks = [np.frombuffer(r["weights_blob"], dtype=np.uint8) for r in recs]
            n = max(m.size for m in masks)
            stacked = np.ones(n, dtype=np.uint8)
            for m in masks:
                padded = np.zeros(n, dtype=np.uint8)
                padded[:m.size] = m
                stacked = np.bitwise_and(stacked, padded)
            return stacked.tobytes()
        if arch_type in ("MGU", "LUT_KAN"):
            term_sets: List[Dict[str, float]] = []
            for r in recs:
                try:
                    data = json.loads(r["weights_blob"].decode("utf-8"))
                    term_sets.append({t[1]: float(t[0]) for t in data["terms"]})
                except Exception:
                    return recs[0]["weights_blob"]  # не JSON — не сливаем
            common = set(term_sets[0])
            for ts in term_sets[1:]:
                common &= set(ts)
            merged = [
                [float(np.mean([ts[k] for ts in term_sets])), k]
                for k in sorted(common)
            ]
            return json.dumps({"terms": merged}, ensure_ascii=False).encode("utf-8")
        # прочие архитектуры: веса победителя (confidence), документированно
        best = max(recs, key=lambda r: float(r["confidence"]))
        return best["weights_blob"]

    @staticmethod
    def merge_passports(passports: List[bytes]) -> bytes:
        """Мажоритарное голосование: бит=1, если единиц строго больше половины."""
        n = len(passports)
        bits = [np.unpackbits(np.frombuffer(p, dtype=np.uint8)) for p in passports]
        stacked = np.stack(bits)
        majority = (stacked.sum(axis=0) * 2 > n).astype(np.uint8)
        return np.packbits(majority).tobytes()

    def merge_cluster(self, ids: List[str]) -> Optional[str]:
        """Слить кластер в одну модель (якорь — самая используемая).
        Возвращает id якоря или None, если слияние невозможно."""
        store = self.store
        recs = [store.get(m) for m in ids]
        recs = [r for r in recs if r is not None]
        if len(recs) < 2:
            return None
        archs = {r["arch_type"] for r in recs}
        if len(archs) != 1:
            return None
        arch = recs[0]["arch_type"]
        anchor = max(recs, key=lambda r: (int(r["usage_count"]),
                                          float(r["confidence"])))
        merged = {
            "model_id": anchor["model_id"],
            "arch_type": arch,
            "hdc_passport": self.merge_passports([r["hdc_passport"] for r in recs]),
            "weights_blob": self.merge_weights(arch, recs),
            "usage_count": sum(int(r["usage_count"]) for r in recs),
            "confidence": max(float(r["confidence"]) for r in recs),
            "last_used": max(float(r["last_used"]) for r in recs),
            "frozen": any(bool(r["frozen"]) for r in recs),
            "in_db": bool(anchor.get("in_db")),
        }
        others = [r["model_id"] for r in recs if r["model_id"] != anchor["model_id"]]
        if others:
            store.delete(others)
        store._pending[merged["model_id"]] = merged
        store.recent.append(merged["model_id"])
        return merged["model_id"]

    # ── шаг 3: обрезка ───────────────────────────────────────────────────
    def prune(self, min_confidence: float = 0.4,
              max_age_days: float = 30.0) -> List[str]:
        """Удалить забытые (conf<0.4, не вызывались30 дней), НЕ frozen."""
        store = self.store
        cutoff = time.time() - max_age_days * 86400
        res = store.client.run(
            "?[model_id] := *nano_models{model_id, confidence, last_used, frozen}, "
            "confidence < $c, last_used < $cut, frozen == false",
            {"c": min_confidence, "cut": cutoff},
        )
        victims = [r[0] for r in res["rows"]]
        if victims:
            store.delete(victims)
        return victims

    # ── полный цикл ─────────────────────────────────────────────────────
    def consolidate_cycle(
        self, min_jaccard: float = 0.85, prune: bool = True,
        min_confidence: float = 0.4, max_age_days: float = 30.0,
        time_budget_s: float = 5.0,
    ) -> Dict[str, Any]:
        """Один «сон»: близнецы → слияние → обрезка → пакетный flush.
        Ограничен по времени — старый ноутбук не греется."""
        t0 = time.perf_counter()
        stats: Dict[str, Any] = {"phase": "twins"}
        pairs = self.find_twins(min_jaccard=min_jaccard)
        clusters = _union_find_pairs(pairs)
        merged_ids: List[str] = []
        merged_models = 0
        for ids in clusters.values():
            if time.perf_counter() - t0 > time_budget_s:
                break
            mid = self.merge_cluster(ids)
            if mid:
                merged_ids.append(mid)
                merged_models += len(ids) - 1
        stats.update({
            "twin_pairs": len(pairs),
            "clusters": len(clusters),
            "merged_models": merged_models,
            "anchors": len(merged_ids),
        })
        stats["phase"] = "prune"
        if prune:
            victims = self.prune(min_confidence=min_confidence,
                                 max_age_days=max_age_days)
            stats["pruned"] = len(victims)
        else:
            stats["pruned"] = 0
        stats["phase"] = "flush"
        stats["flushed"] = self.store.flush()
        stats["ms"] = round((time.perf_counter() - t0) * 1000, 1)
        stats["phase"] = "done"
        stats["models_now"] = self.store.count()
        return stats


_consolidator: Optional[SleepConsolidator] = None


def get_consolidator() -> SleepConsolidator:
    global _consolidator
    if _consolidator is None:
        _consolidator = SleepConsolidator()
    return _consolidator


# ── HTTP-контур ─────────────────────────────────────────────────────────
from flask import Blueprint, jsonify, request  # noqa: E402

sleep_bp = Blueprint("nano_sleep", __name__)


@sleep_bp.route("/api/nano/sleep/status", methods=["GET"])
def sleep_status():
    store = get_store()
    idle = time.time() - store._last_activity
    return jsonify(get_consolidator().should_sleep(idle))


@sleep_bp.route("/api/nano/sleep/run", methods=["POST"])
def sleep_run():
    data = request.get_json(silent=True) or {}
    stats = get_consolidator().consolidate_cycle(
        min_jaccard=float(data.get("min_jaccard", 0.85)),
        prune=bool(data.get("prune", True)),
        min_confidence=float(data.get("min_confidence", 0.4)),
        max_age_days=float(data.get("max_age_days", 30)),
        time_budget_s=float(data.get("time_budget_s", 5.0)),
    )
    return jsonify(stats)


if __name__ == "__main__":
    # самопроверка на синтетике: два близнеца должны слиться в один
    import tempfile

    st = NanoModelStore(db_path=tempfile.mktemp(suffix=".db"), ring_cap=100)
    rng = np.random.default_rng(5)
    base = rng.integers(0, 256, size=64, dtype=np.uint8).tobytes()
    twin = bytearray(base)
    twin[0] ^= 0b00000011  # ~2 бита из 512 → Жаккард ≈ 0.99
    t1 = st.register("TSETLIN", base, bytes([1] * 50), confidence=0.7)
    t2 = st.register("TSETLIN", bytes(twin), bytes([1] * 50), confidence=0.6)
    st.register("LUT_KAN", rng.integers(0, 256, size=64, dtype=np.uint8).tobytes(),
                json.dumps({"terms": [[1.0, "x"], [2.0, "y"]]}).encode(),
                confidence=0.9, frozen=True)
    st.flush()
    sc = SleepConsolidator(st)
    out = sc.consolidate_cycle(prune=False)
    print("цикл:", out)
    print("итого моделей:", st.count(), "(ожидается2: близнец слит + LUT_KAN)")
    assert st.count() == 2, st.count()
    print("СОН: ОК")
