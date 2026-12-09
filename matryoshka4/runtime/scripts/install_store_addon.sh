#!/usr/bin/env bash
# install_store_addon.sh — установка аддона витрины tractor_symbiosis в CS-Cart.
#
# Аддон живёт в двух местах CS-Cart:
#   app/addons/<id>/                          — PHP: хуки, контроллеры, схемы, настройки
#   design/themes/<theme>/templates/addons/<id>/ — Smarty: страницы, блоки, хуки шаблонов
#
# Скрипт можно запускать повторно: все изменения идемпотентны.
set -euo pipefail

M4_ROOT="${M4_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
# shellcheck disable=SC1091
source "$M4_ROOT/runtime/env.sh"

ADDON="tractor_symbiosis"
SRC="$M4_ROOT/shop/addons/$ADDON"
STORE="$M4_ROOT/shop/cscart"
THEME="${M4_STORE_THEME:-responsive}"

[ -d "$SRC" ] || { echo "нет исходников аддона: $SRC" >&2; exit 1; }
[ -d "$STORE" ] || { echo "нет витрины: $STORE" >&2; exit 1; }

echo "1. PHP-часть → app/addons/$ADDON"
rsync -a --delete "$SRC/" "$STORE/app/addons/$ADDON/"

echo "2. Шаблоны → design/themes/$THEME/templates/addons/$ADDON"
TPL="$STORE/design/themes/$THEME/templates/addons/$ADDON"
mkdir -p "$TPL"
rsync -a "$SRC/views/" "$TPL/"
[ -d "$SRC/blocks" ] && rsync -a "$SRC/blocks/" "$TPL/blocks/"

echo "3. Схема БД витрины"
CONF="$STORE/config.local.php"
# config.local.php нельзя подключать из CLI (CS-Cart отвечает «Access denied»),
# поэтому значения читаем строкой.
cfg() { sed -n "s/^\$config\['$1'\] = '\(.*\)';.*/\1/p" "$CONF" | head -1; }
DB_HOST=$(cfg db_host); DB_NAME=$(cfg db_name)
DB_USER=$(cfg db_user); DB_PASS=$(cfg db_password)

MYSQL=(mysql -h "${DB_HOST%%:*}" -P "${DB_HOST##*:}" -u "$DB_USER" "-p$DB_PASS" "$DB_NAME")

# Колонки добавляются по одной: MySQL не умеет ADD COLUMN IF NOT EXISTS.
add_column() { # add_column <таблица> <колонка> <определение>
  local table="$1" column="$2" def="$3"
  if "${MYSQL[@]}" -sN -e "SHOW COLUMNS FROM $table LIKE '$column';" | grep -q .; then
    echo "  · $table.$column уже есть"
  else
    "${MYSQL[@]}" -e "ALTER TABLE $table ADD $column $def;"
    echo "  ✔ $table.$column"
  fi
}

add_column cscart_companies symbiosis_node_code "VARCHAR(64) NULL"
add_column cscart_companies geo_lat "DOUBLE NULL"
add_column cscart_companies geo_lon "DOUBLE NULL"
add_column cscart_companies workshop_capabilities "TEXT NULL"
add_column cscart_products catena_twin_serial "VARCHAR(100) NULL"
add_column cscart_products reman_condition "VARCHAR(32) NOT NULL DEFAULT 'READY'"
add_column cscart_products transfer_terms "VARCHAR(32) NOT NULL DEFAULT 'FREE'"

echo "4. Регистрация аддона"
"${MYSQL[@]}" <<'SQL'
INSERT INTO cscart_addons (addon, status, version, priority, dependencies, conflicts, separate, unmanaged, has_icon, install_datetime)
VALUES ('tractor_symbiosis', 'A', '4.0.0', 4200, '', '', 0, 1, 0, UNIX_TIMESTAMP())
ON DUPLICATE KEY UPDATE status = 'A', version = '4.0.0', priority = 4200;

INSERT INTO cscart_static_data
  (param, param_2, param_3, param_4, param_5, param_6, class, section, status, position, parent_id, id_path, localization)
SELECT 'index.php?dispatch=commons_pool.view', '', '', '', '', '', '', 'A', 'A', 20, 0, '', ''
WHERE NOT EXISTS (
  SELECT 1 FROM cscart_static_data WHERE param = 'index.php?dispatch=commons_pool.view'
);
SQL

echo "5. Сброс кэша витрины"
rm -rf "$STORE"/var/cache/* 2>/dev/null || true

echo
echo "Аддон $ADDON установлен."
echo "  Парк техники:      http://localhost:8080/?dispatch=commons_pool.view"
echo "  Собранные машины:  http://localhost:8080/?dispatch=built_tractors.view"
