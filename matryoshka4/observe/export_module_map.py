#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Выгрузка карты опроса84 модулей (organ_docs) в OpenObserve Enrichment Table.

Связка «опрос → поток»: tech-база (data/cozo/tech_domain, rocksdb) хранит
`organ_docs` — что может каждый модуль (назначение, триггер, семейство,
приоритет). Этот скрипт превращает её в CSV-справочник `module_map` O2,
по которому конвейеры обогащают живые события (workflow mark_module).

Запуск:
    python3 -m matryoshka4.observe.export_module_map
    python3 -m matryoshka4.observe.export_module_map --db <путь> --url <o2>
"""

from __future__ import annotations

import argparse
import csv
import io
import os
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

TABLE = "module_map"
COLS = ["module_id", "family", "priority", "purpose",
        "trigger_condition", "has_test", "has_probe"]


def default_db() -> str:
    # тот же путь, что и у опроса (tech_domain.default_tech_db)
    from matryoshka4.organism.tech_domain import default_tech_db
    return default_tech_db()


def read_organ_docs(db_path: str) -> list:
    from pycozo import Client
    client = Client("rocksdb", db_path, dataframe=False)
    binds = ", ".join(COLS)
    rows = client.run(f"?[{binds}] := *organ_docs{{{binds}}}")[ "rows"]
    return [dict(zip(COLS, r)) for r in rows]


def to_csv(docs: list) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=COLS, extrasaction="ignore")
    writer.writeheader()
    for row in docs:
        writer.writerow({k: ("" if row.get(k) is None else row.get(k))
                         for k in COLS})
    return buf.getvalue()


def upload(url: str, csv_text: str, org: str = "default") -> dict:
    payload = json.dumps({"name": TABLE, "csv": csv_text},
                         ensure_ascii=False).encode("utf-8")
    import base64
    headers = {"Content-Type": "application/json"}
    email = os.environ.get("O2_EMAIL", "").strip()
    password = os.environ.get("O2_PASSWORD", "").strip()
    if not email:
        try:
            secret = (Path.home() /
                      ".config/domovoy/secrets/openobserve-root.txt")
            lines = secret.read_text(encoding="utf-8").splitlines()
            email, password = lines[0].strip(), lines[1].strip()
        except Exception:
            pass
    if email:
        token = base64.b64encode(f"{email}:{password}".encode()).decode()
        headers["Authorization"] = f"Basic {token}"
    req = urllib.request.Request(
        f"{url}/api/{org}/enrichment_tables", data=payload, headers=headers)
    with urllib.request.urlopen(req, timeout=10.0) as resp:
        return json.loads(resp.read().decode())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="organ_docs → module_map")
    ap.add_argument("--db", default=default_db())
    ap.add_argument("--url", default="http://127.0.0.1:5080")
    ap.add_argument("--dry", action="store_true",
                    help="только CSV в stdout, без загрузки")
    args = ap.parse_args(argv)

    docs = read_organ_docs(args.db)
    if not docs:
        print("organ_docs пуст — сначала прогоните опрос (probe #21)")
        return 1
    csv_text = to_csv(docs)
    if args.dry:
        print(csv_text)
        return 0
    out = upload(args.url, csv_text)
    print(f"module_map: выгружено {len(docs)} строк → {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
