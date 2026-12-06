#!/usr/bin/env bash
# start_openobserve.sh — Запуск сервера OpenObserve (:5080) для комплекса «МАТРЁШКА»

set -e
source "$(dirname "${BASH_SOURCE[0]}")/../env.sh"

export OPENOBSERVE_PORT=5080
echo "Запуск сервера OpenObserve на :$OPENOBSERVE_PORT..."

exec python3 "$M4_ROOT/observe/server.py"
