#!/usr/bin/env bash
# backup.sh — Автоматический бэкап баз данных комплекса (каждые 2 часа)

source "$(dirname "${BASH_SOURCE[0]}")/env.sh"

BACKUP_DIR="$M4_DATA/backups"
mkdir -p "$BACKUP_DIR"
TS=$(date +%Y%m%d_%H%M%S)

echo "=== Создание бэкапа Матрёшка-4.0 ($TS) ==="

# 1. Дамп PostgreSQL iota_erp если доступен
if pg_isready -h "$PGHOST" -p "$PGPORT" -d "$PGDATABASE" 2>/dev/null; then
    echo "Дамп PostgreSQL iota_erp..."
    pg_dump -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" "$PGDATABASE" | gzip > "$BACKUP_DIR/iota_erp_$TS.sql.gz"
fi

# 2. Дамп MariaDB cscart_poligon если доступен
if mariadb-admin ping -h 127.0.0.1 -P "$MARIADB_PORT" -u "$MARIADB_USER" 2>/dev/null; then
    echo "Дамп MariaDB cscart_poligon..."
    mariadb-dump -h 127.0.0.1 -P "$MARIADB_PORT" -u "$MARIADB_USER" "$MARIADB_DB" | gzip > "$BACKUP_DIR/cscart_$TS.sql.gz"
fi

# 3. Экспорт op-log tb-core
curl -s -X POST "http://127.0.0.1:$TB_CORE_PORT/api/v1/usb/export" -o "$BACKUP_DIR/tb_oplog_$TS.zip" 2>/dev/null || true

# Ротация: оставляем только последние 5 копий
find "$BACKUP_DIR" -name "*.sql.gz" -o -name "*.zip" | sort -r | tail -n +16 | xargs -r rm -f

echo "Бэкап сохранен в $BACKUP_DIR"
