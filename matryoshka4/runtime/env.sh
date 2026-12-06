#!/usr/bin/env bash
# env.sh — Единые переменные окружения комплекса «МАТРЁШКА-4.0»

export M4_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export M4_DATA="${M4_DATA:-$M4_ROOT/data}"
export M4_LOGS="$M4_DATA/logs"

# Порты по стандарту плана v4.0
export HUB_PORT=8200
export IOTA_PORT=3200
export IOTA_PG_PORT=5438
export TB_CORE_PORT=3300
export CSCART_PORT=8080
export ODK_LITE_PORT=8383
export REDIS_PORT=63799
export ERPNEXT_PORT=8000
export OBSERVE_PORT=5080
export SILERO_PORT=8701
export VOSK_PORT=8702
export POLIGON_MODELS_PORT=8101

# Настройки баз данных
export PGHOST=127.0.0.1
export PGPORT=$IOTA_PG_PORT
export PGDATABASE=iota_erp
export PGUSER=colo

export MARIADB_PORT=3306
export MARIADB_DB=cscart_poligon
export MARIADB_USER=cscart

# Node identity
export M4_NODE_CONFIG="$M4_DATA/node.json"

mkdir -p "$M4_DATA" "$M4_LOGS"
