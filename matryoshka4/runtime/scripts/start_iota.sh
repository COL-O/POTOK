#!/usr/bin/env bash
# start_iota.sh — Запуск IOTA-SDK ERP (:8081) в симбиозе с COL-A (СОЛА)
# Поддерживает режим материнского комплекса (MASTER_HUB) и отпочкованного узла (EDGE_DEVICE).
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BIN="$DIR/matryoshka4/erp/iota/bin/iota-server"

if [ ! -x "$BIN" ]; then
    echo "Сборка iota-server..."
    cd "$DIR/matryoshka4/erp/iota" && go build -o bin/iota-server .
fi

PORT="${M4_PORT_IOTA:-8081}"
DATA_DIR="${M4_DATA:-$DIR/matryoshka4/data}/iota"
COLA_URL="${COLA_URL:-http://127.0.0.1:9067}"
MODE="${BUDDING_MODE:-MASTER_HUB}"
DEVICE="${BUDDING_DEVICE:-master-plant-hub}"

echo "Запуск IOTA-SDK ERP на :$PORT (Режим: $MODE, Состыковка: $COLA_URL)..."
exec "$BIN" -port "$PORT" -data "$DATA_DIR" -cola "$COLA_URL" -mode "$MODE" -device "$DEVICE"
