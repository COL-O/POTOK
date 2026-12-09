#!/usr/bin/env bash
# start_harmonizer.sh — Запуск службы Silero Field Harmonizer & Listener (:8704)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
M4_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

export M4_PORT_HARMONIZER="${M4_PORT_HARMONIZER:-8704}"

echo "[Silero Harmonizer] Запуск слушателя гармонии баз и поля на порту :$M4_PORT_HARMONIZER..."
exec python3 "$M4_ROOT/models/silero_field_harmonizer/field_harmonizer_server.py"
