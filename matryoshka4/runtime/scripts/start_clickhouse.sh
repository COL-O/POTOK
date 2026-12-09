#!/usr/bin/env bash
# start_clickhouse.sh — Запуск многомерной аналитической системы ClickHouse (chdb v26.11) на порту :8123

set -e
source "$(dirname "${BASH_SOURCE[0]}")/../env.sh"

PORT="${M4_PORT_CLICKHOUSE:-8123}"
echo "Запуск ClickHouse OLAP (chdb v26.11) на :$PORT..."

PY="${M4_PY:-$M4_ROOT/.venv-m4/bin/python}"
[ -x "$PY" ] || PY=python3
exec "$PY" "$M4_ROOT/organism/clickhouse_multidimensional.py" --server
