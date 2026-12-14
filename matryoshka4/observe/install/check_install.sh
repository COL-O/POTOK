#!/usr/bin/env bash
# Проверка установки настоящего OpenObserve + нашей связки на ноутбуке.
# Запуск:  bash matryoshka4/observe/install/check_install.sh
# Каждый пункт: ✓ или ✗ с подсказкой. Один ✗ — не готово к отчёту.
#
# Совместимость: проверки работают и с настоящим OpenObserve v1.1.x
# (у streams есть GET, у enrichment tables списка нет — читаем через streams),
# и с совместимым сервером-клоном observe/server.py (старые поля `type`).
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
# Настоящий O2 v1.1.x: у enrichment tables нет GET-списка (только POST загрузка),
# поэтому справочник виден в общем списке потоков (stream_type=enrichment_tables).
# Клон: старый GET /enrichment_tables. Пробуем по порядку, хватает любого ответа.
ROWS=$(curl -s -m 5 "${AUTH[@]}" "$O2/api/default/streams" \
       | grep -o '"module_map"' | head -1)
[ -z "$ROWS" ] && ROWS=$(curl -s -m 5 "${AUTH[@]}" "$O2/api/default/enrichment_tables" \
       | grep -o '"module_map"' | head -1)
[ -n "$ROWS" ]; chk "enrichment table module_map создана (проверь 84 строки в UI)" $?

echo "── Рабочие процессы ──"
# Настоящий O2: у конвейеров поле pipeline_id; клон: поле type.
# Порог 2, а не 3: настоящий O2 запрещает второй realtime-конвейер на тот же
# поток ("A realtime pipeline with same source stream already exists"),
# поэтому «ошибки к диспетчеру» сделаны алертом, а не вторым конвейером.
NPIPE=$(curl -s -m 5 "${AUTH[@]}" "$O2/api/default/pipelines" \
        | grep -oE '"pipeline_id"|"type"' | wc -l)
[ "$NPIPE" -ge 2 ] && echo "  ✓ конвейеров: $NPIPE (обогащение + ночной свод)" && PASS=$((PASS+1)) \
    || { echo "  ✗ конвейеров: $NPIPE (нужно ≥2 — см. гайд §3.3)"; FAIL=$((FAIL+1)); }

# Алерты с webhook: у настоящего O2 назначение — отдельная сущность
# (alerts/destinations со ссылкой), связка видна в /alerts (destinations:[...]).
NAL=$( { curl -s -m 5 "${AUTH[@]}" "$O2/api/default/alerts/destinations" | grep -o '"url"';
         curl -s -m 5 "${AUTH[@]}" "$O2/api/default/alerts" | grep -o '"destinations":\["[^"]*"'; } | wc -l )
[ "$NAL" -ge 1 ] && echo "  ✓ алерты с webhook есть" && PASS=$((PASS+1)) \
    || { echo "  ✗ алерты с webhook не найдены (гайд §3.4)"; FAIL=$((FAIL+1)); }

echo "── Рефлекс-приёмник ──"
curl -s -m 5 "$REFLEX/healthz" | grep -q o2-reflex; chk "приёмник :8099 жив" $?
curl -s -m 8 -o /dev/null -w "" -X POST "$REFLEX/reflex/symbiosis/get_unified_pulse"
chk "вызов реального модуля (get_unified_pulse)" $?

echo "── Живые события ──"
# Настоящий O2: 0..999999999999999999 — «invalid time range»; нужен реальный диапазон в микросекундах.
NOW_US=$(date +%s%6N)
LAST=$(curl -s -m 10 "${AUTH[@]}" -X POST "$O2/api/default/_search" \
    -H 'Content-Type: application/json' \
    -d "{\"query\":{\"sql\":\"SELECT module FROM organism_events ORDER BY _timestamp DESC LIMIT 20\",\"start_time\":$((NOW_US - 3600000000)),\"end_time\":$NOW_US}}")
echo "$LAST" | grep -q '"hits"'; chk "поиск событий работает" $?

echo
echo "ИТОГ: ✓ $PASS   ✗ $FAIL"
[ "$FAIL" -eq 0 ] && echo "ГОТОВО к отчёту основателю." \
                  || echo "НЕ ГОТОВО — по ✗ пункты, тексты ошибок — консультанту."
[ "$FAIL" -eq 0 ]
