#!/usr/bin/env python3
"""
cartograph.py — картографическая система организма.

Ставит в проект маршруты, планы движения и логистику:

- **карта**  — граф поверх объектов space4d: узлы = объекты (сервисы,
  пчёлы, грузы), рёбра = соседство (≤ max_edge шагов), разрывы
  компонент связываются ближайшей парой («мост») — карта всегда связна;
- **план движения** — кратчайший путь A* по графу (эвклидова эвристика
  по координатам узлов — допустима, веса рёбер = евклидовы);
- **логистика** — оптимальный обход точек: матрица графовых расстояний
  + OR-Tools (TSP, PATH_CHEAPEST_ARC); при недоступности OR-Tools —
  ближайший сосед (fallback).

Выбор системы (сравнение, 2026): OSM-движки (OSRM / Valhalla /
GraphHopper / OpenRouteService) — мощные, но под реальную географию:
им нужен дамп OpenStreetMap (в песочнице недоступен) и координаты
lat/lon, а у организма абстрактное поле ±1 000 000 шагов (space4d).
Поэтому картография проекта: NetworkX (граф + A*) + OR-Tools
(логистика). OSM-движки подключим, когда у объектов появятся
настоящие геокоординаты (тогда OSRM — маршруты, Valhalla — грузовики).
"""

import hashlib
import json
import threading

import networkx as nx
import numpy as np
from flask import Blueprint, jsonify, request

try:
    from organism.hdc_semantic_space import pack_trits
except ImportError:
    from hdc_semantic_space import pack_trits

try:
    from organism.space4d import _OBJECTS as _S4D_OBJECTS
    from organism.space4d import _dist as _s4d_dist
except ImportError:  # прямой запуск из каталога organism/
    from space4d import _OBJECTS as _S4D_OBJECTS
    from space4d import _dist as _s4d_dist

cartograph_bp = Blueprint("cartograph", __name__)

_LOCK = threading.Lock()

DEFAULT_MAX_EDGE = 600_000   # порог соседства, шагов (600 км при шаге 1 м)

_MAP_CACHE: dict = {"graph": None, "built": 0.0, "max_edge": None}


# ------------------------------------------------------------------- карта
def build_map(max_edge: int = DEFAULT_MAX_EDGE) -> nx.Graph:
    """Граф поверх объектов space4d.

    1. Узел = каждый объект (id, координаты, имя).
    2. Ребро = пара объектов на расстоянии ≤ max_edge (вес = расстояние).
    3. Если граф разбился на компоненты — соединяем ближайшей парой
       объектов из разных компонент (мост), пока не станет связным:
       маршрут существует между ЛЮБЫМИ двумя точками карты.
    """
    snapshot = [dict(o) for o in list(_S4D_OBJECTS.values())]
    g = nx.Graph()
    for o in snapshot:
        g.add_node(o["id"], x=o["x"], y=o["y"], z=o["z"],
                   name=o.get("name") or o["id"])

    ids = [o["id"] for o in snapshot]
    for i in range(len(snapshot)):
        for j in range(i + 1, len(snapshot)):
            d = _s4d_dist(snapshot[i], snapshot[j])
            if d <= max_edge:
                g.add_edge(ids[i], ids[j], weight=d)

    # мосты: связываем компоненты связности ближайшей парой
    comps = [set(c) for c in nx.connected_components(g)]
    by_id = {o["id"]: o for o in snapshot}
    while len(comps) > 1:
        best = None
        for a in range(len(comps)):
            for b in range(a + 1, len(comps)):
                for ia in comps[a]:
                    for ib in comps[b]:
                        d = _s4d_dist(by_id[ia], by_id[ib])
                        if best is None or d < best[0]:
                            best = (d, ia, ib, a, b)
        d, ia, ib, a, b = best
        g.add_edge(ia, ib, weight=d, bridge=True)
        merged = comps[a] | comps[b]
        comps = [c for k, c in enumerate(comps) if k not in (a, b)] + [merged]

    return g


def get_map(force: bool = False) -> nx.Graph:
    with _LOCK:
        g = _MAP_CACHE.get("graph")
        if g is None or force:
            g = build_map()
            _MAP_CACHE.update(graph=g, built=0.0, max_edge=DEFAULT_MAX_EDGE)
        return g


# ------------------------------------------------------------- план движения
def plan(src: str, dst: str, g: nx.Graph | None = None) -> dict:
    """Кратчайший путь A* между двумя объектами карты."""
    g = g if g is not None else get_map()
    if src not in g:
        raise KeyError(f"объект '{src}' не на карте")
    if dst not in g:
        raise KeyError(f"объект '{dst}' не на карте")

    def heuristic(u, v):
        nu, nv = g.nodes[u], g.nodes[v]
        dx = nu["x"] - nv["x"]
        dy = nu["y"] - nv["y"]
        dz = nu["z"] - nv["z"]
        return (dx * dx + dy * dy + dz * dz) ** 0.5

    path = nx.astar_path(g, src, dst, weight="weight", heuristic=heuristic)
    distance = sum(g[path[i]][path[i + 1]]["weight"] for i in range(len(path) - 1))
    waypoints = [{"id": n, "x": g.nodes[n]["x"], "y": g.nodes[n]["y"],
                  "z": g.nodes[n]["z"], "name": g.nodes[n]["name"]}
                 for n in path]
    bridges = [f"{path[i]}->{path[i + 1]}" for i in range(len(path) - 1)
               if g[path[i]][path[i + 1]].get("bridge")]
    return {"path": path, "hops": len(path) - 1,
            "distance": round(distance, 1),
            "distance_km_if_step_1m": round(distance / 1000.0, 3),
            "waypoints": waypoints, "bridges": bridges}


# ----------------------------------------------------------------- логистика
def logistics(stops: list, g: nx.Graph | None = None) -> dict:
    """Оптимальный обход точек (TSP по матрице графовых расстояний).

    Матрица расстояний — графовые (не прямые): учитывает карту, мосты
    и запрещённые пары. Решатель — OR-Tools (PATH_CHEAPEST_ARC);
    fallback — обход ближайшим соседом.
    """
    g = g if g is not None else get_map()
    for s in stops:
        if s not in g:
            raise KeyError(f"точка '{s}' не на карте")
    n = len(stops)
    if n == 0:
        raise ValueError("нет точек для маршрута")
    if n == 1:
        return {"order": list(stops), "total_distance": 0.0,
                "solver": "single", "matrix": [[0]]}

    matrix = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            if i != j:
                matrix[i][j] = nx.shortest_path_length(
                    g, stops[i], stops[j], weight="weight")

    solver_name = "nearest-neighbor"
    order_idx = None
    try:
        from ortools.constraint_solver import pywrapcp, routing_enums_pb2
        manager = pywrapcp.RoutingIndexManager(n, 1, 0)
        routing = pywrapcp.RoutingModel(manager)

        def transit_cb(from_idx, to_idx):
            return int(matrix[manager.IndexToNode(from_idx)]
                       [manager.IndexToNode(to_idx)] * 10)

        cb_idx = routing.RegisterTransitCallback(transit_cb)
        routing.SetArcCostEvaluatorOfAllVehicles(cb_idx)
        params = pywrapcp.DefaultRoutingSearchParameters()
        params.first_solution_strategy = (
            routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC)
        solution = routing.SolveWithParameters(params)
        if solution:
            order_idx, cur = [], routing.Start(0)
            while not routing.IsEnd(cur):
                order_idx.append(manager.IndexToNode(cur))
                cur = solution.Value(routing.NextVar(cur))
            solver_name = "OR-Tools"
    except Exception:
        order_idx = None

    if order_idx is None:                      # fallback: ближайший сосед
        order_idx, used, cur = [0], {0}, 0
        while len(used) < n:
            nxt = min((j for j in range(n) if j not in used),
                      key=lambda j: matrix[cur][j])
            order_idx.append(nxt)
            used.add(nxt)
            cur = nxt

    order = [stops[i] for i in order_idx]
    total = sum(matrix[order_idx[k]][order_idx[(k + 1) % n]]
                for k in range(n))
    return {"order": order, "total_distance": round(total, 1),
            "total_km_if_step_1m": round(total / 1000.0, 3),
            "solver": solver_name,
            "matrix": [[round(x, 1) for x in row] for row in matrix]}


# ------------------------------------------------- карта-карточка (текст 5)
def map_card(g: nx.Graph | None = None) -> dict:
    """Сверхсжатая карта для передачи по радиоканалу (Collaborative SLAM).

    Вместо «сырой» карты (полные объекты с плавающими точками, метками
    времени) — компактный JSON (целые координаты, индексы рёбер) плюс
    отпечаток карты в нано-коде: SHA-256 компакта -> 64 трита -> hex
    (32 байта) через pack_trits. Два дрона с одним местом получают
    одинаковый отпечаток — «визуальное совпадение» для стыковки.
    """
    g = g if g is not None else get_map()
    nodes = sorted(g.nodes())
    idx = {n: i for i, n in enumerate(nodes)}

    full_objs = [dict(_S4D_OBJECTS[n]) for n in nodes if n in _S4D_OBJECTS]
    raw = json.dumps(full_objs, ensure_ascii=False, sort_keys=True,
                     default=str)

    compact_payload = {
        "n": [[n, int(g.nodes[n]["x"]), int(g.nodes[n]["y"]),
               int(g.nodes[n]["z"])] for n in nodes],
        "e": [[idx[u], idx[v], int(d["weight"])]
              for u, v, d in sorted(g.edges(data=True),
                                    key=lambda e: (idx[e[0]], idx[e[1]]))],
    }
    compact = json.dumps(compact_payload, ensure_ascii=False,
                         separators=(",", ":"), sort_keys=True)

    digest = hashlib.sha256(compact.encode("utf-8")).digest()
    bits = []
    for byte in digest[:8]:                 # 64 бита -> 64 трита
        for k in range(8):
            bits.append(1 if (byte >> k) & 1 else -1)
    card = pack_trits(bits)                 # 64 трита -> 32 hex

    return {
        "card": card, "card_bytes": len(card),
        "json_full_bytes": len(raw.encode("utf-8")),
        "json_compact_bytes": len(compact.encode("utf-8")),
        "nodes": len(nodes), "edges": g.number_of_edges(),
        "compact": compact,
    }


# ------------------------------------------- стыковка карт (loop closure)
def stitch(pairs: list, tol: float = 10.0) -> dict:
    """Межроботное замыкание петли: локальные координаты -> глобальные.

    pairs = [{"local": [x,y,z], "global": [x,y,z]}, ...] — опорные
    совпадения (узнанное общее место). Решение: жёсткая трансформация
    Kabsch (поворот R + смещение t) по методу наименьших квадратов.

    Защита от ложных сшивок (текст 5, RANSAC-идея):
    - меньше 3 опор — отказ (один предмет не доказывает совпадение);
    - после наилучшего наложения остаток (rms) больше tol или
      внутренних точек меньше 3 — отказ (две одинаковые комнаты
      не склеиваются).
    """
    if len(pairs) < 3:
        raise ValueError(
            f"ложная сшивка: {len(pairs)} опор(а) — нужно ≥3 "
            "(один предмет не доказывает совпадение мест)")
    L = np.array([p["local"] for p in pairs], dtype=float)
    G = np.array([p["global"] for p in pairs], dtype=float)

    lc, gc = L.mean(axis=0), G.mean(axis=0)
    H = (L - lc).T @ (G - gc)
    U, _S, Vt = np.linalg.svd(H)
    d = np.linalg.det(Vt.T @ U.T)
    R = Vt.T @ np.diag([1.0, 1.0, d]) @ U.T      # корректный поворот
    t = gc - R @ lc

    residual = np.linalg.norm((L @ R.T + t) - G, axis=1)
    rms = float(np.sqrt(np.mean(residual ** 2)))
    inliers = int((residual <= tol).sum())
    if rms > tol or inliers < 3:
        raise ValueError(
            f"ложная сшивка: остаток {rms:.2f} шагов > tol {tol} "
            f"(внутренних {inliers}/{len(pairs)}) — совпадение мнимое")

    return {"rotation": [[round(x, 6) for x in row] for row in R.tolist()],
            "translation": [round(x, 3) for x in t.tolist()],
            "rms": round(rms, 4), "inliers": inliers,
            "pairs": len(pairs), "tol": tol}


# ------------------------------------------------------------------ маршруты
@cartograph_bp.route("/api/route/map", methods=["GET"])
def route_map():
    """Карта: граф организма (узлы, рёбра, связность)."""
    force = request.args.get("force") == "1"
    g = get_map(force=force)
    comps = list(nx.connected_components(g))
    bridges = [(u, v) for u, v, d in g.edges(data=True) if d.get("bridge")]
    return jsonify({
        "engine": "networkx+ortools",
        "nodes": g.number_of_nodes(),
        "edges": g.number_of_edges(),
        "connected": nx.is_connected(g) if g.number_of_nodes() else False,
        "components": len(comps),
        "bridges": [{"from": u, "to": v} for u, v in bridges],
        "max_edge": DEFAULT_MAX_EDGE,
    })


@cartograph_bp.route("/api/route/plan", methods=["POST"])
def route_plan():
    """План движения: кратчайший путь между двумя объектами."""
    data = request.get_json(silent=True) or {}
    src = (data.get("from") or data.get("src") or "").strip()
    dst = (data.get("to") or data.get("dst") or "").strip()
    if not src or not dst:
        return jsonify({"error": "нужны 'from' и 'to'"}), 400
    try:
        result = plan(src, dst)
    except KeyError as e:
        return jsonify({"error": str(e)}), 404
    except nx.NetworkXNoPath:
        return jsonify({"error": f"пути {src} → {dst} нет"}), 404
    return jsonify({"ok": True, **result})


@cartograph_bp.route("/api/route/logistics", methods=["POST"])
def route_logistics():
    """Логистический маршрут: оптимальный обход заданных точек."""
    data = request.get_json(silent=True) or {}
    stops = data.get("stops") or []
    if isinstance(stops, str):
        stops = [s.strip() for s in stops.split(",") if s.strip()]
    if not stops:
        return jsonify({"error": "нужен список 'stops'"}), 400
    try:
        result = logistics([str(s).strip() for s in stops])
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except KeyError as e:
        return jsonify({"error": str(e)}), 404
    except nx.NetworkXNoPath as e:
        return jsonify({"error": f"нет пути: {e}"}), 404
    return jsonify({"ok": True, **result})


@cartograph_bp.route("/api/route/map-card", methods=["GET"])
def route_map_card():
    """Карта-карточка: компактный JSON + отпечаток в нано-коде (32 байта)."""
    g = get_map()
    card = map_card(g)
    ratio = (card["json_full_bytes"] / card["json_compact_bytes"]
             if card["json_compact_bytes"] else 0)
    return jsonify({k: v for k, v in card.items() if k != "compact"} | {
        "ok": True,
        "compression_ratio": round(ratio, 2),
        "note": "card = SHA-256 компакта в нано-коде (64 трита): "
                "узнавание общего места без передачи самой карты",
    })


@cartograph_bp.route("/api/route/stitch", methods=["POST"])
def route_stitch():
    """Сшивка фрагмента карты второго дрона с глобальной системой.

    Body: {"pairs": [{"local": [x,y,z], "global": [x,y,z]}, ...],
           "tol": 10.0, "fragment": [[x,y,z], ...] (опционально)}
    """
    data = request.get_json(silent=True) or {}
    pairs = data.get("pairs") or []
    if not isinstance(pairs, list) or not all(
            isinstance(p, dict) and "local" in p and "global" in p
            for p in pairs):
        return jsonify({"error": "нужен список pairs "
                                 "[{local:[x,y,z], global:[x,y,z]}]"}), 400
    try:
        tol = float(data.get("tol", 10.0))
        result = stitch(pairs, tol=tol)
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 422
    frag = data.get("fragment")
    if isinstance(frag, list) and frag:
        R = np.array(result["rotation"])
        t = np.array(result["translation"])
        pts = np.array(frag, dtype=float)
        result["fragment_global"] = [
            [round(x, 2) for x in p] for p in (pts @ R.T + t)]
    return jsonify({"ok": True, **result})
