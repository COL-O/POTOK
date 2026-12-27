#!/usr/bin/env python3
"""
space4d.py — Система координат большого расстояния для пространства и объёма.

Фаза «освоения пространства»: перемещение в пространстве требует системы
координат с большим радиусом. Оси наследуют 4D Д-РА-КОН (X, Y, Z, t), но
масштабированы: диапазон ±1 000 000 шагов (2 000 000 шагов ≈ 2 000 км,
если шаг = 1 метр) — «от поля до борозды» целиком.

    X ∈ [-1e6, +1e6]  Программный контур (какой модуль-исполнитель)
    Y ∈ [-1e6, +1e6]  Физическое пространство (маршрут материи)
    Z ∈ [-1e6, +1e6]  Когнитивный план (10 планов бытия)
    t ∈ [0, 1]        Фаза технологического цикла (шампур времени)

Соответствие докам: координата Д-РА-КОН d ∈ [-100, +100] ↔ d × 10 000.
Каждое перемещение фиксируется в единой шине событий (record_event)
с полными координатами — «каждое событие строго позиционировано в 4D».
"""

import json
import threading
import time

from flask import Blueprint, jsonify, request

space4d_bp = Blueprint("space4d", __name__)

# ------------------------------------------------------------- система координат
RANGE = 1_000_000          # ±1e6 шагов — большое расстояние
DRAKON_FACTOR = 10_000     # координата Д-РА-КОН ±100 -> шаги
UNIT = "шаг"               # 1 шаг ≈ 1 метр (условно)
T_MAX = 1.0

_LOCK = threading.Lock()
_OBJECTS: dict = {}


def _clamp(v: float) -> float:
    return float(max(-RANGE, min(RANGE, v)))


def _record(module: str, kind: str, payload: dict) -> None:
    try:
        try:
            from organism.symbiosis import record_event
        except ImportError:
            from matryoshka4.organism.symbiosis import record_event
        record_event(module, kind, payload)
    except Exception:
        pass


def _dist(a: dict, b: dict) -> float:
    dx = a["x"] - b["x"]
    dy = a["y"] - b["y"]
    dz = a["z"] - b["z"]
    return float((dx * dx + dy * dy + dz * dz) ** 0.5)


# ------------------------------------------------------------------- посев
def _seed() -> None:
    """Опорные объекты: сервисы на осях доков4D Д-РА-КОН (d × 10 000)."""
    seeds = [
        # id,             name,                        X,        Y,        Z,       t
        ("organism",      "Нервная система :8003",           0,  -100_000,  400_000, 0.0),
        ("hub",           "Хаб Матрёшки :8200",              0,  +800_000,  700_000, 0.0),
        ("openobserve",   "Наблюдаемость O2 :5080",   -100_000,  -100_000,  900_000, 0.0),
        ("cozodb",        "Смысловая память CozoDB :8002", +200_000, -100_000, 800_000, 0.0),
        ("clickhouse",    "Гиперкуб ClickHouse :8123", +200_000,  -100_000,  800_000, 0.0),
        ("cola",          "Нотариус COL-A :9067",      -100_000,  +800_000,  700_000, 0.0),
        ("silero",        "Голосовой очаг Silero :8700", 0,      +700_000,  300_000, 0.0),
        ("sfera",         "Товарищеский Круг Сферы",   +100_000,  +800_000,  700_000, 0.0),
    ]
    for oid, name, x, y, z, t in seeds:
        _OBJECTS[oid] = {
            "id": oid, "name": name,
            "x": float(x), "y": float(y), "z": float(z), "t": float(t),
            "created": time.time(), "updated": time.time(),
            "moves": 0, "distance_total": 0.0,
        }


_seed()


# ── координатные сетки характеристик: смещение 1 нано (№154) ──────────
# Основная 4D-сетка Д-РА-КОН — система отсчёта; сетка каждой характеристики
# те же координаты, сдвинутые на NANO_EPS по одной оси: сравнимы (одна
# вселенная) и несмешиваемы (не коллидируют в одном узле HNSW).
NANO_EPS = 1e-9
NANO_AXES = ("x", "y", "z", "t")


def nano_offset(coord: dict, axis: str = "x",
                eps: float = NANO_EPS) -> dict:
    """Сетка характеристики: копия координат, ось `axis` сдвинута на 1 нано.

    Исходная координата не меняется (нет коллизии с основной сеткой).
    """
    out = dict(coord)
    if axis not in out:
        axis = NANO_AXES[0]
    out[axis] = float(out.get(axis, 0.0)) + eps
    return out


def nano_lattice(base: dict, axes=NANO_AXES) -> dict:
    """Все координатные сетки характеристик: {ось → сдвинутая координата}."""
    return {a: nano_offset(base, a) for a in axes}


def is_nano_close(a: dict, b: dict, eps: float = NANO_EPS) -> bool:
    """Две точки одной «нано-вселенной»: различаются не более чем на нано."""
    for k in set(a) | set(b):
        if abs(float(a.get(k, 0.0)) - float(b.get(k, 0.0))) > eps + 1e-15:
            return False
    return True


# ------------------------------------------------------------------ маршруты
@space4d_bp.route("/api/space4d/frame", methods=["GET"])
def space_frame():
    """Параметры системы координат большого расстояния."""
    return jsonify({
        "axes": {
            "X": {"range": [-RANGE, RANGE], "meaning": "Программный контур"},
            "Y": {"range": [-RANGE, RANGE], "meaning": "Физическое пространство"},
            "Z": {"range": [-RANGE, RANGE], "meaning": "Когнитивный план"},
            "t": {"range": [0.0, T_MAX], "meaning": "Фаза цикла (шампур времени)"},
        },
        "unit": UNIT,
        "span_steps": 2 * RANGE,
        "span_note": f"2 000 000 {UNIT}ов ≈ 2 000 км при шаге 1 м — большое расстояние",
        "drakon_factor": DRAKON_FACTOR,
        "drakon_note": "координата Д-РА-КОН d ∈ [-100,100] → d × 10 000 шагов",
        "objects": len(_OBJECTS),
    })


@space4d_bp.route("/api/space4d/objects", methods=["GET"])
def space_objects():
    """Реестр объектов в координатах."""
    with _LOCK:
        objs = sorted(_OBJECTS.values(), key=lambda o: (o["y"], o["x"]))
    return jsonify({"count": len(objs), "objects": objs})


@space4d_bp.route("/api/space4d/place", methods=["POST"])
def space_place():
    """Поставить объект в точку пространства (X, Y, Z ∈ ±1e6)."""
    data = request.get_json(silent=True) or {}
    oid = (data.get("id") or "").strip()
    if not oid:
        return jsonify({"error": "нет id"}), 400
    try:
        x = _clamp(float(data.get("x", 0)))
        y = _clamp(float(data.get("y", 0)))
        z = _clamp(float(data.get("z", 0)))
        t = float(max(0.0, min(T_MAX, data.get("t", 0.0))))
    except (TypeError, ValueError):
        return jsonify({"error": "координаты должны быть числами"}), 400
    with _LOCK:
        obj = _OBJECTS.get(oid)
        if obj is None:
            obj = {"id": oid, "created": time.time(), "moves": 0, "distance_total": 0.0}
            _OBJECTS[oid] = obj
        obj.update({"name": data.get("name") or obj.get("name") or oid,
                    "x": x, "y": y, "z": z, "t": t, "updated": time.time()})
        # карточка объекта (тема1): «что это» рядом с «где» — symbol/fingerprint
        if data.get("symbol"):
            obj["symbol"] = str(data["symbol"])[:120]
        if data.get("fingerprint"):
            obj["fingerprint"] = str(data["fingerprint"])[:32]
        obj = dict(obj)
    payload = {"id": oid, "X": x, "Y": y, "Z": z, "t": t}
    if obj.get("symbol"):
        payload["symbol"] = obj["symbol"]
    _record("space4d", "place", payload)
    return jsonify({"status": "PLACED", "object": obj})


@space4d_bp.route("/api/space4d/move", methods=["POST"])
def space_move():
    """Перемещение: смещение (dx, dy, dz) от текущей точки. Движение в объёме."""
    data = request.get_json(silent=True) or {}
    oid = (data.get("id") or "").strip()
    if not oid:
        return jsonify({"error": "нет id"}), 400
    with _LOCK:
        obj = _OBJECTS.get(oid)
        if obj is None:
            return jsonify({"error": f"объект {oid} не размещён"}), 404
        try:
            dx = float(data.get("dx", 0.0))
            dy = float(data.get("dy", 0.0))
            dz = float(data.get("dz", 0.0))
        except (TypeError, ValueError):
            return jsonify({"error": "смещения должны быть числами"}), 400
        old = {"x": obj["x"], "y": obj["y"], "z": obj["z"]}
        obj["x"] = _clamp(obj["x"] + dx)
        obj["y"] = _clamp(obj["y"] + dy)
        obj["z"] = _clamp(obj["z"] + dz)
        step = _dist(old, obj)
        obj["moves"] = obj.get("moves", 0) + 1
        obj["distance_total"] = obj.get("distance_total", 0.0) + step
        obj["updated"] = time.time()
        snap = dict(obj)
    _record("space4d", "move", {"id": oid, "X": snap["x"], "Y": snap["y"],
                                "Z": snap["z"], "t": snap["t"],
                                "step": round(step, 1),
                                "total": round(snap["distance_total"], 1)})
    return jsonify({"status": "MOVED", "step": round(step, 1),
                    "distance_total": round(snap["distance_total"], 1),
                    "object": snap})


@space4d_bp.route("/api/space4d/beacon", methods=["GET"])
def space_beacon():
    """Mesh-маячок (текст 3, тема1): «Я в точке (X,Y,Z), вот кто я».

    Один пакет: координата (где) + карточка (что: symbol/fingerprint из
    дистилляции) + последние перемещения (куда лечу) + число соседей.
    Вес пакета — байты, не видео.
    """
    oid = (request.args.get("id") or "").strip()
    with _LOCK:
        obj = _OBJECTS.get(oid)
        if obj is None:
            return jsonify({"error": f"объект {oid} не размещён"}), 404
        near = sum(1 for o in _OBJECTS.values()
                   if o["id"] != oid and _dist(obj, o) <= 50_000)
        snap = dict(obj)
    symbol = snap.get("symbol") or ""
    fp = snap.get("fingerprint") or ""
    card = json.dumps({"s": symbol, "f": fp}, ensure_ascii=False)
    return jsonify({
        "ok": True,
        "beacon": oid,
        "x": snap["x"], "y": snap["y"], "z": snap["z"], "t": snap.get("t", 0.0),
        "symbol": symbol or None,
        "fingerprint": fp or None,
        "card_bytes": len(card.encode("utf-8")),
        "moves": snap.get("moves", 0),
        "distance_total": round(snap.get("distance_total", 0.0), 1),
        "near_count": near,
    })


@space4d_bp.route("/api/space4d/dist", methods=["GET"])
def space_dist():
    """Расстояние между двумя объектами (евклидово в объёме)."""
    a = _OBJECTS.get(request.args.get("a", ""))
    b = _OBJECTS.get(request.args.get("b", ""))
    if a is None or b is None:
        return jsonify({"error": "оба объекта должны быть размещены"}), 404
    d = _dist(a, b)
    return jsonify({"a": a["id"], "b": b["id"], "distance_steps": round(d, 1),
                    "distance_km_if_step_1m": round(d / 1000.0, 3)})


@space4d_bp.route("/api/space4d/near", methods=["GET"])
def space_near():
    """Ближайшие объекты к точке — понимание объёма вокруг."""
    try:
        x = float(request.args.get("x", 0))
        y = float(request.args.get("y", 0))
        z = float(request.args.get("z", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "x,y,z должны быть числами"}), 400
    k = int(request.args.get("k", 5))
    p = {"x": x, "y": y, "z": z}
    with _LOCK:
        ranked = sorted(_OBJECTS.values(), key=lambda o: _dist(p, o))[:max(1, k)]
        out = [{"id": o["id"], "name": o.get("name"),
                "distance": round(_dist(p, o), 1),
                "x": o["x"], "y": o["y"], "z": o["z"]} for o in ranked]
    return jsonify({"point": p, "nearest": out})
