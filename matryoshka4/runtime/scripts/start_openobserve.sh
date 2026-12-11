#!/usr/bin/env bash
# start_openobserve.sh — Запуск ПОЛНОЦЕННОГО OpenObserve (:5080) для «МАТРЁШКИ 4.0»
# Настоящий движок OpenObserve (Rust): логи, метрики, трассы, SQL-поиск, веб-интерфейс.
# Python-заглушка observe/server.py больше не используется (бэкап рядом).

set -e
source "$(dirname "${BASH_SOURCE[0]}")/../env.sh"

# Локальные секреты и настройки (пароль root, каталог данных)
ENV_FILE="$M4_ROOT/runtime/openobserve.env"
if [ -f "$ENV_FILE" ]; then
    # shellcheck disable=SC1090
    source "$ENV_FILE"
fi

BIN="$M4_ROOT/bin/openobserve"
if [ ! -x "$BIN" ]; then
    echo "[OpenObserve] Бинарник не найден: $BIN" >&2
    echo "[OpenObserve] Ожидается openobserve v0.14.x linux-amd64 в bin/" >&2
    exit 1
fi

mkdir -p "${ZO_DATA_DIR:-$M4_ROOT/data/openobserve}" "$M4_ROOT/runtime/cache"

echo "Запуск OpenObserve на :${ZO_HTTP_PORT:-5080} (данные: ${ZO_DATA_DIR:-$M4_ROOT/data/openobserve})..."
exec "$BIN"
