#!/usr/bin/env python3
"""matryoshka4/organism/hypothesis_dsm.py — Этап Н3 «Гипотезник».

Концепт «Нано-нейросети» (docs/КОНЦЕПТ-НАНО-НЕЙРОСЕТИ.md), этап Н3 —
честность при нехватке данных. Модули подсказок, вшитые в этот орган:

  * **ДСМ-метод Финна** — 4 шага на квазиаксиоматической базе (наш словарь):
    ① **индукция** — среди аналогов (HDC-джаккард ≥ 0.45) ищем частое
    `(Поле, Цель)` у их рёбер `+1`; ② **аналогия** — переносим найденный
    паттерн на неизвестный концепт; ③ **фальсификация** — если у концепта
    уже стоит `−1` с тем же Полем, гипотеза отбрасывается; ④ **маркировка** —
    выжившая идёт в ответ с честной пометкой «Предположение … (нет данных)»
    (трoичность Брусенцова: обещаем не более, чем знаем);
  * **SNN/STDP** — посев причинности: в потоке событий `А раньше Б`
    (Δt в окне 500 мс) связь накапливает `score += 1/(1+Δt)`; набравшие
    порог высаживаются в живой граф Н1 ребром `ПРЕДШЕСТВУЕТ` со статусом
    `0` — честно «неизвестно», пока не подтвердится; такие рёбра `spread`
    показывает в `unknown`, а ДСМ строит над ними гипотезы;
  * **мост в чат** — `abstain` в daisy больше не молчит в пустоту: если
    аналоги найдены, к ответу добавляется предложение-гипотеза
    (`offer()`), иначе текст не меняется.

REST (blueprint `dsm_bp`):
  POST /api/nano/hypothesis        {concept, top_k?, plant?}
  POST /api/nano/hypothesis/seed   {seq: [{t, concept}|str], plant?, window_ms?}
  GET  /api/nano/hypothesis/status
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from flask import Blueprint, jsonify, request

try:  # оба стиля импорта (организм-путь / корень репо)
    from organism.daisy_chat import encode_text, fold512
    from organism.living_graph import get_living_graph
except ImportError:  # pragma: no cover
    from matryoshka4.organism.daisy_chat import encode_text, fold512
    from matryoshka4.organism.living_graph import get_living_graph

dsm_bp = Blueprint("dsm", __name__)

MIN_JACCARD = 0.45   # связано (общие стемы) ~0.54–0.62; чужое ~0.30–0.33
STDP_WINDOW_MS = 500.0
STDP_MIN_SCORE = 0.002


def _jac(a: bytes, b: bytes) -> float:
    import numpy as np
    A = np.unpackbits(np.frombuffer(a, dtype=np.uint8))
    B = np.unpackbits(np.frombuffer(b, dtype=np.uint8))
    u = float(np.logical_or(A, B).sum())
    return float(np.logical_and(A, B).sum()) / u if u else 0.0


def concept_hdc(graph, concept: str) -> bytes:
    """Голограмма концепта: узел графа, иначе — кодовая книга daisy."""
    node = graph.get_node(concept)
    if node and node.get("hdc"):
        return bytes(node["hdc"])
    return fold512(encode_text(concept))


def analogues(graph, concept: str, top_k: int = 5) -> List[Dict[str, Any]]:
    """Ближайшие ЧУЖИЕ узлы по HDC-джаккарду (аналоги для индукции).

    Сравниваем и с голограммой узла (образ+смысл), и с голограммой-именем
    (fold512(encode(id))): образы в карточке разбавляют текст, имя — нет,
    берём максимум из двух."""
    res = graph.client.run("?[id, hdc] := *living_node{id, hdc}")
    hc = concept_hdc(graph, concept)
    out: List[Dict[str, Any]] = []
    for nid, hdc in res["rows"]:
        if nid == concept:
            continue
        j = max(_jac(hc, bytes(hdc)), _jac(hc, fold512(encode_text(str(nid)))))
        if j >= MIN_JACCARD:
            out.append({"id": nid, "jaccard": round(j, 4)})
    out.sort(key=lambda d: -d["jaccard"])
    return out[:top_k]


def hypothesize(graph, concept: str, top_k: int = 5,
                plant: bool = False) -> Dict[str, Any]:
    """ДСМ Финна: индукция → аналогия → фальсификация → маркировка."""
    concept = (concept or "").strip()
    if not concept:
        return {"status": "empty", "phrase": ""}
    ans = analogues(graph, concept, top_k=top_k)
    if not ans:
        return {"status": "no_analogues", "phrase": "", "analogue": []}

    # ① индукция: частые (Поле, Цель) у +1 рёбер аналогов
    votes: Dict[tuple, List[str]] = {}
    for a in ans:
        for e in graph.out_edges(a["id"], status=1):
            votes.setdefault((e["field"], e["dst"]), []).append(a["id"])
    if not votes:
        return {"status": "no_patterns", "phrase": "", "analogue": ans}
    (field, dst), voters = max(votes.items(), key=lambda kv: len(kv[1]))

    # ③ фальсификация: у концепта уже стоит −1 с тем же Полем → гипотеза мертва
    for e in graph.out_edges(concept, status=-1):
        if e["field"] == field:
            return {"status": "falsified", "phrase": "",
                    "field": field, "dst": dst, "counter": e,
                    "analogue": ans}

    # ② аналогия: кандидат переносится на концепт, статус честный — 0
    score = round(min(0.5, 0.2 + 0.1 * len(voters)), 3)
    if plant:
        graph.put_edge(concept, field, dst, status=0, w=score)
    phrase = (f"Предположение по аналогии с «{voters[0]}»: "
              f"{concept} —[{field}]→ {dst} (нет данных).")
    # ④ маркировка: статус 0 в ответе честно помечен
    return {"status": "hypothesis", "phrase": phrase, "field": field,
            "dst": dst, "score": score, "planted": bool(plant),
            "analogue": ans, "voters": voters}


def offer(concept: str) -> str:
    """Для abstain в daisy: предложение-гипотеза или пустая строка."""
    try:
        r = hypothesize(get_living_graph(), concept, plant=False)
        return r.get("phrase", "") if r.get("status") == "hypothesis" else ""
    except Exception:
        return ""


# ── STDP-посев причинности ──────────────────────────────────────────────
def stdp_candidates(seq: List[Dict[str, Any]],
                    window_ms: float = STDP_WINDOW_MS) -> List[Dict[str, Any]]:
    """Пары «А раньше Б» в окне: score += 1/(1+Δt) на каждое совпадение."""
    ev: List[tuple] = []
    for i, item in enumerate(seq):
        if isinstance(item, str):
            ev.append((float(i) * 100.0, item))
        else:
            ev.append((float(item.get("t", i * 100)),
                       str(item.get("concept", ""))))
    ev = sorted((t, c) for t, c in ev if c)  # хронология обязательна
    acc: Dict[tuple, float] = {}
    for i in range(len(ev)):
        for j in range(i + 1, len(ev)):
            dt = ev[j][0] - ev[i][0]
            if dt <= 0:
                continue
            if dt > window_ms:
                break  # по времени отсортировано — дальше только дальше
            key = (ev[i][1], ev[j][1])
            acc[key] = acc.get(key, 0.0) + 1.0 / (1.0 + dt)
    out = [{"src": a, "dst": b, "score": round(s, 5)}
           for (a, b), s in acc.items() if s >= STDP_MIN_SCORE]
    out.sort(key=lambda d: -d["score"])
    return out


def seed(graph, seq: List[Dict[str, Any]], plant: bool = True,
         window_ms: float = STDP_WINDOW_MS) -> Dict[str, Any]:
    """STDP-посев: набравшие score высаживаются рёбрами ПРЕДШЕСТВУЕТ (0)."""
    cands = stdp_candidates(seq, window_ms=window_ms)
    planted: List[str] = []
    if plant:
        for c in cands:
            graph.put_edge(c["src"], "ПРЕДШЕСТВУЕТ", c["dst"], status=0,
                           w=min(1.0, c["score"]))
            planted.append(f"{c['src']}→{c['dst']}")
    return {"candidates": cands, "planted": len(planted), "pairs": planted}


# ── REST ────────────────────────────────────────────────────────────────
@dsm_bp.route("/api/nano/hypothesis/demo", methods=["POST"])
def _hypo_demo():
    """Живое поле ДСМ: добрасывает недостающие «жар/тепло» (цепочка
    огня) и строит гипотезу — воспроизводимый смоук из чистого состояния."""
    d = request.get_json(force=True, silent=True) or {}
    g = get_living_graph()
    now = time.time()
    g.put_node("огонь", {"температура": "высокая", "свет": "яркий"},
               {"польза": "+1 тепло", "опасность": "+1 ожог"},
               {"слово": "огонь", "род": "муж"})
    g.put_node("жар", {"температура": "высокая", "суть": "жар огня"},
               {"польза": "+1 готовка", "опасность": "+1 ожог"},
               {"слово": "жар", "связь": "огонь даёт жар"})
    g.put_node("тепло", {"ощущение": "тепло", "источник": "огонь"},
               {"польза": "+1 жизнь"}, {"слово": "тепло", "связь": "жар даёт тепло"})
    g.put_edge("огонь", "ИЗДАЁТ", "жар", 1,
               {"time": "во время", "place": "пламя", "eval": "полезно"},
               0.8, now)
    g.put_edge("жар", "ПЕРЕДАЁТ", "тепло", 1,
               {"time": "после", "place": "контакт", "eval": "полезно"},
               0.7, now)
    t0 = time.perf_counter()
    out = hypothesize(g, str(d.get("concept", "огонь")),
                      top_k=int(d.get("top_k", 5)),
                      plant=bool(d.get("plant", False)))
    out["ms"] = round((time.perf_counter() - t0) * 1000, 2)
    out["seeded"] = ["жар", "тепло"]
    return jsonify(out)


@dsm_bp.route("/api/nano/hypothesis", methods=["POST"])
def _hypo():
    d = request.get_json(force=True, silent=True) or {}
    t0 = time.perf_counter()
    out = hypothesize(get_living_graph(), str(d.get("concept", "")),
                      top_k=int(d.get("top_k", 5)),
                      plant=bool(d.get("plant", False)))
    out["ms"] = round((time.perf_counter() - t0) * 1000, 2)
    return jsonify(out)


@dsm_bp.route("/api/nano/hypothesis/seed", methods=["POST"])
def _seed():
    d = request.get_json(force=True, silent=True) or {}
    seq = d.get("seq") or []
    out = seed(get_living_graph(), seq, plant=bool(d.get("plant", True)),
               window_ms=float(d.get("window_ms", STDP_WINDOW_MS)))
    return jsonify(out)


@dsm_bp.route("/api/nano/hypothesis/status", methods=["GET"])
def _status():
    g = get_living_graph()
    st = g.stats()
    return jsonify({
        "concept": ("Н3 «Гипотезник»: ДСМ Финна (индукция→аналогия→"
                    "фальсификация→маркировка) + STDP-посев ПРЕДШЕСТВУЕТ (0)"),
        "hypothesis_edges": st["status_hist"].get("0", 0),
        "min_jaccard": MIN_JACCARD,
        "stdp_window_ms": STDP_WINDOW_MS,
        "stdp_min_score": STDP_MIN_SCORE,
        "nodes": st["nodes"],
        "edges": st["edges"],
    })


def _main() -> None:  # pragma: no cover
    import json
    g = get_living_graph()
    print(json.dumps(hypothesize(g, "огонь жар", plant=False),
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":  # pragma: no cover
    _main()
