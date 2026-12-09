#!/usr/bin/env bash
# stop.sh — Корректная остановка комплекса «МАТРЁШКА-4.0»

source "$(dirname "${BASH_SOURCE[0]}")/env.sh"

echo "=== Остановка Матрёшка-4.0 ==="

stop_pid() {
    local pidfile=$1
    local name=$2
    if [ -f "$pidfile" ]; then
        local pid=$(cat "$pidfile")
        if kill -0 "$pid" 2>/dev/null; then
            echo "Остановка $name (PID $pid)..."
            kill -15 "$pid"
            sleep 1
            kill -9 "$pid" 2>/dev/null || true
        fi
        rm -f "$pidfile"
    fi
}

stop_pid "$M4_DATA/hub.pid" "Хаб"
stop_pid "$M4_DATA/tb-core.pid" "tb-core"
stop_pid "$M4_DATA/inventree.pid" "InvenTree"
stop_pid "$M4_DATA/openobserve.pid" "OpenObserve"
stop_pid "$M4_DATA/robofactory.pid" "RoboFactory CozoDB"
stop_pid "$M4_DATA/core_organism.pid" "Go Core Организм"
stop_pid "$M4_DATA/organism.pid" "Нервная Система Организма"
stop_pid "$M4_DATA/victoriametrics.pid" "VictoriaMetrics"
stop_pid "$M4_DATA/clickhouse.pid" "ClickHouse OLAP"
stop_pid "$M4_DATA/cola.pid" "COL-A Реестр"
stop_pid "$M4_DATA/iota.pid" "IOTA-SDK"
stop_pid "$M4_DATA/silero_tts.pid" "Silero TTS"
stop_pid "$M4_DATA/vosk_stt.pid" "Vosk STT"
stop_pid "$M4_DATA/silero_harmonizer.pid" "Silero Harmonizer"

if [ -d "$M4_ROOT/erp/pgdata" ]; then
    echo "Остановка PostgreSQL ERP..."
    pg_ctl -D "$M4_ROOT/erp/pgdata" stop -m fast 2>/dev/null || true
fi

echo "Все сервисы Матрёшка-4.0 остановлены."
