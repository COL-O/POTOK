#!/usr/bin/env bash
# Загрузка данных проб (словари Colab) с GitHub Release в data/dict/hdc.
# Запуск из корня репозитория:  bash scripts/fetch-probe-data.sh
set -euo pipefail
REL="probe-data"
DEST="matryoshka4/data/dict/hdc"
mkdir -p "$DEST"
FILES=(assoc_edges.json merged_dictionary.csv rwn_graph.json rwn_links.json
       dict_stats.json hdc_stats.json)
echo "→ скачиваю словари Colab (Release $REL) в $DEST"
for f in "${FILES[@]}"; do
  if [ -s "$DEST/$f" ]; then
    echo "  = $f уже есть, пропускаю"
  else
    echo "  ↓ $f"
    gh release download "$REL" --repo COL-O/POTOK --pattern "$f" --dir "$DEST" --clobber
  fi
done
echo "✓ готово. Проверка:  make probe   (должно быть 13/13)"
