#!/usr/bin/env bash
# watchdog.sh — самовосстановление дома Матрёшки 4.0.
#
# Что делает: обходит службы дома по карте «порт → юнит», находит упавшие
# и поднимает их через systemd (единственный законный хозяин процессов),
# а не через pkill/Popen. Ведёт журнал, соблюдает лимит перезапусков и
# уважает режим сна (sleep.sh): намеренно остановленное ночью не будит.
#
# Запуск:  runtime/watchdog.sh [--dry-run] [--quiet]
# Таймер:  matryoshka4-watchdog.timer (каждые 2 минуты)
set -uo pipefail

M4_ROOT="${M4_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
# shellcheck disable=SC1091
source "$M4_ROOT/runtime/env.sh"

LOGS="${M4_LOGS:-$M4_DATA/logs}"
STATE_DIR="$M4_DATA/watchdog"
SLEEP_FLAG="$M4_DATA/sleep.flag"
SLEEP_STATE="$M4_DATA/sleep.json"
LOG="$LOGS/watchdog.log"
MAX_PER_HOUR="${M4_WATCHDOG_MAX_PER_HOUR:-3}"
DRY=0
QUIET=0

for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY=1 ;;
    --quiet) QUIET=1 ;;
  esac
done

mkdir -p "$LOGS" "$STATE_DIR"

say() { [ "$QUIET" -eq 1 ] || echo "$*"; }
log() {
  local line
  line="$(date -u '+%Y-%m-%dT%H:%M:%SZ') $*"
  echo "$line" >> "$LOG"
  say "$line"
}

# Карта дома: порт|юнит|имя|класс
# crit — держим всегда; opt — держим, если юнит включён (enabled),
# чтобы намеренно остановленное (сон, ремонт) не поднималось обратно.
MAP="
8200|matryoshka4-hub.service|Хаб (единое окно)|crit
8003|matryoshka4-organism.service|Организм / Поле Вернадского|crit
8085|matryoshka4-core-organism.service|Go Core шина L1/L2|crit
8080|matryoshka4-caddy.service|Caddy шлюз|crit
9067|matryoshka4-cola.service|COL-A доверенный реестр|crit
8002|matryoshka4-robo.service|RoboFactory CozoDB|opt
8428|matryoshka4-victoriametrics.service|VictoriaMetrics пульс|opt
8123|matryoshka4-clickhouse.service|ClickHouse OLAP|opt
5080|matryoshka4-observe.service|OpenObserve|opt
8001|matryoshka4-inventree.service|InvenTree склад|opt
3300|matryoshka4-tbcore.service|tb-core Catena-X|opt
8081|matryoshka4-iota.service|IOTA ERP|opt
8383|matryoshka4-odk.service|ODK Lite|opt
"

# Известные болезни: юнит, который падает по дефекту сборки, а не по сбою.
# Его будим не чаще раза в час и не считаем «дом болен».
# iota: падает на отсутствующих lens-ассетах SDK (just lens build).
KNOWN_SICK="matryoshka4-iota.service"

listens() {
  # Внимание: без pipefail-ловушки. `ss | grep -q` получает SIGPIPE и
  # под set -o pipefail ложно отвечает «не слушает» на живом порту.
  local out
  out=$(ss -ltn 2>/dev/null) || return 1
  grep -qE "[:.]$1 " <<< "$out"
}

restarts_in_hour() {
  local unit="$1" f="$STATE_DIR/$unit.restarts" now
  now=$(date +%s)
  [ -f "$f" ] || { echo 0; return; }
  # оставить только записи за последний час и посчитать
  awk -v now="$now" '$1 > now-3600' "$f" > "$f.tmp" 2>/dev/null || : > "$f.tmp"
  mv "$f.tmp" "$f"
  wc -l < "$f" | tr -d ' '
}

note_restart() {
  local unit="$1" f="$STATE_DIR/$unit.restarts"
  date +%s >> "$f"
}

is_enabled() {
  systemctl --user is-enabled --quiet "$1" 2>/dev/null
}

target_enabled() {
  systemctl --user is-enabled --quiet matryoshka4.target 2>/dev/null
}

# Держим службу живой, если весь дом включён (matryoshka4.target) или юнит
# включён сам. Явно отложенные (SKIP_UNITS) не трогаем: у них известная
# причина, перезапуск ничего не лечит и только шумит в журнале.
SKIP_UNITS="${M4_WATCHDOG_SKIP:-matryoshka4-iota.service}"

skipped() {
  local unit="$1" u
  for u in $SKIP_UNITS; do [ "$u" = "$unit" ] && return 0; done
  return 1
}

should_hold() {
  local unit="$1"
  skipped "$unit" && return 1
  is_enabled "$unit" && return 0
  target_enabled
}


unit_active() {
  systemctl --user is-active --quiet "$1" 2>/dev/null
}

sleeping() { [ -f "$SLEEP_FLAG" ]; }

in_sleep_list() {
  local unit="$1"
  [ -f "$SLEEP_STATE" ] || return 1
  python3 - "$SLEEP_STATE" "$unit" <<'PY' 2>/dev/null
import json, sys
try:
    data = json.load(open(sys.argv[1], encoding="utf-8"))
except Exception:
    sys.exit(1)
sys.exit(0 if sys.argv[2] in (data.get("stopped") or []) else 1)
PY
}

heal() {
  local port="$1" unit="$2" name="$3" klass="$4"
  if ! should_hold "$unit"; then
    say "  · $name: юнит $unit не входит в заботу сторожа — не трогаю"
    return 0
  fi
  if sleeping && in_sleep_list "$unit"; then
    say "  ~ $name: дом спит, служба остановлена намеренно — не бужу"
    return 0
  fi

  if unit_active "$unit" && listens "$port"; then
    say "  ✔ $name :$port жив"
    return 0
  fi

  local max="$MAX_PER_HOUR"
  [ "$unit" = "$KNOWN_SICK" ] && max=1
  local done_count
  done_count=$(restarts_in_hour "$unit")
  if [ "$done_count" -ge "$max" ]; then
    log "БОЛЬ $name ($unit): достигнут лимит $max перезапусков/час — нужен человек"
    return 1
  fi

  if [ "$DRY" -eq 1 ]; then
    log "СУХОЙ ХОД: поднял бы $name ($unit)"
    return 1
  fi

  log "ИСЦЕЛЕНИЕ $name ($unit): active=$(systemctl --user is-active "$unit" 2>/dev/null || echo unknown), порт :$port не слушает"
  systemctl --user reset-failed "$unit" 2>/dev/null || true
  systemctl --user start --no-block "$unit" 2>/dev/null || true
  note_restart "$unit"

  local i
  for i in 1 2 3 4 5 6 7 8 9 10; do
    sleep 1
    if listens "$port"; then
      log "ИСЦЕЛЁН $name :$port (попытка $i)"
      return 0
    fi
  done
  log "НЕ ВСТАЛ $name :$port после перезапуска ($unit)"
  return 1
}

mem_free_mb() { awk '/MemAvailable/ {printf "%d", $2/1024}' /proc/meminfo; }

main() {
  local ok=0 bad=0
  local start_free
  start_free=$(mem_free_mb)
  log "=== обход дома (ОЗУ свободно ${start_free} МБ)$(sleeping && echo ', режим сна' || true)"

  while IFS='|' read -r port unit name klass; do
    [ -z "${port:-}" ] && continue
    if heal "$port" "$unit" "$name" "$klass"; then
      ok=$((ok+1))
    else
      bad=$((bad+1))
    fi
  done <<< "$MAP"

  local end_free
  end_free=$(mem_free_mb)
  log "ИТОГ: живых $ok, требуют внимания $bad, ОЗУ свободно ${end_free} МБ (было ${start_free} МБ)"
  [ "$bad" -eq 0 ]
}

main "$@"
