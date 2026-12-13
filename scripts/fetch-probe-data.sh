#!/usr/bin/env bash
# Распаковка данных проб (словари Colab) для Пробирника.
# Источник1: архив в репозитории matryoshka4/assets/dict-hdc.tar.gz (19 МБ)
# Источник 2 (запасной): GitHub Release «probe-data», если архива нет.
# Запуск из корня репозитория:  bash scripts/fetch-probe-data.sh
set -euo pipefail
DEST="matryoshka4/data/dict"
ARCHIVE="matryoshka4/assets/dict-hdc.tar.gz"
mkdir -p "$DEST"

if [ -s "$DEST/hdc/assoc_edges.json" ]; then
  echo "= словари уже распакованы в $DEST/hdc, пропускаю"
elif [ -s "$ARCHIVE" ]; then
  echo "→ распаковываю $ARCHIVE → $DEST/"
  tar -xzf "$ARCHIVE" -C "$DEST"
else
  echo "→ архива нет, пробую GitHub Release probe-data"
  mkdir -p "$DEST/hdc"
  for f in assoc_edges.json merged_dictionary.csv rwn_graph.json rwn_links.json \
           dict_stats.json hdc_stats.json; do
    gh release download probe-data --repo COL-O/POTOK --pattern "$f" \
      --dir "$DEST/hdc" --clobber
  done
fi

test -s "$DEST/hdc/assoc_edges.json" || { echo "✗ данные не легли"; exit 1; }
echo "✓ словари на месте. Проверка:  make probe   (ожидаем13/13)"
