#!/usr/bin/env python3
"""Пуско-наладка Матрёшки-4: проверка модулей вживую.

Для каждого модуля каталога: файл есть → импорт в отдельном процессе
(плоский режим, как запуск организма: organism/ в sys.path) → в модуле
есть члены из поля `api` (или любые публичные). Пишет modules_report.json.

Окружение:
  M4_ROOT — корень установки (по умолчанию /home/colo/opt/matryoshka4)
  PYTHON  — интерпретатор (по умолчанию $M4_ROOT/.venv-m4/bin/python)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
M4 = Path(os.environ.get("M4_ROOT", "/home/colo/opt/matryoshka4"))
PYTHON = Path(os.environ.get("PYTHON", str(M4 / ".venv-m4" / "bin" / "python")))
CATALOG = M4 / "core/hub/module_catalog.json"
OUT = HERE / "modules_report.json"

PROBE = r"""
import importlib, json, sys
mid, api = sys.argv[1], json.loads(sys.argv[2])
try:
    m = importlib.import_module(mid)
except Exception as e:
    print(json.dumps({"ok": False, "err": type(e).__name__ + ": " + str(e)[:160]}))
    sys.exit(0)
names = set(dir(m))
pub = [n for n in names if not n.startswith("_")]
found = [a for a in api if a in names]
print(json.dumps({"ok": True, "pub": len(pub), "api_found": found,
                  "api_missing": [a for a in api if a not in names]}))
"""


def main() -> int:
    data = json.loads(CATALOG.read_text(encoding="utf-8"))
    mods = data["modules"]
    report = []
    for i, m in enumerate(mods, 1):
        mid = m["id"]
        f = M4 / "organism" / f"{mid}.py"
        row = {"id": mid, "family": m.get("family", ""),
               "priority": m.get("priority"), "file": f.exists()}
        if not row["file"]:
            row.update(status="missing", ok=False, err="нет файла")
            report.append(row)
            print(f"[{i}/{len(mods)}] {mid}: НЕТ ФАЙЛА", flush=True)
            continue
        try:
            p = subprocess.run(
                [str(PYTHON), "-c", PROBE, mid, json.dumps(m.get("api") or [])],
                cwd=str(M4 / "organism"), capture_output=True, text=True, timeout=60)
            out = (p.stdout or "").strip().splitlines()
            res = json.loads(out[-1]) if out else {"ok": False, "err": (p.stderr or "")[-160:]}
        except subprocess.TimeoutExpired:
            res = {"ok": False, "err": "timeout 60s"}
        if res.get("ok"):
            row.update(status="ready" if not res.get("api_missing") else "partial",
                       ok=True, api_found=res.get("api_found"),
                       api_missing=res.get("api_missing"), pub=res.get("pub"))
        else:
            row.update(status="broken", ok=False, err=res.get("err"))
        report.append(row)
        print(f"[{i}/{len(mods)}] {mid}: {row['status']} {row.get('err') or ''}", flush=True)
    cnt = {}
    for r in report:
        cnt[r["status"]] = cnt.get(r["status"], 0) + 1
    OUT.write_text(json.dumps({"counts": cnt, "positions": len(report), "items": report},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print("\nИТОГ:", cnt, "→", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
