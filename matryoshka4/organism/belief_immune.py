#!/usr/bin/env python3
"""matryoshka4/organism/belief_immune.py — «Книжная память»: иммунитет
разума (концепт сообщений 9–10: критический аудит + защита от «тирании
большинства»).

Три механизма поверх живого графа (living.db — единая память):

  1. **Детектор противоречий** (Брусенцов + Альтшуллер): коллизия
     `+1 ∧ −1` у одного узла → блокировка: все рёбра узла → status 0
     («обнаружено системное противоречие»); семантическая инверсия —
     destructive-глагол при +1 / constructive при −1 → тоже блок;
  2. **Карантин по происхождению** (Time Travel): у каждой записи есть
     `provenance {subject, book_id => axiom_id}` (составной ключ: книги
     делят атомы и не затирают друг другу принадлежность);
     провокация аксиомы →
     рекурсивный обход дочерних узлов по рёбрам → их рёбра в status 0,
     сам факт — в `immune_memory` (структурный рисунок Бонгарда);
  3. **Вес истины** (Кузнецов + логическая чистота):
     `Вес(F) = S_природа × sign(ΔP) × 1/(1 + противоречий)` —
     счётчика популярности нет: этаж Природы (Z ≤ 2) главнее толпы.

REST (blueprint `book_bp`):
  POST /api/nano/immune/check    {node_id}
  POST /api/nano/immune/quarantine {axiom_id}
  GET  /api/nano/immune/memory
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from flask import jsonify, request

try:  # package mode
    from .book_worldview import CONSTRUCTIVE, DESTRUCTIVE
    from .living_graph import get_living_graph
except ImportError:  # pragma: no cover — flat mode
    from book_worldview import CONSTRUCTIVE, DESTRUCTIVE
    from living_graph import get_living_graph


class BeliefImmune:
    """Критический аудит: коллизии, карантин, вес истины."""

    def __init__(self, graph=None):
        self.g = graph or get_living_graph()

    # ── 1. детектор противоречий ───────────────────────────────────────
    def _incident_edges(self, node_id: str) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        res = self.g.client.run(
            "?[field, dst, status, e_scale, w] := "
            "*living_edge{src: $id, field, dst, status, e_scale, w}",
            {"id": node_id})
        for r in res["rows"]:
            out.append({"src": node_id, "field": r[0], "dst": r[1],
                        "status": int(r[2]), "eval": r[3], "w": float(r[4]),
                        "dir": "out"})
        res = self.g.client.run(
            "?[src, field, status, e_scale, w] := "
            "*living_edge{dst: $id, src, field, status, e_scale, w}",
            {"id": node_id})
        for r in res["rows"]:
            out.append({"src": r[0], "field": r[1], "dst": node_id,
                        "status": int(r[2]), "eval": r[3], "w": float(r[4]),
                        "dir": "in"})
        return out

    def detect_contradiction(self, node_id: str,
                             block: bool = True) -> Dict[str, Any]:
        """Коллизия +1∧−1 и семантическая инверсия → блок (все рёбра 0)."""
        edges = self._incident_edges(node_id)
        signs = {e["status"] for e in edges}
        collisions: List[str] = []
        if 1 in signs and -1 in signs:
            collisions.append("коллизия +1∧−1 (Брусенцов): правило А "
                              "требует действовать, правило Б — обойти")

        inverted: List[str] = []
        for e in edges:
            f = str(e["field"])
            if e["status"] == 1 and any(m in f for m in DESTRUCTIVE):
                inverted.append(f"семантическая инверсия: '{f}' "
                                "(разрушение) помечена +1")
            if e["status"] == -1 and any(m in f for m in CONSTRUCTIVE):
                inverted.append(f"семантическая инверсия: '{f}' "
                                "(созидание) помечена −1")

        blocked = bool(collisions or inverted)
        if blocked and block:
            for e in edges:
                if e["status"] != 0:
                    self._set_edge_status(e["src"], e["field"], e["dst"], 0)
            node = self.g.get_node(node_id)
            if node:
                node["sense"]["contradiction"] = True
                node["sense"]["polarity"] = 0.0
                self.g.put_node(node_id, image=node["image"],
                                sense=node["sense"], hdc=node["hdc"])
        return {"node": node_id, "blocked": blocked,
                "collisions": collisions, "inverted": inverted,
                "edges": len(edges)}

    def _set_edge_status(self, src: str, field: str, dst: str,
                         status: int) -> None:
        cur = self.g.get_edge(src, field, dst)
        if not cur:
            return
        self.g.put_edge(src, field, dst, status=status,
                        scales=cur.get("scales"), w=cur.get("w", 0.5))

    # ── 2. карантин по происхождению (Time Travel) ─────────────────────
    def quarantine(self, axiom_id: str,
                   max_depth: int = 6) -> Dict[str, Any]:
        """Провокация аксиомы → дочерние узлы (обход по рёбрам) → status 0."""
        res = self.g.client.run(
            "?[subject] := *provenance{axiom_id: $a, subject}",
            {"a": axiom_id})
        roots = [r[0] for r in res["rows"] if str(r[0]).startswith("n:")
                 and "|" not in str(r[0])]

        seen: set = set()
        queue = list(roots)
        depth = {r: 0 for r in roots}
        quarantined_nodes: List[str] = []
        quarantined_edges = 0
        roles: List[str] = []
        signs: List[int] = []

        while queue and len(seen) < 500:
            nid = queue.pop(0)
            if nid in seen:
                continue
            seen.add(nid)
            if depth.get(nid, 0) > max_depth:
                continue
            # блокируем рёбра узла
            for e in self._incident_edges(nid):
                if e["status"] != 0:
                    self._set_edge_status(e["src"], e["field"], e["dst"], 0)
                    quarantined_edges += 1
            node = self.g.get_node(nid)
            if node:
                node["sense"]["quarantined"] = True
                self.g.put_node(nid, image=node["image"],
                                sense=node["sense"], hdc=node["hdc"])
                roles.append(str(node["image"].get("role", "?")))
                signs.append(int(node["sense"].get("polarity", 0) < 0))
                quarantined_nodes.append(nid)
            # дочерние: исходящие рёбра
            res2 = self.g.client.run(
                "?[dst] := *living_edge{src: $id, dst}", {"id": nid})
            for r in res2["rows"]:
                if r[0] not in seen:
                    queue.append(r[0])
                    depth[r[0]] = depth.get(nid, 0) + 1

        # иммунная память: структурный рисунок (Бонгард)
        pattern = "|".join(sorted(set(roles))) + "#" + "".join(
            map(str, sorted(set(signs))))
        try:
            self.g.client.run(
                "?[pattern, note, at] <- $data "
                ":put immune_memory {pattern, note, at}",
                {"data": [[pattern,
                           f"аксиома {axiom_id}: карантин "
                           f"{len(quarantined_nodes)} узлов",
                           time.time()]]})
        except Exception:
            pass
        return {"axiom": axiom_id, "nodes": len(quarantined_nodes),
                "edges": quarantined_edges, "pattern": pattern,
                "quarantined": quarantined_nodes[:20]}

    # ── 3. вес истины (без счётчика популярности) ──────────────────────
    def truth_weight(self, node_id: str) -> Dict[str, Any]:
        """Вес = S_природа × sign(ΔP) × 1/(1+противоречий)."""
        node = self.g.get_node(node_id)
        if not node:
            return {"error": "нет узла", "node": node_id}
        z = int(node["image"].get("z", 3))
        pol = float(node["sense"].get("polarity", 0.0))

        # S_природа: подтверждение на этаже природы (Z ≤ 2)
        s_nature = 0.0
        if z <= 2:
            s_nature = 0.7
        for e in self._incident_edges(node_id):
            if e["status"] != 1:
                continue
            other = e["dst"] if e["dir"] == "out" else e["src"]
            on = self.g.get_node(other)
            if on and int(on["image"].get("z", 9)) <= 2:
                s_nature = 1.0
                break
        if node["sense"].get("quarantined"):
            s_nature = 0.0

        sign_p = 1 if pol >= 0 else -1
        # логическая чистота: число конфликтующих пар +1/−1 у узла
        statuses = [e["status"] for e in self._incident_edges(node_id)]
        contradictions = 1 if (1 in statuses and -1 in statuses) else 0
        if node["sense"].get("contradiction"):
            contradictions = max(contradictions, 1)

        weight = s_nature * sign_p * (1.0 / (1.0 + contradictions))
        return {"node": node_id, "z": z, "S_nature": s_nature,
                "sign_P": sign_p, "contradictions": contradictions,
                "weight": round(weight, 4)}

    def ternary_truth(self, node_id: str,
                      provenance_type: str = "heuristic"
                      ) -> Dict[str, Any]:
        """Троичная проекция поверх вещественного truth (№151,
        PROV-CRED-идея): +1 подтверждён / 0 неопределён / −1
        опровергнут. Вещественный weight НЕ меняется — это
        представление для запросов и отображения."""
        tw = self.truth_weight(node_id)
        if "weight" not in tw:
            return tw
        w = float(tw["weight"])
        if tw.get("quarantined") or tw.get("S_nature", 1) == 0.0:
            ternary = -1
        elif w >= 0.5:
            ternary = 1
        elif w <= -0.35:
            ternary = -1
        else:
            ternary = 0
        return {"node": node_id, "ternary": ternary,
                "weight": w, "provenance_type": provenance_type,
                "z": tw.get("z")}


_DEFAULT: Optional[BeliefImmune] = None


def get_belief_immune() -> BeliefImmune:
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = BeliefImmune()
    return _DEFAULT


# ── REST ────────────────────────────────────────────────────────────────
try:
    from .book_parser import book_bp  # noqa: E402
except ImportError:  # pragma: no cover
    from book_parser import book_bp  # noqa: E402


@book_bp.route("/api/nano/immune/check", methods=["POST"])
def _immune_check():
    d = request.get_json(force=True, silent=True) or {}
    node_id = str(d.get("node_id", ""))
    if not node_id:
        return jsonify({"error": "нужен node_id"}), 400
    return jsonify(get_belief_immune().detect_contradiction(node_id))


@book_bp.route("/api/nano/immune/truth", methods=["POST"])
def _immune_truth():
    d = request.get_json(force=True, silent=True) or {}
    node_id = str(d.get("node_id", ""))
    if not node_id:
        return jsonify({"error": "нужен node_id"}), 400
    out = dict(get_belief_immune().truth_weight(node_id))
    try:
        out.update(get_belief_immune().ternary_truth(node_id))
    except Exception:  # noqa: BLE001
        pass
    return jsonify(out)


@book_bp.route("/api/nano/immune/quarantine", methods=["POST"])
def _immune_quarantine():
    d = request.get_json(force=True, silent=True) or {}
    axiom_id = str(d.get("axiom_id", ""))
    if not axiom_id:
        return jsonify({"error": "нужен axiom_id"}), 400
    return jsonify(get_belief_immune().quarantine(axiom_id))


@book_bp.route("/api/nano/immune/memory", methods=["GET"])
def _immune_memory():
    res = get_belief_immune().g.client.run(
        "?[pattern, note, at] := *immune_memory{pattern, note, at}")
    return jsonify({"memory": [
        {"pattern": r[0], "note": r[1], "at": r[2]} for r in res["rows"]]})
