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
from collections import deque
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

# путь «organism.*» работает и из matryoshka4/, и из корня (как в benchmark_*)
_M4_DIR = str(Path(__file__).resolve().parent.parent)
if _M4_DIR not in sys.path:
    sys.path.insert(0, _M4_DIR)

from organism.nano_model_store import NanoModelStore, get_store  # noqa: E402


# ── очередь неожиданностей (№151, проект «Животное» Бонгарда) ──────
# «запоминать имеет смысл только неожиданные либо важные факты»:
# сюда падают ошибки ответов (self_growth), сон потребляет ПЕРВЫМ.
SURPRISE_QUEUE: deque = deque(maxlen=64)


def push_surprise(item: Dict[str, Any]) -> None:
    item = dict(item)
    item.setdefault("ts", time.time())
    SURPRISE_QUEUE.append(item)


def drain_surprise() -> List[Dict[str, Any]]:
    out = list(SURPRISE_QUEUE)
    SURPRISE_QUEUE.clear()
    return out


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
    def __init__(self, store: Optional[NanoModelStore] = None,
                 chamomile_store=None, living_graph=None):
        self.store = store or get_store()
        self._chamomile_store = chamomile_store
        self._living_graph = living_graph

    @property
    def living_graph(self):
        """Живой граф Н1 (инжектируется в тестах, иначе — синглтон)."""
        if self._living_graph is None:
            from organism.living_graph import get_living_graph
            self._living_graph = get_living_graph()
        return self._living_graph

    @property
    def chamomile_store(self):
        if self._chamomile_store is None:
            from organism.chamomile import ChamomileStore
            self._chamomile_store = ChamomileStore()
        return self._chamomile_store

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

    # ── шаг «сна»: свёртка10 → Мета-Ромашка ─────────────────────────────
    def fold_meta_daisies(self, min_members: int = 10,
                          max_hamming: int = 48,
                          max_groups: int = 5) -> Dict[str, Any]:
        """Свернуть готовые Ромашки с похожими ядрами в Мета-Ромашку
        второго уровня (концепт: «ночной сон сам сворачивает10 накопленных»;
        «почкование» — 10 тесно связанных микро-узлов порождают новый узел).
        Жадная кластеризация по Хэммингу core_hdc — O(окно²), окно ограничено.
        Состав 4+6: первые 4 члена — центр (самые стабильные по resonance),
        остальные 6 — лепестки."""
        cs = self.chamomile_store
        res = cs.client.run(
            "?[cluster_id, core_hdc, resonance] := "
            "*chamomile_clusters{cluster_id, core_hdc, resonance}"
        )
        daisies = [(r[0], r[1], float(r[2])) for r in res["rows"]
                   if r[1] and len(r[1]) == 64]
        hdc_by_id = {cid: hdc for cid, hdc, _ in daisies}
        used, groups_folded, members_used = set(), 0, 0
        folded_members: List[List[str]] = []
        for i, (cid, hdc, _) in enumerate(daisies):
            if groups_folded >= max_groups:
                break
            if cid in used:
                continue
            members = [cid]
            for cid2, hdc2, _ in daisies[i + 1:]:
                if len(members) >= min_members:
                    break
                if cid2 in used:
                    continue
                from organism.nano_model_store import NanoModelStore as _S
                if _S.jaccard(hdc, hdc2) >= 0.75:  # тот же порог, что в LSH
                    members.append(cid2)
            if len(members) >= min_members:
                used.update(members)
                folded_members.append(members)
                groups_folded += 1
                members_used += len(members)
        # запись мета-узлов после кластеризации (мажоритарное ядро);
        # 4+6: центр — самые стабильные (resonance), лепестки — остальные
        res_by_id = {cid: r for cid, _, r in daisies}
        for members in folded_members:
            members.sort(key=lambda m: -res_by_id.get(m, 0.0))
        for gi, members in enumerate(folded_members):
            hdc_all = [hdc_by_id[m] for m in members if m in hdc_by_id]
            merged = self.merge_passports(hdc_all) if hdc_all else b""
            cs.put_group(
                f"META-{int(time.time())}-{gi}", kind="meta", level=2,
                member_ids=members, core_hdc=merged,
            )
        return {"scanned": len(daisies), "groups_folded": groups_folded,
                "members_used": members_used}

    def fold_fractal(self, min_members: int = 3,
                     max_groups: int = 3) -> Dict[str, Any]:
        """Мета-Ромашки → Мета-Мета-Ромашка (концепт: «схема Матрёшка —
        одна в другой, фрактальность»). То же правило Ж≥0.75, что и на
        первом уровне, — но уже над группами; ядро уровня 3 —
        мажоритарное голосование ядер уровней ниже."""
        from organism.nano_model_store import NanoModelStore as _S
        cs = self.chamomile_store
        metas = [g for g in cs.list_groups(kind="meta")
                 if g.get("level") == 2 and len(g.get("core_hdc") or b"") == 64]
        used: set = set()
        folded: List[List[str]] = []
        for i, g in enumerate(metas):
            if len(folded) >= max_groups:
                break
            if g["group_id"] in used:
                continue
            members = [g["group_id"]]
            for g2 in metas[i + 1:]:
                if len(members) >= min_members:
                    break
                if g2["group_id"] in used:
                    continue
                if _S.jaccard(g["core_hdc"], g2["core_hdc"]) >= 0.75:
                    members.append(g2["group_id"])
            if len(members) >= min_members:
                used.update(members)
                folded.append(members)
        cores = {g["group_id"]: g["core_hdc"] for g in metas}
        res_by_id = {g["group_id"]: float(g.get("resonance") or 0.0)
                     for g in metas}
        for members in folded:
            # 4+6: центр — самые стабильные группы, лепестки — остальные
            members.sort(key=lambda m: -res_by_id.get(m, 0.0))
        for gi, members in enumerate(folded):
            merged = self.merge_passports([cores[m] for m in members])
            cs.put_group(
                f"META2-{int(time.time())}-{gi}", kind="meta", level=3,
                member_ids=members, core_hdc=merged,
            )
        return {"metas_scanned": len(metas), "groups_folded": len(folded),
                "metas_used": sum(len(m) for m in folded)}

    # ── шаг «сна»: кросс-опыление ───────────────────────────────────────
    @staticmethod
    def pollinate_merge_terms(donor_blob: bytes, receiver_blob: bytes,
                              cap: int = 16) -> Tuple[bytes, int]:
        """MGU/LUT_KAN: перенести самые сильные термы донора в получателя
        (отсутствующие, по |коэффициент|, до предела cap)."""
        try:
            donor = {t[1]: float(t[0])
                     for t in json.loads(donor_blob.decode())["terms"]}
            recv = {t[1]: float(t[0])
                    for t in json.loads(receiver_blob.decode())["terms"]}
        except Exception:
            return receiver_blob, 0
        added = 0
        for key in sorted(donor, key=lambda k: -abs(donor[k])):
            if len(recv) >= cap:
                break
            if key not in recv:
                recv[key] = donor[key]
                added += 1
        out = json.dumps({"terms": [[v, k] for k, v in sorted(recv.items())]},
                         ensure_ascii=False).encode()
        return out, added

    @staticmethod
    def pollinate_merge_masks(donor_blob: bytes,
                              receiver_blob: bytes) -> Tuple[bytes, int]:
        """TSETLIN: OR масок — получатель наследует клаузы донора."""
        d = np.frombuffer(donor_blob, dtype=np.uint8)
        r = np.frombuffer(receiver_blob, dtype=np.uint8)
        n = max(d.size, r.size)
        dp = np.zeros(n, dtype=np.uint8); dp[:d.size] = d
        rp = np.zeros(n, dtype=np.uint8); rp[:r.size] = r
        out = np.bitwise_or(dp, rp)
        added = int(np.bitwise_and(out, np.bitwise_not(rp)).sum())
        return out.tobytes(), added

    def cross_pollinate(self, max_pairs: int = 5) -> Dict[str, Any]:
        """Обмен удачными формулами между Ромашками одного мета-узла:
        донор — с большей resonance (при равенстве — первый), получатель
        обогащается в слотах той же позиции и архитектуры."""
        from organism.chamomile import Chamomile
        cs = self.chamomile_store
        terms_exchanged = clauses_added = pairs_done = 0
        metas = [g for g in cs.list_groups(kind="meta")
                 if len(g["member_ids"]) >= 2]
        for meta in metas[:2]:
            members = meta["member_ids"]
            for a_id, b_id in zip(members[::2], members[1::2]):
                if pairs_done >= max_pairs:
                    break
                ra, rb = cs.get(a_id), cs.get(b_id)
                if not ra or not rb:
                    continue
                da = Chamomile.unpack(a_id, ra["core_blob"], ra["petals_blob"])
                db = Chamomile.unpack(b_id, rb["core_blob"], rb["petals_blob"])
                # донор с большей резонансностью (при равенстве — первый)
                if (rb.get("resonance") or 0) > (ra.get("resonance") or 0):
                    donor, recv, recv_rec, recv_ch = db, da, ra, da
                    recv_id = a_id
                else:
                    donor, recv, recv_rec, recv_ch = da, db, rb, db
                    recv_id = b_id
                changed = False
                for slot_d, slot_r in zip(donor.core + donor.petals,
                                          recv_ch.core + recv_ch.petals):
                    if slot_d.arch != slot_r.arch or not slot_d.blob:
                        continue
                    if slot_r.arch in ("mgu", "lut_kan"):
                        new_blob, n = self.pollinate_merge_terms(
                            slot_d.blob, slot_r.blob)
                        if n:
                            slot_r.blob = new_blob
                            terms_exchanged += n
                            changed = True
                    elif slot_r.arch == "tsetlin":
                        new_blob, n = self.pollinate_merge_masks(
                            slot_d.blob, slot_r.blob)
                        if n:
                            slot_r.blob = new_blob
                            clauses_added += n
                            changed = True
                if changed:
                    cs.put(recv_ch, core_hdc=recv_rec["core_hdc"])
                    pairs_done += 1
        return {"pairs": pairs_done, "terms_exchanged": terms_exchanged,
                "clauses_added": clauses_added}

    # ── шаг «сна»: функция пригодности «садовника» ──────────────────────
    @staticmethod
    def gardener_fitness(petal_stats: Dict[str, Any]) -> float:
        """fitness = 0.6·confidence + 0.4·min(1, usage/50) — по лепестку."""
        conf = float(petal_stats.get("confidence", 0.0))
        usage = float(petal_stats.get("usage", 0.0))
        return 0.6 * conf + 0.4 * min(1.0, usage / 50.0)

    def gardener_pass(self, min_fitness: float = 0.3,
                      max_replaces: int = 3) -> Dict[str, Any]:
        """Селекция: лепесток с fitness < порога получает «бонус
        любопытства» (пометка), а при наличии лучшего соседа — заменяется
        его лепестком (своп по позиции). Дальзие без статистики не трогаем:
        наблюдений нет — решений нет."""
        from organism.chamomile import Chamomile
        cs = self.chamomile_store
        stats = {}
        for g in cs.list_groups(kind="daisy_stats"):
            stats[g["group_id"]] = g["petal_stats"]
        metas = {m["group_id"]: m["member_ids"]
                 for m in cs.list_groups(kind="meta")}
        checked = boosted = replaced = skipped = 0
        replaces = 0
        for cid, pstats in stats.items():
            if not isinstance(pstats, list) or len(pstats) != 6:
                skipped += 1
                continue
            checked += 1
            fitnesses = [self.gardener_fitness(s) for s in pstats]
            weak = [i for i, f in enumerate(fitnesses) if f < min_fitness]
            if not weak:
                continue
            # соседи по мета-узлу (или пусто — тогда только «любопытство»)
            members = []
            for mids in metas.values():
                if cid in mids:
                    members = [m for m in mids if m != cid]
                    break
            rec = cs.get(cid)
            if rec is None:
                skipped += 1
                continue
            ch = Chamomile.unpack(cid, rec["core_blob"], rec["petals_blob"])
            for i in weak:
                if replaces >= max_replaces:
                    break
                # донор: сосед с fitness этого лепестка ≥ порога и лучше нашего
                donor_id = None
                for m in members:
                    ms = stats.get(m)
                    if not (isinstance(ms, list) and len(ms) == 6):
                        continue
                    mf = self.gardener_fitness(ms[i])
                    if mf >= min_fitness and mf > fitnesses[i]:
                        donor_id = m
                        break
                if donor_id is not None:
                    drec = cs.get(donor_id)
                    if drec:
                        dch = Chamomile.unpack(
                            donor_id, drec["core_blob"], drec["petals_blob"])
                        ch.petals[i].blob = dch.petals[i].blob
                        ch.petals[i].arch = dch.petals[i].arch
                        replaces += 1
                        replaced += 1
                else:
                    # бонус любопытства: usage +1 — вызов при следующем
                    # похожем запросе (концепт: «бонус любопытства»)
                    pstats[i]["usage"] = int(pstats[i].get("usage", 0)) + 1
                    pstats[i]["curious"] = True
                    boosted += 1
            cs.put(ch, core_hdc=rec["core_hdc"])
            if boosted:
                cs.put_daisy_stats(cid, pstats)
        return {"checked": checked, "boosted": boosted,
                "replaced": replaced, "skipped_no_stats": skipped}

    # ── шаг «сна»: внешний экзамен МГУА + клаузы GraphTM (Н5) ──────────
    def exam(self, **kwargs) -> Dict[str, Any]:
        """Этап Н5 «Садовник-2»: split-half экзамен связей (МГУА)."""
        from organism.mgua_exam import mgua_exam
        return mgua_exam(self.living_graph, **kwargs)

    def clauses(self, **kwargs) -> Dict[str, Any]:
        """Этап Н5: читаемые формулы ЕСЛИ—И—НЕ—ТО из статистики w."""
        from organism.mgua_exam import graph_tm
        return graph_tm(self.living_graph, **kwargs)

    # ── полный цикл ─────────────────────────────────────────────────────
    def consolidate_cycle(
        self, min_jaccard: float = 0.85, prune: bool = True,
        min_confidence: float = 0.4, max_age_days: float = 30.0,
        time_budget_s: float = 5.0, exam: bool = True,
        clauses: bool = True,
    ) -> Dict[str, Any]:
        """Один «сон»: близнецы → слияние → обрезка → экзамен МГУА →
        клаузы GraphTM → пакетный flush. Ограничен по времени — старый
        ноутбук не греется."""
        t0 = time.perf_counter()
        stats: Dict[str, Any] = {"phase": "surprise"}
        # фаз0 (№151): сначала потребляем очередь неожиданностей —
        # каждую прогоняем через эпистемический иммунитет
        surprises = drain_surprise()
        checked = []
        for it in surprises[:16]:
            node = str(it.get("node") or "")
            if node:
                try:
                    from organism.belief_immune import (  # noqa: PLC0415
                        get_belief_immune)
                    checked.append({"node": node,
                                    **get_belief_immune().truth_weight(
                                        node)})
                except Exception:  # noqa: BLE001
                    checked.append({"node": node, "error": "immune-na"})
            else:
                checked.append(it)
        stats["surprise_drained"] = len(surprises)
        stats["surprise_checked"] = checked
        stats["phase"] = "twins"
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
        if time.perf_counter() - t0 <= time_budget_s:
            stats["phase"] = "fold"
            stats.update({"fold_" + k: v for k, v in
                          self.fold_meta_daisies().items()})
        if time.perf_counter() - t0 <= time_budget_s:
            stats["phase"] = "fold2"
            stats.update({"fold2_" + k: v for k, v in
                          self.fold_fractal().items()})
        if time.perf_counter() - t0 <= time_budget_s:
            stats["phase"] = "pollinate"
            stats.update({"pollinate_" + k: v for k, v in
                          self.cross_pollinate().items()})
        if time.perf_counter() - t0 <= time_budget_s:
            stats["phase"] = "gardener"
            stats.update({"gardener_" + k: v for k, v in
                          self.gardener_pass().items()})
        # Н5 «Садовник-2»: внешний экзамен МГУА (затухание провалов) и
        # читаемые клаузы GraphTM из статистики w
        if exam and time.perf_counter() - t0 <= time_budget_s:
            stats["phase"] = "exam"
            stats.update({"exam_" + k: v for k, v in self.exam().items()
                          if k != "scores"})
        if clauses and time.perf_counter() - t0 <= time_budget_s:
            stats["phase"] = "clauses"
            stats.update({"clauses_" + k: v for k, v in self.clauses().items()
                          if k not in ("clauses", "fold_accs")})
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
        exam=bool(data.get("exam", True)),
        clauses=bool(data.get("clauses", True)),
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
    out = sc.consolidate_cycle(prune=False, exam=False, clauses=False)
    print("цикл:", out)
    print("итого моделей:", st.count(), "(ожидается2: близнец слит + LUT_KAN)")
    assert st.count() == 2, st.count()
    print("СОН: ОК")
