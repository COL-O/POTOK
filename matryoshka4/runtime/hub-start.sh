#!/usr/bin/env bash
# hub-start.sh — Запуск Хаба Матрёшки 4.0 (:8200)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
M4_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

PORT="${M4_PORT_HUB:-8200}"
DIR="$M4_ROOT/core/hub"

echo "Запуск Хаба Матрёшки на порту :$PORT из $DIR..."
exec python3 -m http.server "$PORT" --directory "$DIR"
