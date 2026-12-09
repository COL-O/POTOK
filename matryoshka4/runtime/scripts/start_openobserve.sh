#!/usr/bin/env bash
# start_openobserve.sh — Запуск сервера OpenObserve (:5080) для комплекса «МАТРЁШКА»

set -e
source "$(dirname "${BASH_SOURCE[0]}")/../env.sh"

export OPENOBSERVE_PORT=5080
echo "Запуск сервера OpenObserve на :$OPENOBSERVE_PORT..."

PY="${M4_PY:-$M4_ROOT/.venv-m4/bin/python}"
[ -x "$PY" ] || PY=python3
exec "$PY" "$M4_ROOT/observe/server.py"
