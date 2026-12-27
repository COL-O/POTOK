#!/usr/bin/env bash
# Сборочный прогон — ритм сборки (предложение №157, введено словом 25.12 №160).
#
# Одна команда перед каждым merge/перед каждым «готово»: карта, тесты,
# пробы, батарея. Порядок №141 (сначала тесты, потом приложение) соблюдён:
# батарея и пробы идут после тестов и требуют живого :8003.
#
#   bash matryoshka4/runtime/sborka.sh          # весь ритм (≈4 мин)
#   bash matryoshka4/runtime/sborka.sh --quick  # без батареи 104 вопросов
set -u
R="$(cd "$(dirname "$0")/../.." && pwd)"
export PYTHONPATH="$R:$R/matryoshka4:$R/matryoshka4/organism"
cd "$R" || exit 1
fail=0
say() { printf '\n== %s ==\n' "$1"; }
run() {  # run "подпись" командa… — код берём из команды, не из tail
  local tag="$1"; shift
  local log; log="$(mktemp)"
  say "$tag"
  "$@" > "$log" 2>&1
  local rc=$?
  tail -8 "$log"
  rm -f "$log"
  if [ "$rc" -ne 0 ]; then fail=1; echo "   ↑ этап «$tag»: код $rc"; fi
  return "$rc"
}

run "1/5 карта дирижёра против кода" \
  python3 matryoshka4/runtime/gen_conductor_doc.py --check

run "2/5 тесты сборки (стыки №160 + реестр + tier1 + llm + книги)" \
  python3 -m unittest organism.test_assembly_joints organism.test_method_registry \
  organism.test_quote_verifier organism.test_llm_fallback \
  organism.test_book_pipeline

run "3/5 регресс организма (чаты, память, 4D, союзники, кортекс)" \
  python3 -m unittest organism.test_nano_chat organism.test_daisy_chat \
  organism.test_cozo_organism_memory organism.test_space4d \
  organism.test_nano_allies organism.test_nano_cfc \
  organism.test_ternary_drakon4d organism.test_gardener_gateway \
  organism.test_cortex organism.test_hypothesis_dsm

run "4/5 пробы сборки (нужен живой :8003)" \
  python3 matryoshka4/runtime/preflight.py --groups flight

if [ "${1:-}" = "--quick" ]; then
  say "5/5 батарея осмысленности — ПРОПУЩЕНА (--quick)"
else
  run "5/5 батарея 104 вопросов (база 89 контент / 15 честных нулей / 0 шума)" \
    python3 matryoshka4/runtime/battery_meaning.py --baseline
fi

printf '\n────────────────────────────────────────────\n'
if [ "$fail" -eq 0 ]; then
  echo "СБОРКА В РИТМЕ ✓ — карта, тесты, пробы, батарея сошлись"
else
  echo "СБОРКА НЕ В РИТМЕ ✗ — см. этап(ы) выше; не мержить молча"
fi
exit "$fail"
