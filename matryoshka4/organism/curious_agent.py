#!/usr/bin/env python3
"""matryoshka4/organism/curious_agent.py — «Книжная память»: автономный
агент любопытства (концепт сообщения 7: голод → запрос → осмысление →
карантин → закон).

Цикл (Фристон × Брусенцов × Анохин × ДСМ × МГУА):

  1. **Голод** (свободная энергия F): для узла нет природного моста →
     F = 1.0 (нужен самостоятельный поиск);
  2. **Запрос** (акцептор Анохина): «раздевание» ситуации до
     структурного скелета — маркерные семейства vec → ключевые леммы
     (в лесу нет «стартапов» — ищем «симбиоз/устойчивость/давление»);
  3. **Поиск** (реальный, не заглушка): обратный индекс `chunk_word` →
     микросцены `book_chunk` природных слоёв (nature/science/foundation);
  4. **Осмысление** (Кузнецов × Ганди): маркеры созидания/разрушения →
     новое знание сначала в **карантин status = 0**;
  5. **Проверка TRM**: косинус vec ≥ 0.90 → мост получает
     **+1 («изоморфен_закону_природы»)**, иначе остаётся 0.

REST (blueprint `book_bp`):
  POST /api/nano/agent/step {node_id}
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from flask import jsonify, request

try:  # package mode
    from .book_parser import lemmatize
    from .book_worldview import (CONSTRUCTIVE, DESTRUCTIVE,
                                 _vec_from_text, get_book_worldview)
    from .nature_bridge import _cos, find_bridge
except ImportError:  # pragma: no cover — flat mode
    from book_parser import lemmatize
    from book_worldview import (CONSTRUCTIVE, DESTRUCTIVE,
                                _vec_from_text, get_book_worldview)
    from nature_bridge import _cos, find_bridge

NATURE_LAYERS = ("nature", "science", "foundation")
TRM_SIM = 0.90
HUNGER_SIM = 0.55  # ниже этого моста нет → голод

# семейства маркеров → поисковые ключи (структурный скелет запроса)
_MARKER_KEYS = (
    ("connect", ["симбиоз", "обмен", "вместе", "связь", "взаимопомощь",
                 "сотрудничество", "сплетение"]),
    ("press", ["выживание", "устойчивость", "адаптация", "дефицит",
               "давление", "мороз", "засуха"]),
    ("stable", ["устойчивость", "прочность", "корень", "опора"]),
    ("power", ["рост", "множение", "живучесть"]),
)


class CuriousAgent:
    """Информационный голод → поиск природного прототипа → закон/карантин."""

    def __init__(self, graph=None):
        self.bw = get_book_worldview()
        self.g = self.bw.g if graph is None else graph

    # ── 1. голод ───────────────────────────────────────────────────────
    def hunger(self, node_id: str) -> Dict[str, Any]:
        bridge, _ = find_bridge(self._node_question(node_id))
        if bridge and bridge["sim"] >= HUNGER_SIM:
            return {"F": 0.0, "bridge": bridge["id"],
                    "sim": bridge["sim"]}
        return {"F": 1.0, "bridge": None, "sim": 0.0}

    def _node_question(self, node_id: str) -> str:
        node = self.g.get_node(node_id)
        if not node:
            return node_id
        parts = [node_id]
        parts += [str(v) for v in node["image"].items()]
        return " ".join(f"{k} {v}" for k, v in node["image"].items())

    # ── 2. структурный запрос (акцептор Анохина) ───────────────────────
    def formulate(self, node_id: str) -> Dict[str, Any]:
        node = self.g.get_node(node_id)
        vec = (node["image"].get("vec") if node else None) or [0, 0, 0, 0]
        keys: List[str] = []
        for i, (name, words) in enumerate(_MARKER_KEYS):
            if i < len(vec) and vec[i] >= 0.4:
                keys += words
        if not keys:
            keys = ["устойчивость", "выживание"]
        return {"source_entity": node_id, "vec": vec, "query_terms": keys}

    # ── 3. реальный поиск по микросценам природных слоёв ───────────────
    def fetch(self, query: Dict[str, Any]) -> List[Dict[str, Any]]:
        hits: List[Dict[str, Any]] = []
        seen_idx: set = set()
        for term in query["query_terms"]:
            for lem in lemmatize(term):
                res = self.g.client.run(
                    "?[book_id, idx] := *chunk_word{lemma: $l, book_id, idx}",
                    {"l": lem})
                for book_id, idx in res["rows"]:
                    if str(book_id) not in {
                            b["id"] for b in self.bw.library()
                            if b["layer"] in NATURE_LAYERS}:
                        continue
                    key = (book_id, idx)
                    if key in seen_idx:
                        continue
                    seen_idx.add(key)
                    res2 = self.g.client.run(
                        "?[text, chapter] := *book_chunk{book_id: $b, "
                        "idx: $i, text, chapter}",
                        {"b": book_id, "i": int(idx)})
                    if res2["rows"]:
                        hits.append({"book": book_id, "idx": int(idx),
                                     "text": str(res2["rows"][0][0]),
                                     "chapter": str(res2["rows"][0][1]),
                                     "term": term})
                if len(hits) >= 6:
                    break
            if len(hits) >= 6:
                break
        return hits[:6]

    # ── 4. осмысление + этический фильтр (карантин 0) ──────────────────
    def comprehend(self, hit: Dict[str, Any]) -> Dict[str, Any]:
        lemmas = lemmatize(hit["text"])
        pos = sum(1 for l in lemmas if l in CONSTRUCTIVE)
        neg = sum(1 for l in lemmas if l in DESTRUCTIVE)
        if neg > pos:
            return {"status": -1, "polarity": -0.8,
                    "route": "табу (Ахимса)"}
        polarity = min(1.0, 0.5 + 0.1 * pos) if pos else 0.2
        return {"status": 0, "polarity": round(polarity, 2),
                "route": "карантин (Брусенцов): ждёт проверки TRM",
                "vec": _vec_from_text(hit["text"])}

    # ── 5. цикл TRM: кристаллизация или отбраковка ─────────────────────
    def step(self, node_id: str) -> Dict[str, Any]:
        t0 = time.perf_counter()
        h = self.hunger(node_id)
        if h["F"] < 0.5:
            return {"status": "sated", "node": node_id, "F": h["F"],
                    "bridge": h["bridge"], "sim": h["sim"]}

        q = self.formulate(node_id)
        hits = self.fetch(q)
        if not hits:
            return {"status": "hunger", "node": node_id, "F": 1.0,
                    "query": q["query_terms"], "fetched": 0,
                    "note": "в природных слоях библиотеки нет "
                            "подходящих микросцен — нужна новая книга"}

        node = self.g.get_node(node_id)
        vec_t = (node["image"].get("vec") if node else None) or q["vec"]

        best: Optional[Dict[str, Any]] = None
        examined = 0
        for hit in hits:
            examined += 1
            comp = self.comprehend(hit)
            if comp["status"] == -1:
                continue  # табу даже не рассматривается
            # TRM: косинус с целью ≥ 0.90 → закон (+1), иначе 0
            sim = _cos(vec_t, comp["vec"])
            if sim >= TRM_SIM:
                best = {"hit": hit, "sim": round(sim, 4),
                        "polarity": comp["polarity"]}
                break
            if best is None or sim > best.get("sim", -1):
                best = {"hit": hit, "sim": round(sim, 4),
                        "polarity": comp["polarity"], "weak": True}

        if best and not best.get("weak"):
            # подтверждено: ребро-мост +1 («изоморфен закону природы»)
            nat_lem = lemmatize(best["hit"]["text"])
            target = f"n:{nat_lem[0]}" if nat_lem else "n:природа"
            if not self.g.get_node(target):
                target = None
            if target:
                try:
                    self.g.put_edge(node_id, "изоморфен_закону_природы",
                                    target, status=1,
                                    scales={"time": best["hit"]["chapter"],
                                            "place": best["hit"]["book"],
                                            "eval": f"{best['polarity']:+.1f}"},
                                    w=round(0.92 * best["sim"], 2))
                except Exception:
                    pass
            return {"status": "law", "node": node_id, "F": 1.0,
                    "examined": examined, "bridge": target,
                    "sim": best["sim"],
                    "source": best["hit"]["book"],
                    "text": best["hit"]["text"][:200],
                    "ms": round((time.perf_counter() - t0) * 1000, 1)}

        return {"status": "hypothesis", "node": node_id, "F": 1.0,
                "examined": examined,
                "sim": (best or {}).get("sim"),
                "note": "не прошёл изоморфизм TRM — остался в статусе 0",
                "ms": round((time.perf_counter() - t0) * 1000, 1)}


_DEFAULT: Optional[CuriousAgent] = None


def get_curious_agent() -> CuriousAgent:
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = CuriousAgent()
    return _DEFAULT


# ── REST ────────────────────────────────────────────────────────────────
try:
    from .book_parser import book_bp  # noqa: E402
except ImportError:  # pragma: no cover
    from book_parser import book_bp  # noqa: E402


@book_bp.route("/api/nano/agent/step", methods=["POST"])
def _agent_step():
    d = request.get_json(force=True, silent=True) or {}
    node_id = str(d.get("node_id", "")).strip()
    if not node_id:
        return jsonify({"error": "нужен node_id"}), 400
    if not node_id.startswith("n:"):
        node_id = "n:" + node_id
    return jsonify(get_curious_agent().step(node_id))


@book_bp.route("/api/nano/agent/status", methods=["GET"])
def _agent_status():
    return jsonify({
        "concept": ("голод Фристона → структурный запрос Анохина → "
                    "реальный поиск по chunk_word → карантин 0 → "
                    "TRM ≥ 0.90 → закон +1"),
        "trm_sim": TRM_SIM, "nature_layers": list(NATURE_LAYERS),
    })
