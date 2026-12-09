#!/usr/bin/env bash
# tb-core Матрёшки 4.0 — Catena-X паспорта, OFacT-планировщик, реестр кооперации,
# техкарты GitBuilding, федерация узлов. Порт 3300.
set -euo pipefail

M4_ROOT="${M4_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
# shellcheck disable=SC1091
source "$M4_ROOT/runtime/env.sh"

BIN="$M4_ROOT/erp/tb-core/tb-core"
[ -x "$BIN" ] || { echo "tb-core не собран: $BIN" >&2; exit 1; }

mkdir -p "$M4_DATA/tb-core"
if ss -ltn 2>/dev/null | grep -qE "[:.]${M4_PORT_TB} "; then
  echo "tb-core уже слушает :$M4_PORT_TB"
  exit 0
fi

PORT="$M4_PORT_TB" DATA_DIR="$M4_DATA/tb-core" setsid nohup "$BIN" \
  >"$M4_LOGS/tb-core.log" 2>&1 &
echo $! > "$M4_DATA/tb-core.pid"
sleep 1
echo "tb-core запущен на :$M4_PORT_TB"
