#!/usr/bin/env python3
"""matryoshka4/organism/nature_bridge.py — «Книжная память»: мосты между
этажами (концепт: изоморфизм Бонгарда–Богданова + сборка речи).

Вопрос человека (этаж Z ≥ 3) → структурный скелет (4D-вектор
[устойчивость, связность, давление, мощность]) → поиск природного
прототипа (Z ≤ 2, оба полюса созидательны, role-совпадение) → образный
ответ с источником-книгой и координатами (прозрачность!).

  * фильтры: природный атом не в карантине, sign(polarity) = +,
    косинус vec ≥ порога (0.55 по4D — малая размерность, порог честный);
  * роль-бонус: «ингрессия_мост» +0.2 (мосты стыкуют этажи);
  * если природного аналога нет — честный «Статус 0 (Брусенцов)».

REST (blueprint `book_bp`):
  POST /api/nano/bridge/answer {question} → {answer, bridge, coords}
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Tuple

from flask import jsonify, request

try:  # package mode
    from .belief_immune import get_belief_immune
    from .book_parser import lemmatize
    from .book_worldview import _vec_from_text, get_book_worldview
except ImportError:  # pragma: no cover — flat mode
    from belief_immune import get_belief_immune
    from book_parser import lemmatize
    from book_worldview import _vec_from_text, get_book_worldview

MIN_SIM = 0.55


def _cos(a: List[float], b: List[float]) -> float:
    num = sum(x * y for x, y in zip(a, b))
    da = math.sqrt(sum(x * x for x in a))
    db = math.sqrt(sum(x * x for x in b))
    if da == 0 or db == 0:
        return 0.0
    return num / (da * db)


def _nature_atoms(bw) -> List[Dict[str, Any]]:
    """Природные атомы (Z ≤ 2): vec, роль, полярность, без карантина."""
    res = bw.g.client.run(
        "?[id, image, sense] := *living_node{id, image, sense}")
    out = []
    for nid, image, sense in res["rows"]:
        try:
            import json
            img = json.loads(image) if isinstance(image, str) else image
            sen = json.loads(sense) if isinstance(sense, str) else sense
        except Exception:
            continue
        if int(img.get("z", 9)) <= 2 and not sen.get("quarantined") \
                and float(sen.get("polarity", 0)) >= 0:
            out.append({"id": nid, "vec": img.get("vec") or [0, 0, 0, 0],
                        "role": img.get("role", "граница"),
                        "z": int(img.get("z", 2)),
                        "polarity": float(sen.get("polarity", 0)),
                        "book": img.get("book", "")})
    return out


def find_bridge(question: str,
                top_k: int = 5) -> Tuple[Optional[Dict[str, Any]],
                                         List[Dict[str, Any]]]:
    """Вопрос → (лучший природный мост, кандидаты)."""
    bw = get_book_worldview()
    q_lemmas = set(lemmatize(question))
    # скелет вопроса: либо vec узлов базы по леммам, либо маркеры текста
    vecs: List[List[float]] = []
    matched: List[str] = []
    for lem in q_lemmas:
        node = bw.g.get_node(f"n:{lem}")
        if node and node["image"].get("vec"):
            vecs.append(node["image"]["vec"])
            matched.append(lem)
    if not vecs:
        vecs = [_vec_from_text(question)]

    immune = get_belief_immune()
    scored: List[Dict[str, Any]] = []
    for atom in _nature_atoms(bw):
        sim = max(_cos(v, atom["vec"]) for v in vecs)
        bonus = 0.2 if atom["role"] == "ингрессия_мост" else 0.0
        truth = immune.truth_weight(atom["id"])["weight"]
        score = sim + bonus + 0.1 * max(0.0, truth)
        if sim >= MIN_SIM:
            scored.append({**atom, "sim": round(sim, 4),
                           "score": round(score, 4)})
    scored.sort(key=lambda a: -a["score"])
    return (scored[0] if scored else None), scored[:top_k]


def _source_info(bridge: Dict[str, Any]) -> Dict[str, Any]:
    bw = get_book_worldview()
    res = bw.g.client.run(
        "?[title, chapter] := "
        "*chunk_word{lemma: $l, book_id: $b, idx: i}, "
        "*book_chunk{book_id: $b, idx: i, chapter}, "
        "*book{id: $b, title}",
        {"b": bridge["book"], "l": bridge["id"][2:]})
    title, chapter = "", ""
    if res["rows"]:
        title, chapter = res["rows"][0][0], res["rows"][0][1]
    # координаты сцены (прозрачность: X, Y, Z)
    res2 = bw.g.client.run(
        "?[x, y, z, role] := *scene_node{scene_id: $b, node_id: $n, "
        "x, y, z, role}", {"b": bridge["book"], "n": bridge["id"]})
    coords = None
    if res2["rows"]:
        r = res2["rows"][0]
        coords = {"x": round(float(r[0]), 3), "y": round(float(r[1]), 3),
                  "z": int(r[2]), "role": r[3]}
    # фрагмент-источник (микросцена с леммой)
    excerpt = ""
    res3 = bw.g.client.run(
        "?[idx] := *chunk_word{lemma: $l, book_id: $b, idx}",
        {"l": bridge["id"][2:], "b": bridge["book"]})
    if res3["rows"]:
        idx = int(res3["rows"][0][0])
        res4 = bw.g.client.run(
            "?[text] := *book_chunk{book_id: $b, idx: $i, text}",
            {"b": bridge["book"], "i": idx})
        if res4["rows"]:
            excerpt = str(res4["rows"][0][0])[:240]
    return {"book_title": title, "chapter": chapter, "coords": coords,
            "excerpt": excerpt}


def synthesize_answer(question: str) -> Dict[str, Any]:
    """Сборка ответа (Леонтьев: образ → программа высказывания)."""
    bridge, cands = find_bridge(question)
    if not bridge:
        return {
            "status": "hypothesis",
            "answer": ("Статус 0 (Брусенцов): в библиотеке пока нет "
                       "подтверждённых природных аналогов — загрузите "
                       "книгу о природе (слой nature) и повторите."),
            "bridge": None, "candidates": [],
        }
    info = _source_info(bridge)
    lemma = bridge["id"][2:]
    coords = info.get("coords") or {}
    z = coords.get("z", bridge.get("z", 2))
    role = coords.get("role", bridge.get("role", "граница"))
    excerpt = info.get("excerpt", "")
    book_title = info.get("book_title", "") or bridge.get("book", "")
    chapter = info.get("chapter", "")

    answer = (
        f"[Найдено пересечение смыслов | изоморфизм {bridge['sim']:.2f} | "
        f"роль: {role} | этаж Z={z}]\n"
        f"Ваш вопрос: «{question}».\n"
        f"Природный прототип (этаж Z≤2): «{lemma}» — {chapter}, "
        f"«{book_title}».\n"
        f"«{excerpt}»\n"
        f"Вывод: та же структура работает и в вашей ситуации — "
        f"мощность связи подтверждена самой природой, а не числом "
        f"повторяющих голосов."
    )
    return {"status": "law", "answer": answer,
            "bridge": {"atom": bridge["id"], "sim": bridge["sim"],
                       "role": role, "z": z, "book": bridge["book"],
                       "book_title": book_title, "chapter": chapter,
                       "coords": coords},
            "candidates": cands[1:]}


# ── REST ────────────────────────────────────────────────────────────────
try:
    from .book_parser import book_bp  # noqa: E402
except ImportError:  # pragma: no cover
    from book_parser import book_bp  # noqa: E402


@book_bp.route("/api/nano/bridge/answer", methods=["POST"])
def _bridge_answer():
    d = request.get_json(force=True, silent=True) or {}
    question = str(d.get("question", "")).strip()
    if not question:
        return jsonify({"error": "нужен question"}), 400
    return jsonify(synthesize_answer(question))


@book_bp.route("/api/nano/bridge/status", methods=["GET"])
def _bridge_status():
    return jsonify({
        "concept": ("изоморфизм Бонгарда: геометрия, а не слова; "
                    "оба полюса созидательны; роль-бонус за "
                    "ингрессию"),
        "min_sim": MIN_SIM,
    })
