#!/usr/bin/env python3
"""control_shot — СКВОЗНОЙ тест «Контрольный выстрел» (ОТВЕТ-5, ч. 2).

«Сделай тест, что не закончил» — слиток всех звеньев из частей 1–2
в одном чистом контуре:

    текст фразы → книга → тензорные микросетки tensor_hv → coord_lattice
      → Ω₀-фильтр Ганди (status != −1; ветка −1: анти-закон)
      → природный мост (bridge_unions: ≥3 общих чистых оператора)
      → речь (unroll: инвариант Z5 → Oper1 Мельчука + морфология)

Плюс память проекта (ОТВЕТ-5): органы реестра сидятся ДО работы, рефлекс
dispatch_organs подсказывает органы задачи, слои жгут hits (touch_organ),
в конце — audit: не остался ли орган цепи «мёртвым».

Любое звено без доказательства → RuntimeError: в Пробирнике «Контрольный
выстрел» пройдёт только если все стыки склеены.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict

try:  # пакетный или плоский импорт
    from .book_to_holo import (ANTI_OMEGA, grow_book, omega_status)
    from .hdc_semantic_space import hv_int8
    from .holo_universe import HoloUniverse
    from .project_memory import (audit_memory, dispatch_organs, seed_memory,
                                 touch_organ)
    from .speech_unroll import image_levels, unroll_speech
except ImportError:  # pragma: no cover
    from book_to_holo import ANTI_OMEGA, grow_book, omega_status
    from hdc_semantic_space import hv_int8
    from holo_universe import HoloUniverse
    from project_memory import (audit_memory, dispatch_organs, seed_memory,
                                touch_organ)
    from speech_unroll import image_levels, unroll_speech

# два облака с ТРЕМЯ общими глаголами → природный мост обязан собраться
S1 = "Роща крепко сплетается, держится и выживает вместе."
S2 = "Община крепко сплетается, держится и выживает вместе."
SUBJ = "роща"
CHAIN_ORGANS = ["book_to_holo", "speech_unroll", "hdc_semantic_space",
                "holo_universe", "nature_bridge"]


def _clean_subject(u: HoloUniverse, name: str) -> None:
    """Изоляция: детей и ROOT-узла субъекта убираем (ключ тройной)."""
    for pid, nid, aid in u.client.run(
            "?[parent_id, node_id, axis_id] := "
            "*coord_lattice{parent_id, node_id, axis_id}")["rows"]:
        if str(pid) == f"node_{name}" or str(nid) == f"node_{name}":
            u.client.rm("coord_lattice",
                        [{"parent_id": pid, "node_id": nid,
                          "axis_id": aid}])


def run_control_shot(db_path: str) -> Dict[str, Any]:
    """Полный сквозной цикл. Все звенья — с доказательством."""
    u = HoloUniverse(db_path)
    u.ensure_schema()
    u.seed_core_genome()

    # ──0. ПАМЯТЬ: сид реестра + рефлекс до работы ────────────────────
    mem = seed_memory(u)
    if mem["missing"]:
        raise RuntimeError(f"память неполна: {mem['missing']}")
    organs = dispatch_organs(u, "книга в тензоры мост и русская фраза")
    chain_hit = {r["module_id"] for r in organs[:5]}
    if "book_to_holo" not in chain_hit:
        raise RuntimeError(f"рефлекс не нашёл book_to_holo: {organs}")
    touch_organ(u, "holo_universe")

    # изоляция контура (чистый прогон, чужих детей не видим)
    _clean_subject(u, SUBJ)
    _clean_subject(u, "община")

    # ── 1+3. книга → тензоры → coord_lattice + природный мост ───────
    # grow_book делает4 шага: разбор → отпочкования (Ω₀ в каждом форке)
    # → bridge_unions (≥3 общих оператора) → созревание + уплотнение
    res = grow_book(db_path, [S1, S2], "control-shot")
    if res["rows_written"] <= 0:
        raise RuntimeError(f"микросетки не отпочкованы: {res}")
    # tensor_hv канон D=10000 у детских строк
    ten = u.client.run(
        "?[tensor_hv] := *coord_lattice{parent_id: 'node_роща', "
        "tensor_hv, status: 1}")["rows"]
    if not ten or any(len(t[0]) != 10000 for t in ten):
        raise RuntimeError("tensor_hv не канон D=10000 у микросеток")
    unions = [t for t in res["unions"] if t[2] >= 3]
    if not unions:
        raise RuntimeError(f"природный мост не собрался: {res['unions']}")
    touch_organ(u, "book_to_holo")
    touch_organ(u, "hdc_semantic_space")
    touch_organ(u, "nature_bridge")

    # ── 2. Ω₀-фильтр Ганди: status != −1 ─────────────────────────────
    om = u.core_crystal()
    statuses = [omega_status(p, om)[0] for p in
                ("сплетаться", "держаться", "выживать")]
    if any(s == -1 for s in statuses):
        raise RuntimeError(f"фильтр Ганди пропустил анти-закон: {statuses}")
    # ветка −1: анти-закон сконструирован (полная противоположность оси)
    anti_st, anti_cos = omega_status("сплетаться", -hv_int8("сплетаться"))
    if not (anti_st == -1 and anti_cos < ANTI_OMEGA):
        raise RuntimeError(f"ветка −1 не сработала: {anti_st}, {anti_cos:.3f}")
    # инъекция −1-строки в живой кристалл: речь её обязана не видеть
    u.put_lattice_batch([
        {"parent_id": "node_роща", "node_id": "prop_роща_разрушать",
         "prop_name": "разрушать", "dx": 0.0, "dy": 0.0, "dz": 0.0,
         "scale_factor": 0.01, "box_extent": 0.05, "level_z": 4,
         "status": -1, "source_book": "control-shot",
         "phase_angle": 0.0}])

    # ── 4. речь: инвариант Z5 → Oper1 Мельчука + морфология ─────────
    # (слой «помощь» Z5 и природа «корень» Z2 — оси как в живых данных)
    u.put_lattice_batch([
        {"parent_id": "node_роща", "node_id": "prop_помощь",
         "prop_name": "помощь", "dx": 0.0, "dy": 0.0, "dz": 0.0,
         "scale_factor": 0.01, "box_extent": 0.05, "level_z": 5,
         "status": 1, "source_book": "control-shot", "phase_angle": 0.0},
        {"parent_id": "node_роща", "node_id": "prop_корень",
         "prop_name": "корень", "dx": 0.0, "dy": 0.0, "dz": 0.0,
         "scale_factor": 0.01, "box_extent": 0.05, "level_z": 2,
         "status": 1, "source_book": "control-shot", "phase_angle": 0.0}])
    out = unroll_speech(u, SUBJ)
    phrase = str(out.get("phrase", ""))
    for token in ("Роща", "окажет", "помощь", "корню"):
        if token not in phrase:
            raise RuntimeError(f"словарь Мельчука не дошёл: {phrase!r} "
                               f"(нет {token!r})")
    if "Z5" not in str(out["steps"][0]) or out["invariant"] != "помощь":
        raise RuntimeError(f"инвариант не Z5-«помощь»: {out['steps']}")
    # щит: −1-строка (status −1) в этажи речи не попадает
    levels = image_levels(u, f"node_{SUBJ}")
    flat = [w for lst in levels.values() for w, _n in lst]
    if "разрушать" in flat or "разрушать" in phrase:
        raise RuntimeError(f"щит Ганди не сработал: {flat} / {phrase!r}")
    touch_organ(u, "speech_unroll")

    # ── 5. телеметрия: цепь не оставила мёртвых органов ─────────────
    audit = audit_memory(u)
    dead = [m for m in CHAIN_ORGANS if m in audit["silent"]]
    if dead:
        raise RuntimeError(f"органы цепи не сработали ни разу: {dead}")

    return {
        "phrase": phrase,
        "invariant": out["invariant"],
        "bridge": out["bridge"],
        "unions": [[a, b, int(c)] for a, b, c in unions],
        "statuses": statuses,
        "anti_status": anti_st,
        "memory": {"registered": mem["in_db"], "dispatch": sorted(chain_hit),
                   "touched": audit["touched"]},
        "audit_silent_total": len(audit["silent"]),
    }


if __name__ == "__main__":  # pragma: no cover
    import json
    import tempfile
    db = sys.argv[1] if len(sys.argv) > 1 else str(
        Path(tempfile.mkdtemp()) / "shot.db")
    print(json.dumps(run_control_shot(db), ensure_ascii=False, indent=1))
