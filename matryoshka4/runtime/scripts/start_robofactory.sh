#!/usr/bin/env bash
# start_robofactory.sh — Запуск сервиса Автономного Робо-Завода (CozoDB :8002)

set -e
source "$(dirname "${BASH_SOURCE[0]}")/../env.sh"

export ROBO_PORT=8002
echo "Запуск сервера Автономного Робо-Завода на :$ROBO_PORT (CozoDB)..."

exec python3 "$M4_ROOT/robotics/service.py"
