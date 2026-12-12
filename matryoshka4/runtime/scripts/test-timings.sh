#!/usr/bin/env bash
# ============================================================================
# Матрёшка-4: прогон тайминг-тестов на чистой машине
#
# Зачем: пороги времени (test_reservoir_prc 300 мс, test_kan_ode 30 000 мс…)
# измеряют скорость кода. Когда рядом работает организм (4,8 млн нано-нейронов,
# пульс, ~1 ГБ ОЗУ), процессор занят и те же миллисекунды растут в 3–4 раза —
# тест краснеет без поломки кода. Это отдельный прогон: организм на время
# замеров останавливается, затем поднимается обратно (даже при Ctrl+C).
#
#   bash runtime/scripts/test-timings.sh                 # штатные два теста
#   bash runtime/scripts/test-timings.sh test_nano_allies.py
#   M4_UNIT=matryoshka4-organism.service bash runtime/scripts/test-timings.sh
#
# Код возврата: 0 — все тесты зелёные; 1 — есть падения; 2 — не удалось
# остановить организм/освободить порт.
# ============================================================================
set -uo pipefail

M4_ROOT="${M4_ROOT:-/home/colo/opt/matryoshka4}"
PY="${M4_PYTHON:-$M4_ROOT/.venv-m4/bin/python}"
UNIT="${M4_UNIT:-matryoshka4-organism.service}"
PORT="${M4_PORT_ORGANISM:-8003}"
ORGANISM_DIR="$M4_ROOT/organism"

DEFAULT_TESTS=(test_reservoir_prc.py test_kan_ode.py)
if [ "$#" -gt 0 ]; then
  TESTS=("$@")
else
  TESTS=("${DEFAULT_TESTS[@]}")
fi

was_active=0
restored=0

restore() {
  [ "$restored" = 1 ] && return 0
  restored=1
  if [ "$was_active" = 1 ]; then
    echo
    echo "↩ поднимаю организм обратно: $UNIT"
    systemctl --user start "$UNIT" 2>/dev/null || true
    for _ in $(seq 1 60); do
      systemctl --user is-active --quiet "$UNIT" && break
      sleep 1
    done
    if systemctl --user is-active --quiet "$UNIT"; then
      echo "  ✔ организм снова активен (порт $PORT оживёт после инициализации ~2 мин)"
    else
      echo "  ⚠ организм не поднялся — проверьте: systemctl --user status $UNIT"
    fi
  else
    echo "↩ организм изначально был остановлен — оставляю остановленным"
  fi
}
trap restore EXIT INT TERM

if [ ! -x "$PY" ]; then
  echo "✖ нет Python окружения: $PY" >&2; exit 2
fi
if [ ! -d "$ORGANISM_DIR" ]; then
  echo "✖ нет каталога организма: $ORGANISM_DIR" >&2; exit 2
fi

echo "Матрёшка-4 · тайминг-тесты на чистой машине"
echo "  тесты:  ${TESTS[*]}"
echo "  юнит:   $UNIT"
echo "  порт:   $PORT"
echo

if systemctl --user is-active --quiet "$UNIT"; then
  was_active=1
  echo "■ останавливаю организм на время замеров…"
  systemctl --user stop "$UNIT" 2>/dev/null || true
fi

# Ждём, пока порт освободится: иначе тесты всё ещё делят CPU с живым Flask.
for _ in $(seq 1 60); do
  if ! ss -ltn 2>/dev/null | grep -qE "[:.]${PORT} "; then break; fi
  sleep 1
done
if ss -ltn 2>/dev/null | grep -qE "[:.]${PORT} "; then
  echo "✖ порт $PORT всё ещё занят — остановите процесс вручную" >&2
  exit 2
fi
echo "  ✔ порт $PORT свободен, машина чистая"
echo

fails=0
declare -a RESULTS=()
for t in "${TESTS[@]}"; do
  path="$ORGANISM_DIR/$t"
  if [ ! -f "$path" ]; then
    echo "⚠ нет теста: $t"
    RESULTS+=("$t|нет файла|-")
    fails=$((fails + 1))
    continue
  fi
  printf "%-26s " "$t"
  log="/tmp/opencode/timing-${t%.py}.log"
  start_ms=$(date +%s%3N)
  ( cd "$ORGANISM_DIR" && timeout 600 "$PY" "$t" ) >"$log" 2>&1
  rc=$?
  end_ms=$(date +%s%3N)
  took=$((end_ms - start_ms))
  if [ "$rc" -eq 0 ]; then
    echo "OK   (${took} мс, весь прогон)"
    RESULTS+=("$t|OK|${took} мс")
  else
    echo "FAIL (${took} мс) — лог: $log"
    grep -E "AssertionError|FAIL:|Traceback" "$log" | tail -2 | sed 's/^/    /'
    RESULTS+=("$t|FAIL|${took} мс")
    fails=$((fails + 1))
  fi
done

echo
echo "Итог:"
for r in "${RESULTS[@]}"; do
  IFS='|' read -r name verdict ms <<<"$r"
  printf "  %-26s %-5s %s\n" "$name" "$verdict" "$ms"
done
echo
if [ "$fails" -eq 0 ]; then
  echo "✔ все тайминг-тесты зелёные на чистой машине"
  exit 0
else
  echo "✖ падений: $fails — это реальное замедление, а не конкуренция за CPU"
  exit 1
fi
