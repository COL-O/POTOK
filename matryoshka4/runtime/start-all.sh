#!/usr/bin/env bash
# start-all.sh — Запуск всей Матрёшки 4.0: базы, службы, модули, шлюз, ядро.
# Порядок важен: сначала базы, затем службы приложений, затем расширенные модули,
# в конце — хаб и шлюз (точка входа).
#
# Переменные:
#   M4_SKIP_HEAVY=1  — не поднимать тяжёлые модули (InvenTree, ERPNext)
#   M4_ONLY="hub,tb" — поднять только перечисленные компоненты
set -uo pipefail

M4_ROOT="${M4_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
# shellcheck disable=SC1091
source "$M4_ROOT/runtime/env.sh"
export M4_ROOT

log() { printf '\n== %s ==\n' "$1"; }

want() { # want <имя> — фильтр по M4_ONLY
  [ -z "${M4_ONLY:-}" ] && return 0
  case ",$M4_ONLY," in *",$1,"*) return 0 ;; esac
  return 1
}

start() { # start <имя> <скрипт|команда…>
  local name="$1"; shift
  want "$name" || { echo "  – $name (пропущено)"; return 0; }
  if "$@" >"$M4_LOGS/start-$name.out" 2>&1; then
    echo "  ✔ $name"
  else
    echo "  ✖ $name — смотрите $M4_LOGS/start-$name.out"
  fi
}

# Фоновый запуск бинарника с pid-файлом
start_bin() { # start_bin <имя> <pid-файл> <команда…>
  local name="$1"; local pidf="$2"; shift 2
  want "$name" || { echo "  – $name (пропущено)"; return 0; }
  if [ -f "$pidf" ] && kill -0 "$(cat "$pidf" 2>/dev/null)" 2>/dev/null; then
    echo "  ↺ $name уже работает (pid $(cat "$pidf"))"; return 0
  fi
  nohup "$@" >"$M4_LOGS/$name.log" 2>&1 &
  echo $! > "$pidf"
  echo "  ✔ $name (pid $!)"
}

log "Базы данных"
start "postgres" "$M4_ROOT/runtime/pg-start.sh"
start "mariadb"  "$M4_ROOT/runtime/mariadb-start.sh"
start "redis"    "$M4_ROOT/runtime/redis-start.sh"

log "Службы приложений"
start "php-fpm"  "$M4_ROOT/runtime/phpfpm-start.sh"
start_bin "iota" "$M4_DATA/iota.pid" "$M4_ROOT/runtime/iota-start.sh"
start "odk"      "$M4_ROOT/runtime/odk-start.sh"

if [ -x "$M4_ROOT/runtime/erp-start.sh" ] && [ -d "$M4_ROOT/erp/frappe-bench" ] && [ "${M4_SKIP_HEAVY:-0}" != "1" ]; then
  start "erpnext" "$M4_ROOT/runtime/erp-start.sh"
fi

log "Расширенные модули"
# tb-core — Catena-X паспорта, OFacT-планировщик, реестр кооперации, техкарты GitBuilding
if [ -x "$M4_ROOT/erp/tb-core/tb-core" ]; then
  start_bin "tb-core" "$M4_DATA/tb-core.pid" env PORT="$M4_PORT_TB" DATA_DIR="$M4_DATA/tb-core" "$M4_ROOT/erp/tb-core/tb-core"
fi

# OpenObserve — наблюдаемость всего комплекса
[ -x "$M4_ROOT/runtime/scripts/start_openobserve.sh" ] && \
  start_bin "openobserve" "$M4_DATA/openobserve.pid" "$M4_ROOT/runtime/scripts/start_openobserve.sh"

# Робо-завод на CozoDB (Datalog, цифровые двойники станков)
[ -x "$M4_ROOT/runtime/scripts/start_robofactory.sh" ] && \
  start_bin "robofactory" "$M4_DATA/robofactory.pid" "$M4_ROOT/runtime/scripts/start_robofactory.sh"

# VictoriaMetrics — сверхлёгкий сервер пульса и временных рядов на Go (:8428, 25 МБ ОЗУ)
[ -x "$M4_ROOT/runtime/scripts/start_victoriametrics.sh" ] && \
  start_bin "victoriametrics" "$M4_DATA/victoriametrics.pid" "$M4_ROOT/runtime/scripts/start_victoriametrics.sh"

# Многомерная аналитическая система ClickHouse (chdb v26.11 OLAP гиперкуб)
[ -x "$M4_ROOT/runtime/scripts/start_clickhouse.sh" ] && \
  start_bin "clickhouse" "$M4_DATA/clickhouse.pid" "$M4_ROOT/runtime/scripts/start_clickhouse.sh"

# Независимый доверенный реестр COL-A (СОЛА) (учет вклада, нотариат, DEX)
[ -x "$M4_ROOT/runtime/scripts/start_cola.sh" ] && \
  start_bin "cola" "$M4_DATA/cola.pid" "$M4_ROOT/runtime/scripts/start_cola.sh"

# Go Core Organism (L1/L2 шина событий, HDC/KAN, Prometheus :8085)
[ -x "$M4_ROOT/runtime/scripts/start_core_organism.sh" ] && \
  start_bin "core-organism" "$M4_DATA/core_organism.pid" "$M4_ROOT/runtime/scripts/start_core_organism.sh"

# Нервная система (Поле Вернадского, рой малых моделей, симбиоз)
[ -x "$M4_ROOT/runtime/scripts/start_organism.sh" ] && \
  start_bin "organism" "$M4_DATA/organism.pid" "$M4_ROOT/runtime/scripts/start_organism.sh"

# Silero Clean TTS — синтез речи и голосовое управление (:8700)
[ -x "$M4_ROOT/runtime/scripts/start_tts.sh" ] && \
  start_bin "silero-tts" "$M4_DATA/silero_tts.pid" "$M4_ROOT/runtime/scripts/start_tts.sh"

# Vosk STT — распознавание речи и цеховых команд (:8702)
[ -x "$M4_ROOT/runtime/scripts/start_stt.sh" ] && \
  start_bin "vosk-stt" "$M4_DATA/vosk_stt.pid" "$M4_ROOT/runtime/scripts/start_stt.sh"

# Silero Field Harmonizer & DB Listener — слушает пространство и базы (:8704)
[ -x "$M4_ROOT/runtime/scripts/start_harmonizer.sh" ] && \
  start_bin "silero-harmonizer" "$M4_DATA/silero_harmonizer.pid" "$M4_ROOT/runtime/scripts/start_harmonizer.sh"

# InvenTree — тяжёлый Django, по умолчанию поднимаем, если не отключён
if [ "${M4_SKIP_HEAVY:-0}" != "1" ] && [ -x "$M4_ROOT/runtime/scripts/start_inventree.sh" ]; then
  start_bin "inventree" "$M4_DATA/inventree.pid" "$M4_ROOT/runtime/scripts/start_inventree.sh"
fi

log "Ядро и шлюз"
start_bin "hub"   "$M4_DATA/hub.pid"   "$M4_ROOT/runtime/hub-start.sh"
start     "caddy" "$M4_ROOT/runtime/caddy-start.sh"

log "Проверка портов"
for p in "${M4_PORT_PG}:postgres" "${M4_PORT_MARIADB}:mariadb" \
         "${M4_PORT_REDIS}:redis" "${M4_PORT_PHPFPM}:php-fpm" \
         "${M4_PORT_IOTA}:iota" "${M4_PORT_ODK}:odk" \
         "${M4_PORT_TB}:tb-core" "${M4_PORT_OBSERVE}:openobserve" \
         "${M4_PORT_VICTORIA}:victoriametrics" \
         "${M4_PORT_CLICKHOUSE}:clickhouse" \
         "${M4_PORT_COLA_REST:-${M4_PORT_ERACHAIN_REST}}:cola" \
         "${M4_PORT_ROBO}:robofactory" "${M4_PORT_ORGANISM}:organism" \
         "${M4_PORT_CORE_BUS}:core-organism" \
         "${M4_PORT_TTS}:silero-tts" "${M4_PORT_STT}:vosk-stt" \
         "${M4_PORT_HARMONIZER}:silero-harmonizer" \
         "${M4_PORT_INVENTREE}:inventree" \
         "${M4_PORT_HUB}:hub" "${M4_PORT_CADDY}:caddy"; do
  port="${p%%:*}"; name="${p##*:}"
  if ss -ltn 2>/dev/null | grep -qE "[:.]${port} "; then
    echo "  ✔ $name :$port"
  else
    echo "  – $name :$port — не слушает"
  fi
done

echo
echo "Точка входа: http://localhost:${M4_PORT_CADDY}/"
echo "Хаб (единое окно): http://localhost:${M4_PORT_HUB}/"
echo "Диагностика: $M4_ROOT/runtime/health.sh"

# Предполётный опрос по листу (функции, не только порты) — допуск к работе.
# Полный лист: docs/ОПРОСНЫЙ-ЛИСТ-ПЕРЕД-ПУСКОМ.md
echo
echo "== Предполётный опрос (preflight) =="
python3 "$M4_ROOT/runtime/preflight.py" || echo \
  "  ⚠ борт НЕ готов — см. строки ✗ выше (лист: docs/ОПРОСНЫЙ-ЛИСТ-ПЕРЕД-ПУСКОМ.md)"
