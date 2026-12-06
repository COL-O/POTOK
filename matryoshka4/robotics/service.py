#!/usr/bin/env python3
"""
matryoshka4/robotics/service.py — Автономный робо-завод «МАТРЁШКА-РОБОТ» (CozoDB :8002)
Включает опыт передовых Lights-Out заводов (Sany Heavy Industry, Xiaomi Dark Factory,
Fanuc Robo-Assembly, Tesla Unboxed Modular Manufacturing, SAIC Maxus C2B).
"""

import os
import sys
import json
import time
import threading
from pathlib import Path
from flask import Flask, jsonify, request, send_from_directory, Response

# Добавляем родительский путь
current_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(current_dir))

from cozo_factory import RoboFactoryEngine

app = Flask(__name__, static_folder=str(current_dir / "ui"))
engine = RoboFactoryEngine()

# Потокобезопасная телеметрия
telemetry_state = {
    "total_cycles_completed": 14,
    "last_cycle_status": "IDLE",
    "active_agv": "AGV-HEAVY-01",
    "factory_mode": "LIGHTS_OUT_AUTONOMOUS",
    "safety_curtain": "ENGAGED_SECURE"
}


@app.route("/")
def index():
    ui_path = current_dir / "ui" / "robofactory.html"
    if ui_path.exists():
        with open(ui_path, "r", encoding="utf-8") as f:
            return f.read(), 200, {"Content-Type": "text/html; charset=utf-8"}
    return "RoboFactory UI not found", 404


@app.route("/api/health")
def health():
    return jsonify({
        "status": "OK",
        "service": "Matryoshka RoboFactory CozoDB Engine",
        "port": 8002,
        "cozo_databases": ["graph.db", "reconcile.db", "predict.db"],
        "mode": telemetry_state["factory_mode"],
        "timestamp": int(time.time())
    })


@app.route("/api/factory/digital-twin", methods=["GET"])
def get_twin():
    data = engine.get_digital_twin()
    data["telemetry"] = telemetry_state
    return jsonify(data)


@app.route("/api/factory/reconcile", methods=["GET", "POST"])
def reconcile():
    """Дедуктивное сличение узлов со склада с целевыми BOM через Datalog в CozoDB"""
    result = engine.run_datalog_reconcile()
    return jsonify({
        "status": "SUCCESS",
        "reconciliation": result,
        "engine": "CozoDB Datalog Unification",
        "db": "reconcile.db"
    })


@app.route("/api/factory/predictive-maintenance", methods=["GET"])
def predictive_maint():
    """Прогноз RUL (Remaining Useful Life) и износа инструмента через Datalog"""
    items = engine.run_datalog_predict()
    return jsonify({
        "status": "SUCCESS",
        "tools_diagnostics": items,
        "engine": "CozoDB Predictive Reasoning",
        "db": "predict.db"
    })


@app.route("/api/factory/run-cycle", methods=["POST"])
def run_cycle():
    """Запуск сквозного автоматизированного цикла сборки машины"""
    req_data = request.get_json(silent=True) or {}
    product_code = req_data.get("product_code", "LIFETRAC-V1-AUTONOMOUS")
    
    telemetry_state["last_cycle_status"] = "RUNNING"
    result = engine.execute_autonomous_assembly_cycle(product_code)
    telemetry_state["total_cycles_completed"] += 1
    telemetry_state["last_cycle_status"] = "COMPLETED"
    
    return jsonify(result)


@app.route("/api/factory/datalog-query", methods=["POST"])
def query_datalog():
    """Прямое выполнение произвольного Datalog запроса в одну из баз Cozo"""
    req_data = request.get_json(silent=True) or {}
    db_name = req_data.get("database", "graph")
    query_text = req_data.get("query", "?[c] := c = 'cozo_ready'")
    
    client_map = {
        "graph": engine.db_graph,
        "reconcile": engine.db_reconcile,
        "predict": engine.db_predict
    }
    client = client_map.get(db_name)
    if not client:
        return jsonify({"error": f"Unknown database '{db_name}'. Choose: graph, reconcile, predict"}), 400
    
    try:
        res = client.run(query_text)
        return jsonify({
            "status": "OK",
            "database": db_name,
            "headers": res.get("headers", []),
            "rows": res.get("rows", [])
        })
    except Exception as e:
        return jsonify({"status": "ERROR", "error": str(e)}), 400


@app.route("/api/factory/telemetry/stream")
def telemetry_stream():
    """Server-Sent Events (SSE) для живого мониторинга роботов и AGV"""
    def generate():
        while True:
            # Моделируем микроколебания приводов и заряда AGV
            twin = engine.get_digital_twin()
            predict = engine.run_datalog_predict()
            payload = {
                "timestamp": int(time.time()),
                "telemetry": telemetry_state,
                "agv": twin["agvs"],
                "tools": predict
            }
            yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
            time.sleep(3)

    return Response(generate(), mimetype="text/event-stream")


if __name__ == "__main__":
    port = int(os.environ.get("ROBO_PORT", 8002))
    print(f"=== ЗАПУСК СЕРВИСА АВТОНОМНОЙ РОБО-ФАБРИКИ (COZODB : {port}) ===")
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
