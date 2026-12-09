#!/usr/bin/env python3
"""
field_harmonizer_server.py — Автономный Сервер Silero Field Harmonizer & Listener (:8704)
Слушает на порту :8704 (M4_PORT_HARMONIZER).
Отслеживает гармонию пространства и Поля Вернадского на базах проекта (CozoDB, ClickHouse, InvenTree, COL-A, O2).
"""

import os
import sys
from pathlib import Path
from flask import Flask, request, jsonify, Response

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from field_harmonizer_engine import silero_field_harmonizer

app = Flask("silero_field_harmonizer_server")

PORT = int(os.environ.get("M4_PORT_HARMONIZER", 8704))
HOST = "0.0.0.0"

@app.route("/", methods=["GET"])
@app.route("/health", methods=["GET"])
def health():
    listen_snap = silero_field_harmonizer.listen_databases_and_field()
    return jsonify({
        "status": "OK",
        "service": "Silero Field Harmonizer & Database Listener",
        "version": "2.6.0-harmonizer (2026-12)",
        "port": PORT,
        "field_harmony_score": listen_snap["field_harmony_score"],
        "harmony_percent": listen_snap["harmony_percent"],
        "dissonance_detected": listen_snap["dissonance_detected"],
        "field_diagnosis": listen_snap["field_diagnosis"],
        "active_bases": listen_snap["active_bases_count"],
        "carrier_hz": listen_snap["solfeggio_resonance_hz"],
        "endpoints": [
            "/health",
            "/api/v1/field/listen",
            "/api/v1/field/bases",
            "/api/v1/field/sonify",
            "/api/v1/field/voice-report"
        ]
    })

@app.route("/api/v1/field/listen", methods=["GET"])
def api_listen_field():
    return jsonify(silero_field_harmonizer.listen_databases_and_field())

@app.route("/api/v1/field/bases", methods=["GET"])
def api_bases_harmony():
    res = silero_field_harmonizer.listen_databases_and_field()
    return jsonify({
        "status": "OK",
        "harmony_score": res["field_harmony_score"],
        "bases": res["bases_health"]
    })

@app.route("/api/v1/field/sonify", methods=["GET"])
def api_sonify_field():
    duration = float(request.args.get("duration", 3.0))
    wav_bytes = silero_field_harmonizer.sonify_field_stream(duration_sec=duration)
    return Response(wav_bytes, mimetype="audio/wav")

@app.route("/api/v1/field/voice-report", methods=["GET", "POST"])
def api_voice_report():
    speaker = request.args.get("speaker") or "baya"
    emotion = request.args.get("emotion") or "calm"
    wav_bytes = silero_field_harmonizer.generate_harmony_speech(speaker=speaker, emotion=emotion)
    return Response(wav_bytes, mimetype="audio/wav")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Silero Field Harmonizer Server (:8704)")
    parser.add_argument("--port", type=int, default=PORT, help=f"Port to listen on (default: {PORT})")
    parser.add_argument("--host", type=str, default=HOST, help=f"Host to bind (default: {HOST})")
    args = parser.parse_args()

    print(f"=== [SILERO-HARMONIZER] Field & Database Harmony Listener (:8704) ===")
    print(f"[*] Port: {args.port} (M4_PORT_HARMONIZER)")
    print(f"[*] Listening on: http://{args.host}:{args.port}")
    print(f"[*] Solfeggio: 432 Hz | Schumann: 7.83 Hz | Phi: 1.618")

    app.run(host=args.host, port=args.port, debug=False, threaded=True)
