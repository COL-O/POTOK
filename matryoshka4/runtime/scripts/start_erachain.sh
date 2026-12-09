#!/usr/bin/env bash
# start_erachain.sh — Псевдоним для запуска COL-A (СОЛА) (:9067, P2P :9066)
exec "$(dirname "${BASH_SOURCE[0]}")/start_cola.sh" "$@"

