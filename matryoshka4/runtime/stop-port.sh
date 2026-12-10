#!/usr/bin/env bash
# stop-port.sh — остановка службы по порту (используется systemd юнитами и скриптами)
set -uo pipefail

port="${1:-}"
name="${2:-служба}"

if [ -z "$port" ]; then
  echo "Использование: $0 <порт> [название]" >&2
  exit 1
fi

pid=$(ss -ltnp 2>/dev/null | grep -E "[:.]${port} " | grep -oP 'pid=\K[0-9]+' | head -1)
if [ -n "${pid:-}" ]; then
  kill -TERM "$pid" 2>/dev/null && echo "  ✔ $name :$port остановлен (pid $pid)"
  sleep 1
  kill -0 "$pid" 2>/dev/null && kill -KILL "$pid" 2>/dev/null || true
else
  echo "  – $name :$port не работает"
fi
