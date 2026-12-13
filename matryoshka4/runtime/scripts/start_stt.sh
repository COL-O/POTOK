#!/usr/bin/env bash
# start_stt.sh — Запуск службы распознавания речи Vosk STT Modern (:8702)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
M4_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

export M4_PORT_STT="${M4_PORT_STT:-8702}"

# Порт канонический: на узле его держит общесистемный voice-input (:8702, Vosk small-ru).
# Второй процесс на том же порту уходил бы в петлю auto-restart — выходим с успехом.
if nc -z -w 1 127.0.0.1 "$M4_PORT_STT" 2>/dev/null; then
  echo "[Vosk STT] порт :$M4_PORT_STT уже обслуживает каноническая служба — дубль не запускается"
  exit 0
fi

# Пустая модель (каталог без файлов) — не повод крутить перезапуски.
if [ ! -f "$M4_ROOT/models/vosk_clean/vosk_stt_server.py" ] || \
   [ -z "$(ls -A "$M4_ROOT/models/vosk_clean/vosk-model-small-ru-0.22" 2>/dev/null || true)" ]; then
  echo "[Vosk STT] полноценной модели vosk_clean нет — используем общий voice-input (:8702)"
  exit 0
fi

echo "[Vosk STT] Запуск сервера распознавания речи на порту :$M4_PORT_STT..."
exec python3 "$M4_ROOT/models/vosk_clean/vosk_stt_server.py"
