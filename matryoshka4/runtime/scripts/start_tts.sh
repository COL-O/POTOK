#!/usr/bin/env bash
# start_tts.sh — Запуск службы синтеза речи Silero Clean TTS (:8700)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
M4_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

export M4_PORT_TTS="${M4_PORT_TTS:-8700}"

echo "[Silero TTS] Запуск сервера синтеза речи на порту :$M4_PORT_TTS..."
exec python3 "$M4_ROOT/models/silero_clean/silero_tts_server.py"
