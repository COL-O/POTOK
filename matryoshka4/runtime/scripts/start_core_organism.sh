#!/usr/bin/env bash
# start_core_organism.sh — Запуск Go-ядра Организма (L1/L2 шина, HDC, KAN, Prometheus :8080, UDP :9000)

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../env.sh"

PORT="${M4_PORT_CORE_BUS:-8080}"
UDP_PORT="${M4_PORT_CORE_UDP:-9000}"
BIN="$M4_ROOT/bin/organism"
if [ ! -x "$BIN" ]; then
    echo "[Core Organism] Сборка bin/organism..."
    ( cd "$M4_ROOT/flat" 2>/dev/null && make build ) || \
        ( cd /home/colo/POTOK/flat && go build -o "$M4_ROOT/bin/organism" ./cmd/organism )
fi

echo "[Core Organism] Запуск Go-ядра на HTTP :$PORT и UDP :$UDP_PORT..."
export ORGANISM_DAEMON=1
export ORGANISM_PORT="$PORT"
export ORGANISM_UDP_PORT="$UDP_PORT"

exec "$BIN"
