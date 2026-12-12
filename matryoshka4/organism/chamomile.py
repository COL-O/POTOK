#!/usr/bin/env python3
"""
matryoshka4/organism/chamomile.py — «Ромашка»: кластер из 10 разнородных
нано-моделей (4 ядра + 6 лепестков) со своим «кругом» и стыковкой в поле.

Этап А обновлённого концепта (свободная интерпретация — концепт задаёт
смысл, реализация наша):

* **16-байтный протокол кадра** ``PetalFrame`` — единая валюта «круга»:
  role / confidence / flags / n_values + 12×int8. Любой лепесток (МГУА,
  Цетлин, HDC, CfC…) обязан уложить свой ответ сюда — иначе его голос
  не считается. Ровно 16 байт: ``<4B12b``.
* **Упаковка** ``Chamomile.pack()`` — ядро и лепестки в контейнере
  (uint16-длина + байты слота), с замером реального размера и честным
  вердиктом по бюджету страницы (4096 Б). Мы НЕ обещаем «ровно 4096»:
  слоты диктуют размер, а бюджет — контроль. (Консультант предлагал
  Fixed-Stride вслепую; мы меряем и решаем по факту.)
* **Хранение** ``ChamomileStore`` — таблица ``chamomile_clusters`` в том же
  CozoDB-файле, что и «холодный улей» (один файл — один замок, один SSD).
  ``neighbor_ids`` — JSON-строка (в этой сборке CozoDB не проверяли на
  массивы — честная замена).
* **Агрегатор** ``aggregate()`` — консенсус «разных языков»: взвешенное по
  confidence голосование12 измерений → вердикт, согласие и энтропия
  разногласия (энтропия = семя будущего контура «любопытства»).
* **Живая сборка** ``build_demo_chamomile()`` — Ромашка из реальных форматов
  проекта: CfC — настоящие веса ``CfcCell``, HDC — реальный паспорт 64 Б,
  Tsetlin — маска клауз, МГУА — JSON-термы формата ``sleep_consolidator``.

Соседство: ``nano_model_store`` (LSH-поиск), ``sleep_consolidator`` (ночь:
свёртка 10→1, кросс-опыление — следующие этапы), ``fractal_matryoshka.py``
НЕ трогаем — там другая модель (философская иерархия «дыхания»).
"""

from __future__ import annotations

import json
import struct
import sys
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

# путь «organism.*» работает и из matryoshka4/, и из корня (как в benchmark_*)
_M4_DIR = str(Path(__file__).resolve().parent.parent)
if _M4_DIR not in sys.path:
    sys.path.insert(0, _M4_DIR)

FRAME_FMT = "<4B12b"          # role, confidence, flags, n_values, int8[12]
FRAME_SIZE = struct.calcsize(FRAME_FMT)  # = 16
STRIDE_PAGE = 4096            # страница памяти — ориентир бюджета
CORE_SLOTS = 4
PETAL_SLOTS = 6

FLAG_ABSTAIN = 0b0000_0001    # лепесток воздержался (нет данных)
FLAG_CONFLICT = 0b0000_0010   # лепесток видит противоречие

ROLE_CODES = {
    "hdc": 0, "cfc": 1, "tsetlin": 2, "mgu": 3, "lut_kan": 4,
    "wisard": 5, "snn": 6, "esn": 7, "gmdh": 8, "generic": 15,
}
ROLE_NAMES = {v: k for k, v in ROLE_CODES.items()}


# ── 16-байтный протокол «круга» ────────────────────────────────────────
@dataclass
class PetalFrame:
    role: int = 0
    confidence: int = 0          # 0..127
    flags: int = 0
    values: List[int] = field(default_factory=lambda: [0] * 12)

    def pack(self) -> bytes:
        vals = [max(-128, min(127, int(v))) for v in self.values[:12]]
        vals += [0] * (12 - len(vals))
        n = min(12, len(self.values))
        return struct.pack(
            FRAME_FMT,
            self.role & 0xFF,
            max(0, min(127, int(self.confidence))) & 0xFF,
            self.flags & 0xFF,
            n,
            *vals,
        )

    @classmethod
    def from_bytes(cls, raw: bytes) -> "PetalFrame":
        if len(raw) != FRAME_SIZE:
            raise ValueError(f"кадр ровно {FRAME_SIZE} Б, получено {len(raw)}")
        role, conf, flags, n, *vals = struct.unpack(FRAME_FMT, raw)
        return cls(role=role, confidence=conf, flags=flags,
                   values=list(vals[:n]))

    @property
    def abstains(self) -> bool:
        return bool(self.flags & FLAG_ABSTAIN)


# ── контейнер Ромашки ──────────────────────────────────────────────────
def _pack_slots(slots: List["Slot"]) -> bytes:
    """Контейнер v2: <H len><B arch_code><blob> — архитектура едет с весами
    (без неё ночи неизвестно, что кросс-опылять и чем менять «садовнику»)."""
    out = bytearray()
    for s in slots:
        if len(s.blob) > 0xFFFF:
            raise ValueError("слот больше 64 КБ — не Ромашка, а дуб")
        code = ROLE_CODES.get(s.arch, ROLE_CODES["generic"])
        out += struct.pack("<HB", len(s.blob), code)
        out += s.blob
    return bytes(out)


def _unpack_slots(raw: bytes, count: int) -> List["Slot"]:
    slots, pos = [], 0
    for _ in range(count):
        if pos + 3 > len(raw):
            raise ValueError("контейнер оборван")
        ln, code = struct.unpack_from("<HB", raw, pos)
        pos += 3
        if pos + ln > len(raw):
            raise ValueError("контейнер оборван (длина слота)")
        arch = ROLE_NAMES.get(code, "generic")
        slots.append(Slot(arch=arch, blob=raw[pos:pos + ln]))
        pos += ln
    if pos != len(raw):
        raise ValueError("лишние байты в контейнере")
    return slots


@dataclass
class Slot:
    arch: str
    blob: bytes
    source: str = "synth"       # "real" — веса из живого модуля


@dataclass
class Chamomile:
    cluster_id: str
    core: List[Slot]            # ровно 4
    petals: List[Slot]          # ровно 6
    resonance: float = 0.0
    neighbor_ids: List[str] = field(default_factory=list)

    def __post_init__(self):
        if len(self.core) != CORE_SLOTS:
            raise ValueError(f"ядро — ровно {CORE_SLOTS} слота")
        if len(self.petals) != PETAL_SLOTS:
            raise ValueError(f"лепестки — ровно {PETAL_SLOTS} слотов")

    @property
    def petal_mask(self) -> int:
        """6-битная маска: бит i = лепесток i присутствует и не пуст."""
        mask = 0
        for i, s in enumerate(self.petals):
            if s.blob:
                mask |= 1 << i
        return mask

    def pack(self, stride: int = STRIDE_PAGE) -> Dict[str, Any]:
        core_blob = _pack_slots(self.core)
        petals_blob = _pack_slots(self.petals)
        total = FRAME_SIZE + len(core_blob) + len(petals_blob) + 24
        # +24: служебная шапка кластера (id, маска, resonance — грубо)
        return {
            "core_blob": core_blob,
            "petals_blob": petals_blob,
            "core_bytes": len(core_blob),
            "petals_bytes": len(petals_blob),
            "total_bytes": total,
            "stride_budget": stride,
            "fits_stride": total <= stride,
            "over_bytes": max(0, total - stride),
        }

    @classmethod
    def unpack(
        cls, cluster_id: str, core_blob: bytes, petals_blob: bytes,
        arches_core: Optional[List[str]] = None,
        arches_petals: Optional[List[str]] = None,
    ) -> "Chamomile":
        cores = _unpack_slots(core_blob, CORE_SLOTS)
        petals = _unpack_slots(petals_blob, PETAL_SLOTS)
        return cls(cluster_id=cluster_id, core=cores, petals=petals)


# ── агрегатор: консенсус «разных языков» ───────────────────────────────
def aggregate(frames: List[PetalFrame]) -> Dict[str, Any]:
    """Взвешенное по confidence голосование12 измерений.
    Возвращает вердикт, согласие (доля веса за большинством) и нормированную
    энтропию распределения веса (0 — один диктует,1 — равные доли)."""
    live = [f for f in frames if not f.abstains and f.confidence > 0]
    if not live:
        return {"verdict": [0] * 12, "agreement": 0.0, "entropy": 1.0,
                "n_active": 0, "n_abstain": len(frames) - len(live)}
    weights = np.array([f.confidence for f in live], dtype=np.float64)
    w = weights / weights.sum()
    stacked = np.array(
        [[max(-128, min(127, v)) for v in f.values[:12]] for f in live],
        dtype=np.float64,
    )
    weighted = (stacked * w[:, None]).sum(axis=0)
    verdict = np.clip(np.round(weighted), -127, 127).astype(int)
    # согласие: доля веса, чей знак совпадает с вердиктом (по измерениям)
    signs = np.sign(stacked)
    v_sign = np.sign(verdict)
    # ничья по измерению (вердикт0) — никто не «совпал», это не консенсус
    match = signs == v_sign
    agreement = float((match * w[:, None]).sum() / max(1, match.shape[1]))
    p = w[w > 0]
    entropy = float(-(p * np.log2(p)).sum() / np.log2(len(p))) if len(p) > 1 else 0.0
    return {
        "verdict": [int(v) for v in verdict],
        "agreement": round(agreement, 4),
        "entropy": round(entropy, 4),
        "n_active": len(live),
        "n_abstain": len(frames) - len(live),
    }


# ── хранение в CozoDB (тот же файл, что «холодный улей») ──────────────
class ChamomileStore:
    def __init__(self, db_path: Optional[str] = None):
        import pycozo
        from organism.nano_model_store import HIVE_DB_PATH

        self.client = pycozo.Client("sqlite", db_path or HIVE_DB_PATH,
                                    dataframe=False)
        self._lock = threading.RLock()
        try:
            self.client.run(
                ":create chamomile_clusters {cluster_id: String => "
                "core_hdc: Bytes, core_blob: Bytes, petals_blob: Bytes, "
                "petal_mask: Int, resonance: Float, neighbor_ids: String}"
            )
        except Exception:
            pass
        # группы: «мета-Ромашки» (свёртка10→1) и статистика лепестков
        try:
            self.client.run(
                ":create chamomile_groups {group_id: String => kind: String, "
                "level: Int, member_ids: String, core_hdc: Bytes, "
                "petal_stats: String, resonance: Float, created_at: Float}"
            )
        except Exception:
            pass

    def put(self, ch: Chamomile, core_hdc: bytes = b"") -> None:
        if not core_hdc:
            core_hdc = next(
                (s.blob for s in ch.core if s.arch == "hdc"), b"")
        packed = ch.pack()
        with self._lock:
            self.client.run(
                "?[cluster_id, core_hdc, core_blob, petals_blob, petal_mask, "
                "resonance, neighbor_ids] <- $data :put chamomile_clusters "
                "{cluster_id, core_hdc, core_blob, petals_blob, petal_mask, "
                "resonance, neighbor_ids}",
                {"data": [[ch.cluster_id, core_hdc, packed["core_blob"],
                           packed["petals_blob"], ch.petal_mask,
                           float(ch.resonance),
                           json.dumps(ch.neighbor_ids)]]},
            )

    def get(self, cluster_id: str) -> Optional[Dict[str, Any]]:
        # seek-паттерн по уроку nano_model_store: ключ биндим дважды
        # (параметр + символ для head) и дублируем через == $cid — иначе
        # планировщик CozoDB отбрасывает ограничение и сканирует таблицу
        res = self.client.run(
            "?[core_hdc, core_blob, petals_blob, petal_mask, resonance, "
            "neighbor_ids] := *chamomile_clusters{cluster_id: $cid, "
            "cluster_id, core_hdc, core_blob, petals_blob, petal_mask, "
            "resonance, neighbor_ids}, cluster_id == $cid",
            {"cid": cluster_id},
        )
        if not res["rows"]:
            return None
        hdc, cb, pb, mask, reso, nbrs = res["rows"][0]
        return {
            "cluster_id": cluster_id, "core_hdc": hdc, "core_blob": cb,
            "petals_blob": pb, "petal_mask": mask, "resonance": reso,
            "neighbor_ids": json.loads(nbrs),
        }

    def count(self) -> int:
        res = self.client.run(
            "?[cluster_id] := *chamomile_clusters{cluster_id}"
        )
        return len(res["rows"])

    # ── группы: мета-Ромашки и статистика «садовника» ──────────────────
    def put_group(self, group_id: str, kind: str, level: int = 0,
                  member_ids: Optional[List[str]] = None,
                  core_hdc: bytes = b"", petal_stats: str = "[]",
                  resonance: float = 0.0) -> None:
        with self._lock:
            self.client.run(
                "?[group_id, kind, level, member_ids, core_hdc, petal_stats, "
                "resonance, created_at] <- $data :put chamomile_groups "
                "{group_id, kind, level, member_ids, core_hdc, petal_stats, "
                "resonance, created_at}",
                {"data": [[group_id, kind, level,
                           json.dumps(member_ids or []), core_hdc,
                           petal_stats, float(resonance), time.time()]]},
            )

    def get_group(self, group_id: str) -> Optional[Dict[str, Any]]:
        res = self.client.run(
            "?[kind, level, member_ids, core_hdc, petal_stats, resonance, "
            "created_at] := *chamomile_groups{group_id: $gid, group_id, kind, "
            "level, member_ids, core_hdc, petal_stats, resonance, created_at}, "
            "group_id == $gid",
            {"gid": group_id},
        )
        if not res["rows"]:
            return None
        kind, level, members, hdc, pstats, reso, created = res["rows"][0]
        return {
            "group_id": group_id, "kind": kind, "level": level,
            "member_ids": json.loads(members), "core_hdc": hdc,
            "petal_stats": json.loads(pstats), "resonance": reso,
            "created_at": created,
        }

    def list_groups(self, kind: Optional[str] = None) -> List[Dict[str, Any]]:
        res = self.client.run(
            "?[group_id, kind] := *chamomile_groups{group_id, kind}"
        )
        out = []
        for gid, k in res["rows"]:
            if kind is None or k == kind:
                g = self.get_group(gid)
                if g:
                    out.append(g)
        return out

    def put_daisy_stats(self, cluster_id: str,
                        petal_stats: List[Dict[str, Any]]) -> None:
        """Статистика лепестков (usage/confidence) для «садовника»."""
        self.put_group(cluster_id, kind="daisy_stats", level=1,
                       petal_stats=json.dumps(petal_stats))

    def get_daisy_stats(self, cluster_id: str) -> Optional[List[Dict[str, Any]]]:
        g = self.get_group(cluster_id)
        if g is None or g["kind"] != "daisy_stats":
            return None
        return g["petal_stats"]


# ── живая сборка из реальных модулей проекта ───────────────────────────
def build_demo_chamomile() -> Tuple[Chamomile, Dict[str, Any]]:
    """Ромашка-демонстрация из реальных форматов/весов проекта.
    Возвращает (Ромашка, отчёт о происхождении каждого слота)."""
    from organism.nano_cfc import CfcCell

    # ядро1: HDC-паспорт — реальный формат «холодного улья» (64 Б = 512 бит)
    hdc_blob = np.random.default_rng(20261212).integers(
        0, 256, size=64, dtype=np.uint8).tobytes()
    # ядро2: CfC — НАСТОЯЩИЕ веса компактной ячейки (слот диктует размер)
    cell = CfcCell(n_in=4, n_h=8, seed=7)
    cfc_blob = np.concatenate([
        cell.Wx.ravel(), cell.Wh.ravel(), cell.b.ravel(),
        cell.Wtau.ravel(), cell.btau.ravel(),
    ]).astype(np.float32).tobytes()
    # ядро3: Tsetlin — маска клауз0/1 (формат слияния sleep_consolidator)
    tsetlin_blob = np.random.default_rng(3).integers(
        0, 2, size=64, dtype=np.uint8).tobytes()
    # ядро4: МГУА — JSON-термы формата sleep_consolidator.merge_weights
    mgu_blob = json.dumps({"terms": [
        [0.42, "wind^2"], [0.11, "angle"], [-0.07, "wind*angle"]
    ]}, ensure_ascii=False).encode("utf-8")

    core = [
        Slot("hdc", hdc_blob, "real"),
        Slot("cfc", cfc_blob, "real"),
        Slot("tsetlin", tsetlin_blob, "format-synth"),
        Slot("mgu", mgu_blob, "format-synth"),
    ]

    # лепестки6: узкие специалисты (форматы проекта, веса синтетические)
    petals = [
        Slot("lut_kan", json.dumps(
            {"lut": [[0.1, 0.2, 0.15, 0.3]]}).encode(), "format-synth"),
        Slot("esn", np.random.default_rng(11).normal(
            0, 0.1, 48).astype(np.float32).tobytes(), "format-synth"),
        Slot("gmdh", json.dumps(
            {"nodes": [[0, 1, [1.2, -0.4, 0.05, 0.0, 0.0, 0.0]]]}
        ).encode(), "format-synth"),
        Slot("snn", np.packbits(np.random.default_rng(12).integers(
            0, 2, 96, dtype=np.uint8)).tobytes(), "format-synth"),
        Slot("wisard", np.random.default_rng(13).integers(
            0, 256, size=96, dtype=np.uint8).tobytes(), "format-synth"),
        Slot("generic", "stub: русский словарь / тон речи".encode("utf-8"),
             "format-synth"),
    ]

    ch = Chamomile(cluster_id=f"CH-{uuid.uuid4().hex[:12]}",
                   core=core, petals=petals)
    packed = ch.pack()
    report = {
        "cluster_id": ch.cluster_id,
        "slot_sources": {
            "core": [s.source for s in ch.core],
            "petals": [s.source for s in ch.petals],
        },
        "cfc_real_params": int(cell.n_params),
        "cfc_real_bytes": int(cell.size_bytes_f32()),
        "packed": packed,
        "petal_mask": ch.petal_mask,
    }
    return ch, report


# ── HTTP ───────────────────────────────────────────────────────────────
from flask import Blueprint, jsonify, request  # noqa: E402

chamomile_bp = Blueprint("nano_chamomile", __name__)
_store_ch: Optional[ChamomileStore] = None
_store_ch_lock = threading.Lock()


def get_chamomile_store() -> ChamomileStore:
    global _store_ch
    with _store_ch_lock:
        if _store_ch is None:
            _store_ch = ChamomileStore()
        return _store_ch


# ── иерархическая фрактальная маршрутизация ─────────────────────────────
def route(hdc: bytes, k: int = 5,
          store: Optional[ChamomileStore] = None) -> Dict[str, Any]:
    """Маршрут запроса сверху вниз — «луч фонарика» по срезам Матрёшки
    (концепт: «одна в другой, фрактальность» + «двойная проводимость»):

    - уровень 3 — срез **64 бита** (корень, топ-2 ветки);
    - уровень 2 — срез **256 бит** (лучшая Мета-Ромашка в ветке);
    - лист — полные **512 бит**: топ-k Ромашек, роли 4+6
      (первые 4 члена узла — центр, остальные — лепестки);
    - **латеральный шаг**: если лучший кандидат слаб (Ж<0.6 — «знания
      не хватает»), шаг вбок к семейству того же уровня с лучшим ядром.
    Пустое дерево → пустой маршрут, без ошибок."""
    from organism.nano_model_store import NanoModelStore
    st = store or get_chamomile_store()

    def jsl(bits: int, a: bytes, b: bytes) -> float:
        n = bits // 8
        return NanoModelStore.jaccard(a[:n], b[:n])

    metas = [g for g in st.list_groups(kind="meta")
             if len(g.get("core_hdc") or b"") == 64]
    lvl3 = [g for g in metas if g.get("level") == 3]
    lvl2 = {g["group_id"]: g for g in metas if g.get("level") == 2}

    # 1) вертикаль: корневой срез 64 бита → топ-2 ветки → срез 256 бит
    branches: List[Tuple[Optional[Dict[str, Any]], Dict[str, Any]]] = []
    if lvl3:
        ranked = sorted(lvl3, key=lambda g: jsl(64, hdc, g["core_hdc"]),
                        reverse=True)[:2]
        for g in ranked:
            inner = [lvl2[m] for m in g.get("member_ids", []) if m in lvl2]
            if inner:
                best = max(inner, key=lambda m: jsl(256, hdc, m["core_hdc"]))
                branches.append((g, best))
    elif lvl2:
        best = max(lvl2.values(),
                   key=lambda m: jsl(256, hdc, m["core_hdc"]))
        branches.append((None, best))

    # 2) лист: полные 512 бит, роли 4+6
    cands: Dict[str, Tuple[float, str]] = {}
    best_meta_j = 0.0
    for _, meta in branches:
        best_meta_j = max(best_meta_j,
                          NanoModelStore.jaccard(hdc, meta["core_hdc"]))
        for i, did in enumerate(meta.get("member_ids", [])):
            rec = st.get(did)
            if rec and rec.get("core_hdc"):
                j = NanoModelStore.jaccard(hdc, rec["core_hdc"])
                role = "core" if i < 4 else "petal"
                if did not in cands or j > cands[did][0]:
                    cands[did] = (j, role)

    # 3) одиночные Ромашки вне дерева — плоский добор (новые/не свёрнутые
    #    ночью: пока не влиты в мета-узел, они видны только так)
    members_all = {m for g in lvl2.values() for m in g.get("member_ids", [])}
    loose_scanned = 0
    for cid, chdc in st.client.run(
            "?[cluster_id, core_hdc] := "
            "*chamomile_clusters{cluster_id, core_hdc}")["rows"]:
        if loose_scanned >= 512:
            break
        if cid in members_all or not chdc or len(chdc) != 64:
            continue
        loose_scanned += 1
        j = NanoModelStore.jaccard(hdc, chdc)
        if cid not in cands or j > cands[cid][0]:
            cands[cid] = (j, "loose")

    # 4) латеральный шаг («двойная проводимость»): вбок, если спуск слаб
    lateral: Optional[Dict[str, Any]] = None
    best_j = max((v[0] for v in cands.values()), default=0.0)
    if best_j < 0.6 and branches:
        visited = {m["group_id"] for _, m in branches}
        side, side_j = None, 0.0
        for gid, g in lvl2.items():
            if gid in visited:
                continue
            mj = NanoModelStore.jaccard(hdc, g["core_hdc"])
            if mj > side_j:
                side, side_j = g, mj
        if side is not None and side_j > best_meta_j:
            lateral = {"from": branches[0][1]["group_id"],
                       "to": side["group_id"],
                       "jaccard": round(side_j, 4)}
            for i, did in enumerate(side.get("member_ids", [])):
                rec = st.get(did)
                if rec and rec.get("core_hdc"):
                    j = NanoModelStore.jaccard(hdc, rec["core_hdc"])
                    role = "core" if i < 4 else "petal"
                    if did not in cands or j > cands[did][0]:
                        cands[did] = (j, role)

    # путь: лучшая ветка (по полному ядру Мета-Ромашки)
    path: List[Dict[str, Any]] = []
    if branches:
        top_node, best_meta = max(
            branches,
            key=lambda p: NanoModelStore.jaccard(hdc, p[1]["core_hdc"]))
        if top_node is not None:
            path.append({"id": top_node["group_id"], "level": 3,
                         "jaccard": round(jsl(64, hdc,
                                              top_node["core_hdc"]), 4)})
        path.append({"id": best_meta["group_id"], "level": 2,
                     "jaccard": round(NanoModelStore.jaccard(
                         hdc, best_meta["core_hdc"]), 4)})
    ranked_c = sorted(cands.items(), key=lambda x: -x[1][0])
    return {
        "path": path,
        "candidates": [{"cluster_id": c, "jaccard": round(j, 4), "role": r}
                       for c, (j, r) in ranked_c[:k]],
        "lateral": lateral,
        "depth": len(path),
    }


@chamomile_bp.route("/api/nano/chamomile/route", methods=["GET"])
def chamomile_route():
    """Маршрутизация по дереву Матрёшки: ?hdc=<128 hex>&k=5."""
    hdc_hex = request.args.get("hdc", "")
    k = min(max(int(request.args.get("k", 5)), 1), 50)
    try:
        hdc = bytes.fromhex(hdc_hex)
    except ValueError:
        return jsonify({"error": "hdc — hex-строка"}), 400
    if len(hdc) != 64:
        return jsonify({"error": "hdc — ровно 64 байта (128 hex-символов)"}), 400
    return jsonify(route(hdc, k=k))


@chamomile_bp.route("/api/nano/chamomile/demo", methods=["GET"])
def chamomile_demo():
    ch, report = build_demo_chamomile()
    # демо-консенсус: два согласных кадра и один воздержавшийся
    f1 = PetalFrame(role=ROLE_CODES["mgu"], confidence=90,
                    values=[10, -3, 5, 0, 2, -1, 0, 0, 1, 0, 0, 4])
    f2 = PetalFrame(role=ROLE_CODES["tsetlin"], confidence=70,
                    values=[8, -2, 6, 1, 3, 0, 0, 0, 2, 0, 1, 3])
    f3 = PetalFrame(role=ROLE_CODES["hdc"], confidence=0, flags=FLAG_ABSTAIN)
    cons = aggregate([f1, f2, f3])
    packed_view = dict(report["packed"])
    packed_view["core_blob"] = packed_view["core_blob"].hex()
    packed_view["petals_blob"] = packed_view["petals_blob"].hex()
    return jsonify({
        "cluster_id": ch.cluster_id,
        "frame_size": FRAME_SIZE,
        "frame_hex": f1.pack().hex(),
        "packed": packed_view,
        "petal_mask": ch.petal_mask,
        "slot_sources": report["slot_sources"],
        "cfc": {"params": report["cfc_real_params"],
                "f32_bytes": report["cfc_real_bytes"],
                "note": "полная ячейка n_h=32 не влезает в слот — "
                        "демо использует компактную n_h=8 (слот диктует "
                        "размер, бюджет контролирует pack())"},
        "consensus_demo": cons,
        "stored_before": get_chamomile_store().count(),
    })


if __name__ == "__main__":
    ch, rep = build_demo_chamomile()
    print(f"Ромашка {ch.cluster_id}: ядро {rep['packed']['core_bytes']} Б, "
          f"лепестки {rep['packed']['petals_bytes']} Б, "
          f"итого {rep['packed']['total_bytes']} Б "
          f"(бюджет {rep['packed']['stride_budget']}, "
          f"влезает: {rep['packed']['fits_stride']})")
    print("маска лепестков:", bin(ch.petal_mask))
