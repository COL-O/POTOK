#!/usr/bin/env bash
# start_stt.sh — Запуск службы распознавания речи Vosk STT Modern (:8702)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
M4_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

export M4_PORT_STT="${M4_PORT_STT:-8702}"

echo "[Vosk STT] Запуск сервера распознавания речи на порту :$M4_PORT_STT..."
exec python3 "$M4_ROOT/models/vosk_clean/vosk_stt_server.py"
