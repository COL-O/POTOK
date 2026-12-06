#!/usr/bin/env bash
# symbiosis_cron.sh — Регулярная пульсация и синхронизация памяти Дома с OpenObserve

set -e
source "$(dirname "${BASH_SOURCE[0]}")/../env.sh"

echo "[Симбиоз] Запуск синхронизации памяти и пульса Матрёшка-4..."
python3 "$M4_ROOT/organism/symbiosis.py"
