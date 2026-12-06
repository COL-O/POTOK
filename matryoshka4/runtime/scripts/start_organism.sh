#!/usr/bin/env bash
# start_organism.sh — Запуск Нервной системы единого организма «МАТРЁШКА / ПОТОК» (:8003)

set -e
source "$(dirname "${BASH_SOURCE[0]}")/../env.sh"

export ORGANISM_PORT=8003
echo "Запуск Нервной системы Единого Организма на :$ORGANISM_PORT..."

exec python3 "$M4_ROOT/organism/neural_mesh.py"
