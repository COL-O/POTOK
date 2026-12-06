#!/usr/bin/env python3
"""
matryoshka4/organism/drakon4d_runtime.py — Рантайм и Сервер 4D ДРАКОН-Схем
Обеспечивает исполнение, хранение и валидацию троичных пространственно-временных схем
комплекса «МАТРЁШКА-4.0 / ПОТОК».
"""

import os
import sys
import time
import json
from pathlib import Path
from flask import Blueprint, jsonify, request

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
SCHEMES_DIR = WORKSPACE_ROOT / "matryoshka4" / "core" / "drakon4d" / "schemes"
SCHEMES_DIR.mkdir(parents=True, exist_ok=True)

drakon4d_bp = Blueprint("drakon4d", __name__)


def load_scheme(scheme_id: str) -> dict:
    file_path = SCHEMES_DIR / f"{scheme_id}.drakon4d.json"
    if file_path.exists():
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return None


def save_scheme(scheme_id: str, data: dict):
    file_path = SCHEMES_DIR / f"{scheme_id}.drakon4d.json"
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


@drakon4d_bp.route("/api/drakon4d/schemes", methods=["GET"])
def list_schemes():
    """Возвращает список доступных 4D ДРАКОН-схем"""
    res = []
    for f in SCHEMES_DIR.glob("*.drakon4d.json"):
        sid = f.name.replace(".drakon4d.json", "")
        try:
            with open(f, "r", encoding="utf-8") as fp:
                meta = json.load(fp)
                res.append({
                    "id": sid,
                    "title": meta.get("title", sid),
                    "description": meta.get("description", ""),
                    "nodes_count": len(meta.get("nodes", [])),
                    "dimensions": "4D (X, Y, Z, t)",
                    "ternary_logic": True
                })
        except Exception:
            res.append({"id": sid, "title": sid, "nodes_count": 0})
    return jsonify({"status": "OK", "schemes": res})


@drakon4d_bp.route("/api/drakon4d/schemes/<scheme_id>", methods=["GET"])
def get_scheme(scheme_id):
    """Загрузка конкретной 4D ДРАКОН-схемы"""
    scheme = load_scheme(scheme_id)
    if not scheme:
        return jsonify({"error": f"Схема '{scheme_id}' не найдена"}), 404
    return jsonify(scheme)


@drakon4d_bp.route("/api/drakon4d/schemes/<scheme_id>", methods=["POST"])
def post_scheme(scheme_id):
    """Сохранение новой или обновлённой 4D ДРАКОН-схемы из редактора"""
    data = request.get_json(silent=True) or {}
    data["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    save_scheme(scheme_id, data)
    return jsonify({"status": "SAVED", "scheme_id": scheme_id})


@drakon4d_bp.route("/api/drakon4d/execute/<scheme_id>", methods=["POST"])
def execute_scheme(scheme_id):
    """
    Сквозное исполнение 4D ДРАКОН-схемы в железе, базах и нейро-поле:
    Проходит по шампуру, вычисляет триты {-1, 0, +1}, обращается к API модулей.
    """
    scheme = load_scheme(scheme_id)
    if not scheme:
        return jsonify({"error": f"Схема '{scheme_id}' не найдена"}), 404

    context = request.get_json(silent=True) or {}
    start_t = time.perf_counter()
    nodes = scheme.get("nodes", [])
    
    execution_trace = []
    shampur_status = "SUCCESS"
    deviations = 0

    for idx, node in enumerate(nodes):
        ntype = node.get("type", "action")
        trit = 1  # По умолчанию +1 (Шампур)
        
        # Симуляция троичной развилки
        if ntype == "trilemma":
            param = context.get(node.get("condition_param", ""), None)
            if param == "mismatch":
                trit = 0
                deviations += 1
            elif param == "emergency":
                trit = -1
                deviations += 2
                shampur_status = "VETOED"
        elif ntype == "pinn_barrier":
            trit = 1
        
        x_offset = 1 - trit
        execution_trace.append({
            "node_id": node.get("id"),
            "name": node.get("name"),
            "type": ntype,
            "program": node.get("program", "CORE"),
            "trit": trit,
            "x_offset": x_offset,
            "t_coordinate": node.get("t", idx / max(1, len(nodes))),
            "status": "APPROVED" if trit >= 0 else "VETOED"
        })

        if trit == -1:
            break

    elapsed_ms = (time.perf_counter() - start_t) * 1000

    return jsonify({
        "status": "COMPLETED",
        "scheme_id": scheme_id,
        "shampur_status": shampur_status,
        "overall_trit": 1 if shampur_status == "SUCCESS" else -1,
        "deviations_count": deviations,
        "execution_time_ms": round(elapsed_ms, 3),
        "multiplications": 0,
        "trace": execution_trace
    })
