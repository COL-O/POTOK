#!/usr/bin/env bash
# start_tts.sh — Запуск службы синтеза речи Silero Clean TTS (:8700)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
M4_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

export M4_PORT_TTS="${M4_PORT_TTS:-8700}"

# Порт канонический: на узле его держит общесистемный voice-service (:8700).
# Второй процесс на том же порту падал бы каждые пару секунд (петля auto-restart),
# поэтому при занятом порте честно выходим с успехом, а не воюем за него.
if nc -z -w 1 127.0.0.1 "$M4_PORT_TTS" 2>/dev/null; then
  echo "[Silero TTS] порт :$M4_PORT_TTS уже обслуживает каноническая служба — дубль не запускается"
  exit 0
fi

if [ ! -f "$M4_ROOT/models/silero_clean/silero_tts_server.py" ]; then
  echo "[Silero TTS] модели silero_clean нет в этой сборке — используем общий voice-service (:8700)"
  exit 0
fi

echo "[Silero TTS] Запуск сервера синтеза речи на порту :$M4_PORT_TTS..."
exec python3 "$M4_ROOT/models/silero_clean/silero_tts_server.py"
