#!/usr/bin/env bash
# start_erachain.sh — Запуск независимого доверенного реестра Erachain-Go (:9067, P2P :9066)

set -e
source "$(dirname "${BASH_SOURCE[0]}")/../env.sh"

NODE_NUM="${ERACHAIN_NODE_NUM:-0}"
PORT="${M4_PORT_ERACHAIN_REST:-9067}"
P2P_PORT="${M4_PORT_ERACHAIN_P2P:-9066}"
DATA_DIR="${M4_DATA}/erachain"
mkdir -p "$DATA_DIR"

BIN="$M4_ROOT/erp/erachain/erachain-node"
if [ ! -x "$BIN" ]; then
    echo "[Erachain] Сборка бинарного узла Go..."
    (cd "$M4_ROOT/erp/erachain" && go build -o erachain-node .)
fi

echo "Запуск Erachain-Go Нода #$NODE_NUM на :$PORT (P2P :$P2P_PORT)..."
exec "$BIN" -node "$NODE_NUM" -port "$PORT" -p2p "$P2P_PORT" -data "$DATA_DIR"
