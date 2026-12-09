#!/usr/bin/env bash
# start_robofactory.sh — Запуск сервиса Автономного Робо-Завода (CozoDB :8002)

set -e
source "$(dirname "${BASH_SOURCE[0]}")/../env.sh"

export ROBO_PORT=8002
echo "Запуск сервера Автономного Робо-Завода на :$ROBO_PORT (CozoDB)..."

PY="${M4_PY:-$M4_ROOT/.venv-m4/bin/python}"
[ -x "$PY" ] || PY=python3
exec "$PY" "$M4_ROOT/robotics/service.py"
