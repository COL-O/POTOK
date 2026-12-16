#!/usr/bin/env bash
# PostgreSQL Матрёшки 4.0 — свой кластер на порту 54329, данные в $M4_DATA/pg.
# Не трогает системный PostgreSQL :5432 и кластер Матрёшки-3 (/home/colo/opt/iota-pg).
set -euo pipefail

M4_ROOT="${M4_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
# shellcheck disable=SC1091
source "$M4_ROOT/runtime/env.sh"

PGBIN="${PGBIN:-/usr/lib/postgresql/16/bin}"
PGDATA="$M4_DATA/pg"
PGSOCK="$M4_DATA/pg-sock"
PGLOG="$M4_ROOT/runtime/cache/postgres.log"
PORT="${M4_PORT_PG:-54329}"

mkdir -p "$M4_DATA" "$M4_ROOT/runtime/cache" "$PGSOCK"

if [ ! -f "$PGDATA/PG_VERSION" ]; then
  echo "Первый запуск: initdb в $PGDATA"
  "$PGBIN/initdb" -D "$PGDATA" -U postgres --auth-local=trust --auth-host=trust \
    --encoding=UTF8 --locale=C.UTF-8 >/dev/null
  # только локальные подключения
  echo "listen_addresses = '127.0.0.1'" >> "$PGDATA/postgresql.conf"
  echo "port = $PORT" >> "$PGDATA/postgresql.conf"
  echo "unix_socket_directories = '$PGSOCK'" >> "$PGDATA/postgresql.conf"
fi

# Надёжная проверка: pg_isready, а не только pg_ctl status (тот верит PID из
# postmaster.pid даже если PID переиспользован чужим процессом — тогда
# «уже работает» при мёртвом сервере).
if "$PGBIN/pg_isready" -h 127.0.0.1 -p "$PORT" >/dev/null 2>&1; then
  echo "PostgreSQL уже работает (:${PORT})"
  exit 0
fi
if [ -f "$PGDATA/postmaster.pid" ]; then
  stale_pid="$(head -1 "$PGDATA/postmaster.pid" 2>/dev/null || true)"
  if [ -z "$stale_pid" ] || [ "$(ps -p "$stale_pid" -o comm= 2>/dev/null | tr -d ' ')" != "postgres" ]; then
    echo "Сброс устаревшего postmaster.pid (PID ${stale_pid:-?} — не postgres)"
    rm -f "$PGDATA/postmaster.pid"
  fi
fi

echo "Запуск PostgreSQL :$PORT (данные: $PGDATA)"
"$PGBIN/pg_ctl" -D "$PGDATA" -l "$PGLOG" -w -t 30 start

for i in $(seq 1 30); do
  if "$PGBIN/pg_isready" -h 127.0.0.1 -p "$PORT" >/dev/null 2>&1; then
    echo "PostgreSQL готов (:${PORT})"
    exit 0
  fi
  sleep 0.5
done

echo "PostgreSQL не поднялся — смотрите $PGLOG" >&2
tail -20 "$PGLOG" >&2
exit 1
