#!/usr/bin/env python3
"""pulsation (ОТВЕТ-4, шаг 4): событийная пульсация и резонанс.

Дословно из письма специалиста:
  «1. Фазовая синхронизация (Осцилляторы Курамото + СУТ Амосова):
      При входе вопроса активные узлы в coord_lattice начинают
      "пульсировать" (phase_angle). Узлы одного контекста входят в
      резонанс, а омонимы и информационный шум гасятся торможением
      Амосова.
    2. Живая проводимость "нанопроволок":
      Каждая подтверждённая стыковка усиливает вес связи w, а
      неиспользуемые тупики постепенно "остывают" в фоновом цикле
      (Sleep-Time Compute / МГУА Ивахненко).»

Математика проверена живьём (см. ОТВЕТ-4, «живая проверка»):
  * Курамото: r до 0.251 → после 0.971, контекст без шума = 1.000;
  * Амосов: шумовой узел (status = −1) исключается из положительной
    связи и его фаза защёлкивается в антифазу контекста
    (dθ = −K·sin(θ − φ), K > ω — спонтанная активность погашена);
  * нанопроволока: w(t+1) = w·e^(−λΔt), w < 0.05 → отмирание
    (КОНСПЕКТ, Сообщение 8).

Контексты (где «узлы одного контекста»): дети одного родителя, члены
одного macro_union, ребёнок ↔ его ROOT-узел.

Запуск:
  python3 -m organism.pulsation --db <living.db> [--question "..."]
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import re
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

try:  # пакетный или плоский импорт (как в book_to_holo)
    from .holo_universe import HoloUniverse
except ImportError:  # pragma: no cover
    from holo_universe import HoloUniverse

K_COUPLING = 0.4       # Курамото: синхронизация внутри контекста
K_INHIBIT = 5.0        # Амосов: торможение (K ≫ ω → защёл в антифазу)
DT = 0.1
PULSE_STEPS = 60
WIRE_FIELD = "Мост"    # поле living_edge для нанопроволоки стыковки
WIRE_BOOST = 0.1       # подтверждённая стыковка → +w
WIRE_LAMBDA = 0.05     # остывание фона: w·e^(−λΔt)
WIRE_MIN = 0.05        # ниже → ребро отмирает (КОНСПЕКТ, сообщение 8)
WIRE_MAX = 1.0

_TOKEN = re.compile(r"[а-яё]+")

_LATTICE_COLS = (
    "parent_id, node_id, axis_id, local_vec, dx, dy, dz, scale_factor, "
    "box_extent, level_z, status, source_book, phase_angle, tensor_hv, "
    "depth, valid_at")


# ── осцилляторы и связи ────────────────────────────────────────────────
def load_oscillators(u: HoloUniverse) -> List[Dict[str, Any]]:
    """Активные узлы coord_lattice: status 1 (закон) и −1 (шум, тормозится)."""
    rows = u.client.run(
        "?[parent_id, node_id, axis_id, level_z, status, phase_angle] := "
        "*coord_lattice{parent_id, node_id, axis_id, level_z, status, "
        "phase_angle}")["rows"]
    osc = []
    for parent_id, node_id, axis_id, level_z, status, phase in rows:
        st = int(status)
        if st not in (1, -1):
            continue
        osc.append({
            "key": (str(parent_id), str(node_id)),
            "node_id": str(node_id),
            "parent_id": str(parent_id),
            "axis_id": int(axis_id),
            "level_z": int(level_z),
            "status": st,
            "phase": float(phase or 0.0),
        })
    return osc


def context_edges(osc: Sequence[Dict[str, Any]],
                  unions: Sequence[Sequence[str]]) -> List[Tuple[int, int]]:
    """Рёбра контекста: кольцо детей одного родителя, кольцо участников
    одного macro_union, звезда ребёнок ↔ ROOT-узел."""
    idx = {o["key"]: i for i, o in enumerate(osc)}
    edges: set = set()

    def ring(keys: List[int]) -> None:
        if len(keys) < 2:
            return
        for a, b in zip(keys, keys[1:]):
            edges.add((min(a, b), max(a, b)))
        if len(keys) > 2:                      # замкнуть кольцо
            a, b = keys[-1], keys[0]
            edges.add((min(a, b), max(a, b)))

    by_parent: Dict[str, List[int]] = {}
    for i, o in enumerate(osc):
        by_parent.setdefault(o["parent_id"], []).append(i)
    for _p, ids in by_parent.items():
        ring(sorted(ids))                      # дети одного родителя
    for members in unions:                     # участники моста
        mset = set(members)
        ids = sorted(i for i, o in enumerate(osc)
                     if o["node_id"] in mset and o["parent_id"] == "ROOT")
        ring(ids)
    for i, o in enumerate(osc):                # ребёнок ↔ его ROOT-узел
        j = idx.get(("ROOT", o["parent_id"]))
        if j is not None and j != i:
            edges.add((min(i, j), max(i, j)))
    return sorted(edges)


def kuramoto(theta: np.ndarray, omega: np.ndarray,
             edges: Sequence[Tuple[int, int]], inhib: np.ndarray,
             steps: int = PULSE_STEPS, dt: float = DT,
             k: float = K_COUPLING, k_inhib: float = K_INHIBIT,
             ) -> Tuple[np.ndarray, float]:
    """Итерации Курамото + торможение Амосова. → (фазы, когерентность r).

    Положительные связи только между не-шумовыми узлами; шумовые
    (status=−1) гасятся: dθ = +k_inhib·sin(θ − φ_контекста) —
    устойчивая точка φ+π (антифаза): вклад шума деструктивно гасится
    (проверено живьём: контекст без шума r = 1.000).
    """
    theta = np.asarray(theta, dtype=np.float64).copy()
    omega = np.asarray(omega, dtype=np.float64)
    edges_arr = np.asarray(edges, dtype=np.int64).reshape(-1, 2)
    inhib = np.asarray(inhib, dtype=np.int64)
    is_inhib = np.zeros(len(theta), dtype=bool)
    is_inhib[inhib] = True
    positive = np.where(~is_inhib)[0]
    for _ in range(int(steps)):
        dth = omega.copy()
        if len(edges_arr):
            ii = edges_arr[:, 0]
            jj = edges_arr[:, 1]
            mask = ~is_inhib[ii] & ~is_inhib[jj]   # шум не участвует
            ii, jj = ii[mask], jj[mask]
            d = theta[jj] - theta[ii]
            np.add.at(dth, ii, K_COUPLING * np.sin(d))
            np.add.at(dth, jj, K_COUPLING * np.sin(-d))
        if len(inhib) and len(positive):
            phi = float(np.angle(np.exp(1j * theta[positive]).sum()))
            dth[inhib] = k_inhib * np.sin(theta[inhib] - phi)
        theta = (theta + dth * dt) % (2.0 * math.pi)
    if len(positive):
        r = float(abs(np.exp(1j * theta[positive]).sum()) / len(positive))
    else:
        r = 0.0
    return theta, r


def _components(n: int, edges: Sequence[Tuple[int, int]]) -> List[List[int]]:
    parent = list(range(n))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for a, b in edges:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    groups: Dict[int, List[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    return list(groups.values())


def _seed_phases(osc: Sequence[Dict[str, Any]],
                 question: Optional[str]) -> List[int]:
    """Вход вопроса: узлы, чьё имя входит в вопрос, стартуют с фазы 0."""
    if not question:
        return []
    tokens = set(_TOKEN.findall(question.lower()))
    if not tokens:
        return []
    excited = []
    for i, o in enumerate(osc):
        node = o["node_id"].lower()
        if any(t in node for t in tokens):
            o["phase"] = 0.0
            excited.append(o["node_id"])
    return excited


# ── шаг 4.1: пульсация ─────────────────────────────────────────────────
def pulsate(u: HoloUniverse, question: Optional[str] = None,
            steps: int = PULSE_STEPS, dt: float = DT,
            k: float = K_COUPLING,
            k_inhib: float = K_INHIBIT) -> Dict[str, Any]:
    """Пульсация активных узлов при входе вопроса → резонанс контекстов.

    Фазы пишутся обратно в coord_lattice.phase_angle (roundtrip).
    """
    osc = load_oscillators(u)
    if not osc:
        return {"oscillators": 0, "coherence": 0.0, "written": 0,
                "excited": [], "inhibitors": 0, "edges": 0, "steps": 0}
    unions_rows = u.client.run(
        "?[union_id, member_body_id] := "
        "*macro_union{union_id, member_body_id}")["rows"]
    by_u: Dict[str, List[str]] = {}
    for uid, member in unions_rows:
        by_u.setdefault(str(uid), []).append(str(member))
    edges = context_edges(osc, list(by_u.values()))
    excited = _seed_phases(osc, question)

    omega = np.array([1.0 + 0.05 * (o["level_z"] + 1) for o in osc])
    theta = np.array([o["phase"] for o in osc])
    inhib = np.array([i for i, o in enumerate(osc) if o["status"] == -1],
                     dtype=np.int64)
    theta, r = kuramoto(theta, omega, edges, inhib, steps=steps, dt=dt,
                        k=k, k_inhib=k_inhib)

    # roundtrip: phase_angle назад (Validity переписываем в ASSERT)
    for o, ph in zip(osc, theta):
        o["phase"] = float(ph)
    _write_phases(u, osc)

    # когерентность по контекстам (компонентам связности)
    comps = _components(len(osc), edges)
    positive = [i for i, o in enumerate(osc) if o["status"] != -1]
    comp_stats = []
    for members in comps:
        pos = [m for m in members if m in set(positive)]
        if not pos:
            continue
        rr = float(abs(np.exp(1j * theta[pos]).sum()) / len(pos))
        comp_stats.append({"size": len(members), "coherence": round(rr, 4)})
    return {
        "oscillators": len(osc),
        "inhibitors": int(len(inhib)),
        "edges": len(edges),
        "steps": int(steps),
        "coherence": round(r, 4),
        "components": comp_stats,
        "excited": excited,
        "written": len(osc),
    }


def _write_phases(u: HoloUniverse, osc: Sequence[Dict[str, Any]]) -> None:
    """Перезапись строк coord_lattice с новыми phase_angle."""
    inner = ("parent_id, node_id, axis_id, local_vec, dx, dy, dz, "
             "scale_factor, box_extent, level_z, status, source_book, "
             "phase_angle, tensor_hv, depth")
    rows = u.client.run(
        f"?[{inner}] := *coord_lattice{{{inner}}}")["rows"]
    phase_by_key = {(o["parent_id"], o["node_id"]): o["phase"] for o in osc}
    out = []
    for r in rows:
        key = (str(r[0]), str(r[1]))
        if key not in phase_by_key:
            continue
        # r =15 полей parent..depth; фаза (idx12) заменяется, + valid_at
        out.append(list(r[:12]) + [phase_by_key[key], r[13], r[14], "ASSERT"])
    cols = _LATTICE_COLS
    for i in range(0, len(out), 500):
        u.client.run(
            f"?[{cols}] <- $d :put coord_lattice{{{cols}}}",
            {"d": out[i:i + 500]})


# ── шаг 4.2: живая проводимость «нанопроволок» ─────────────────────────
def conductivity_cycle(u: HoloUniverse, boost: float = WIRE_BOOST,
                       lam: float = WIRE_LAMBDA, min_w: float = WIRE_MIN,
                       dt: float = 1.0,
                       now: Optional[float] = None) -> Dict[str, Any]:
    """Фоновый цикл: подтверждённые стыковки усиливают w, тупики остывают.

    Правило (КОНСПЕКТ, Сообщение 8): w(t+1) = w·e^(−λΔt),
    w < min_w → ребро удаляется (физическое отмирание шума).
    """
    ts = time.time() if now is None else float(now)
    unions_rows = u.client.run(
        "?[union_id, member_body_id] := "
        "*macro_union{union_id, member_body_id}")["rows"]
    by_u: Dict[str, List[str]] = {}
    for uid, member in unions_rows:
        by_u.setdefault(str(uid), []).append(str(member))

    boosted = 0
    for members in by_u.values():
        for a, b in itertools.combinations(sorted(set(members)), 2):
            got = u.client.run(
                "?[w, hits] := *living_edge{src: $s, field: $f, dst: $d, "
                "w, hits}", {"s": a, "f": WIRE_FIELD, "d": b})["rows"]
            if got:
                w, hits = float(got[0][0]), int(got[0][1])
            else:
                w, hits = 0.0, 0
            w = min(WIRE_MAX, w + float(boost))
            _put_wire(u, a, b, w, hits + 1, ts)
            boosted += 1

    # остывание всех нанопроволок
    wires = u.client.run(
        "?[src, dst, w] := *living_edge{src, field: $f, dst, w}",
        {"f": WIRE_FIELD})["rows"]
    cooled = removed = 0
    decay = math.exp(-float(lam) * float(dt))
    for src, dst, w in wires:
        w2 = float(w) * decay
        if w2 < float(min_w):
            u.client.rm("living_edge",
                        [{"src": src, "field": WIRE_FIELD, "dst": dst}])
            removed += 1
        else:
            _put_wire(u, str(src), str(dst), w2, None, ts, keep_hits=True)
            cooled += 1
    return {"boosted": boosted, "cooled": cooled, "removed": removed,
            "min_w": min_w}


def _put_wire(u: HoloUniverse, src: str, dst: str, w: float,
              hits: Optional[int], ts: float, keep_hits: bool = False) -> None:
    if keep_hits:
        got = u.client.run(
            "?[hits] := *living_edge{src: $s, field: $f, dst: $d, hits}",
            {"s": src, "f": WIRE_FIELD, "d": dst})["rows"]
        hits = int(got[0][0]) if got else 0
    cols = ("src, field, dst, status, t_scale, p_scale, e_scale, w, "
            "last_used, hits, level_z")
    u.client.run(
        f"?[{cols}] <- $d :put living_edge{{{cols}}}",
        {"d": [[src, WIRE_FIELD, dst, 1, "", "", "", float(w), float(ts),
                int(hits or 0), 0]]})


# ── CLI ────────────────────────────────────────────────────────────────
if __name__ == "__main__":  # pragma: no cover
    ap = argparse.ArgumentParser(description="pulsation: шаг 4 (ОТВЕТ-4)")
    ap.add_argument("--db", required=True, help="путь к living.db")
    ap.add_argument("--question", default=None, help="вопрос-триггер")
    ap.add_argument("--steps", type=int, default=PULSE_STEPS)
    args = ap.parse_args()
    u = HoloUniverse(args.db)
    u.ensure_schema()
    print(json.dumps(pulsate(u, question=args.question, steps=args.steps),
                     ensure_ascii=False, indent=1))
    print(json.dumps(conductivity_cycle(u),
                     ensure_ascii=False, indent=1))
