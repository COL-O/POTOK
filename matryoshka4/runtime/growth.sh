#!/usr/bin/env bash
# growth.sh — ежедневная веха саморазвития дома.
#
# Не «магия», а честный рост, который можно проверить:
#   * сколько служб дома живо сейчас и сколько было вчера;
#   * сколько инцидентов и сколько из них дом вылечил сам;
#   * сколько свободной памяти и сколько исцелений сделал watchdog за сутки.
#
# Всё пишется в data/growth/journal-YYYY-MM.jsonl (история) и state.json
# (последняя веха + лучшая за всё время). Из этих данных строится кривая
# роста: если дом деградирует, это видно на следующий день, а не «по памяти».
#
# Запуск: runtime/growth.sh [--quiet]
# Таймер: matryoshka4-growth.timer (раз в сутки)
set -uo pipefail

M4_ROOT="${M4_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
# shellcheck disable=SC1091
source "$M4_ROOT/runtime/env.sh"

GROWTH_DIR="$M4_DATA/growth"
LOG="${M4_LOGS:-$M4_DATA/logs}/growth.log"
mkdir -p "$GROWTH_DIR" "$(dirname "$LOG")"

QUIET=0
[ "${1:-}" = "--quiet" ] && QUIET=1
say() { [ "$QUIET" -eq 1 ] || echo "$*"; }

PORTS="8200 8003 8085 8080 9067 8002 8428 8123 5080 8001 3300 8081 8383 8700 8702 8704"

alive=0; dead=0; dead_list=""
SS_OUT=$(ss -ltn 2>/dev/null || true)
for p in $PORTS; do
  if grep -qE "[:.]${p} " <<< "$SS_OUT"; then
    alive=$((alive+1))
  else
    dead=$((dead+1)); dead_list="$dead_list $p"
  fi
done

units_ok=$(systemctl --user list-units 'matryoshka4-*' --no-legend --plain 2>/dev/null \
  | awk '$3=="active" || $4=="running" {c++} END {print c+0}')
mem_mb=$(awk '/MemAvailable/ {printf "%d", $2/1024}' /proc/meminfo)
load1=$(awk '{print $1}' /proc/loadavg)
watchdog_heals=$(awk -v d="$(date -u +%Y-%m-%d)" '$0 ~ d && /ИСЦЕЛЁН/ {c++} END {print c+0}' \
  "${M4_LOGS:-$M4_DATA/logs}/watchdog.log" 2>/dev/null || echo 0)

TMP_INC="$GROWTH_DIR/.last-incidents.json"
TMP_ST="$GROWTH_DIR/.last-status.json"
curl -s --max-time 3 "http://127.0.0.1:${M4_PORT_ORGANISM:-8003}/api/self-help/incidents" -o "$TMP_INC" 2>/dev/null || : > "$TMP_INC"
curl -s --max-time 3 "http://127.0.0.1:${M4_PORT_ORGANISM:-8003}/api/self-help/status" -o "$TMP_ST" 2>/dev/null || : > "$TMP_ST"

python3 - "$GROWTH_DIR" "$alive" "$dead" "$dead_list" "$units_ok" "$mem_mb" "$load1" \
          "$watchdog_heals" "$TMP_INC" "$TMP_ST" <<'PY'
import json, os, sys, time

(gdir, alive, dead, dead_list, units_ok, mem_mb, load1,
 heals, inc_path, st_path) = sys.argv[1:11]

def load_json_file(path, fallback):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return fallback

inc = load_json_file(inc_path, {})
st = load_json_file(st_path, {})

items = inc.get("incidents") if isinstance(inc, dict) else inc
if isinstance(items, list):
    incidents_total = len(items)
else:
    incidents_total = 0

healed_total = st.get("autonomous_healed_count", 0) if isinstance(st, dict) else 0

ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
day = time.strftime("%Y-%m-%d", time.gmtime())
entry = {
    "ts": ts,
    "day": day,
    "ports_alive": int(alive),
    "ports_dead": int(dead),
    "ports_dead_list": dead_list.split(),
    "units_active": int(units_ok),
    "mem_free_mb": int(mem_mb),
    "loadavg_1": float(load1 or 0),
    "watchdog_heals_today": int(heals),
    "incidents_total": incidents_total,
    "autonomous_healed_total": healed_total,
}
# «здоровье» — простая проверяемая метрика, не выдумка
entry["health_index"] = round(
    (entry["ports_alive"] / max(1, entry["ports_alive"] + entry["ports_dead"])) * 100, 1
)

state_path = os.path.join(gdir, "state.json")
best = 0.0
prev = None
if os.path.isfile(state_path):
    try:
        prev_state = json.load(open(state_path, encoding="utf-8"))
        best = float(prev_state.get("best_health_index", 0))
        prev = prev_state.get("last")
    except Exception:
        pass

best = max(best, entry["health_index"])
delta = None
if prev:
    delta = round(entry["health_index"] - float(prev.get("health_index", 0)), 1)
entry["health_delta_vs_prev"] = delta

with open(os.path.join(gdir, f"journal-{day[:7]}.jsonl"), "a", encoding="utf-8") as f:
    f.write(json.dumps(entry, ensure_ascii=False) + "\n")

with open(state_path, "w", encoding="utf-8") as f:
    json.dump({
        "best_health_index": best,
        "last": entry,
        "updated": ts,
    }, f, ensure_ascii=False, indent=2)

# Слово вехи — коротко, без прикрас
word = "рост" if (delta is None or delta >= 0) else "просадка"
print(f"ВЕХА {ts}: {word}. Живых портов {entry['ports_alive']} из "
      f"{entry['ports_alive'] + entry['ports_dead']}, юнитов {entry['units_active']}, "
      f"ОЗУ {entry['mem_free_mb']} МБ, исцелений за сутки {entry['watchdog_heals_today']}, "
      f"инцидентов {incidents_total}, самовылечено {healed_total}. "
      f"Индекс здоровья {entry['health_index']} (лучший {best}).")
if entry["ports_dead_list"]:
    print("  молчат порты: " + ", ".join(entry["ports_dead_list"]))
if delta is not None and delta < 0:
    print("  ВНИМАНИЕ: дом просел относительно прошлой вехи — смотреть watchdog.log.")
PY

say "$(date -u '+%Y-%m-%dT%H:%M:%SZ') веха записана в $GROWTH_DIR" | tee -a "$LOG" >/dev/null
