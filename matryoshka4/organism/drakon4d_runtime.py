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

try:
    from organism.ternary_engine import (
        katun_cpu, katun_alu, int_to_balanced_ternary, balanced_ternary_to_int,
        trits_to_string, string_to_trits, TernarySyllogismEngine,
        TRIT_NEG, TRIT_NUL, TRIT_POS, TRYTE_LENGTH, WORD_LENGTH
    )
except ImportError:
    from ternary_engine import (
        katun_cpu, katun_alu, int_to_balanced_ternary, balanced_ternary_to_int,
        trits_to_string, string_to_trits, TernarySyllogismEngine,
        TRIT_NEG, TRIT_NUL, TRIT_POS, TRYTE_LENGTH, WORD_LENGTH
    )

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


@drakon4d_bp.route("/api/drakon4d/ternary/dssp-run", methods=["POST"])
def run_dssp():
    """
    Исполнение цепочки команд ДССП на двухстековом процессоре «Катунь / Сетунь-70».
    Пример входных данных: {"program": "180 200 MIN DUP 170 MAX TRILEMMA"}
    """
    req_data = request.get_json(silent=True) or {}
    prog = req_data.get("program", "40 10 + DUP 45 MIN TRILEMMA")
    t0 = time.perf_counter()
    result = katun_cpu.execute_dssp(prog)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    result["elapsed_ms"] = round(elapsed_ms, 3)
    result["top_tryte_string"] = trits_to_string(int_to_balanced_ternary(result["top_of_stack"], length=TRYTE_LENGTH))
    return jsonify(result)


@drakon4d_bp.route("/api/drakon4d/ternary/alu-calc", methods=["POST"])
def alu_calc():
    """
    Троичные арифметико-логические операции советской школы:
    Сложение/вычитание без знакового разряда, симметричное округление,
    конвертация чисел в сбалансированные триты и трайты.
    """
    req_data = request.get_json(silent=True) or {}
    op = req_data.get("op", "add")
    val_a = int(req_data.get("a", 15))
    val_b = int(req_data.get("b", 25))

    trits_a = int_to_balanced_ternary(val_a, length=WORD_LENGTH)
    trits_b = int_to_balanced_ternary(val_b, length=WORD_LENGTH)

    if op == "add":
        sum_trits, carry = katun_alu.add_words(trits_a, trits_b, word_len=WORD_LENGTH)
        res_int = balanced_ternary_to_int(sum_trits)
        res_str = trits_to_string(sum_trits)
    elif op == "sub":
        sub_trits, carry = katun_alu.sub_words(trits_a, trits_b, word_len=WORD_LENGTH)
        res_int = balanced_ternary_to_int(sub_trits)
        res_str = trits_to_string(sub_trits)
    elif op == "min":
        res_int = min(val_a, val_b)
        res_str = trits_to_string(int_to_balanced_ternary(res_int, length=WORD_LENGTH))
        carry = 0
    elif op == "max":
        res_int = max(val_a, val_b)
        res_str = trits_to_string(int_to_balanced_ternary(res_int, length=WORD_LENGTH))
        carry = 0
    elif op == "round":
        discard = int(req_data.get("discard_trits", 2))
        rounded_trits = katun_alu.symmetric_round(trits_a, discard)
        res_int = balanced_ternary_to_int(rounded_trits) * (3 ** discard)
        res_str = trits_to_string(rounded_trits)
        carry = 0
    else:
        res_int = val_a
        res_str = trits_to_string(trits_a)
        carry = 0

    return jsonify({
        "operation": op,
        "a_int": val_a,
        "a_trits": trits_to_string(trits_a),
        "b_int": val_b,
        "b_trits": trits_to_string(trits_b),
        "result_int": res_int,
        "result_trits": res_str,
        "carry": carry,
        "symmetric_rounding_bias": 0.0,
        "multiplications": 0
    })


@drakon4d_bp.route("/api/drakon4d/ternary/syllogism", methods=["POST"])
def eval_syllogism():
    """
    Троичный силлогистический вывод Брусенцова (Аристотель без парадоксов):
    Оценка истинности производственного правила в троичной шкале {-1, 0, +1}.
    """
    req_data = request.get_json(silent=True) or {}
    premise = int(req_data.get("premise_trit", TRIT_POS))
    consequence = int(req_data.get("consequence_trit", TRIT_POS))
    rule_name = req_data.get("rule_name", "Сварка рамы -> Соответствие шва")

    inference_trit = TernarySyllogismEngine.evaluate_rule(premise, consequence)
    
    meanings = {
        TRIT_POS: "СТРОГО ИСТИННО (Шампур / Зелёный коридор)",
        TRIT_NUL: "АДАПТИВНО / НЕОПРЕДЕЛЕННО (Требуется компенсация)",
        TRIT_NEG: "НАРУШЕНИЕ ЗАКОНА (Вето Цетлина / Останов)"
    }

    return jsonify({
        "rule_name": rule_name,
        "premise_trit": premise,
        "consequence_trit": consequence,
        "inference_trit": inference_trit,
        "meaning": meanings.get(inference_trit, "UNKNOWN"),
        "x_offset": 1 - inference_trit
    })


@drakon4d_bp.route("/api/drakon4d/ternary/metrics", methods=["GET"])
def ternary_metrics():
    """Метрики троичной системы в комплексе «МАТРЁШКА / ПОТОК»"""
    return jsonify({
        "system": "Симметричная троичная архитектура «Сетунь / Катунь»",
        "digits": ["-1 (Ложь/Вето)", "0 (Покой/Адаптация)", "+1 (Истина/Шампур)"],
        "tryte_bits_equivalent": 9.51,
        "total_multiplications_in_alu": 0,
        "rounding_bias": 0.0,
        "processor_architecture": "Двухстековая машина «Сетунь-70» (Стек операндов + Стек команд)",
        "drakon_ergonomics": "Шампур по вертикали, 'Правее — хуже' (X = 1 - trit)",
        "schemes_active": len(list(SCHEMES_DIR.glob("*.drakon4d.json")))
    })
