#!/usr/bin/env bash
# sleep.sh — остановка проекта, чтобы освободить оборудование от нагрузки.
#
# Два профиля:
#   light — гасим тяжёлые и необязательные службы (наблюдаемость, OLAP, ERP,
#           станки). Дом остаётся живым: хаб, организм, шина, реестр, голос.
#   deep  — гасим всё, кроме минимального ядра (хаб + организм + шина):
#           хватает, чтобы открыть чат и разбудить дом командой wake.sh.
#
# Ничего не удаляется: остановка — это сон, а не смерть. Состояние (что именно
# остановлено) пишется в data/sleep.json, и wake.sh поднимает ровно это.
#
# Запуск:  runtime/sleep.sh [light|deep] ["причина"]
# Будильник: runtime/wake.sh
set -uo pipefail

M4_ROOT="${M4_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
# shellcheck disable=SC1091
source "$M4_ROOT/runtime/env.sh"

PROFILE="${1:-light}"
REASON="${2:-освобождение оборудования}"
STATE="$M4_DATA/sleep.json"
FLAG="$M4_DATA/sleep.flag"
LOG="${M4_LOGS:-$M4_DATA/logs}/lifecycle.log"
mkdir -p "$(dirname "$LOG")"

case "$PROFILE" in
  light|deep) ;;
  *) echo "Профиль: light | deep" >&2; exit 2 ;;
esac

# Порядок важен: сначала потребители, потом основания.
LIGHT_UNITS="
matryoshka4-inventree.service
matryoshka4-tbcore.service
matryoshka4-iota.service
matryoshka4-odk.service
matryoshka4-robo.service
matryoshka4-victoriametrics.service
matryoshka4-observe.service
matryoshka4-clickhouse.service
"

DEEP_UNITS="
$LIGHT_UNITS
matryoshka4-caddy.service
matryoshka4-harmonizer.service
matryoshka4-cola.service
matryoshka4-phpfpm.service
matryoshka4-redis.service
matryoshka4-mariadb.service
matryoshka4-pg.service
"

UNITS="$LIGHT_UNITS"
[ "$PROFILE" = "deep" ] && UNITS="$DEEP_UNITS"

mem_free_mb() { awk '/MemAvailable/ {printf "%d", $2/1024}' /proc/meminfo; }
stamp() { date -u '+%Y-%m-%dT%H:%M:%SZ'; }

BEFORE=$(mem_free_mb)
STOPPED=""
echo "$(stamp) СОН профиль=$PROFILE причина=\"$REASON\" ОЗУ свободно ${BEFORE} МБ" | tee -a "$LOG"

for unit in $UNITS; do
  [ -z "$unit" ] && continue
  if systemctl --user is-active --quiet "$unit" 2>/dev/null; then
    systemctl --user stop "$unit" 2>/dev/null && echo "  ⌛ остановлен $unit" | tee -a "$LOG"
    STOPPED="$STOPPED $unit"
  fi
done

# Лента журналов служб тоже не нужна во сне
if systemctl --user is-active --quiet matryoshka4-observe-feed.timer 2>/dev/null; then
  systemctl --user stop matryoshka4-observe-feed.timer 2>/dev/null \
    && echo "  ⌛ остановлен matryoshka4-observe-feed.timer" | tee -a "$LOG"
  STOPPED="$STOPPED matryoshka4-observe-feed.timer"
fi

AFTER=$(mem_free_mb)
python3 - "$STATE" "$FLAG" "$PROFILE" "$REASON" "$BEFORE" "$AFTER" "$STOPPED" <<'PY'
import json, sys, time
state, flag, profile, reason, before, after, stopped = sys.argv[1:8]
data = {
    "profile": profile,
    "reason": reason,
    "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    "mem_free_before_mb": int(before),
    "mem_free_after_mb": int(after),
    "stopped": [u for u in stopped.split() if u],
}
with open(state, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
with open(flag, "w", encoding="utf-8") as f:
    f.write(f"{profile} {data['ts']}\n")
PY

echo "$(stamp) СОН завершён: свободно ${AFTER} МБ (было ${BEFORE}, +$((AFTER-BEFORE)) МБ). Будильник: runtime/wake.sh" | tee -a "$LOG"
