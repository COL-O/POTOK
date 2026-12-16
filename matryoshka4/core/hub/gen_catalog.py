#!/usr/bin/env python3
"""Каталог модулей (сейчас 86) → module_catalog.json для страницы «Модули» окна.

Запуск:  python3 matryoshka4/core/hub/gen_catalog.py
Источник: tech_domain.survey_modules() — тот же опрос, что и в
docs/ОПРОС-МОДУЛЕЙ-84-МЕСТО-В-СТРУКТУРЕ.md.
"""
import json
import sys
import time
from pathlib import Path

HUB = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB.parents[2]))  # корень репозитория

from matryoshka4.organism.tech_domain import survey_modules  # noqa: E402

rows = survey_modules()
out = []
for r in rows:
    out.append({
        "id": r["module_id"],
        "family": r["family"],
        "priority": r.get("priority"),
        "purpose": (r.get("purpose_desc") or "")[:300],
        "trigger": (r.get("trigger_condition") or "")[:300],
        "place": r.get("place", ""),
        "api": r.get("api", []),
        "classes": r.get("classes", []),
        "doc": (r.get("doc") or "")[:400],
        "refs_in": r.get("refs_in", 0),
        "refs_out": r.get("refs_out", 0),
        "refs_out_names": r.get("refs_out_names", []),
        "has_test": bool(r.get("has_test")),
        "has_probe": bool(r.get("has_probe")),
        "lines": r.get("lines", 0),
        "missing": bool(r.get("missing")),
    })

cat = {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
       "count": len(out), "modules": out}
(HUB / "module_catalog.json").write_text(
    json.dumps(cat, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"catalog: {len(out)} modules -> {HUB / 'module_catalog.json'}")
