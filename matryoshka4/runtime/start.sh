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

# 1a. Запуск InvenTree (BOM & Parts Management :8001)
if [ -f "$M4_ROOT/runtime/scripts/start_inventree.sh" ]; then
    echo "Запуск InvenTree на :8001..."
    nohup "$M4_ROOT/runtime/scripts/start_inventree.sh" > "$M4_LOGS/inventree.log" 2>&1 &
    echo $! > "$M4_DATA/inventree.pid"
fi

# 1b. Запуск OpenObserve v1.1.2 (O2 — Телеметрия, логи и зрение организма :5080)
if [ -f "$M4_ROOT/runtime/scripts/start_openobserve.sh" ]; then
    echo "Запуск OpenObserve на :5080..."
    nohup "$M4_ROOT/runtime/scripts/start_openobserve.sh" > "$M4_LOGS/openobserve.log" 2>&1 &
    echo $! > "$M4_DATA/openobserve.pid"
fi

# 1c. Запуск Автономного Робо-Завода (CozoDB :8002)
if [ -f "$M4_ROOT/runtime/scripts/start_robofactory.sh" ]; then
    echo "Запуск Автономного Робо-Завода на :8002..."
    nohup "$M4_ROOT/runtime/scripts/start_robofactory.sh" > "$M4_LOGS/robofactory.log" 2>&1 &
    echo $! > "$M4_DATA/robofactory.pid"
fi

# 1d. Запуск Нервной Системы Единого Организма (:8003)
if [ -f "$M4_ROOT/runtime/scripts/start_organism.sh" ]; then
    echo "Запуск Нервной Системы Единого Организма на :8003..."
    nohup "$M4_ROOT/runtime/scripts/start_organism.sh" > "$M4_LOGS/organism.log" 2>&1 &
    echo $! > "$M4_DATA/organism.pid"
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

# 4. Инициализация сквозного симбиоза Матрёшка-4
if [ -f "$M4_ROOT/organism/symbiosis.py" ]; then
    echo "Инициализация симбиотического моста Матрёшка-4..."
    python3 "$M4_ROOT/organism/symbiosis.py" || true
fi

sleep 1
"$M4_ROOT/runtime/health.sh"
