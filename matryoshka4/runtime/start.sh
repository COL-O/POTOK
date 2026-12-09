#!/usr/bin/env bash
# start.sh — Запуск комплекса «МАТРЁШКА-4.0»
# Поддерживает режим автономного цеха (Edge / Ноутбук 10+ лет) и полного серверного контура.

source "$(dirname "${BASH_SOURCE[0]}")/env.sh"

echo "=== Запуск комплекса «МАТРЁШКА-4.0» ==="

start_service() {
    local name=$1
    local port=$2
    local script=$3
    local pidfile=$4
    local logfile=$5

    if [ -n "$port" ] && nc -z -w 1 127.0.0.1 "$port" 2>/dev/null; then
        echo "[*] $name уже запущен и слушает :$port"
        return 0
    fi

    if [ -f "$script" ]; then
        echo "Запуск $name на :$port..."
        nohup "$script" > "$logfile" 2>&1 &
        echo $! > "$pidfile"
    fi
}

# 1. Сверхлёгкие базы данных (Ноутбук 10+ лет)
start_service "VictoriaMetrics" "$M4_PORT_VICTORIA" "$M4_ROOT/runtime/scripts/start_victoriametrics.sh" "$M4_DATA/victoriametrics.pid" "$M4_LOGS/victoria.log"
start_service "ClickHouse OLAP (chdb)" "$M4_PORT_CLICKHOUSE" "$M4_ROOT/runtime/scripts/start_clickhouse.sh" "$M4_DATA/clickhouse.pid" "$M4_LOGS/clickhouse.log"
start_service "CozoDB RoboFactory" "$M4_PORT_ROBO" "$M4_ROOT/runtime/scripts/start_robofactory.sh" "$M4_DATA/robofactory.pid" "$M4_LOGS/robofactory.log"
start_service "COL-A (СОЛА) Реестр" "${M4_PORT_COLA_REST:-9067}" "$M4_ROOT/runtime/scripts/start_cola.sh" "$M4_DATA/cola.pid" "$M4_LOGS/cola.log"

# 2. Производственные ERP и цифровые двойники
if [ -f "$M4_ROOT/erp/tb-core/tb-core" ]; then
    if nc -z -w 1 127.0.0.1 "$M4_PORT_TB" 2>/dev/null; then
        echo "[*] tb-core уже запущен и слушает :$M4_PORT_TB"
    else
        echo "Запуск tb-core на :$M4_PORT_TB..."
        PORT=$M4_PORT_TB nohup "$M4_ROOT/erp/tb-core/tb-core" > "$M4_LOGS/tb-core.log" 2>&1 &
        echo $! > "$M4_DATA/tb-core.pid"
    fi
fi

start_service "InvenTree BOM & WMS" "$M4_PORT_INVENTREE" "$M4_ROOT/runtime/scripts/start_inventree.sh" "$M4_DATA/inventree.pid" "$M4_LOGS/inventree.log"
start_service "IOTA-SDK ERP" "$M4_PORT_IOTA" "$M4_ROOT/runtime/scripts/start_iota.sh" "$M4_DATA/iota.pid" "$M4_LOGS/iota.log"

# 3. Нервная система и наблюдаемость
start_service "Go Core Организм (L1/L2 Шина)" "$M4_PORT_CORE_BUS" "$M4_ROOT/runtime/scripts/start_core_organism.sh" "$M4_DATA/core_organism.pid" "$M4_LOGS/core_organism.log"
start_service "Нервная Система Организма" "$M4_PORT_ORGANISM" "$M4_ROOT/runtime/scripts/start_organism.sh" "$M4_DATA/organism.pid" "$M4_LOGS/organism.log"
start_service "OpenObserve (O2)" "$M4_PORT_OBSERVE" "$M4_ROOT/runtime/scripts/start_openobserve.sh" "$M4_DATA/openobserve.pid" "$M4_LOGS/openobserve.log"

# 4. Голосовой контур и сонификатор
start_service "Silero Clean TTS" "$M4_PORT_TTS" "$M4_ROOT/runtime/scripts/start_tts.sh" "$M4_DATA/silero_tts.pid" "$M4_LOGS/tts.log"
start_service "Vosk Clean STT" "$M4_PORT_STT" "$M4_ROOT/runtime/scripts/start_stt.sh" "$M4_DATA/vosk_stt.pid" "$M4_LOGS/stt.log"
start_service "Silero Harmonizer" "$M4_PORT_HARMONIZER" "$M4_ROOT/runtime/scripts/start_harmonizer.sh" "$M4_DATA/silero_harmonizer.pid" "$M4_LOGS/harmonizer.log"

# 5. Веб-Хаб (Единое окно)
if nc -z -w 1 127.0.0.1 "$M4_PORT_HUB" 2>/dev/null; then
    echo "[*] Хаб v4 уже запущен и слушает :$M4_PORT_HUB"
elif [ -f "$M4_ROOT/core/hub/matryoshka4_hub" ]; then
    echo "Запуск Хаба v4 на :$M4_PORT_HUB..."
    nohup "$M4_ROOT/core/hub/matryoshka4_hub" > "$M4_LOGS/hub.log" 2>&1 &
    echo $! > "$M4_DATA/hub.pid"
elif [ -d "$M4_ROOT/core/hub" ]; then
    echo "Запуск Хаба v4 (статический сервер) на :$M4_PORT_HUB..."
    nohup python3 -m http.server "$M4_PORT_HUB" --directory "$M4_ROOT/core/hub" > "$M4_LOGS/hub.log" 2>&1 &
    echo $! > "$M4_DATA/hub.pid"
fi

# 6. Если на машине развернут серверный PostgreSQL ERP
if [ -d "$M4_ROOT/erp/pgdata" ]; then
    echo "Запуск PostgreSQL ERP :$IOTA_PG_PORT..."
    pg_ctl -D "$M4_ROOT/erp/pgdata" -l "$M4_LOGS/pg.log" start 2>/dev/null || true
fi

# 7. Инициализация сквозного симбиоза Матрёшка-4
if [ -f "$M4_ROOT/organism/symbiosis.py" ]; then
    echo "Инициализация симбиотического моста Матрёшка-4..."
    python3 "$M4_ROOT/organism/symbiosis.py" || true
fi

sleep 1
"$M4_ROOT/runtime/health.sh"
