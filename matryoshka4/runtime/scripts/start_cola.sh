#!/usr/bin/env bash
# start_cola.sh — Запуск независимого доверенного реестра COL-A (СОЛА) (:9067, P2P :9066)

set -e
source "$(dirname "${BASH_SOURCE[0]}")/../env.sh"

NODE_NUM="${COLA_NODE_NUM:-${ERACHAIN_NODE_NUM:-0}}"
PORT="${M4_PORT_COLA_REST:-${M4_PORT_ERACHAIN_REST:-9067}}"
P2P_PORT="${M4_PORT_COLA_P2P:-${M4_PORT_ERACHAIN_P2P:-9066}}"
DATA_DIR="${M4_DATA}/cola"
mkdir -p "$DATA_DIR"

BIN="$M4_ROOT/erp/cola/cola-node"
if [ ! -x "$BIN" ]; then
    echo "[COL-A] Сборка бинарного узла COL-A (СОЛА)..."
    (cd "$M4_ROOT/erp/cola" && go build -o cola-node .)
fi

echo "Запуск COL-A (СОЛА) Нода #$NODE_NUM на :$PORT (P2P :$P2P_PORT)..."
exec "$BIN" -node "$NODE_NUM" -port "$PORT" -p2p "$P2P_PORT" -data "$DATA_DIR"
