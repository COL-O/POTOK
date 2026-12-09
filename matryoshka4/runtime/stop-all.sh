#!/usr/bin/env bash
# Остановка всех служб Матрёшки 4.0 (по портам, без pkill по строке).
set -uo pipefail

M4_ROOT="${M4_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
# shellcheck disable=SC1091
source "$M4_ROOT/runtime/env.sh"

stop_port() { # stop_port <порт> <название>
  local port="$1" name="$2" pid
  pid=$(ss -ltnp 2>/dev/null | grep -E "[:.]${port} " | grep -oP 'pid=\K[0-9]+' | head -1)
  if [ -n "${pid:-}" ]; then
    kill -TERM "$pid" 2>/dev/null && echo "  ✔ $name :$port остановлен (pid $pid)"
    sleep 1
    kill -0 "$pid" 2>/dev/null && kill -KILL "$pid" 2>/dev/null || true
  else
    echo "  – $name :$port не работает"
  fi
}

echo "Остановка Матрёшки 4.0"
stop_port "${M4_PORT_CADDY}" caddy
stop_port "${M4_PORT_HUB}" hub
stop_port "${M4_PORT_CORE_BUS}" core-organism
stop_port "${M4_PORT_ORGANISM}" organism
stop_port "${M4_PORT_TTS}" "silero-tts"
stop_port "${M4_PORT_STT}" "vosk-stt"
stop_port "${M4_PORT_HARMONIZER}" "silero-harmonizer"
stop_port "${M4_PORT_VICTORIA}" victoriametrics
stop_port "${M4_PORT_CLICKHOUSE}" clickhouse
stop_port "${M4_PORT_COLA_REST:-${M4_PORT_ERACHAIN_REST}}" "cola (сола)"
stop_port "${M4_PORT_ROBO}" robofactory
stop_port "${M4_PORT_OBSERVE}" openobserve
stop_port "${M4_PORT_INVENTREE}" inventree
stop_port "${M4_PORT_ODK}" odk
stop_port "${M4_PORT_IOTA}" iota
stop_port "${M4_PORT_TB}" tb-core
stop_port "${M4_PORT_ERPNEXT}" erpnext
stop_port "${M4_PORT_PHPFPM}" php-fpm
stop_port "${M4_PORT_REDIS}" redis
stop_port "${M4_PORT_MARIADB}" mariadb

# PostgreSQL гасим его же pg_ctl, чтобы данные закрылись аккуратно
PGBIN="${PGBIN:-/usr/lib/postgresql/16/bin}"
if [ -f "$M4_DATA/pg/PG_VERSION" ]; then
  "$PGBIN/pg_ctl" -D "$M4_DATA/pg" -m fast -w stop >/dev/null 2>&1 \
    && echo "  ✔ postgres :${M4_PORT_PG} остановлен" \
    || echo "  – postgres не работал"
fi

rm -f "$M4_DATA"/*.pid 2>/dev/null || true
echo "Готово."
