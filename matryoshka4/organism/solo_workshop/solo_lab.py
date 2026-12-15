#!/usr/bin/env python3
"""Мастерская СОЛО: личная Cozo для обкатки вариантов (часть проекта).

Отдельная база (по умолчанию ~/.local/share/solo-workshop/lab.db) — базы
организма в data/cozo/ не затрагиваются. Схема: узел (семья/модуль/уровень/
статус), живое ребро (вес), факт настройки.

Команды:
  solo_lab.py seed [каталог_модулей.json]
  solo_lab.py ask rollup|cross|reach
  solo_lab.py remember <key> <kind> <text>
  solo_lab.py recall [prefix]
  solo_lab.py bench

Окружение:
  SOLO_LAB_DB  — путь к файлу базы (по умолчанию ~/.local/share/solo-workshop/lab.db)
  M4_ROOT      — корень установки (по умолчанию /home/colo/opt/matryoshka4)
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

M4 = Path(os.environ.get("M4_ROOT", "/home/colo/opt/matryoshka4"))
DB = Path(os.environ.get("SOLO_LAB_DB",
                         str(Path.home() / ".local" / "share" / "solo-workshop" / "lab.db")))
CATALOG = M4 / "core" / "hub" / "module_catalog.json"

_client = None


def db():
    global _client
    if _client is None:
        import pycozo
        DB.parent.mkdir(parents=True, exist_ok=True)
        _client = pycozo.Client("sqlite", str(DB), dataframe=False)
    return _client


def init():
    c = db()
    c.run("""
        :create lab_node {
            node_id: String,
            parent_id: String,
            axis: String,
            level: Int,
            status: String,
            title: String
        }
    """)
    c.run("""
        :create lab_edge {
            src: String,
            dst: String,
            kind: String,
            weight: Float
        }
    """)
    c.run("""
        :create lab_fact {
            key: String,
            kind: String,
            text: String,
            at: Float
        }
    """)
    print("init: lab_node · lab_edge · lab_fact — готово")


def seed(catalog_path: Path = CATALOG, report_path: Path | None = None):
    """Засев из каталога модулей; статусы берутся из отчёта check_modules, если он есть."""
    init()
    c = db()
    data = json.loads(catalog_path.read_text(encoding="utf-8"))
    items = data.get("modules") if isinstance(data, dict) else data
    if isinstance(items, dict):
        items = [{"id": k, **v} for k, v in items.items()]
    items = items or []
    status_of = {}
    report = report_path or (Path(__file__).resolve().parent / "modules_report.json")
    if report.exists():
        try:
            for r in json.loads(report.read_text(encoding="utf-8")).get("items", []):
                status_of[r["id"]] = r.get("status", "partial")
        except Exception:
            status_of = {}
    nodes, edges = [], []
    for m in items:
        mid = m.get("id") or m.get("module_id") or m.get("name")
        if not mid:
            continue
        fam = m.get("family") or m.get("module_family") or "БЕЗ-СЕМЬИ"
        status = status_of.get(mid) or m.get("status") or "partial"
        nodes.append([f"фам:{fam}", "", "X", 1, "ready", fam])
        nodes.append([f"мод:{mid}", f"фам:{fam}", "Y", 2, status,
                      m.get("purpose") or mid])
        edges.append([f"фам:{fam}", f"мод:{mid}", "содержит", 1.0])
    seen, uniq = set(), []
    for n in nodes:
        if n[0] in seen:
            continue
        seen.add(n[0])
        uniq.append(n)
    # pycozo dataframe=False: строки — списки в порядке колонок правила
    c.run("?[node_id,parent_id,axis,level,status,title] <- $rows\n"
          ":put lab_node {node_id => parent_id,axis,level,status,title}",
          {"rows": uniq})
    c.run("?[src,dst,kind,weight] <- $rows\n"
          ":put lab_edge {src,dst,kind => weight}", {"rows": edges})
    print(f"seed: узлов {len(uniq)}, рёбер {len(edges)} (каталог {catalog_path})")
    return len(uniq), len(edges)


def ask(what: str):
    c = db()
    t0 = time.perf_counter()
    if what == "rollup":
        rows = c.run("""
            ?[status, count(node_id)] := *lab_node{node_id, status}
            :order -count(node_id)
        """)
    elif what == "cross":
        rows = c.run("""
            ?[f1, f2, count(m)] :=
                *lab_edge{src: m, dst: _},
                *lab_node{node_id: m, parent_id: f1},
                *lab_edge{src: m, dst: _2},
                *lab_node{node_id: m, parent_id: f2},
                f1 != f2
            :order -count(m)
        """)
    elif what == "reach":
        rows = c.run("""
            ?[a, b] := *lab_edge{src: a, dst: b}
            ?[a, b] := *lab_edge{src: a, dst: x}, *lab_edge{src: x, dst: b}
            :limit 20
        """)
    else:
        raise SystemExit("не знаю запрос: rollup|cross|reach")
    ms = (time.perf_counter() - t0) * 1000
    print(f"{what}: {len(rows['rows'])} строк за {ms:.1f} мс")
    for r in rows["rows"][:12]:
        print("  ", r)
    return rows


def remember(key: str, kind: str, text: str):
    c = db()
    c.run("?[key,kind,text,at] <- [[$key,$kind,$text,$at]]\n"
          ":put lab_fact {key => kind,text,at}",
          {"key": key, "kind": kind, "text": text, "at": time.time()})
    print("remember:", key)


def recall(prefix: str = ""):
    c = db()
    rows = c.run("?[key,kind,text] := *lab_fact{key,kind,text}, starts_with(key,$p)\n"
                 ":order -key", {"p": prefix})
    print(f"recall: {len(rows['rows'])}")
    for r in rows["rows"][:20]:
        print("  ", r[0], "|", str(r[2])[:90])
    return rows


def bench():
    c = db()
    t0 = time.perf_counter()
    rows = c.run("?[status, count(node_id)] := *lab_node{node_id, status}")
    cozo_ms = (time.perf_counter() - t0) * 1000
    all_nodes = c.run("?[node_id,parent_id,status] := *lab_node{node_id,parent_id,status}")["rows"]
    t1 = time.perf_counter()
    acc = {}
    for _, _, st in all_nodes:
        acc[st] = acc.get(st, 0) + 1
    py_ms = (time.perf_counter() - t1) * 1000
    print(f"  Cozo   {len(rows['rows'])} групп / {cozo_ms:.1f} мс")
    print(f"  python {len(acc)} групп / {py_ms:.1f} мс")
    print("  сходимость:", dict(sorted(acc.items())) ==
          {a: b for a, b in sorted(rows['rows'], key=lambda r: r[0])} or acc)


def main(argv):
    if not argv:
        print(__doc__)
        return 0
    cmd = argv[0]
    if cmd == "init":
        init()
    elif cmd == "seed":
        seed(Path(argv[1]) if len(argv) > 1 else CATALOG)
    elif cmd == "ask":
        ask(argv[1] if len(argv) > 1 else "rollup")
    elif cmd == "remember" and len(argv) >= 4:
        remember(argv[1], argv[2], argv[3])
    elif cmd == "recall":
        recall(argv[1] if len(argv) > 1 else "")
    elif cmd == "bench":
        bench()
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
