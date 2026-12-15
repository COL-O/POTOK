#!/usr/bin/env python3
"""Дашборд «СОЛО — цех вживую» из реальных потоков OpenObserve.

Панели: события организма, срабатывания тревог, службы в строю, события
общества, свежие тревоги, свежие события общества. В отличие от
`o2/dashboard-organism.json` (ждёт potok_metrics/agent_events от нервной
системы) — строится только по потокам, которые есть на машине.

Окружение:
  M4_ROOT     — корень установки (по умолчанию /home/colo/opt/matryoshka4)
  O2_ENV      — файл входа O2 (по умолчанию $M4_ROOT/runtime/openobserve.env)
  O2_URL      — адрес O2 (по умолчанию http://127.0.0.1:5080)
  O2_FOLDER   — папка дашбордов по имени (по умолчанию «Организм»)
"""
from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

M4 = Path(os.environ.get("M4_ROOT", "/home/colo/opt/matryoshka4"))
ENV = Path(os.environ.get("O2_ENV", str(M4 / "runtime" / "openobserve.env")))
O2 = os.environ.get("O2_URL", "http://127.0.0.1:5080")
FOLDER_NAME = os.environ.get("O2_FOLDER", "Организм")


def creds():
    env = {}
    for line in ENV.read_text().splitlines():
        line = line.strip()
        if line.startswith("export ") and "=" in line:
            k, v = line[len("export "):].split("=", 1)
            env[k] = v.strip('"')
    return env["ZO_ROOT_USER_EMAIL"], env["ZO_ROOT_USER_PASSWORD"]


USER, PW = creds()


def api(method, path, body=None):
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    r = urllib.request.Request(O2 + path, data=data, method=method)
    r.add_header("Content-Type", "application/json")
    r.add_header("Authorization", "Basic " + base64.b64encode(f"{USER}:{PW}".encode()).decode())
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "{}")


def panel(i, kind, title, sql, stream, layout):
    return {"id": str(7529099999999990000 + i), "type": kind, "title": title,
            "description": "", "config": {"show_legends": kind != "table",
            "legends_position": None, "base_map": None, "map_view": None},
            "queryType": "sql",
            "queries": [{"query": sql, "vrlFunctionQuery": None, "customQuery": False,
                         "fields": {"stream": stream, "stream_type": "logs",
                                    "x": [], "y": [], "z": [],
                                    "filter": {"filterType": "group",
                                               "logicalOperator": "AND",
                                               "conditions": []}},
                         "config": {"promql_legend": ""}}],
            "layout": layout}


def find_folder(kind="dashboards"):
    st, d = api("GET", f"/api/v2/default/folders/{kind}")
    for f in d.get("list", []):
        if f.get("name") == FOLDER_NAME and f.get("folderId") != "default":
            return f["folderId"]
    return None


panels = [
    panel(1, "line", "События организма по часам",
          "select histogram(_timestamp, '1 hour') as ts, count(*) as cnt "
          "from organism_events group by histogram(_timestamp, '1 hour') order by ts",
          "organism_events", {"x": 0, "y": 0, "w": 48, "h": 12, "i": 1}),
    panel(2, "bar", "Срабатывания тревог",
          "select status as st, count(*) as cnt from triggers group by st order by cnt desc",
          "triggers", {"x": 48, "y": 0, "w": 48, "h": 12, "i": 2}),
    panel(3, "bar", "Службы в строю (последний замер)",
          "select name as svc, max(ok) as up from services_health group by svc order by up desc",
          "services_health", {"x": 0, "y": 12, "w": 48, "h": 12, "i": 3}),
    panel(4, "line", "События общества по часам",
          "select histogram(_timestamp, '1 hour') as ts, count(*) as cnt "
          "from society_events group by histogram(_timestamp, '1 hour') order by ts",
          "society_events", {"x": 48, "y": 12, "w": 48, "h": 12, "i": 4}),
    panel(5, "table", "Свежие тревоги",
          "select _timestamp, key, status, substr(error, 1, 80) as err "
          "from triggers order by _timestamp desc",
          "triggers", {"x": 0, "y": 24, "w": 48, "h": 14, "i": 5}),
    panel(6, "table", "Свежие события общества",
          "select _timestamp, host, action, summary, room, wake_needed "
          "from society_events order by _timestamp desc",
          "society_events", {"x": 48, "y": 24, "w": 48, "h": 14, "i": 6}),
]

body = {"version": 8, "dashboardId": "", "title": "СОЛО — цех вживую",
        "description": "Живое зрение цеха: события организма, тревоги, службы, общество. "
                       "Источник — реальные потоки O2.",
        "role": "", "owner": USER,
        "tabs": [{"tabId": "default", "name": "Обзор", "panels": panels}],
        "variables": {"list": []}}

st, resp = api("POST", "/api/default/dashboards?folder=default", body)
print(st, str(resp)[:200])
did = (resp.get("v8") or {}).get("dashboardId") if isinstance(resp, dict) else None
folder = find_folder("dashboards")
if did and folder:
    print("move:", api("PUT", f"/api/default/folders/dashboards/{did}",
                       {"from": "default", "to": folder}))
