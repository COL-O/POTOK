#!/usr/bin/env bash
# Матрёшка-4.0 — единые переменные окружения.
# Подключается из всех скриптов:  source runtime/env.sh
# Пути — относительные от корня каталога, ничего не прописано жёстко.

M4_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export M4_ROOT

# Данные (живые базы, логи, фото, бэкапы) — вне кода, можно вынести на другой диск
export M4_DATA="${M4_DATA:-$M4_ROOT/data}"
export M4_LOGS="$M4_DATA/logs"
export M4_BACKUPS="$M4_DATA/backups"
mkdir -p "$M4_DATA" "$M4_LOGS" "$M4_BACKUPS"

# Идентификатор узла (создаётся install.sh/first-run)
export M4_NODE_FILE="$M4_DATA/node.json"

# --- Порты (как в документе «СБОРКА 4.0») ---
export M4_PORT_HUB=8200          # стартовая страница / хаб (из v3)
export M4_PORT_CORE_BUS=8085     # Go Core Organism (L1/L2 шина, Prometheus :8085)
export M4_PORT_CORE_UDP=9000     # UDP-шлюз телеметрии и графов
export M4_PORT_OBSERVER=9911     # Ergo Observer (в v3 занят, пока работает v3)
export M4_PORT_DEPT_FIRST=8201   # отделы 8201..8210
export M4_PORT_DEPT_LAST=8210
export M4_PORT_CADDY=8080        # единый веб-шлюз
export M4_PORT_IOTA=8081         # IOTA-SDK + модуль tractorbuilder
export M4_PORT_ERPNEXT=8001      # ERPNext / Frappe (8000 занят SurrealDB ДОМОВОГО)
export M4_PORT_ODK=8383          # ODK Central Lite
export M4_PORT_PHPFPM=9001       # PHP-FPM (CS-Cart); 9000 занят ClickHouse ДОМОВОГО
export M4_PORT_PG=54329          # PostgreSQL (IOTA + ODK)
export M4_PORT_MARIADB=33069     # MariaDB (ERPNext + CS-Cart)
export M4_PORT_REDIS=63799       # Redis
export M4_PORT_TB=3300           # tb-core (если понадобится облегчённый сервис)
export M4_PORT_MODELS=8101       # модели poligon
export M4_PORT_TTS=8700          # Silero TTS
export M4_PORT_STT=8702          # Vosk STT
export M4_PORT_HARMONIZER=8704   # Silero Field Harmonizer & DB Listener (Шуман 7.83 Гц + Сольфеджио 432 Гц)
export M4_PORT_OBSERVE=5080      # OpenObserve
export M4_PORT_VICTORIA=8428     # VictoriaMetrics пульс и временные ряды на Go (~19 МБ, 25 МБ ОЗУ)
export M4_PORT_CLICKHOUSE=8123   # ClickHouse OLAP (chdb v26.11 многомерный гиперкуб)
export M4_PORT_COLA_REST=9067    # COL-A (СОЛА) доверенный реестр вклада и нотариата
export M4_PORT_COLA_P2P=9066     # COL-A (СОЛА) P2P синхронизация узлов
export M4_PORT_ERACHAIN_REST=9067 # Псевдоним для совместимости
export M4_PORT_ERACHAIN_P2P=9066  # Псевдоним для совместимости
export M4_PORT_INVENTREE=8001    # InvenTree (BOM и склад)
export M4_PORT_ROBO=8002         # Робо-завод (CozoDB, Datalog)
export M4_PORT_ORGANISM=8003     # Нервная система / Поле Вернадского
export M4_PORT_GITBUILDING=3300  # техкарты GitBuilding (см. tb-core /guide)

# Внутренний токен кластера (document: cluster.env)
export CLUSTER_SECRET_TOKEN="${CLUSTER_SECRET_TOKEN:-local_appimage_secret_token}"
export CURRENT_HUB_CODE="${CURRENT_HUB_CODE:-HUB-MAIN}"

# --- Пути сервисов ---
export M4_HUB="$M4_ROOT/core/hub"
export M4_DEPTS="$M4_ROOT/core/depts"
export M4_IOTA="$M4_ROOT/erp/iota"
export M4_PGDATA="$M4_ROOT/erp/pgdata"
export M4_FRAPPE="$M4_ROOT/erp/frappe"
export M4_TB="$M4_ROOT/erp/tb-core"
export M4_SHOP="$M4_ROOT/shop/cscart"
export M4_ODK="$M4_ROOT/odk/central"
export M4_MODELS="$M4_ROOT/models"
export M4_MARIADB_SOCK="$M4_DATA/mariadb/mysql.sock"
export M4_PG_SOCK="$M4_DATA/postgres"
export M4_UPLOADS="$M4_ROOT/odk/uploads"

# --- Адреса ---
export M4_HUB_URL="http://127.0.0.1:$M4_PORT_HUB"
export M4_TB_URL="http://127.0.0.1:$M4_PORT_TB"
export M4_IOTA_URL="http://127.0.0.1:$M4_PORT_IOTA"
export M4_SHOP_URL="http://127.0.0.1:$M4_PORT_CADDY"
export M4_ODK_URL="http://127.0.0.1:$M4_PORT_ODK"
export M4_ERP_URL="http://127.0.0.1:$M4_PORT_ERPNEXT"

# --- Модели ---
# Малые модели (≤600 МБ) лежат внутри каталога, большие — снаружи.
export M4_MODELS_SMALL="$M4_ROOT/models"
export M4_MODELS_EXTERNAL="${M4_MODELS_EXTERNAL:-/home/colo/poligon/models}"
