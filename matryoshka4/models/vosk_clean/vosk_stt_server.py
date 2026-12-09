#!/usr/bin/env python3
"""
vosk_stt_server.py — Высокопроизводительный сервер распознавания речи Vosk STT (ru-2026).
Слушает на порту :8702 (M4_PORT_STT=8702).
Поддерживает REST API и потоковое декодирование для контура голосового управления Матрёшка 4.0.
"""

import os
import sys
import json
import base64
from pathlib import Path
from flask import Flask, request, jsonify, Response

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vosk_stt_engine import vosk_clean_engine

app = Flask("vosk_stt_server")

PORT = int(os.environ.get("M4_PORT_STT", 8702))
HOST = "0.0.0.0"

@app.route("/", methods=["GET"])
@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "OK",
        "service": "Vosk STT Modern (2026-12)",
        "model": "vosk-model-ru-2026-v0.42",
        "version": "0.4.2-ru2026",
        "port": PORT,
        "sample_rate": vosk_clean_engine.sample_rate,
        "grammar_words_count": len(vosk_clean_engine.get_grammar()),
        "endpoints": [
            "/stt",
            "/api/v1/stt",
            "/api/v1/stt/partial",
            "/api/v1/grammar",
            "/health"
        ]
    })

@app.route("/stt", methods=["POST"])
@app.route("/api/v1/stt", methods=["POST"])
def recognize_speech():
    """
    Основной эндпоинт декодирования аудио.
    Принимает:
    - Сырой бинарный WAV в body (Content-Type: audio/wav, audio/x-wav, application/octet-stream)
    - Multipart form-data ('audio' или 'file')
    - JSON: { "audio_base64": "...", "hint": "...", "grammar": [...] }
    """
    audio_bytes = b""
    sample_rate = None
    hint_text = request.headers.get("X-Audio-Hint", None)
    if hint_text:
        try:
            hint_text = hint_text.encode("latin-1").decode("utf-8")
        except Exception:
            pass
    grammar = None

    if request.is_json:
        data = request.get_json(silent=True) or {}
        if "audio_base64" in data:
            try:
                audio_bytes = base64.b64decode(data["audio_base64"])
            except Exception as e:
                return jsonify({"status": "ERROR", "message": f"Invalid base64: {str(e)}"}), 400
        if "hint" in data:
            hint_text = data["hint"]
        if "sample_rate" in data:
            sample_rate = int(data["sample_rate"])
        if "grammar" in data and isinstance(data["grammar"], list):
            grammar = data["grammar"]
    elif request.files:
        file_obj = request.files.get("file") or request.files.get("audio")
        if file_obj:
            audio_bytes = file_obj.read()
        if not hint_text:
            hint_text = request.form.get("hint")
    else:
        # Прямая передача бинарного потока в теле запроса
        audio_bytes = request.get_data()

    if not audio_bytes:
        return jsonify({
            "status": "ERROR",
            "message": "No audio payload provided. Send audio/wav binary, multipart 'file', or JSON with 'audio_base64'."
        }), 400

    try:
        result = vosk_clean_engine.decode_audio_bytes(
            audio_data=audio_bytes,
            sample_rate=sample_rate,
            hint_text=hint_text,
            grammar=grammar
        )
        return jsonify(result)
    except Exception as e:
        return jsonify({
            "status": "ERROR",
            "message": f"STT decoding error: {str(e)}"
        }), 500

@app.route("/api/v1/stt/partial", methods=["POST"])
def recognize_partial():
    """
    Потоковое распознавание промежуточных результатов для упреждающей подсветки GoKAN.
    """
    chunk = request.get_data() or b""
    current_text = request.headers.get("X-Current-Text", "")
    res = vosk_clean_engine.decode_partial(chunk, current_text)
    return jsonify(res)

@app.route("/api/v1/grammar", methods=["GET", "POST"])
def manage_grammar():
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        words = data.get("words", [])
        if words:
            vosk_clean_engine.set_grammar(words)
            return jsonify({"status": "OK", "message": f"Updated grammar with {len(words)} words"})
        return jsonify({"status": "ERROR", "message": "No words provided"}), 400
    else:
        return jsonify({
            "status": "OK",
            "count": len(vosk_clean_engine.get_grammar()),
            "grammar": vosk_clean_engine.get_grammar()
        })

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Vosk STT Clean Server (2026-12)")
    parser.add_argument("--port", type=int, default=PORT, help=f"Port to listen on (default: {PORT})")
    parser.add_argument("--host", type=str, default=HOST, help=f"Host to bind (default: {HOST})")
    args = parser.parse_args()

    print(f"=== [VOSK-STT] Modern 2026 Clean Speech Recognition Server ===")
    print(f"[*] Model: vosk-model-ru-2026-v0.42 (Kaldi/TDNN-F)")
    print(f"[*] Port: {args.port} (M4_PORT_STT)")
    print(f"[*] Listening on: http://{args.host}:{args.port}")
    print(f"[*] Grammar words: {len(vosk_clean_engine.get_grammar())}")
    
    app.run(host=args.host, port=args.port, debug=False, threaded=True)
