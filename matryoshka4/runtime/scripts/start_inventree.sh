#!/usr/bin/env bash
# start_inventree.sh — Запуск InvenTree (BOM и склад) на порту 8001.
# Использует общий Python Матрёшки (.venv-m4), база SQLite в data/inventree.
set -euo pipefail

M4_ROOT="${M4_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
# shellcheck disable=SC1091
source "$M4_ROOT/runtime/env.sh"

INV="$M4_ROOT/erp/inventree"
MANAGE="$INV/src/backend/InvenTree/manage.py"
[ -f "$MANAGE" ] || { echo "InvenTree не установлен: нет $MANAGE" >&2; exit 1; }

PY="${M4_PY:-$M4_ROOT/.venv-m4/bin/python}"
[ -x "$PY" ] || PY=python3

mkdir -p "$M4_DATA/inventree"/{static,media,backup,plugins}

export INVENTREE_DEBUG="${INVENTREE_DEBUG:-true}"
export INVENTREE_CONFIG_FILE="$M4_DATA/inventree/config.yaml"
export INVENTREE_SECRET_KEY_FILE="$M4_DATA/inventree/secret_key.txt"
export INVENTREE_STATIC_ROOT="$M4_DATA/inventree/static"
export INVENTREE_MEDIA_ROOT="$M4_DATA/inventree/media"
export INVENTREE_BACKUP_DIR="$M4_DATA/inventree/backup"
export INVENTREE_PLUGIN_DIR="$M4_DATA/inventree/plugins"
export INVENTREE_DB_ENGINE=sqlite3
export INVENTREE_DB_NAME="$M4_DATA/inventree/inventree.db"
export INVENTREE_SITE_URL="http://localhost:8001"
export INVENTREE_ALLOWED_HOSTS="localhost,127.0.0.1,0.0.0.0,*"

# Первый старт: миграции схемы
if [ ! -f "$M4_DATA/inventree/inventree.db" ]; then
  echo "InvenTree: первый запуск — миграции базы…"
  ( cd "$INV/src/backend/InvenTree" && "$PY" "$MANAGE" migrate --no-input )
fi

# Администратор (логин admin / admin123) — создаётся один раз
if [ ! -f "$M4_DATA/inventree/.admin_created" ]; then
  ( cd "$INV/src/backend/InvenTree" && "$PY" "$MANAGE" shell -c "
from django.contrib.auth import get_user_model
U = get_user_model()
if not U.objects.filter(username='admin').exists():
    U.objects.create_superuser('admin', 'admin@potok.local', 'admin123')
" ) && touch "$M4_DATA/inventree/.admin_created" || true
fi

echo "Запуск InvenTree на :$M4_PORT_INVENTREE"
cd "$INV/src/backend/InvenTree"
exec "$PY" "$MANAGE" runserver "0.0.0.0:${M4_PORT_INVENTREE}" --noreload
