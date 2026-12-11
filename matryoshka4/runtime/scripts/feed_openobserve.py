#!/usr/bin/env python3
"""
feed_openobserve.py — доставка журналов служб «МАТРЁШКИ 4.0» в настоящий OpenObserve.

Читает журнал systemd --user за последние ~2 минуты по списку юнитов и отправляет
записи в поток m4_services на :5080 (JSON-ingest OpenObserve). Запускается таймером
matryoshka4-observe-feed.timer раз в минуту.

Секреты не хранит: логин/пароль берёт из runtime/openobserve.env.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone

ROOT = os.environ.get("M4_ROOT", "/home/colo/opt/matryoshka4")
ENV_FILE = os.path.join(ROOT, "runtime", "openobserve.env")

UNITS = [
    "matryoshka4-hub",
    "matryoshka4-organism",
    "matryoshka4-core-organism",
    "matryoshka4-observe",
    "matryoshka4-cola",
    "matryoshka4-victoriametrics",
    "matryoshka4-inventree",
    "matryoshka4-tbcore",
    "matryoshka4-iota",
    "matryoshka4-harmonizer",
]

MAX_RECORDS = 2000


def load_env(path: str) -> dict[str, str]:
    env: dict[str, str] = {}
    if not os.path.isfile(path):
        return env
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line.startswith("export "):
                continue
            key, _, val = line[len("export "):].partition("=")
            env[key.strip()] = val.strip().strip('"').strip("'")
    return env


def read_journal(units: list[str], since: str = "-2min") -> list[dict]:
    args = ["journalctl", "--user", "--since", since, "--output=json", "--no-pager"]
    for unit in units:
        args += ["-u", unit]
    try:
        out = subprocess.run(args, capture_output=True, text=True, timeout=25).stdout
    except Exception as exc:  # noqa: BLE001
        print(f"[observe-feed] journalctl недоступен: {exc}", file=sys.stderr)
        return []

    records: list[dict] = []
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        ts = item.get("__REALTIME_TIMESTAMP")
        try:
            ts_us = int(ts) if ts else 0
        except (TypeError, ValueError):
            ts_us = 0
        if ts_us:
            ts_iso = datetime.fromtimestamp(ts_us / 1_000_000, tz=timezone.utc).isoformat()
        else:
            ts_iso = datetime.now(tz=timezone.utc).isoformat()
        message = item.get("MESSAGE", "")
        if isinstance(message, list):
            message = " ".join(str(m) for m in message)
        records.append({
            "ts": ts_iso,
            "unit": item.get("_SYSTEMD_USER_UNIT") or item.get("_SYSTEMD_UNIT") or item.get("SYSLOG_IDENTIFIER") or "unknown",
            "priority": item.get("PRIORITY", "6"),
            "message": str(message)[:4000],
        })
    return records[-MAX_RECORDS:]


def main() -> int:
    env = load_env(ENV_FILE)
    host = f"http://127.0.0.1:{env.get('ZO_HTTP_PORT', '5080')}"
    user = env.get("ZO_ROOT_USER_EMAIL", "")
    password = env.get("ZO_ROOT_USER_PASSWORD", "")
    org = env.get("ZO_ORG", "default")
    stream = env.get("ZO_STREAM", "m4_services")

    records = read_journal(UNITS)
    if not records:
        return 0

    payload = json.dumps(records, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        f"{host}/api/{org}/{stream}/_json",
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode(),
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = resp.read().decode("utf-8", "replace")
        print(f"[observe-feed] отправлено {len(records)} записей: {body[:200]}")
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"[observe-feed] ошибка отправки: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
