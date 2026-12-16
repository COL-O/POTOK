#!/usr/bin/env bash
# Прогон suite с ЖЁСТКИМ ПОТОЛКОМ и статусом каждые 10 минут.
# Зависший тест не должен стопорить проект: по истечении TIMEOUT
# процесс убивается, в логе видно, на чём застрял (последняя строка).
#
#   ./run_suite.sh [TIMEOUT_сек] [лог]        по умолчанию 600 с и /tmp/suite_watch.log
#
# Использование в работе: запустить в фоне, проверять каждые 10 минут
# (heartbeat-строки пишутся в $LOG.heartbeat), при таймауте — смотреть
# хвост лога и чинить конкретный тест, а не ждать бесконечно.
set -u
TIMEOUT="${1:-600}"
LOG="${2:-/tmp/suite_watch.log}"
HEARTBEAT="$LOG.heartbeat"
: > "$LOG"; : > "$HEARTBEAT"

cd "$(dirname "$0")" || exit 2

# Интерпретатор: сначала .venv-m4 (там numpy 2.x и pycozo), иначе системный
# python3. Без этого suite идёт системным python без pycozo / со старым numpy
# (нет np.bitwise_count) и валит тесты ложными ERROR/FAIL.
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
    if [ -x "./.venv-m4/bin/python" ]; then
        PY="./.venv-m4/bin/python"
    else
        PY="python3"
    fi
fi
echo "[watch] старт $(date '+%H:%M:%S'), потолок ${TIMEOUT}с → $LOG, python $PY" > "$HEARTBEAT"

# -u: небуферизованный вывод — хвост лога ВСЕГДА показывает живой тест
timeout -k 15 "$TIMEOUT" "$PY" -u -m unittest discover \
    -s organism -p 'test_*.py' -v > "$LOG" 2>&1 &
PID=$!

# Heartbeat каждые 10 минут, пока жив (проверка раз в минуту — сразу
# замечаем завершение, а не спим ещё 10 минут после)
N=0
while kill -0 "$PID" 2>/dev/null; do
    sleep 60
    N=$((N + 1))
    if [ "$N" -ge 10 ] && kill -0 "$PID" 2>/dev/null; then
        N=0
        LAST=$(grep '\.\.\. ' "$LOG" | tail -1 | cut -c1-120)
        echo "[watch] $(date '+%H:%M:%S') живой, строк $(wc -l < "$LOG"), сейчас: $LAST" >> "$HEARTBEAT"
    fi
done

wait "$PID"
RC=$?
if [ "$RC" -eq 124 ] || [ "$RC" -eq 137 ]; then
    echo "[watch] $(date '+%H:%M:%S') ⚠ TIMEOUT ${TIMEOUT}с — УБИТ. Хвост лога:" >> "$HEARTBEAT"
    tail -5 "$LOG" | sed 's/^/    /' >> "$HEARTBEAT"
else
    tail -3 "$LOG" | grep -E '^(Ran|OK|FAILED)' >> "$HEARTBEAT" 2>/dev/null
    echo "[watch] $(date '+%H:%M:%S') завершён, код $RC" >> "$HEARTBEAT"
fi

# След прогона в OpenObserve (нервная система видит здоровье suite)
# Авторизация настоящего O2: env O2_EMAIL/O2_PASSWORD или secrets-файл
O2_CURL_AUTH=()
if [ -n "${O2_EMAIL:-}" ]; then
    O2_CURL_AUTH=(-u "${O2_EMAIL}:${O2_PASSWORD:-}")
elif [ -f "$HOME/.config/domovoy/secrets/openobserve-root.txt" ]; then
    O2_CURL_AUTH=(-u "$(head -1 "$HOME/.config/domovoy/secrets/openobserve-root.txt"):$(sed -n 2p "$HOME/.config/domovoy/secrets/openobserve-root.txt")")
fi
RAN=$(grep -oE 'Ran [0-9]+ tests' "$LOG" | tail -1 | grep -oE '[0-9]+')
curl -s -m 2 "${O2_CURL_AUTH[@]}" -X POST http://127.0.0.1:5080/api/default/organism_events/_json \
    -H 'Content-Type: application/json' \
    -d "{\"module\":\"suite\",\"kind\":\"test_run\",\"rc\":$RC,\"tests\":${RAN:-0},\"log\":\"$LOG\",\"ts\":$(date +%s)}" \
    >/dev/null 2>&1 || true

echo "[watch] heartbeat: $HEARTBEAT"
exit "$RC"
