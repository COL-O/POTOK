#!/usr/bin/env bash
# start.sh — Запуск комплекса «МАТРЁШКА-4.0»

source "$(dirname "${BASH_SOURCE[0]}")/env.sh"

echo "=== Запуск Матрёшка-4.0 ==="

# 1. Запуск tb-core
if [ -f "$M4_ROOT/erp/tb-core/tb-core" ]; then
    echo "Запуск tb-core на :$TB_CORE_PORT..."
    PORT=$TB_CORE_PORT nohup "$M4_ROOT/erp/tb-core/tb-core" > "$M4_LOGS/tb-core.log" 2>&1 &
    echo $! > "$M4_DATA/tb-core.pid"
fi

# 2. Если на машине развернут PostgreSQL ERP (:5438)
if [ -d "$M4_ROOT/erp/pgdata" ]; then
    echo "Запуск PostgreSQL ERP :$IOTA_PG_PORT..."
    pg_ctl -D "$M4_ROOT/erp/pgdata" -l "$M4_LOGS/pg.log" start 2>/dev/null || true
fi

# 3. Если есть хаб
if [ -f "$M4_ROOT/core/hub/matryoshka4_hub" ]; then
    echo "Запуск Хаба v4 на :$HUB_PORT..."
    nohup "$M4_ROOT/core/hub/matryoshka4_hub" > "$M4_LOGS/hub.log" 2>&1 &
    echo $! > "$M4_DATA/hub.pid"
fi

sleep 1
"$M4_ROOT/runtime/health.sh"
