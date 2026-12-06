#!/usr/bin/env bash
# health.sh — Единая диагностика здоровья сервисов Матрёшка-4.0

source "$(dirname "${BASH_SOURCE[0]}")/env.sh"

echo "================================================="
echo "  МАТРЁШКА-4.0 // ПРОВЕРКА ЗДОРОВЬЯ СЕРВИСОВ   "
echo "  Время: $(date -u '+%Y-%m-%d %H:%M:%S UTC')   "
echo "================================================="

check_port() {
    local port=$1
    local name=$2
    if nc -z -w 1 127.0.0.1 "$port" 2>/dev/null; then
        echo -e "[ \033[32mOK\033[0m ] :$port — $name слушает"
        return 0
    else
        echo -e "[\033[31mFAIL\033[0m] :$port — $name НЕ отвечает"
        return 1
    fi
}

check_http() {
    local url=$1
    local name=$2
    local code=$(curl -s -o /dev/null -w "%{http_code}" -m 2 "$url" 2>/dev/null || echo "000")
    if [ "$code" = "200" ] || [ "$code" = "302" ]; then
        echo -e "[ \033[32mOK\033[0m ] $url ($code) — $name"
    else
        echo -e "[\033[33mWARN\033[0m] $url ($code) — $name"
    fi
}

echo "1. Проверка портов:"
check_port "$HUB_PORT" "Хаб Матрёшки v4"
check_port "$IOTA_PORT" "IOTA-SDK ERP"
check_port "$IOTA_PG_PORT" "PostgreSQL ERP"
check_port "$TB_CORE_PORT" "tb-core (Catena/OFacT/Coop)"
check_port "8001" "InvenTree BOM & Inventory"
check_port "8002" "RoboFactory CozoDB Engine"
check_port "8003" "Нервная Система Организма (Neural Mesh)"
check_port "1880" "Node-RED IoT & Automation"
check_port "$CSCART_PORT" "Витрина CS-Cart"
check_port "$SILERO_PORT" "Silero TTS"
check_port "$OBSERVE_PORT" "OpenObserve"

echo ""
echo "2. Проверка HTTP API:"
check_http "http://127.0.0.1:$TB_CORE_PORT/health" "tb-core health"
check_http "http://127.0.0.1:$TB_CORE_PORT/gitbuilding/" "GitBuilding Open Hardware Guide"
check_http "http://localhost:8001/api/" "InvenTree REST API (:8001)"
check_http "http://127.0.0.1:8002/api/health" "RoboFactory CozoDB Engine (:8002)"
check_http "http://127.0.0.1:8003/api/organism/state" "Нервная Система Организма (:8003)"
check_http "http://127.0.0.1:1880/" "Node-RED Web Editor (:1880)"
check_http "http://127.0.0.1:$TB_CORE_PORT/api/v1/coop/balances" "tb-core LETS zero-sum"
check_http "http://127.0.0.1:$HUB_PORT/" "Хаб единое окно"

echo "================================================="
