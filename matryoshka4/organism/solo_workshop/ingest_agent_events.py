#!/usr/bin/env python3
"""Журнал агента → OpenObserve (поток agent_events).

Читает JSONL из каталога журнала (`agent-log.sh`), шлёт новые записи.
Курсор — в каталоге данных мастерской (~/.local/share/solo-workshop/).

Окружение:
  M4_ROOT      — корень установки (по умолчанию /home/colo/opt/matryoshka4)
  O2_ENV       — файл входа O2 (по умолчанию $M4_ROOT/runtime/openobserve.env)
  O2_URL       — адрес O2 (по умолчанию http://127.0.0.1:5080)
  JOURNAL_DIR  — журнал (по умолчанию ~/.local/state/agent-events)
  SOLO_DATA    — каталог данных мастерской (по умолчанию ~/.local/share/solo-workshop)
"""
from __future__ import annotations

import base64
import glob
import json
import os
import time
import urllib.request
from pathlib import Path

HOME = Path.home()
M4 = Path(os.environ.get("M4_ROOT", "/home/colo/opt/matryoshka4"))
ENV = Path(os.environ.get("O2_ENV", str(M4 / "runtime" / "openobserve.env")))
O2 = os.environ.get("O2_URL", "http://127.0.0.1:5080")
JOURNAL = Path(os.environ.get("JOURNAL_DIR", str(HOME / ".local/state/agent-events")))
DATA = Path(os.environ.get("SOLO_DATA", str(HOME / ".local/share/solo-workshop")))
CURSOR = DATA / ".agent-events-cursor.json"


def creds():
    env = {}
    for line in ENV.read_text().splitlines():
        line = line.strip()
        if line.startswith("export ") and "=" in line:
            k, v = line[len("export "):].split("=", 1)
            env[k] = v.strip('"')
    return env["ZO_ROOT_USER_EMAIL"], env["ZO_ROOT_USER_PASSWORD"]


def main() -> int:
    user, pw = creds()
    cur = {}
    if CURSOR.exists():
        try:
            cur = json.loads(CURSOR.read_text())
        except Exception:
            cur = {}
    sent = 0
    for path in sorted(glob.glob(str(JOURNAL / "events-*.jsonl")))[-3:]:
        name = Path(path).name
        offset = int(cur.get(name, 0))
        lines = Path(path).read_text(encoding="utf-8").splitlines()
        if offset >= len(lines):
            continue
        batch = []
        for i, line in enumerate(lines[offset:], start=offset):
            try:
                e = json.loads(line)
            except Exception:
                continue
            batch.append({
                "_timestamp": int(time.time() * 1e6) + sent + i,
                "ts": e.get("ts"),
                "kind": e.get("kind"),
                "symptoms": e.get("symptoms"),
                "action": e.get("action"),
                "result": e.get("result"),
                "lesson": e.get("lesson"),
                "source": "agent-log",
            })
        if not batch:
            cur[name] = len(lines)
            continue
        data = json.dumps(batch, ensure_ascii=False).encode()
        req = urllib.request.Request(f"{O2}/api/default/agent_events/_json",
                                     data=data, method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("Authorization", "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode())
        with urllib.request.urlopen(req, timeout=25) as r:
            r.read()
        sent += len(batch)
        cur[name] = len(lines)
        print(f"{name}: +{len(batch)}")
    DATA.mkdir(parents=True, exist_ok=True)
    CURSOR.write_text(json.dumps(cur, ensure_ascii=False, indent=1))
    print("итого отправлено:", sent)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
