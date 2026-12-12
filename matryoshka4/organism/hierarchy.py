#!/usr/bin/env python3
"""
hierarchy.py — три уровня нервной системы организма (текст 7).

Пример текста — домашний робот и команда «принеси стакан» — описывает
иерархию по образцу нервной системы:

    Уровень 1 «Спинной мозг и кожа»   1–5 мс     нано-рефлексы, LNN
    Уровень 2 «Пространственное зрение» 20–50 мс  SLAM, образы, физика
    Уровень 3 «Кора, смыслы и рой»     500–1000 мс  VLM, кворум роя

Здесь каждый уровень НЕ описан словами, а ЗАМЕРЕН на реальных модулях
организма (median по нескольким прогонам):

    1 → nano_transductor.transduce_to_allies  (HDC 10k + сплайны + Цетлин)
    2 → hdc_semantic_space.build_context      (образное пространство 10k)
    3 → swarm_colony.deliberate_and_reach_consensus (кворум-танец)

Бюджеты уровней — из текста (1–5 / 20–50 / 500–1000 мс). Verdict
честный: если модуль не уложился в бюджет — так и пишем.
"""

import statistics
import time

from flask import Blueprint, jsonify, request

try:
    from organism.nano_lingua import nano_transductor
    from organism.hdc_semantic_space import build_context
    from organism.drakon4d_runtime import swarm_colony
except ImportError:
    from nano_lingua import nano_transductor
    from hdc_semantic_space import build_context
    from drakon4d_runtime import swarm_colony

hierarchy_bp = Blueprint("hierarchy", __name__)

# бюджеты уровней из текста 7, мс
LEVELS = {
    1: {"name": "Рефлексы (спинной мозг, кожа)",
        "budget_ms": (1.0, 5.0),
        "role": "не дать стакану выскользнуть, удержать баланс",
        "runs": 5},
    2: {"name": "Пространство (SLAM, образы, физика)",
        "budget_ms": (20.0, 50.0),
        "role": "видеть путь в темноте, строить карту, оценить устойчивость",
        "runs": 5},
    3: {"name": "Смыслы и рой (кора, VLM, кворум)",
        "budget_ms": (500.0, 1000.0),
        "role": "понять просьбу человека, найти предмет, договориться с роем",
        "runs": 3},
}

_WAGGLE_PROPOSALS = [
    {"name": "Вариант А: Закупка импортных деталей", "quality": 0.35,
     "angle": 30.0},
    {"name": "Вариант Б: Ремануфактуринг доноров + ezdxf", "quality": 0.95,
     "angle": 120.0},
    {"name": "Вариант В: Ожидание внешних субсидий", "quality": 0.20,
     "angle": 210.0},
]


def run_level(level: int, text: str = "мокрый стакан скользит") -> dict:
    """Один импульс через уровень: реальный модуль + замер latency."""
    if level not in LEVELS:
        raise ValueError(f"уровень должен быть 1, 2 или 3 (получен {level})")
    meta = LEVELS[level]
    t0 = time.perf_counter()

    if level == 1:
        resp = nano_transductor.transduce_to_allies(text)
        summary = {"module": "nano_transductor",
                   "keys": sorted(resp.keys())[:8],
                   "transductions": nano_transductor.total_transductions}
    elif level == 2:
        resp = build_context(text)
        summary = {"module": "hdc.build_context",
                   "keys": sorted(resp.keys())[:8]}
    else:
        resp = swarm_colony.deliberate_and_reach_consensus(
            [dict(p) for p in _WAGGLE_PROPOSALS])
        chosen = None
        if isinstance(resp, dict):
            chosen = (resp.get("chosen_hypothesis")
                      or resp.get("chosen")
                      or resp.get("decision"))
        summary = {"module": "swarm_colony.deliberate",
                   "chosen": chosen,
                   "swarm_iq": swarm_colony.get_swarm_iq()}

    latency_ms = (time.perf_counter() - t0) * 1000.0
    lo, hi = meta["budget_ms"]
    if latency_ms <= hi:
        verdict = "в пределах бюджета"
    else:
        verdict = f"не уложился в {hi} мс"
    return {"level": level, "name": meta["name"],
            "latency_ms": round(latency_ms, 3),
            "budget_ms": list(meta["budget_ms"]),
            "verdict": verdict, "summary": summary}


def status_table() -> list:
    """Таблица уровней: median latency по прогонам + вердикт."""
    out = []
    for level, meta in LEVELS.items():
        samples = [run_level(level)["latency_ms"]
                   for _ in range(meta["runs"])]
        med = statistics.median(samples)
        lo, hi = meta["budget_ms"]
        if med <= hi:
            verdict = "в пределах бюджета"
        else:
            verdict = f"не уложился в {hi} мс"
        out.append({
            "level": level, "name": meta["name"], "role": meta["role"],
            "budget_ms": list(meta["budget_ms"]),
            "latency_median_ms": round(med, 3),
            "latency_min_ms": round(min(samples), 3),
            "latency_max_ms": round(max(samples), 3),
            "runs": meta["runs"], "verdict": verdict,
        })
    return out


# ------------------------------------------------------------------ маршруты
@hierarchy_bp.route("/api/hierarchy/impulse", methods=["POST"])
def hierarchy_impulse():
    """Импульс через один уровень иерархии."""
    data = request.get_json(silent=True) or {}
    try:
        level = int(data.get("level", 1))
        text = str(data.get("text") or "мокрый стакан скользит")
        res = run_level(level, text)
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    return jsonify({"ok": True, **res})


@hierarchy_bp.route("/api/hierarchy/status", methods=["GET"])
def hierarchy_status():
    """Сводная таблица: три уровня, живые задержки, бюджеты из текста."""
    return jsonify({
        "ok": True,
        "levels": status_table(),
        "note": "задержки — median реальных вызовов модулей организма; "
                "бюджеты 1–5 / 20–50 / 500–1000 мс — из текста 7",
    })
