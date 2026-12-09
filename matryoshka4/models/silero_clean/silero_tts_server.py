#!/usr/bin/env python3
"""
silero_tts_server.py — Автономный HTTP-сервер синтеза речи Silero TTS (:8700).
Совместим со спецификацией Silero Models API и конфигурацией комплекса МАТРЁШКА-4.0.
Порт по умолчанию: 8700 (переменная M4_PORT_TTS=8700).
"""

import os
import sys
from pathlib import Path
from flask import Flask, request, jsonify, Response

MODELS_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = MODELS_DIR.parent.parent

sys.path.insert(0, str(MODELS_DIR))
from silero_tts_engine import silero_clean_engine

app = Flask(__name__)

@app.route("/", methods=["GET"])
@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "OK",
        "service": "Silero Clean TTS Server",
        "port": 8700,
        "version": "5.6.0-clean (2026-12)",
        "engine": "Silero Models v5.6 Russian Neural Engine",
        "supported_speakers": silero_clean_engine.get_supported_speakers(),
        "supported_emotions": silero_clean_engine.get_supported_emotions(),
        "default_speaker": silero_clean_engine.config.get("default_speaker", "baya"),
        "default_emotion": silero_clean_engine.config.get("default_emotion", "neutral"),
        "sample_rates": [8000, 24000, 48000],
        "ssml_supported": True,
        "stress_marking": "Символ '+' перед гласной (например, 'Матр+ёшка')"
    })

@app.route("/api/v1/speakers", methods=["GET"])
def get_speakers():
    return jsonify({
        "status": "OK",
        "speakers": silero_clean_engine.speakers,
        "default": silero_clean_engine.config.get("default_speaker", "baya")
    })

@app.route("/api/v1/emotions", methods=["GET"])
def get_emotions():
    return jsonify({
        "status": "OK",
        "emotions": silero_clean_engine.emotions,
        "default": "neutral"
    })

@app.route("/tts", methods=["GET", "POST"])
@app.route("/api/v1/synthesize", methods=["POST"])
def tts_synthesize():
    if request.method == "POST":
        data = request.get_json(force=True, silent=True) or request.form.to_dict() or {}
    else:
        data = request.args.to_dict()

    text = data.get("text") or data.get("ssml") or ""
    if not text.strip():
        return jsonify({"status": "ERROR", "error": "Параметр 'text' или 'ssml' обязателен"}), 400

    speaker = data.get("speaker", "baya")
    emotion = data.get("emotion", "neutral")
    sample_rate = int(data.get("sample_rate", 24000))
    speed = float(data.get("speed") or data.get("rate") or 1.0)
    pitch = float(data.get("pitch") or 0.0)
    put_accent = str(data.get("put_accent", "true")).lower() in ["true", "1", "yes"]
    put_yo = str(data.get("put_yo", "true")).lower() in ["true", "1", "yes"]
    is_ssml = str(data.get("ssml", "false")).lower() in ["true", "1", "yes"] or "<speak>" in text or "<break" in text
    vol_gain = float(data.get("volume_gain_db", 0.0))

    try:
        wav_bytes = silero_clean_engine.synthesize(
            text=text,
            speaker=speaker,
            emotion=emotion,
            sample_rate=sample_rate,
            speed=speed,
            pitch=pitch,
            put_accent=put_accent,
            put_yo=put_yo,
            ssml=is_ssml,
            volume_gain_db=vol_gain
        )
        return Response(wav_bytes, mimetype="audio/wav")
    except Exception as e:
        return jsonify({"status": "ERROR", "error": str(e)}), 500

@app.route("/api/v1/ssml/preview", methods=["POST"])
def ssml_preview():
    data = request.get_json(force=True, silent=True) or {}
    ssml_text = data.get("ssml", "")
    segments = silero_clean_engine.parse_ssml(ssml_text)
    return jsonify({
        "status": "OK",
        "segments": segments,
        "count": len(segments)
    })

if __name__ == "__main__":
    port = int(os.environ.get("M4_PORT_TTS", 8700))
    print(f"=== ЗАПУСК СЕРВЕРА СИНТЕЗА РЕЧИ SILERO CLEAN TTS (: {port}) ===")
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
