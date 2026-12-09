#!/usr/bin/env bash
# budding.sh — CLI-утилита архитектуры «Отпочковывания» (Budding Management)
# Позволяет выделить из монолита Матрёшка-4.0 автономную связку:
# [IOTA-SDK ERP + COL-A (СОЛА) Trust Node + Symbiosis Bridge]
# и запустить её на любом отдельном устройстве (ЧПУ станок, планшет, Raspberry Pi, трактор).

set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BIN="$DIR/matryoshka4/erp/iota/bin/iota-server"
IOTA_URL="${IOTA_URL:-http://127.0.0.1:8081}"
COLA_URL="${COLA_URL:-http://127.0.0.1:9067}"

usage() {
    echo "Использование: $0 <команда> [параметры]"
    echo ""
    echo "Команды:"
    echo "  status                       Показать статус отпочковывания и состыковки"
    echo "  package <name> [type]        Сформировать пакет отпочковывания для устройства"
    echo "                               (Типы: CNC_MACHINE, ASSEMBLY_TERMINAL, FIELD_TRACTOR, WORKSHOP_PI)"
    echo "  sync [hub_url]               Выполнить P2P слияние дельт с материнским хабом"
    echo "  edge-run <name> [port]       Запустить отпочкованный узел в автономном режиме"
    echo ""
    exit 1
}

cmd="${1:-status}"

case "$cmd" in
    status)
        echo "=== СТАТУС СИМБИОЗА И ОТПОЧКОВЫВАНИЯ ==="
        curl -s "$IOTA_URL/api/v1/budding/status" | jq . || echo "IOTA-SDK не запущен на $IOTA_URL"
        ;;
    package)
        dev_name="${2:-edge-terminal-01}"
        dev_type="${3:-ASSEMBLY_TERMINAL}"
        echo "Формирование пакета отпочковывания для '$dev_name' ($dev_type)..."
        curl -s -X POST "$IOTA_URL/api/v1/budding/package" \
            -H "Content-Type: application/json" \
            -d "{\"device_name\": \"$dev_name\", \"device_type\": \"$dev_type\"}" | jq .
        ;;
    sync)
        hub="${2:-http://127.0.0.1:8081}"
        echo "Слияние дельт с материнским хабом $hub..."
        curl -s -X POST "$IOTA_URL/api/v1/budding/sync" \
            -H "Content-Type: application/json" \
            -d "{\"hub_url\": \"$hub\"}" | jq .
        ;;
    edge-run)
        dev_name="${2:-edge-cnc-01}"
        port="${3:-8082}"
        data_dir="/tmp/iota_edge_$dev_name"
        mkdir -p "$data_dir"
        echo "Запуск отпочкованного автономного узла '$dev_name' на порту :$port..."
        exec "$BIN" -port "$port" -data "$data_dir" -cola "$COLA_URL" -mode "EDGE_DEVICE" -device "$dev_name"
        ;;
    *)
        usage
        ;;
esac
