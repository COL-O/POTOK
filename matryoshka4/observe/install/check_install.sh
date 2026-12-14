#!/usr/bin/env bash
# Проверка установки настоящего OpenObserve + нашей связки на ноутбуке.
# Запуск:  bash matryoshka4/observe/install/check_install.sh
# Каждый пункт: ✓ или ✗ с подсказкой. Один ✗ — не готово к отчёту.
set -u
O2="${O2_URL:-http://127.0.0.1:5080}"
REFLEX="${REFLEX_URL:-http://127.0.0.1:8099}"
PASS=0; FAIL=0

# авторизация: env → secrets-файл → без (клон)
AUTH=()
if [ -n "${O2_EMAIL:-}" ]; then
    AUTH=(-u "${O2_EMAIL}:${O2_PASSWORD:-}")
elif [ -f "$HOME/.config/domovoy/secrets/openobserve-root.txt" ]; then
    AUTH=(-u "$(head -1 "$HOME/.config/domovoy/secrets/openobserve-root.txt"):$(sed -n 2p "$HOME/.config/domovoy/secrets/openobserve-root.txt")")
fi

chk() {  # chk "название" "0|ненулевой код"
    if [ "$2" -eq 0 ]; then echo "  ✓ $1"; PASS=$((PASS+1));
    else echo "  ✗ $1"; FAIL=$((FAIL+1)); fi
}

echo "── OpenObserve ──"
curl -s -m 5 "${AUTH[@]}" "$O2/healthz" >/dev/null 2>&1; chk "healthz отвечает" $?
curl -s -m 5 "${AUTH[@]}" "$O2/api/default/streams" | grep -q organism_events
chk "поток organism_events существует" $?

echo "── Справочник опроса ──"
ROWS=$(curl -s -m 5 "${AUTH[@]}" "$O2/api/default/enrichment_tables" \
       | grep -o '"module_map"' | head -1)
[ -n "$ROWS" ]; chk "enrichment table module_map создана (проверь 84 строки в UI)" $?

echo "── Рабочие процессы ──"
NPIPE=$(curl -s -m 5 "${AUTH[@]}" "$O2/api/default/pipelines" \
        | grep -o '"type"' | wc -l)
[ "$NPIPE" -ge 3 ] && echo "  ✓ конвейеров: $NPIPE (нужно ≥3)" && PASS=$((PASS+1)) \
    || { echo "  ✗ конвейеров: $NPIPE (нужно ≥3 — см. гайд §3.3)"; FAIL=$((FAIL+1)); }
NAL=$(curl -s -m 5 "${AUTH[@]}" "$O2/api/default/alerts" \
      | grep -c 'webhook' || true)
[ "$NAL" -ge 1 ] && echo "  ✓ алерты с webhook есть" && PASS=$((PASS+1)) \
    || { echo "  ✗ алерты с webhook не найдены (гайд §3.4)"; FAIL=$((FAIL+1)); }

echo "── Рефлекс-приёмник ──"
curl -s -m 5 "$REFLEX/healthz" | grep -q o2-reflex; chk "приёмник :8099 жив" $?
curl -s -m 8 -o /dev/null -w "" -X POST "$REFLEX/reflex/symbiosis/get_unified_pulse"
chk "вызов реального модуля (get_unified_pulse)" $?

echo "── Живые события ──"
LAST=$(curl -s -m 5 "${AUTH[@]}" -X POST "$O2/api/default/_search" \
    -H 'Content-Type: application/json' \
    -d '{"query":{"sql":"SELECT module FROM organism_events ORDER BY _timestamp DESC LIMIT 20","start_time":0,"end_time":999999999999999999}}')
echo "$LAST" | grep -q '"hits"'; chk "поиск событий работает" $?

echo
echo "ИТОГ: ✓ $PASS   ✗ $FAIL"
[ "$FAIL" -eq 0 ] && echo "ГОТОВО к отчёту основателю." \
                  || echo "НЕ ГОТОВО — по ✗ пункты, тексты ошибок — консультанту."
[ "$FAIL" -eq 0 ]
