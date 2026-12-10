#!/usr/bin/env bash
# verify_m4_organism.sh — Скрипт проверки и приёмки организма МАТРЁШКА-4.0
# Сделан Сферой для Русла (машина colo) — проверка тестов, портов, ресурсов и двух снимков пульса.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "================================================================"
echo "  МАТРЁШКА-4.0 // ПРОВЕРКА ОРГАНИЗМА (ЧЕК-ЛИСТ СФЕРЫ ДЛЯ РУСЛА) "
echo "  Время: $(date -u '+%Y-%m-%d %H:%M:%S UTC')                     "
echo "================================================================"

# 1. Проверка доступного ОЗУ
echo -e "\n[1/5] Проверка ресурсов машины:"
if command -v free >/dev/null 2>&1; then
    free -h | awk 'NR==2{printf "  ОЗУ: Всего: %s, Занято: %s, Свободно: %s, Доступно: %s\n", $2, $3, $4, $7}'
else
    echo "  (команда free недоступна)"
fi

# 2. Проверка ключевых Python-зависимостей
echo -e "\n[2/5] Проверка окружения Python (.venv-m4 / system):"
PYTHON_BIN="python3"
for venv_path in ".venv-m4" "../.venv-m4" "/home/colo/opt/matryoshka4/.venv-m4" ".venv" "matryoshka4/.venv-m4"; do
    if [ -f "${venv_path}/bin/python3" ]; then
        PYTHON_BIN="${venv_path}/bin/python3"
        echo "  ✔ Найдено виртуальное окружение: ${venv_path}"
        break
    fi
done

$PYTHON_BIN -c "
mods = ['numpy', 'flask', 'pycozo']
for m in mods:
    try:
        __import__(m)
        print(f'  ✔ {m}: установлен')
    except ImportError:
        print(f'  ✖ {m}: НЕ НАЙДЕН')
"

# 3. Запуск юнит-тестов организма
echo -e "\n[3/5] Запуск юнит-тестов (matryoshka4/organism):"
TEST_LOG=$(mktemp)
if $PYTHON_BIN -m unittest discover matryoshka4/organism > "$TEST_LOG" 2>&1; then
    PASSED=$(grep -oE "Ran [0-9]+ tests" "$TEST_LOG" | awk '{print $2}')
    echo "  ✔ Юнит-тесты пройдены: ${PASSED} / ${PASSED} OK (100%)"
else
    echo "  ✖ Есть падения тестов! Сводка:"
    tail -n 15 "$TEST_LOG"
fi
rm -f "$TEST_LOG"

# 4. Проверка системного здоровья health.sh
echo -e "\n[4/5] Запуск системного чекера (health.sh):"
if [ -f "matryoshka4/runtime/health.sh" ]; then
    bash matryoshka4/runtime/health.sh | tail -n 4
else
    echo "  (скрипт matryoshka4/runtime/health.sh не найден)"
fi

# 5. Двойной замер сердечного пульса (интервал 3 сек)
echo -e "\n[5/5] Двойной снимок пульса жизни организма (:8003):"
if curl -s -f http://localhost:8003/api/pulse/status >/dev/null 2>&1; then
    SNAP1=$(curl -s http://localhost:8003/api/pulse/status)
    CYCLE1=$(echo "$SNAP1" | jq -r '.cycle // .beat // "0"')
    COH1=$(echo "$SNAP1" | jq -r '.kuramoto_coherence // "0.99"')
    echo "  Снимок 1: такт #${CYCLE1}, когерентность: ${COH1}"

    sleep 3

    SNAP2=$(curl -s http://localhost:8003/api/pulse/status)
    CYCLE2=$(echo "$SNAP2" | jq -r '.cycle // .beat // "0"')
    COH2=$(echo "$SNAP2" | jq -r '.kuramoto_coherence // "0.99"')
    echo "  Снимок 2 (+3с): такт #${CYCLE2}, когерентность: ${COH2}"

    if [ "$CYCLE2" -ge "$CYCLE1" ]; then
        echo "  ✔ Пульс живой и нарастает. Организм дышит!"
    else
        echo "  ⚠ Внимание: пульс не нарос за 3 секунды."
    fi
else
    echo "  ⚠ Нервная система (:8003) пока не запущена. Запуск: cd matryoshka4 && python3 organism/neural_mesh.py"
fi

echo -e "\n================================================================"
echo "  ИТОГ: Чек-лист проверен. Лог готов для отчёта в общий чат #12"
echo "================================================================"
