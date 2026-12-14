#!/usr/bin/env python3
"""matryoshka4/organism/mgua_exam.py — Этап Н5 «Садовник-2».

Концепт «Нано-нейросети» (docs/КОНЦЕПТ-НАНО-НЕЙРОСЕТИ.md), этап Н5 —
созидание во сне. Модули подсказок, вшитые в этот орган:

  * **МГУА Ивахненко (внешний экзамен)** — «предсказывает ли связь на
    незнакомой половине»: факты узла (все инцидентные рёбра) делятся
    пополам детерминированным crc32-сплитом (сортировка по хешу, через
    один — сбалансированно и воспроизводимо); правило первой половины
    (поле → большинство статусов, фолбэк — глобальное большинство)
    проверяется на второй, и наоборот; средняя точность = балл экзамена.
    Провал (< pass_score) = **затухание**: w всех рёбер узла ×fade
    (пол W_FLOOR), уже лежащие на полу — **удаление**; энергия узла ×fade.
    Экзаменуемость: ≥ min_facts рёбер и обе половины непусты.
  * **GraphTM / Машина Цетлина (клаузы)** — из статистики w живого графа
    растут читаемые формулы `ЕСЛИ—И—НЕ—ТО`: рёбра → 16 бинарных
    предикатов (w-пороги, шкалы Поспелова, свежесть, степени, частые
    поля), метка = «связь проводит (+1)». Обучение — закрытый принцип
    `TsetlinMachine` (не дублируем), честность — внешний критерий МГУА:
    стратифицированный сплит половинами (train A → test B и наоборот),
    публикуемая формула растёт на всех данных, а её точность — средняя
    двух половин. **МГУА строит, Цетлин формулирует.**

REST (blueprint `exam_bp`, зарегистрирован в neural_mesh):
  POST /api/nano/sleep/exam   {min_facts?, pass_score?, fade?}
  POST /api/nano/graph_tm     {epochs?, seed?, acc_min?, min_samples?}
"""

from __future__ import annotations

import time
import zlib
from collections import Counter
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
from flask import Blueprint, jsonify, request

try:  # оба стиля импорта (организм-путь / корень репо)
    from organism.living_graph import W_FLOOR, get_living_graph
    from organism.tsetlin_machine import TsetlinMachine
except ImportError:  # pragma: no cover
    from matryoshka4.organism.living_graph import W_FLOOR, get_living_graph
    from matryoshka4.organism.tsetlin_machine import TsetlinMachine

exam_bp = Blueprint("exam", __name__)

DAY = 86_400.0

# 16 предикатов GraphTM (в порядке битов X)
PRED_NAMES: List[str] = [
    "w≥0.5", "w≥0.75", "hits≥2",
    "время=после", "время=до", "время=иное",
    "место=контакт", "место=иное",
    "оценка=полезно", "оценка=опасно", "оценка=иное",
    "свежее<суток", "источник≥3связей", "приёмник≥3связей",
    "частое поле", "слабое w≤0.3",
]


# ── сплит пополам (МГУА) ────────────────────────────────────────────────
def _split(items: Sequence[Any],
           key_fn: Callable[[Any], str]) -> Tuple[List[Any], List[Any]]:
    """Детерминированный сплит пополам: сортировка по crc32, через один.

    Воспроизводим (в отличие от hash()), сбалансирован (|A|−|B| ≤ 1),
    без пересечений — классика split-half Ивахненко."""
    keyed = sorted(items,
                   key=lambda it: zlib.crc32(str(key_fn(it)).encode("utf-8")))
    return list(keyed[::2]), list(keyed[1::2])


def _rule_of(half: List[Dict[str, Any]]) -> Tuple[Dict[str, int], int]:
    """Правило половины: поле → большинство статусов + глобальный фолбэк."""
    counts: Dict[str, Dict[int, int]] = {}
    glob: Dict[int, int] = {}
    for e in half:
        counts.setdefault(e["field"], {}).setdefault(e["status"], 0)
        counts[e["field"]][e["status"]] += 1
        glob[e["status"]] = glob.get(e["status"], 0) + 1
    rule = {f: max(c.items(), key=lambda kv: (kv[1], kv[0]))[0]
            for f, c in counts.items()}
    fallback = max(glob.items(), key=lambda kv: (kv[1], kv[0]))[0] if glob else 0
    return rule, fallback


def _score_half(train: List[Dict[str, Any]],
                test: List[Dict[str, Any]]) -> float:
    """Доля рёбер тестовой половины, предсказанных правилом обученной."""
    rule, fallback = _rule_of(train)
    if not test:
        return 0.0
    ok = sum(1 for e in test
             if rule.get(e["field"], fallback) == e["status"])
    return ok / len(test)


def exam_score(edges: List[Dict[str, Any]]) -> Optional[float]:
    """Балл экзамена узла: среднее «A→B» и «B→A»; None — неэкзаменуем."""
    a, b = _split(edges, key_fn=lambda e: f"{e['src']}|{e['field']}|{e['dst']}")
    if not a or not b:
        return None
    return 0.5 * (_score_half(a, b) + _score_half(b, a))


def _incident_edges(graph) -> Dict[str, List[Dict[str, Any]]]:
    """Все инцидентные рёбра по узлам (в обе стороны, без петель-дублей)."""
    by_node: Dict[str, List[Dict[str, Any]]] = {}
    for r in graph._all_edges():
        e = {"src": r[0], "field": r[1], "dst": r[2], "status": int(r[3]),
             "scales": {"time": r[4], "place": r[5], "eval": r[6]},
             "w": float(r[7]), "last_used": float(r[8]), "hits": int(r[9]),
             "level_z": int(r[10]) if len(r) > 10 else -1}
        e["key"] = (e["src"], e["field"], e["dst"])
        by_node.setdefault(e["src"], []).append(e)
        if e["dst"] != e["src"]:
            by_node.setdefault(e["dst"], []).append(e)
    return by_node


# ── МГУА-экзамен ───────────────────────────────────────────────────────
def mgua_exam(graph=None, min_facts: int = 4, pass_score: float = 0.5,
              fade: float = 0.5) -> Dict[str, Any]:
    """Внешний экзамен МГУА по живому графу: провал → затухание/удаление."""
    t0 = time.perf_counter()
    if graph is None:
        graph = get_living_graph()
    by_node = _incident_edges(graph)
    scores: Dict[str, float] = {}
    skipped_lt = skipped_unsplit = 0
    for node, inc in by_node.items():
        if len(inc) < min_facts:
            skipped_lt += 1
            continue
        sc = exam_score(inc)
        if sc is None:
            skipped_unsplit += 1
            continue
        scores[node] = round(sc, 4)

    failed = sorted(n for n, s in scores.items() if s < pass_score)
    # затухание: рёбра провалившихся (одно ребро — один раз), на полу — удаление
    fade_edges: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    removed: List[Tuple[str, str, str]] = []
    for node in failed:
        for e in by_node.get(node, []):
            if e["key"] in fade_edges:
                continue
            if e["w"] <= W_FLOOR + 1e-9:
                removed.append(e["key"])
            else:
                fade_edges[e["key"]] = e
    rows = []
    for e in fade_edges.values():
        new_w = max(W_FLOOR, e["w"] * float(fade))
        rows.append([e["src"], e["field"], e["dst"], e["status"],
                     e["scales"]["time"], e["scales"]["place"],
                     e["scales"]["eval"], new_w, e["last_used"], e["hits"],
                     e.get("level_z", -1)])
    if rows:
        graph.client.run(
            "?[src, field, dst, status, t_scale, p_scale, e_scale, w, "
            "last_used, hits, level_z] <- $data :put living_edge {src, "
            "field, dst, status, t_scale, p_scale, e_scale, w, last_used, "
            "hits, level_z}",
            {"data": rows},
        )
    if removed:
        graph.client.run(
            "?[src, field, dst] <- $data :delete living_edge "
            "{src, field, dst}",
            {"data": [list(k) for k in removed]},
        )
    # энергия узлов-неудачников ×fade (затухание «жизни» узла)
    if failed:
        for nid in failed:
            rec = graph.get_node(nid)
            if rec is None:
                continue
            new_e = max(0.0, float(rec["energy"]) * float(fade))
            graph.client.run(
                "?[id, image, sense, hdc, lex, energy, archetype_id, "
                "polarity] <- $data :put living_node {id, image, sense, "
                "hdc, lex, energy, archetype_id, polarity}",
                {"data": [[nid, _dumps(rec["image"]), _dumps(rec["sense"]),
                           rec["hdc"], _dumps(rec["lex"]), new_e,
                           rec.get("archetype_id", "") or "",
                           float(rec.get("polarity", 0.0) or 0.0)]]},
            )
    return {
        "examined": len(scores),
        "passed": sum(1 for s in scores.values() if s >= pass_score),
        "faded_nodes": len(failed),
        "faded_edges": len(rows),
        "removed_edges": len(removed),
        "skipped_lt_facts": skipped_lt,
        "skipped_unsplit": skipped_unsplit,
        "scores": dict(sorted(scores.items(), key=lambda kv: kv[1])),
        "pass_score": pass_score,
        "ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def _dumps(v: Any) -> str:
    import json
    return json.dumps(v if v is not None else {}, ensure_ascii=False)


# ── GraphTM: образцы из статистики w ───────────────────────────────────
def edge_samples(graph) -> Tuple[np.ndarray, np.ndarray, List[str]]:
    """Рёбра → X (n,16) бинарных предикатов, y = «проводит (+1)», ключи."""
    edges = _incident_edges(graph)
    seen: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for inc in edges.values():
        for e in inc:
            seen[e["key"]] = e
    rows = list(seen.values())
    deg: Counter = Counter()
    freq: Counter = Counter()
    for e in rows:
        deg[e["src"]] += 1
        deg[e["dst"]] += 1
        freq[e["field"]] += 1
    top3 = {f for f, _ in freq.most_common(3)}
    now = time.time()
    X = np.zeros((len(rows), len(PRED_NAMES)), dtype=np.uint8)
    y = np.zeros(len(rows), dtype=np.uint8)
    keys: List[str] = []
    for i, e in enumerate(rows):
        s, w = e["scales"], e["w"]
        X[i] = [
            int(w >= 0.5), int(w >= 0.75), int(e["hits"] >= 2),
            int(s["time"] == "после"), int(s["time"] == "до"),
            int(s["time"] not in ("после", "до")),
            int(s["place"] == "контакт"), int(s["place"] != "контакт"),
            int(s["eval"] == "полезно"), int(s["eval"] == "опасно"),
            int(s["eval"] not in ("полезно", "опасно")),
            int(now - e["last_used"] < DAY),
            int(deg[e["src"]] >= 3), int(deg[e["dst"]] >= 3),
            int(e["field"] in top3), int(w <= 0.3),
        ]
        y[i] = int(e["status"] == 1)
        keys.append("|".join(e["key"]))
    return X, y, keys


def _strat_split(keys: List[str], y: np.ndarray) -> Tuple[List[int], List[int]]:
    """Стратифицированный сплит: внутри каждого класса по crc32 через один —
    обе половины содержат оба класса (внешний критерий на малых данных)."""
    a: List[int] = []
    b: List[int] = []
    for cls in (0, 1):
        idx = [i for i in range(len(y)) if int(y[i]) == cls]
        idx.sort(key=lambda i: zlib.crc32(keys[i].encode("utf-8")))
        a += idx[::2]
        b += idx[1::2]
    return a, b


def _readable_clauses(tm: TsetlinMachine) -> List[str]:
    """«ЕСЛИ … И … ТО связь проводит (+1)» из строк клависуль команды 1."""
    out: List[str] = []
    for s in tm.clause_strings(team=1):
        if s == "⊤" or "⊥" in s:
            continue
        lits = []
        for tok in s.split(" ∧ "):
            if tok.startswith("¬"):
                k = int(tok[1:].lstrip("x")) - 1
                lits.append(f"НЕ {PRED_NAMES[k]}")
            else:
                k = int(tok.lstrip("x")) - 1
                lits.append(PRED_NAMES[k])
        out.append(f"ЕСЛИ {' И '.join(lits)} ТО связь проводит (+1)")
    return out


def graph_tm(graph=None, epochs: int = 60, seed: int = 0,
             acc_min: float = 0.75, min_samples: int = 8,
             n_clauses: int = 8, s: float = 2.0, T: float = 8.0
             ) -> Dict[str, Any]:
    """МГУА строит (экзамен по половинам), Цетлин формулирует (клаузы)."""
    t0 = time.perf_counter()
    if graph is None:
        graph = get_living_graph()
    X, y, keys = edge_samples(graph)
    n = len(y)
    base = {"samples": n, "positives": int(y.sum()),
            "ms": round((time.perf_counter() - t0) * 1000, 2)}
    if n < min_samples:
        return {"status": "few_samples", "min_samples": min_samples, **base}
    if len(set(int(v) for v in y)) < 2:
        return {"status": "single_class", **base}
    a_idx, b_idx = _strat_split(keys, y)
    fold_accs: List[float] = []
    for tr, te in ((a_idx, b_idx), (b_idx, a_idx)):
        if not tr or not te or len(set(int(v) for v in y[tr])) < 2:
            continue
        tm = TsetlinMachine(n_bits=len(PRED_NAMES), n_clauses=n_clauses,
                            s=s, T=T, seed=seed)
        tm.partial_fit(X[tr], y[tr], epochs=epochs)
        fold_accs.append(float((tm.predict(X[te]) == y[te]).mean()))
    if not fold_accs:
        return {"status": "unstable_folds", **base}
    honest = float(np.mean(fold_accs))
    # публикуемая формула — на всех данных; честность — средняя половин
    tm = TsetlinMachine(n_bits=len(PRED_NAMES), n_clauses=n_clauses,
                        s=s, T=T, seed=seed)
    tm.partial_fit(X, y, epochs=epochs)
    clauses = _readable_clauses(tm)
    return {
        "status": "ok",
        "passed": bool(honest >= acc_min),
        "honest_acc": round(honest, 4),
        "fold_accs": [round(x, 4) for x in fold_accs],
        "acc_min": acc_min,
        "clauses": clauses,
        "n_clauses": len(clauses),
        "epochs": epochs,
        **base,
    }


# ── REST ────────────────────────────────────────────────────────────────
@exam_bp.route("/api/nano/sleep/exam", methods=["POST"])
def _exam_route():
    d = request.get_json(force=True, silent=True) or {}
    out = mgua_exam(
        min_facts=int(d.get("min_facts", 4)),
        pass_score=float(d.get("pass_score", 0.5)),
        fade=float(d.get("fade", 0.5)),
    )
    return jsonify(out)


@exam_bp.route("/api/nano/graph_tm", methods=["POST"])
def _graph_tm_route():
    d = request.get_json(force=True, silent=True) or {}
    out = graph_tm(
        epochs=int(d.get("epochs", 60)),
        seed=int(d.get("seed", 0)),
        acc_min=float(d.get("acc_min", 0.75)),
        min_samples=int(d.get("min_samples", 8)),
    )
    return jsonify(out)
