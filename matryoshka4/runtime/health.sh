#!/usr/bin/env bash
# health.sh — Единая диагностика здоровья сервисов Матрёшка-4.0
# Проверяет все контуры: базы, витрину, ERP, ядро, наблюдаемость, голос.
# Возвращает 0, если живы все ключевые контуры, иначе 1 (для systemd/watchdog).

source "$(dirname "${BASH_SOURCE[0]}")/env.sh"

FAILS=0
OKS=0

echo "================================================="
echo "  МАТРЁШКА-4.0 // ПРОВЕРКА ЗДОРОВЬЯ СЕРВИСОВ   "
echo "  Время: $(date -u '+%Y-%m-%d %H:%M:%S UTC')   "
echo "================================================="

check_port() {
    local port=$1
    local name=$2
    if [ -z "$port" ]; then
        echo -e "[\033[31mFAIL\033[0m] — $name: порт не задан"
        FAILS=$((FAILS+1)); return 1
    fi
    if nc -z -w 1 127.0.0.1 "$port" 2>/dev/null; then
        echo -e "[ \033[32mOK\033[0m ] :$port — $name слушает"
        OKS=$((OKS+1)); return 0
    else
        echo -e "[\033[31mFAIL\033[0m] :$port — $name НЕ отвечает"
        FAILS=$((FAILS+1)); return 1
    fi
}

check_port_optional() {
    local port=$1
    local name=$2
    if [ -z "$port" ]; then
        echo -e "[ \033[36mINFO\033[0m ] — $name: не сконфигурирован"
        return 0
    fi
    if nc -z -w 1 127.0.0.1 "$port" 2>/dev/null; then
        echo -e "[ \033[32mOK\033[0m ] :$port — $name слушает"
        OKS=$((OKS+1)); return 0
    else
        echo -e "[ \033[36mINFO\033[0m ] :$port — $name (подключается по требованию)"
        return 0
    fi
}

check_http() {
    local url=$1
    local name=$2
    local code
    code=$(curl -s -o /dev/null -w "%{http_code}" -m 3 -H "Host: localhost" "$url" 2>/dev/null || echo "000")
    case "$code" in
        200|201|301|302|401|403)
            echo -e "[ \033[32mOK\033[0m ] $code — $name"
            OKS=$((OKS+1)) ;;
        *)
            echo -e "[\033[33mWARN\033[0m] $code — $name ($url)"
            FAILS=$((FAILS+1)) ;;
    esac
}

# Состояние systemd-юнита: active — OK, отсутствует — INFO, иначе FAIL.
check_unit() {
    local unit=$1
    local name=$2
    local state
    state=$(systemctl --user is-active "$unit" 2>/dev/null || true)
    case "$state" in
        active|activating)
            echo -e "[ \033[32mOK\033[0m ] $unit = $state — $name"
            OKS=$((OKS+1)) ;;
        inactive|failed|"")
            if systemctl --user list-unit-files "$unit" --no-legend 2>/dev/null | grep -q "^$unit"; then
                echo -e "[\033[31mFAIL\033[0m] $unit = ${state:-unknown} — $name"
                FAILS=$((FAILS+1))
            else
                echo -e "[ \033[36mINFO\033[0m ] $unit не установлен — $name"
            fi ;;
        *)
            echo -e "[\033[33mWARN\033[0m] $unit = $state — $name"
            FAILS=$((FAILS+1)) ;;
    esac
}

# Петля перезапуска: юнит в состоянии activating/auto-restart — это тихая авария,
# которую проверка по порту не видит (порт может держать другой живой процесс).
check_restart_loops() {
    local loops real=""
    loops=$(systemctl --user list-units --all --no-pager --no-legend 2>/dev/null \
            | awk '$4=="auto-restart" || $3=="activating" {print $1" ("$3" "$4")"}')
    # Таймерный oneshot в момент работы тоже виден как activating (start) —
    # это штатная работа (например, opencode-trace каждые 5 минут), а не петля.
    if [ -n "$loops" ]; then
        while IFS= read -r line; do
            [ -z "$line" ] && continue
            local unit="${line%% *}"
            local trig
            trig=$(systemctl --user show -p TriggeredBy --value "$unit" 2>/dev/null)
            if [ -n "$trig" ]; then
                echo -e "[ \033[33mINFO\033[0m ] $unit — работа по таймеру ($trig), не петля"
            else
                real="${real}${line}"$'\n'
            fi
        done <<< "$loops"
    fi
    if [ -z "$real" ]; then
        if [ -z "$loops" ]; then
            echo -e "[ \033[32mOK\033[0m ] петель перезапуска нет"
        else
            echo -e "[ \033[32mOK\033[0m ] петель перезапуска нет (таймерные работы — не в счёт)"
        fi
        OKS=$((OKS+1))
    else
        echo -e "[\033[31mFAIL\033[0m] петли перезапуска:"
        echo "$real" | sed '/^$/d; s/^/        /'
        FAILS=$((FAILS+1))
    fi
}

echo "1. Ключевые базы данных автономного комплекса (Ноутбук 10+ лет):"
check_port "$M4_PORT_VICTORIA" "VictoriaMetrics (:8428, Go пульс)"
check_port "$M4_PORT_CLICKHOUSE" "ClickHouse OLAP (chdb v26.11 / DuckDB)"
check_port "$M4_PORT_ROBO" "RoboFactory (CozoDB :8002)"
check_port "${M4_PORT_COLA_REST:-$M4_PORT_ERACHAIN_REST}" "COL-A (СОЛА) доверенный реестр (:9067)"

echo ""
echo "2. Производственные ERP и цифровые двойники:"
check_port "$M4_PORT_IOTA" "IOTA-SDK + tractorbuilder (:8081)"
check_port "$M4_PORT_INVENTREE" "InvenTree BOM & WMS (:8001)"
check_port "$M4_PORT_TB" "tb-core (Catena-X / OFacT / Coop :3300)"

echo ""
echo "3. Нервная система и наблюдаемость:"
check_port "$M4_PORT_CORE_BUS" "Go Core Организм (L1/L2 Шина :$M4_PORT_CORE_BUS)"
check_port "$M4_PORT_ORGANISM" "Нервная система (Neural Mesh :8003)"
check_port "$M4_PORT_OBSERVE" "OpenObserve (O2 :5080)"
check_port "$M4_PORT_HUB" "Хаб Матрёшки v4 (:8200)"

echo ""
echo "4. Голосовой контур и сонификатор:"
check_port_optional "$M4_PORT_TTS" "Silero TTS (:8700)"
check_port_optional "$M4_PORT_STT" "Vosk STT (:8702)"
check_port_optional "$M4_PORT_HARMONIZER" "Silero Field Harmonizer & DB Listener (:8704)"
check_unit "voice-service.service" "единый голосовой узел (:8700)"
check_unit "silero-tts.service" "Silero TTS v5.6 (:8701)"
check_unit "voice-input.service" "слух Vosk small-ru (:8702)"
check_restart_loops

echo ""
echo "5. Серверные контуры полного развертывания (по требованию):"
check_port_optional "$M4_PORT_PG" "PostgreSQL 4.0 (:54329)"
check_port_optional "$M4_PORT_MARIADB" "MariaDB 4.0 (:33069)"
check_port_optional "$M4_PORT_REDIS" "Redis 4.0 (:63799)"
check_port_optional "$M4_PORT_CADDY" "Caddy — единый шлюз (:8080)"
check_port_optional "$M4_PORT_PHPFPM" "PHP-FPM (CS-Cart :9001)"
check_port_optional "$M4_PORT_ODK" "ODK Lite (анкеты :8383)"
check_port_optional "$M4_PORT_MODELS" "poligon (локальные LLM :8101)"

echo ""
echo "6. Проверка HTTP API:"
if nc -z -w 1 127.0.0.1 "$M4_PORT_CADDY" 2>/dev/null; then
    check_http "http://127.0.0.1:$M4_PORT_CADDY/" "витрина CS-Cart (через шлюз)"
    check_http "http://127.0.0.1:$M4_PORT_CADDY/iota/login" "IOTA-SDK (через шлюз)"
    check_http "http://127.0.0.1:$M4_PORT_CADDY/odk/formList" "ODK Lite (через шлюз)"
else
    echo -e "[ \033[36mINFO\033[0m ] Caddy шлюз (:8080) не запущен — прямое подключение к портам сервисов активно"
fi
check_http "http://127.0.0.1:$M4_PORT_TB/health" "tb-core health"
check_http "http://127.0.0.1:$M4_PORT_CORE_BUS/health" "Go Core Организм health (:8085)"
check_http "http://127.0.0.1:$M4_PORT_TB/api/v1/status" "tb-core status"
check_http "http://127.0.0.1:$M4_PORT_TB/guide" "GitBuilding техкарты"
check_http "http://127.0.0.1:$M4_PORT_INVENTREE/api/" "InvenTree REST API"
check_http "http://127.0.0.1:$M4_PORT_ROBO/api/health" "RoboFactory CozoDB"
check_http "http://127.0.0.1:$M4_PORT_ORGANISM/api/organism/state" "Нервная система"
check_http "http://127.0.0.1:$M4_PORT_ORGANISM/api/pulse/status" "Автономный пульс жизни (20 bpm)"
check_http "http://127.0.0.1:$M4_PORT_ORGANISM/api/pulse/phase-transition-metrics" "Метрики фазового скачка и Гроккинга (PID)"
check_http "http://127.0.0.1:$M4_PORT_ORGANISM/api/organism/holistic-state" "Единый Холобионт и Биоэлектрическое поле Левина"
check_http "http://127.0.0.1:$M4_PORT_ORGANISM/api/cozo/identity" "CozoDB постоянная память и сознание"
check_http "http://127.0.0.1:$M4_PORT_ORGANISM/api/clickhouse/hypercube" "ClickHouse через шлюз Организма"
if [ "${M4_FORCE_DUCKDB:-0}" = "1" ]; then
    check_http "http://127.0.0.1:$M4_PORT_ORGANISM/api/clickhouse/hypercube" "ClickHouse гиперкуб (OLAP DuckDB-embedded :$M4_PORT_ORGANISM)"
else
    check_http "http://127.0.0.1:$M4_PORT_CLICKHOUSE/ping" "ClickHouse HTTP ping"
fi
check_http "http://127.0.0.1:${M4_PORT_COLA_REST:-$M4_PORT_ERACHAIN_REST}/api/v1/cola/status" "COL-A (СОЛА) статус узла и реестра"
check_http "http://127.0.0.1:${M4_PORT_COLA_REST:-$M4_PORT_ERACHAIN_REST}/api/v1/cola/federation/status" "COL-A IBC-Lite Федерация Общин и Клиринг"
check_http "http://127.0.0.1:$M4_PORT_ORGANISM/api/drakon4d/ternary/metrics" "Троичные метрики 4D ДРАКОН"
check_http "http://127.0.0.1:$M4_PORT_ORGANISM/drakon4d/editor.html" "4D ДРАКОН Редактор Смыслов"
check_http "http://127.0.0.1:$M4_PORT_ORGANISM/api/self-help/status" "Штаб Самопомощи и Иммунного Исцеления (:8003)"
check_http "http://127.0.0.1:$M4_PORT_OBSERVE/healthz" "OpenObserve healthz (движок Rust)"
check_http "http://127.0.0.1:$M4_PORT_OBSERVE/web/" "OpenObserve — веб-интерфейс (:5080)"
check_http "http://127.0.0.1:$M4_PORT_VICTORIA/health" "VictoriaMetrics health (:8428, Go пульс)"
check_http "http://127.0.0.1:$M4_PORT_HUB/" "Хаб — единое окно"
check_http "http://127.0.0.1:$M4_PORT_HUB/hub.html" "Хаб — мир 4D"
check_http "http://127.0.0.1:$M4_PORT_STT/health" "Vosk Clean STT ru-2026 (:8702)"
check_http "http://127.0.0.1:$M4_PORT_HARMONIZER/health" "Silero Field Harmonizer & DB Listener (:8704)"
check_http "http://127.0.0.1:$M4_PORT_ORGANISM/api/organism/symbiosis/status" "WANN (Инстинкт) + Forward-Forward (Опыт) Симбиоз"
check_http "http://127.0.0.1:$M4_PORT_ORGANISM/api/organism/nano-allies/census" "Ансамбль 400 000 Нано-Соратников (Census)"
check_http "http://127.0.0.1:$M4_PORT_ORGANISM/api/organism/nano-allies/pulse" "Синхронный такт 400 000 Нано-Соратников (Pulse)"
check_http "http://127.0.0.1:$M4_PORT_ORGANISM/api/organism/evolutionary-cadres/report" "Эволюционные Нано-Сотрудники (Tsetlin, WANN, FF, FEP, Hopfield)"
check_http "http://127.0.0.1:$M4_PORT_ORGANISM/api/gardener/status" "Садовник Поля и Страж Осознанности (:8003)"
check_http "http://127.0.0.1:$M4_PORT_ORGANISM/api/gardener/models" "Каталог SLM 200–400 МБ Садовника (:8003)"
check_http "http://127.0.0.1:$M4_PORT_ORGANISM/api/gardener/department/status" "Отдел Осознанного Садоводства и Заботы (:8003)"
check_http "http://127.0.0.1:$M4_PORT_ORGANISM/api/organism/polyphony/census" "Холобионт 4 800 000 Соратников (по 400 000 каждому, Census :8003)"
check_http "http://127.0.0.1:$M4_PORT_ORGANISM/api/organism/polyphony/pulse" "Синхронный такт Холобионта (Polyphony :8003)"

echo "================================================="
echo "  ИТОГО: OK = $OKS, проблем = $FAILS"
echo "================================================="
[ "$FAILS" -eq 0 ] || exit 1
