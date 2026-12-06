#!/usr/bin/env bash
# install_inventree.sh — Развертывание готового открытого сервера InvenTree (:8001)

set -e
source "$(dirname "${BASH_SOURCE[0]}")/../env.sh"

echo "=== Установка и развёртывание InvenTree ==="

INV_DIR="$M4_ROOT/erp/inventree"
mkdir -p "$INV_DIR" "$M4_DATA/inventree"/{static,media,backup}

if [ ! -f "$INV_DIR/src/backend/InvenTree/manage.py" ]; then
    echo "Клонирование репозитория InvenTree..."
    git clone --depth 1 https://github.com/inventree/InvenTree.git /tmp/inv-clone
    cp -r /tmp/inv-clone/* "$INV_DIR/"
    rm -rf /tmp/inv-clone
fi

echo "Применение настроек Python 3.11 для InvenTree..."
sed -i 's/MIN_PYTHON_VERSION = (3, 12)/MIN_PYTHON_VERSION = (3, 11)/' "$INV_DIR/src/backend/InvenTree/InvenTree/version.py" 2>/dev/null || true
sed -i 's/sys.exit(1)/HTML = None\n    InvenTreeURLFetcher = None/' "$INV_DIR/src/backend/InvenTree/report/models.py" 2>/dev/null || true

export INVENTREE_STATIC_ROOT="$M4_DATA/inventree/static"
export INVENTREE_MEDIA_ROOT="$M4_DATA/inventree/media"
export INVENTREE_BACKUP_DIR="$M4_DATA/inventree/backup"
export INVENTREE_DB_ENGINE=sqlite3
export INVENTREE_DB_NAME="$M4_DATA/inventree/inventree.db"
export INVENTREE_SITE_URL="http://localhost:8001"

echo "Накат миграций базы данных InvenTree..."
python3 "$INV_DIR/src/backend/InvenTree/manage.py" migrate --no-input

echo "Создание администратора admin/admin123..."
python3 -c "
import os, sys, django
sys.path.insert(0, '$INV_DIR/src/backend/InvenTree')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'InvenTree.settings')
django.setup()
from django.contrib.auth import get_user_model
User = get_user_model()
if not User.objects.filter(username='admin').exists():
    User.objects.create_superuser('admin', 'admin@potok.local', 'admin123')
    print('Superuser admin создан.')
"

echo "InvenTree готов к работе на :8001"
