#!/usr/bin/env bash
# install.sh — Развёртывание Матрёшки-4.0 на новом ноутбуке / узле

set -e
source "$(dirname "${BASH_SOURCE[0]}")/env.sh"

echo "=== Инициализация нового узла Матрёшка-4.0 ==="

mkdir -p "$M4_DATA" "$M4_LOGS" "$M4_ROOT/data/uploads"

# Генерация node.json если отсутствует
if [ ! -f "$M4_NODE_CONFIG" ]; then
    NODE_ID="node-$(date +%s)-$RANDOM"
    cat <<EOF > "$M4_NODE_CONFIG"
{
  "node_id": "$NODE_ID",
  "name": "Цеховой узел $NODE_ID",
  "role": "цех",
  "created_at": "$(date -u '+%Y-%m-%dT%H:%M:%SZ')",
  "version": "4.0"
}
EOF
    echo "Сгенерирован паспорт узла: $M4_NODE_CONFIG"
fi

# Проверка бинарника tb-core
if [ ! -f "$M4_ROOT/erp/tb-core/tb-core" ]; then
    echo "Компиляция tb-core..."
    (cd "$M4_ROOT/erp/tb-core" && go build -o tb-core .)
fi

echo "Развёртывание завершено успешно. Для запуска выполните: ./runtime/start.sh"
