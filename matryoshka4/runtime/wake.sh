#!/usr/bin/env bash
# wake.sh — пробуждение дома после sleep.sh.
# Поднимает ровно те службы, что были остановлены (data/sleep.json), в
# обратном порядке — основания раньше потребителей.
#
# Запуск: runtime/wake.sh
set -uo pipefail

M4_ROOT="${M4_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
# shellcheck disable=SC1091
source "$M4_ROOT/runtime/env.sh"

STATE="$M4_DATA/sleep.json"
FLAG="$M4_DATA/sleep.flag"
LOG="${M4_LOGS:-$M4_DATA/logs}/lifecycle.log"
mkdir -p "$(dirname "$LOG")"

mem_free_mb() { awk '/MemAvailable/ {printf "%d", $2/1024}' /proc/meminfo; }
stamp() { date -u '+%Y-%m-%dT%H:%M:%SZ'; }

if [ ! -f "$STATE" ]; then
  echo "Нет записи о сне ($STATE) — нечего будить." | tee -a "$LOG"
  rm -f "$FLAG"
  exit 0
fi

UNITS=$(python3 - "$STATE" <<'PY'
import json, sys
try:
    data = json.load(open(sys.argv[1], encoding="utf-8"))
except Exception:
    sys.exit(0)
print("\n".join(reversed(data.get("stopped") or [])))
PY
)

BEFORE=$(mem_free_mb)
echo "$(stamp) ПРОБУЖДЕНИЕ (ОЗУ свободно ${BEFORE} МБ)" | tee -a "$LOG"

for unit in $UNITS; do
  [ -z "$unit" ] && continue
  systemctl --user reset-failed "$unit" 2>/dev/null || true
  systemctl --user start "$unit" 2>/dev/null \
    && echo "  ☀ поднят $unit" | tee -a "$LOG" \
    || echo "  ! не поднялся $unit" | tee -a "$LOG"
done

rm -f "$FLAG"
AFTER=$(mem_free_mb)
echo "$(stamp) ПРОБУЖДЕНИЕ завершено: свободно ${AFTER} МБ. Дальше watchdog проверит порты." | tee -a "$LOG"
