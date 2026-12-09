#!/usr/bin/env bash
# start_victoriametrics.sh — Запуск сверхлёгкого Go-сервера временных рядов VictoriaMetrics (:8428)
# Специально оптимизирован для ноутбуков 10+ лет (2–4 ГБ ОЗУ, Core i3/i5, низкое потребление диска)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
M4_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

source "$M4_ROOT/runtime/env.sh"

PORT="${M4_PORT_VICTORIA:-8428}"
DATA_DIR="${M4_DATA}/victoria_metrics"
mkdir -p "$DATA_DIR"

BIN="$M4_ROOT/bin/victoria-metrics"
if [ ! -x "$BIN" ]; then
  echo "[VictoriaMetrics] Ошибка: Исполняемый файл $BIN не найден или нет прав на исполнение." >&2
  exit 1
fi

echo "[VictoriaMetrics] Запуск сверхлёгкого сервера пульса и метрик на порту :$PORT..."
echo "[*] Режим экономии ОЗУ для ноутбуков 10+ лет: memory.allowedBytes=128MB, retention=1M"

exec "$BIN" \
  -storageDataPath="$DATA_DIR" \
  -httpListenAddr="0.0.0.0:$PORT" \
  -memory.allowedBytes=128MB \
  -search.maxMemoryPerQuery=32MB \
  -retentionPeriod=1M
