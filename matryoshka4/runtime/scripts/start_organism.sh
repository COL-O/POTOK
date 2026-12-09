#!/usr/bin/env bash
# start_organism.sh — Запуск Нервной системы единого организма «МАТРЁШКА / ПОТОК» (:8003)

set -e
source "$(dirname "${BASH_SOURCE[0]}")/../env.sh"

export ORGANISM_PORT=8003
echo "Запуск Нервной системы Единого Организма на :$ORGANISM_PORT..."

PY="${M4_PY:-$M4_ROOT/.venv-m4/bin/python}"
[ -x "$PY" ] || PY=python3
exec "$PY" "$M4_ROOT/organism/neural_mesh.py"
