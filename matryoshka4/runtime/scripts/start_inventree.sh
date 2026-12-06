#!/usr/bin/env bash
# start_inventree.sh — Запуск полноценного сервера InvenTree (:8001)

source "$(dirname "${BASH_SOURCE[0]}")/../env.sh"

export INVENTREE_STATIC_ROOT="$M4_DATA/inventree/static"
export INVENTREE_MEDIA_ROOT="$M4_DATA/inventree/media"
export INVENTREE_BACKUP_DIR="$M4_DATA/inventree/backup"
export INVENTREE_DB_ENGINE=sqlite3
export INVENTREE_DB_NAME="$M4_DATA/inventree/inventree.db"
export INVENTREE_SITE_URL="http://localhost:8001"
export INVENTREE_SECRET_KEY="potok-matryoshka-inventree-secret-key-2026"

mkdir -p "$INVENTREE_STATIC_ROOT" "$INVENTREE_MEDIA_ROOT" "$INVENTREE_BACKUP_DIR"

echo "=== Запуск InvenTree на 0.0.0.0:8001 ==="
exec python3 "$M4_ROOT/erp/inventree/src/backend/InvenTree/manage.py" runserver 0.0.0.0:8001 --noreload
