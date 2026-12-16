#!/usr/bin/env python3
"""Пульс организма → OpenObserve (поток organism_metrics).

Источник: GET :8003/api/organism/state (vital_signs, mycelium).
Назначение: живое зрение цеха в O2 (дашборд «СОЛО — цех вживую»).

Окружение:
  M4_ROOT       — корень установки (по умолчанию /home/colo/opt/matryoshka4)
  O2_ENV        — файл входа O2 (по умолчанию $M4_ROOT/runtime/openobserve.env)
  O2_URL        — адрес O2 (по умолчанию http://127.0.0.1:5080)
  ORGANISM_URL  — организм (по умолчанию http://127.0.0.1:8003)
"""
from __future__ import annotations

import base64
import json
import os
import time
import urllib.request
from pathlib import Path

M4 = Path(os.environ.get("M4_ROOT", "/home/colo/opt/matryoshka4"))
ENV = Path(os.environ.get("O2_ENV", str(M4 / "runtime" / "openobserve.env")))
O2 = os.environ.get("O2_URL", "http://127.0.0.1:5080")
STATE = os.environ.get("ORGANISM_URL", "http://127.0.0.1:8003") + "/api/organism/state"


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
    with urllib.request.urlopen(STATE, timeout=15) as r:
        st = json.loads(r.read().decode())
    v = st.get("vital_signs", {})
    my = st.get("mycelium", {})
    event = {
        "_timestamp": int(time.time() * 1e6),
        "ts": int(time.time()),
        "status": st.get("status"),
        "active_neural_models": v.get("active_neural_models"),
        "biocenosis_guilds": v.get("biocenosis_guilds"),
        "field_energy": v.get("field_energy"),
        "field_negentropy": v.get("field_negentropy"),
        "harmony_score": v.get("harmony_score"),
        "helpers_on_duty": v.get("helpers_on_duty"),
        "total_biocenosis_models": v.get("total_biocenosis_models"),
        "mycelium_models": my.get("total_models") if isinstance(my, dict) else None,
        "mycelium_cycle_ms": my.get("total_cycle_time_ms") if isinstance(my, dict) else None,
        "source": "ingest_pulse",
    }
    data = json.dumps([event], ensure_ascii=False).encode()
    req = urllib.request.Request(f"{O2}/api/default/organism_metrics/_json",
                                 data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode())
    with urllib.request.urlopen(req, timeout=20) as r:
        print(r.status, r.read().decode()[:120])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
