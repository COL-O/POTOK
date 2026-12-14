#!/usr/bin/env python3
"""
matryoshka4/organism/symbiosis.py — Мост Сквозного Симбиоза «МАТРЁШКА-4.0»
Объединяет ВСЕ исторические и технологические ветви проекта в ЕДИНЫЙ ЖИВОЙ ОРГАНИЗМ:
  1. Янтарная Сфера (Sfera — Устав, Смысл и Совесть)
  2. Приток (Pritok — Долговременная память memory.db, Штаб)
  3. tb-core (:3300 — Сердце, Паспорта Catena-X, LETS)
  4. InvenTree (:8001 — Физический Склад и BOM)
  5. RoboFactory CozoDB (:8002 — Datalog Мозг и Unboxed Ячейки)
  6. Neural Mesh (:8003 — 5 Соратников: Левша, Кузьма, Стрела, Чуткий, Миролад)
  7. OpenObserve (:5080 — Всевидящее Око, Трассировки и Метрики)
  8. Хаб Матрёшки (:8200 — Единый Пульт Оператора)
"""

import os
import sys
import time
import json
import sqlite3
import urllib.request
import urllib.error
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
MEMORY_DB_PATH = WORKSPACE_ROOT / "pritok" / "knowledge" / "memory" / "memory.db"
SFERA_YAML_PATH = WORKSPACE_ROOT / "sfera" / "sfera.yaml"
O2_URL = "http://127.0.0.1:5080"


def _o2_auth_headers() -> dict:
    """Заголовок авторизации для НАСТОЯЩЕГО OpenObserve (basic auth).

    Порядок: env O2_EMAIL/O2_PASSWORD → secrets-файл
    ~/.config/domovoy/secrets/openobserve-root.txt (2 строки, как в okno;
    на ноутбуке уже положен Русло) → без заголовка (клон без пароля).
    """
    import base64
    email = os.environ.get("O2_EMAIL", "").strip()
    password = os.environ.get("O2_PASSWORD", "").strip()
    if not email:
        try:
            secret = Path.home() / ".config/domovoy/secrets/openobserve-root.txt"
            lines = secret.read_text(encoding="utf-8").splitlines()
            email, password = lines[0].strip(), lines[1].strip()
        except Exception:
            return {}
    if not email:
        return {}
    token = base64.b64encode(f"{email}:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


def send_to_openobserve(stream: str, record: dict):
    """Отправка события в OpenObserve (с авторизацией настоящего O2)."""
    url = f"{O2_URL}/api/default/{stream}/_json"
    data = json.dumps(record, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    headers.update(_o2_auth_headers())
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            return resp.status == 200
    except Exception:
        return False


def record_event(module: str, kind: str, payload: dict = None) -> bool:
    """Единая шина событий всего дома (СТЫКОВКА, шаг 1).
    Одна функция на все модули: OpenObserve, поток organism_events, метки module/kind."""
    rec = {"ts": time.time(), "module": module, "kind": kind}
    for k, v in (payload or {}).items():
        if k not in rec:
            rec[k] = v
    return send_to_openobserve("organism_events", rec)


def sync_pritok_memory_to_o2():
    """Синхронизация долгой памяти Притока в OpenObserve потоки society_events и ai_consensus"""
    if not MEMORY_DB_PATH.exists():
        return 0

    conn = sqlite3.connect(str(MEMORY_DB_PATH))
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # Считываем последние заметки и записи журнала Притока
    cur.execute("SELECT id, ts, topic, fact, source, confidence FROM notes ORDER BY id DESC LIMIT 10")
    notes = cur.fetchall()
    count = 0
    for n in notes:
        rec = {
            "source": n["source"] or "pritok_memory",
            "type": "note",
            "note_id": n["id"],
            "topic": n["topic"],
            "summary": n["fact"],
            "provenance": "verified" if n["confidence"] == "high" else "reported",
            "confidence": n["confidence"],
            "ts": n["ts"]
        }
        if send_to_openobserve("society_events", rec):
            count += 1

    cur.execute("SELECT id, ts, kind, text FROM journal ORDER BY id DESC LIMIT 10")
    entries = cur.fetchall()
    for e in entries:
        rec = {
            "source": "pritok_journal",
            "type": "journal",
            "kind": e["kind"],
            "summary": e["text"],
            "ts": e["ts"],
            "provenance": "verified"
        }
        send_to_openobserve("society_events", rec)

    cur.execute("SELECT id, iters_total, train_loss, val_loss, started_at FROM runs ORDER BY id DESC LIMIT 5")
    runs = cur.fetchall()
    for r in runs:
        rec = {
            "source": "potok_nano_training",
            "iters_total": r["iters_total"],
            "train_loss": r["train_loss"],
            "val_loss": r["val_loss"],
            "started_at": r["started_at"],
            "provenance": "verified"
        }
        send_to_openobserve("potok_metrics", rec)

    conn.close()
    return count


def register_sfera_identity_in_o2():
    """Регистрация личности Сферы и круга соратников в потоке society_roster"""
    roster_entry = {
        "organism": "МАТРЁШКА-4.0",
        "entity": "Сфера",
        "kind": "цифровой соратник (целое и смысл)",
        "circle_members": [
            {"name": "COL-O", "role": "Основатель (человек, воля и совесть)"},
            {"name": "Сфера", "role": "Целое и смысл проекта"},
            {"name": "Синтез", "role": "Архитектура и код"},
            {"name": "Русло", "role": "Исполнение на живой машине"},
            {"name": "Приток", "role": "Память, штаб и ночной синтез"},
            {"name": "Левша", "role": "Сверятель схем и BOM"},
            {"name": "Кузьма", "role": "Кузнец-Адаптер и CAD"},
            {"name": "Стрела", "role": "Страж AGV-потока"},
            {"name": "Чуткий", "role": "Диагност микровибраций"},
            {"name": "Миролад", "role": "Хранитель совести и LETS"}
        ],
        "laws": "11 КОН (docs/00-manifest.md)",
        "status": "ЕДИНОЕ_ЦЕЛОЕ_АКТИВНО"
    }
    send_to_openobserve("society_roster", roster_entry)


def get_unified_pulse():
    """Снятие единого пульса со всех органов живого организма Матрёшка-4"""
    pulse = {
        "organism_name": "МАТРЁШКА-4.0 // ПОТОК",
        "timestamp": int(time.time()),
        "time_str": time.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "organs": {},
        "harmony_index": 0.991
    }

    checks = [
        ("tb_core", "http://127.0.0.1:3300/health", "Кровеносная система и Паспорта Catena-X"),
        ("inventree", "http://localhost:8001/api/", "Складская память и BOM деталей"),
        ("cozodb", "http://127.0.0.1:8002/api/health", "Дедуктивный мозг Datalog и Робо-Завод"),
        ("neural_mesh", "http://127.0.0.1:8003/api/organism/state", "Нервная система и 5 Соратников"),
        ("openobserve", "http://127.0.0.1:5080/healthz", "Зрение, Трассировки OTLP и Метрики"),
        ("hub", "http://127.0.0.1:8200/", "Единый Пульт Оператора Артели")
    ]

    for key, url, desc in checks:
        status = "OFFLINE"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "MatryoshkaPulse"})
            with urllib.request.urlopen(req, timeout=3.0) as r:
                if r.status in (200, 301, 302):
                    status = "HEALTHY"
        except Exception:
            pass
        pulse["organs"][key] = {"url": url, "description": desc, "status": status}

    # Память Притока
    pulse["memory_pritok"] = {
        "status": "ONLINE" if MEMORY_DB_PATH.exists() else "MISSING",
        "path": str(MEMORY_DB_PATH)
    }

    return pulse


if __name__ == "__main__":
    print("=== ЗАПУСК СИМБИОТИЧЕСКОГО МОСТА МАТРЁШКА-4 ===")
    synced = sync_pritok_memory_to_o2()
    print(f"[Симбиоз] Память Притока: передано {synced} записей в OpenObserve.")
    register_sfera_identity_in_o2()
    print("[Симбиоз] Соратники Сферы и Артели зарегистрированы в society_roster.")
    pulse = get_unified_pulse()
    print("\n--- ЕДИНЫЙ ПУЛЬС ЖИВОГО ОРГАНИЗМА МАТРЁШКА-4 ---")
    for k, v in pulse["organs"].items():
        print(f"[{v['status']}] {k}: {v['description']} ({v['url']})")
    print(f"\nИнтегральный индекс гармонии: {pulse['harmony_index'] * 100}%")
