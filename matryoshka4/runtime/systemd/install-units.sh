#!/usr/bin/env bash
# Установка user-systemd юнитов Матрёшки 4.0 в текущий каталог сборки.
# Запуск: runtime/systemd/install-units.sh [--enable]
set -euo pipefail

M4_ROOT="${M4_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
ENABLE="${1:-}"

mkdir -p "$UNIT_DIR"

# Голосовой контур узла канонический: общесистемные voice-service (:8700),
# silero-tts (:8701) и voice-input (:8702). Если они установлены, дубли
# matryoshka4-tts/stt НЕ создаём: два процесса на одном порту уходят в петлю
# auto-restart, а health по порту этого не видит. Дубли нужны только на чистой
# машине, где канонического голоса ещё нет.
HAVE_CANON_VOICE=0
for u in voice-service.service silero-tts.service voice-input.service; do
  if systemctl --user list-unit-files "$u" --no-legend 2>/dev/null | grep -q "^$u"; then
    HAVE_CANON_VOICE=1
  fi
done

# name|описание|порт|скрипт запуска|доп. After|тип (oneshot|simple)
SERVICES="
matryoshka4-pg|PostgreSQL 4.0 (:54329)|54329|runtime/pg-start.sh|-|oneshot
matryoshka4-mariadb|MariaDB 4.0 (:33069)|33069|runtime/mariadb-start.sh|-|oneshot
matryoshka4-redis|Redis 4.0 (:63799)|63799|runtime/redis-start.sh|-|oneshot
matryoshka4-phpfpm|PHP-FPM 4.0 (:9001)|9001|runtime/phpfpm-start.sh|-|oneshot
matryoshka4-iota|IOTA ERP 4.0 (:8081)|8081|runtime/iota-start.sh|matryoshka4-pg.service matryoshka4-mariadb.service matryoshka4-redis.service|oneshot
matryoshka4-odk|ODK Lite 4.0 (:8383)|8383|runtime/odk-start.sh|-|oneshot
matryoshka4-tbcore|tb-core Catena-X/OFacT (:3300)|3300|runtime/tbcore-start.sh|matryoshka4-pg.service|oneshot
matryoshka4-inventree|InvenTree BOM и склад (:8001)|8001|runtime/scripts/start_inventree.sh|-|simple
matryoshka4-observe|OpenObserve 4.0 (:5080)|5080|runtime/scripts/start_openobserve.sh|-|simple
matryoshka4-robo|RoboFactory CozoDB (:8002)|8002|runtime/scripts/start_robofactory.sh|-|simple
matryoshka4-organism|Нервная система / Поле Вернадского (:8003)|8003|runtime/scripts/start_organism.sh|-|simple
matryoshka4-victoriametrics|VictoriaMetrics (:8428, Go пульс)|8428|runtime/scripts/start_victoriametrics.sh|-|simple
matryoshka4-clickhouse|ClickHouse OLAP chdb/DuckDB (:8123)|8123|runtime/scripts/start_clickhouse.sh|-|simple
matryoshka4-cola|COL-A (СОЛА) доверенный реестр (:9067)|9067|runtime/scripts/start_cola.sh|-|simple
matryoshka4-core-organism|Go Core Организм L1/L2 шина (:8085)|8085|runtime/scripts/start_core_organism.sh|-|simple
matryoshka4-tts|Silero TTS синтез речи (:8700)|8700|runtime/scripts/start_tts.sh|-|simple
matryoshka4-stt|Vosk STT распознавание речи (:8702)|8702|runtime/scripts/start_stt.sh|-|simple
matryoshka4-harmonizer|Silero Field Harmonizer (:8704)|8704|runtime/scripts/start_harmonizer.sh|-|simple
matryoshka4-caddy|Caddy шлюз 4.0 (:8080)|8080|runtime/caddy-start.sh|matryoshka4-phpfpm.service matryoshka4-iota.service matryoshka4-odk.service matryoshka4-tbcore.service|oneshot
"

gen_unit() {
  local name="$1" desc="$2" port="$3" script="$4" after="$5" type="${6:-oneshot}"
  local after_line=""
  if [ "$after" != "-" ]; then after_line="After=network.target $after"; else after_line="After=network.target"; fi
  local extra=""
  if [ "$type" = "oneshot" ]; then extra="RemainAfterExit=yes"; else extra=$'Restart=on-failure\nRestartSec=5'; fi
  cat > "$UNIT_DIR/$name.service" <<EOF
[Unit]
Description=$desc
$after_line

[Service]
Type=$type
$extra
Environment=M4_ROOT=$M4_ROOT
WorkingDirectory=$M4_ROOT
ExecStart=$M4_ROOT/$script
ExecStop=/bin/bash $M4_ROOT/runtime/stop-port.sh $port $name
TimeoutStartSec=180
TimeoutStopSec=30

[Install]
WantedBy=default.target
EOF
}

while IFS='|' read -r name desc port script after type; do
  [ -z "$name" ] && continue
  if [ "$HAVE_CANON_VOICE" = "1" ] && { [ "$name" = "matryoshka4-tts" ] || [ "$name" = "matryoshka4-stt" ]; }; then
    echo "пропуск: $name.service — голос обслуживает каноническая служба узла"
    continue
  fi
  gen_unit "$name" "$desc" "$port" "$script" "$after" "$type"
  echo "юнит: $name.service"
done <<< "$SERVICES"

# OpenObserve — доставка журналов служб в поток m4_services (таймер раз в минуту)
for f in matryoshka4-observe-feed.service matryoshka4-observe-feed.timer; do
  if [ -f "$M4_ROOT/runtime/systemd/$f" ]; then
    sed "s#/home/colo/opt/matryoshka4#$M4_ROOT#g" \
      "$M4_ROOT/runtime/systemd/$f" > "$UNIT_DIR/$f"
    echo "юнит: $f"
  fi
done

# Хаб — отдельный процесс с pid-файлом
if [ -f "$M4_ROOT/runtime/systemd/matryoshka4-hub.service" ]; then
  sed "s#/home/colo/opt/matryoshka4#$M4_ROOT#g" \
    "$M4_ROOT/runtime/systemd/matryoshka4-hub.service" > "$UNIT_DIR/matryoshka4-hub.service"
  echo "юнит: matryoshka4-hub.service"
fi

# Голосовые дубли попадают в цель только на чистой машине (без канонического голоса).
VOICE_UNITS=""
if [ "$HAVE_CANON_VOICE" = "0" ]; then
  VOICE_UNITS="matryoshka4-tts.service matryoshka4-stt.service"
fi

cat > "$UNIT_DIR/matryoshka4.target" <<EOF
[Unit]
Description=Матрёшка 4.0 — весь комплекс (базы, ERP, витрина, модули, шлюз, хаб)
Wants=matryoshka4-pg.service matryoshka4-mariadb.service matryoshka4-redis.service \
      matryoshka4-phpfpm.service matryoshka4-iota.service matryoshka4-odk.service \
      matryoshka4-tbcore.service matryoshka4-inventree.service matryoshka4-observe.service matryoshka4-robo.service \
      matryoshka4-organism.service matryoshka4-victoriametrics.service matryoshka4-clickhouse.service \
      matryoshka4-cola.service matryoshka4-core-organism.service $VOICE_UNITS \
      matryoshka4-harmonizer.service matryoshka4-caddy.service matryoshka4-hub.service

[Install]
WantedBy=default.target
EOF
echo "юнит: matryoshka4.target"

systemctl --user daemon-reload
echo
echo "Готово. Управление:"
echo "  systemctl --user start matryoshka4.target"
echo "  systemctl --user stop matryoshka4.target"
echo "  systemctl --user status matryoshka4-iota.service"

if [ "$ENABLE" = "--enable" ]; then
  systemctl --user enable matryoshka4.target
  echo "Автозапуск включён: matryoshka4.target"
fi
