#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Рабочие процессы OpenObserve (наш клон, API по документации OpenObserve).

Реализует то, что в реальном OpenObserve описано как Pipelines / Enrichment
Tables / Functions / Alerts:

  * **Enrichment Tables** — CSV-справочники (например, карта опроса 84 модулей
    `module_map`) и обогащение событий по ним.
  * **Functions (VRL-диалект)** — именованные трансформации. Наш диалект —
    честное подмножество Vector Remap Language: присваивания полей, приведение
    типов, regex-извлечение, `enrich(...)`, `del(...)`. Полный VRL — это Rust,
    здесь реализовано то, что нужно проекту (см. docs/OPENOBSERVE-ПОЛНЫЙ-СТЫК.md).
  * **Real-time Pipelines** — узлы Condition (правила) → Function (VRL) →
    Destination (поток | remote-вебхук) на каждом входящем событии.
  * **Scheduled Pipelines** — SQL по расписанию (аналог ночного «сна») →
    функция → поток-получатель (например, `daily_module_facts`).
  * **Alerts + Webhook** — правила на входящих событиях → срабатывание →
    POST на локальный рефлекс-приёмник (`reflex.py`), т.е. «рефлексы» без
    удалённых из OpenObserve Actions.

Подключение: `server.py` вызывает `register(...)` и хуки `on_ingest` /
`flush_remotes` вокруг приёма событий.
"""

from __future__ import annotations

import csv
import io
import json
import re
import threading
import time
import urllib.request
from typing import Any, Callable, Dict, List, Optional

from flask import Blueprint, jsonify, request

o2wf = Blueprint("o2wf", __name__)

# ── зависимости из server.py (передаются в register) ─────────────────────
_db: Dict[str, Any] = {"get_db": None, "db_lock": None,
                       "ensure_stream_table": None, "apply_vrl": None}

# кэши (перечитываются при изменении через API)
_ENRICH: Dict[str, List[Dict[str, str]]] = {}
_FUNCS: Dict[str, str] = {}
_ALERTS: List[Dict[str, Any]] = []
_REMOTES: List[tuple] = []            # (url, payload) — после commit
_STATE: Dict[str, Any] = {"last_run": {}, "alert_fired": {}}
_CACHE_TS = {"alerts": 0.0}
_SCHED_STOP = threading.Event()


# ════════════════════════════════════════════════════════════════════════
# Общее: поля, правила
# ════════════════════════════════════════════════════════════════════════

def get_field(rec: Dict[str, Any], path: str) -> Any:
    """`.a.b.c` из словаря (отсутствующее → None)."""
    cur: Any = rec
    for part in str(path).split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def eval_rules(rec: Dict[str, Any], rules: List[Dict[str, Any]],
               op: str = "and") -> bool:
    """Правило условия (Condition-узел / алерт).

    rules: [{"field": "severity_lc", "operator": "in", "value": ["error"]}]
    Операторы: eq ne gt gte lt lte contains in regex exists missing
    """
    if not rules:
        return True
    results = []
    for rule in rules:
        field = rule.get("field", "")
        oper = str(rule.get("operator", "eq")).lower()
        want = rule.get("value")
        val = get_field(rec, field)
        try:
            if oper == "exists":
                ok = val is not None
            elif oper == "missing":
                ok = val is None
            elif oper == "eq":
                ok = str(val) == str(want) if not isinstance(want, (int, float)) \
                    or isinstance(val, bool) else val == want
            elif oper == "ne":
                ok = str(val) != str(want)
            elif oper in ("gt", "gte", "lt", "lte"):
                fval, fwant = float(val), float(want)
                ok = {"gt": fval > fwant, "gte": fval >= fwant,
                      "lt": fval < fwant, "lte": fval <= fwant}[oper]
            elif oper == "contains":
                ok = want in str(val or "")
            elif oper == "not_contains":
                ok = want not in str(val or "")
            elif oper == "in":
                ok = str(val) in [str(x) for x in (want or [])]
            elif oper == "regex":
                ok = bool(re.search(str(want), str(val or "")))
            else:
                ok = False
        except (TypeError, ValueError):
            ok = False
        results.append(ok)
    return all(results) if str(op).lower() != "or" else any(results)


# ════════════════════════════════════════════════════════════════════════
# VRL-диалект: построчный интерпретатор
# ════════════════════════════════════════════════════════════════════════

_STR_RE = re.compile(r'^"((?:[^"\\]|\\.)*)"$|^\'((?:[^\'\\]|\\.)*)\'$')
_NUM_RE = re.compile(r"^-?\d+(\.\d+)?$")


def _parse_args(src: str) -> List[str]:
    """Аргументы вызова через запятую с учётом скобок/кавычек."""
    args, depth, cur, quote = [], 0, "", ""
    for ch in src:
        if quote:
            cur += ch
            if ch == quote and (len(cur) < 2 or cur[-2] != "\\"):
                quote = ""
            continue
        if ch in "\"'":
            quote = ch
            cur += ch
        elif ch == "(":
            depth += 1
            cur += ch
        elif ch == ")":
            depth -= 1
            cur += ch
        elif ch == "," and depth == 0:
            args.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        args.append(cur.strip())
    return args


def _eval_expr(expr: str, rec: Dict[str, Any]) -> Any:
    expr = expr.strip()
    if not expr:
        return None
    # сырые строки r"..." — regex без экранирования (как в VRL)
    if expr[0] in "rR" and len(expr) > 1 and expr[1] in "\"'":
        body = expr[2:]
        if body.endswith(expr[1]):
            body = body[:-1]
        return body
    m = _STR_RE.match(expr)
    if m:
        return (m.group(1) if m.group(1) is not None else m.group(2)) \
            .replace('\\"', '"').replace("\\'", "'")
    if _NUM_RE.match(expr):
        return float(expr) if "." in expr else int(expr)
    if expr in ("true", "True"):
        return True
    if expr in ("false", "False"):
        return False
    if expr == "null" or expr == "None":
        return None
    if expr.startswith("."):
        return get_field(rec, expr[1:])
    fm = re.match(r"^([a-z_][a-z0-9_]*)\((.*)\)$", expr, re.S)
    if fm:
        fname, fargs = fm.group(1), _parse_args(fm.group(2))
        return _call_func(fname, fargs, rec)
    raise ValueError(f"VRL-диалект: не разбираю выражение {expr!r}")


def _call_func(fname: str, raw_args: List[str],
               rec: Dict[str, Any]) -> Any:
    vals = [_eval_expr(a, rec) for a in raw_args]
    if fname == "string":
        return "" if vals[0] is None else str(vals[0])
    if fname == "int":
        try:
            return int(float(str(vals[0]).replace(",", ".")))
        except (TypeError, ValueError):
            return 0
    if fname == "float":
        try:
            return float(str(vals[0]).replace(",", "."))
        except (TypeError, ValueError):
            return 0.0
    if fname == "bool":
        return bool(vals[0])
    if fname == "downcase":
        return str(vals[0] or "").lower()
    if fname == "upcase":
        return str(vals[0] or "").upper()
    if fname == "trim":
        return str(vals[0] or "").strip()
    if fname == "round":
        return round(float(vals[0] or 0), int(vals[1]) if len(vals) > 1 else 2)
    if fname == "len":
        return len(vals[0] or "")
    if fname == "coalesce":
        for v in vals:
            if v is not None and v != "":
                return v
        return None
    if fname == "now":
        return time.time()
    if fname == "extract":
        # аналог regex-извлечения: extract(.text, r"Z=(\d+)") → "12" | null
        m = re.search(str(vals[1]), str(vals[0] or ""))
        if not m:
            return None
        return m.group(1) if m.lastindex else m.group(0)
    if fname == "enrich":
        # enrich("module_map", .module, "family") → поле справочника
        table, key = str(vals[0]), vals[1]
        field = str(vals[2]) if len(vals) > 2 else ""
        row = _enrich_lookup(table, key)
        if row is None:
            return None
        return row.get(field) if field else row
    raise ValueError(f"VRL-диалект: неизвестная функция {fname!r}")


def run_vrl(body: str, rec: Dict[str, Any]) -> Dict[str, Any]:
    """Исполняет тело VRL-функции (диалект) над записью. Строки `#` — коммент."""
    out = dict(rec)
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("del(") and line.endswith(")"):
            path = line[4:-1].strip().lstrip(".")
            parts = path.split(".")
            cur = out
            for p in parts[:-1]:
                cur = cur.get(p) if isinstance(cur, dict) else None
                if cur is None:
                    break
            if isinstance(cur, dict):
                cur.pop(parts[-1], None)
            continue
        if "=" not in line:
            raise ValueError(f"VRL-диалект: ожидал присваивание: {line!r}")
        left, right = line.split("=", 1)
        path = left.strip().lstrip(".")
        if not path:
            raise ValueError(f"VRL-диалект: пустое поле слева: {line!r}")
        value = _eval_expr(right, out)
        parts = path.split(".")
        cur = out
        for p in parts[:-1]:
            cur = cur.setdefault(p, {})
        cur[parts[-1]] = value
    return out


def _enrich_lookup(table: str, key: Any) -> Optional[Dict[str, str]]:
    for row in _ENRICH.get(str(table), []):
        for v in row.values():
            if str(v) == str(key):
                return row
        # совпадение по первому столбцу (обычно module_id/id)
        if row and str(next(iter(row.values()))) == str(key):
            return row
    return None


# ════════════════════════════════════════════════════════════════════════
# Запись в потоки (переиспользует схему server.py)
# ════════════════════════════════════════════════════════════════════════

def insert_row(cur, stream: str, rec: Dict[str, Any]) -> None:
    """Запись события в поток назначения.

    Событие проходит полный цикл приёмника (конвейеры+алерты этого потока) —
    как в настоящем OpenObserve: запись в поток будит его обработчики.
    Защита от зацикливания — маркер `_wf` (id уже пройденных конвейеров).
    """
    rec = on_ingest(cur, stream, rec)
    ensure = _db.get("ensure_stream_table")
    safe = ensure(cur, stream, rec)
    raw_str = json.dumps(rec, ensure_ascii=False)
    cur.execute(f"PRAGMA table_info({safe})")
    cols = [c[1] for c in cur.fetchall()]
    vals = []
    for c in cols:
        if c == "_timestamp":
            vals.append(rec.get("_timestamp"))
        elif c == "_raw_json":
            vals.append(raw_str)
        else:
            v = rec.get(c, None)
            if isinstance(v, (dict, list)):
                v = json.dumps(v, ensure_ascii=False)
            vals.append(v)
    placeholders = ", ".join(["?"] * len(cols))
    cur.execute(f"INSERT INTO {safe} ({', '.join(cols)}) "
                f"VALUES ({placeholders})", vals)
    cur.execute("""
        INSERT INTO _stream_meta (stream_name, stream_type, created_at, records_count)
        VALUES (?, 'logs', ?, 1)
        ON CONFLICT(stream_name) DO UPDATE SET records_count = records_count + 1
    """, (stream, int(time.time())))


# ════════════════════════════════════════════════════════════════════════
# Real-time: конвейеры + алерты на входящем событии
# ════════════════════════════════════════════════════════════════════════

def _load_pipelines(cur) -> List[Dict[str, Any]]:
    cur.execute("SELECT id, name, type, config, enabled FROM _pipelines")
    out = []
    for row in cur.fetchall():
        out.append({"id": row[0], "name": row[1], "type": row[2],
                    "config": json.loads(row[3] or "{}"),
                    "enabled": bool(row[4])})
    return out


def _reload_alerts(cur) -> None:
    if time.time() - _CACHE_TS["alerts"] < 5.0:
        return
    try:
        cur.execute("""SELECT alert_id, stream_name, title, rules_json,
                              webhook_url, cooldown_s, severity, is_active
                       FROM _alerts_config WHERE is_active = 1""")
        _ALERTS[:] = []
        for r in cur.fetchall():
            rules = json.loads(r[3] or "[]")
            if not rules:
                continue  # легаси sql_condition-алерты — не через правила
            _ALERTS.append({"alert_id": r[0], "stream": r[1], "title": r[2],
                            "rules": rules,
                            "webhook_url": r[4], "cooldown": int(r[5] or 30),
                            "severity": r[6] or "WARNING"})
        _CACHE_TS["alerts"] = time.time()
    except Exception:
        pass


def on_ingest(cur, stream: str, rec: Dict[str, Any]) -> Dict[str, Any]:
    """Хук server.py на каждое входящее событие.

    1) realtime-конвейеры: Condition → Function(VRL) → Destination
       (поток — прямой вставкой, remote — в очередь на POST после commit);
    2) алерты: правила на событии → _triggered_alerts + webhook-очередь.
    Возвращает (возможно обогащённую) запись для основного потока.
    """
    _reload_alerts(cur)

    # ── алерты (рефлексы) ──
    for al in _ALERTS:
        if al["stream"] != stream:
            continue
        if not eval_rules(rec, al["rules"], "and"):
            continue
        fired_key = f"{al['alert_id']}"
        last = _STATE["alert_fired"].get(fired_key, 0)
        if time.time() - last < al["cooldown"]:
            continue
        _STATE["alert_fired"][fired_key] = time.time()
        msg = (f"{al['title']} | поток {stream} | "
               f"{json.dumps(rec, ensure_ascii=False)[:400]}")
        cur.execute("""INSERT INTO _triggered_alerts
                       (alert_id, title, severity, message, timestamp)
                       VALUES (?, ?, ?, ?, ?)""",
                    (al["alert_id"], al["title"], al["severity"], msg,
                     int(time.time())))
        if al["webhook_url"]:
            _REMOTES.append((al["webhook_url"],
                             {"alert_id": al["alert_id"],
                              "title": al["title"],
                              "severity": al["severity"],
                              "stream": stream, "record": rec}))

    # ── realtime-конвейеры ──
    try:
        pipelines = [p for p in _load_pipelines(cur)
                     if p["enabled"] and p["type"] == "realtime"
                     and p["config"].get("source", {}).get("stream") == stream]
    except Exception:
        pipelines = []
    for p in pipelines:
        applied = rec.setdefault("_wf", [])
        if p["id"] in applied:
            continue
        candidate = dict(rec)
        candidate["_wf"] = list(applied) + [p["id"]]
        passed = True
        dests: List[Dict[str, Any]] = []
        for node in p["config"].get("nodes", []):
            ntype = node.get("type")
            if ntype == "condition":
                if not eval_rules(candidate, node.get("rules", []),
                                  node.get("op", "and")):
                    passed = False
                    break
            elif ntype == "function":
                body = _FUNCS.get(str(node.get("function", "")))
                if body:
                    try:
                        candidate = run_vrl(body, candidate)
                    except Exception:
                        pass
            elif ntype == "destination":
                dests.append(node)
        if not passed:
            continue
        # конвейер прошёл → основная запись обогащена (как в O2: transform
        # перед маршрутизацией), копии уходят по назначениям
        rec = candidate
        for d in dests:
            if d.get("stream"):
                insert_row(cur, str(d["stream"]), dict(candidate))
            elif d.get("url"):
                _REMOTES.append((str(d["url"]), dict(candidate)))
    return rec


def flush_remotes() -> int:
    """POST-очередь (remote-назначения и вебхуки) — вызывается ПОСЛЕ commit."""
    if not _REMOTES:
        return 0
    jobs, _REMOTES[:] = list(_REMOTES), []
    sent = 0
    for url, payload in jobs:
        try:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(
                url, data=data, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                if resp.status == 200:
                    sent += 1
        except Exception:
            pass
    return sent


# ════════════════════════════════════════════════════════════════════════
# Scheduled-конвейеры: SQL по расписанию → функция → поток
# ════════════════════════════════════════════════════════════════════════

_PERIOD_S = {"seconds": 1, "minutes": 60, "hours": 3600, "days": 86400}


def run_scheduled(p: Dict[str, Any]) -> Dict[str, Any]:
    """Один прогон планового конвейера: SQL → функции → поток-получатель."""
    cfg = p["config"]
    query = cfg.get("query", "")
    if not query:
        return {"ok": False, "error": "нет query"}
    with _db["db_lock"]:
        conn = _db["get_db"]()
        cur = conn.cursor()
        try:
            cur.execute(query)
            cols = [d[0] for d in cur.description or []]
            rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        except Exception as exc:
            conn.close()
            return {"ok": False, "error": str(exc)}
        written = 0
        now_us = int(time.time() * 1_000_000)
        for row in rows:
            rec = dict(row)
            rec.setdefault("_timestamp", now_us)
            for node in cfg.get("nodes", []):
                if node.get("type") == "function":
                    body = _FUNCS.get(str(node.get("function", "")))
                    if body:
                        try:
                            rec = run_vrl(body, rec)
                        except Exception:
                            pass
                elif node.get("type") == "destination" and node.get("stream"):
                    rec2 = dict(rec)
                    rec2["_timestamp"] = now_us
                    insert_row(cur, str(node["stream"]), rec2)
                    written += 1
            if not any(n.get("type") == "destination"
                       for n in cfg.get("nodes", [])):
                insert_row(cur, str(cfg.get("source", {})
                                    .get("stream", "scheduled_facts")), rec)
                written += 1
        conn.commit()
        conn.close()
    flush_remotes()  # алерты от записи назначения → webhook-рефлексы
    _STATE["last_run"][p["id"]] = time.time()
    return {"ok": True, "rows": len(rows), "written": written}


def _scheduler_loop() -> None:
    """Фоновый планировщик: каждые 30 с проверяет срок плановых конвейеров."""
    while not _SCHED_STOP.wait(30):
        try:
            with _db["db_lock"]:
                conn = _db["get_db"]()
                cur = conn.cursor()
                pipelines = [p for p in _load_pipelines(cur)
                             if p["enabled"] and p["type"] == "scheduled"]
                conn.close()
            for p in pipelines:
                sched = p["config"].get("schedule", {})
                period = str(sched.get("period", "hours")).lower()
                every = int(sched.get("frequency", 24)) * _PERIOD_S.get(
                    period, 3600)
                last = _STATE["last_run"].get(p["id"], 0)
                if time.time() - last >= every:
                    run_scheduled(p)
        except Exception:
            pass


# ════════════════════════════════════════════════════════════════════════
# REST API (формат — по документации OpenObserve)
# ════════════════════════════════════════════════════════════════════════

def _init_tables() -> None:
    with _db["db_lock"]:
        conn = _db["get_db"]()
        cur = conn.cursor()
        cur.execute("""CREATE TABLE IF NOT EXISTS _enrichment_tables (
            name TEXT PRIMARY KEY, csv_content TEXT,
            rows_count INTEGER DEFAULT 0, created_at INTEGER)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS _vrl_functions (
            name TEXT PRIMARY KEY, body TEXT, created_at INTEGER)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS _pipelines (
            id TEXT PRIMARY KEY, name TEXT, type TEXT, config TEXT,
            enabled INTEGER DEFAULT 1, created_at INTEGER,
            last_run INTEGER DEFAULT 0, runs_count INTEGER DEFAULT 0)""")
        # расширение _alerts_config (вебхук-рефлекс)
        for col_ddl in ("rules_json TEXT", "webhook_url TEXT",
                        "cooldown_s INTEGER DEFAULT 30"):
            col = col_ddl.split()[0]
            cur.execute("PRAGMA table_info(_alerts_config)")
            if col not in {r[1] for r in cur.fetchall()}:
                cur.execute(f"ALTER TABLE _alerts_config ADD COLUMN {col_ddl}")
        conn.commit()
        # первичные данные: карта опроса, если уже выгружена
        conn.close()
    _reload_caches()


def _reload_caches() -> None:
    with _db["db_lock"]:
        conn = _db["get_db"]()
        cur = conn.cursor()
        _ENRICH.clear()
        cur.execute("SELECT name, csv_content FROM _enrichment_tables")
        for name, content in cur.fetchall():
            try:
                reader = csv.DictReader(io.StringIO(content or ""))
                _ENRICH[name] = [dict(r) for r in reader]
            except Exception:
                _ENRICH[name] = []
        _FUNCS.clear()
        cur.execute("SELECT name, body FROM _vrl_functions")
        for name, body in cur.fetchall():
            _FUNCS[name] = body or ""
        conn.close()
    _CACHE_TS["alerts"] = 0.0


# ── Enrichment Tables ───────────────────────────────────────────────────

@o2wf.route("/api/<org>/enrichment_tables", methods=["GET"])
def list_enrichment(org):
    with _db["db_lock"]:
        conn = _db["get_db"]()
        cur = conn.cursor()
        cur.execute("""SELECT name, rows_count, created_at
                       FROM _enrichment_tables ORDER BY name""")
        rows = [{"name": r[0], "rows": r[1], "created_at": r[2]}
                for r in cur.fetchall()]
        conn.close()
    return jsonify({"list": rows}), 200


@o2wf.route("/api/<org>/enrichment_tables", methods=["POST"])
def create_enrichment(org):
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    content = data.get("csv", "")
    if not name or not content:
        return jsonify({"code": 400, "error": "нужны name и csv"}), 400
    try:
        reader = csv.DictReader(io.StringIO(content))
        parsed = [dict(r) for r in reader]
    except Exception as exc:
        return jsonify({"code": 400, "error": f"CSV: {exc}"}), 400
    with _db["db_lock"]:
        conn = _db["get_db"]()
        cur = conn.cursor()
        cur.execute("""INSERT INTO _enrichment_tables
                       (name, csv_content, rows_count, created_at)
                       VALUES (?, ?, ?, ?)
                       ON CONFLICT(name) DO UPDATE SET
                       csv_content = excluded.csv_content,
                       rows_count = excluded.rows_count""",
                    (name, content, len(parsed), int(time.time())))
        conn.commit()
        conn.close()
    _ENRICH[name] = parsed
    return jsonify({"code": 200, "name": name, "rows": len(parsed)}), 200


@o2wf.route("/api/<org>/enrichment_tables/<name>", methods=["DELETE"])
def delete_enrichment(org, name):
    with _db["db_lock"]:
        conn = _db["get_db"]()
        cur = conn.cursor()
        cur.execute("DELETE FROM _enrichment_tables WHERE name = ?", (name,))
        conn.commit()
        conn.close()
    _ENRICH.pop(name, None)
    return jsonify({"code": 200}), 200


@o2wf.route("/api/<org>/enrichment_tables/<name>/rows", methods=["GET"])
def enrichment_rows(org, name):
    return jsonify({"name": name, "rows": _ENRICH.get(name, [])[:100]}), 200


# ── Functions (VRL-диалект) ─────────────────────────────────────────────

@o2wf.route("/api/<org>/functions", methods=["GET"])
def list_functions(org):
    with _db["db_lock"]:
        conn = _db["get_db"]()
        cur = conn.cursor()
        cur.execute("SELECT name, body FROM _vrl_functions ORDER BY name")
        rows = [{"name": r[0], "body": r[1]} for r in cur.fetchall()]
        conn.close()
    return jsonify({"functions": rows}), 200


@o2wf.route("/api/<org>/functions", methods=["POST"])
def create_function(org):
    data = request.get_json(silent=True) or {}
    name, body = str(data.get("name", "")).strip(), data.get("body", "")
    if not name or not body:
        return jsonify({"code": 400, "error": "нужны name и body"}), 400
    # самопроверка: прогон тестовой записи
    try:
        run_vrl(body, {"probe": True})
    except Exception as exc:
        return jsonify({"code": 400, "error": f"VRL: {exc}"}), 400
    with _db["db_lock"]:
        conn = _db["get_db"]()
        cur = conn.cursor()
        cur.execute("""INSERT INTO _vrl_functions (name, body, created_at)
                       VALUES (?, ?, ?)
                       ON CONFLICT(name) DO UPDATE SET body = excluded.body""",
                    (name, body, int(time.time())))
        conn.commit()
        conn.close()
    _FUNCS[name] = body
    return jsonify({"code": 200, "name": name}), 200


@o2wf.route("/api/<org>/functions/<name>", methods=["DELETE"])
def delete_function(org, name):
    with _db["db_lock"]:
        conn = _db["get_db"]()
        cur = conn.cursor()
        cur.execute("DELETE FROM _vrl_functions WHERE name = ?", (name,))
        conn.commit()
        conn.close()
    _FUNCS.pop(name, None)
    return jsonify({"code": 200}), 200


# ── Pipelines (Рабочие процессы) ────────────────────────────────────────

def _pipeline_row(cur, pid: str) -> Optional[Dict[str, Any]]:
    cur.execute("""SELECT id, name, type, config, enabled, last_run, runs_count
                   FROM _pipelines WHERE id = ?""", (pid,))
    r = cur.fetchone()
    if not r:
        return None
    return {"id": r[0], "name": r[1], "type": r[2],
            "config": json.loads(r[3] or "{}"), "enabled": bool(r[4]),
            "last_run": r[5], "runs_count": r[6]}


@o2wf.route("/api/<org>/pipelines", methods=["GET"])
def list_pipelines(org):
    with _db["db_lock"]:
        conn = _db["get_db"]()
        cur = conn.cursor()
        ids = [r[0] for r in cur.execute(
            "SELECT id FROM _pipelines ORDER BY name").fetchall()]
        pipes = [_pipeline_row(cur, pid) for pid in ids]
        conn.close()
    return jsonify({"pipelines": [p for p in pipes if p]}), 200


@o2wf.route("/api/<org>/pipelines", methods=["POST"])
def create_pipeline(org):
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    ptype = str(data.get("type", "realtime")).lower()
    config = data.get("config") or {}
    if not name or ptype not in ("realtime", "scheduled"):
        return jsonify({"code": 400, "error": "нужны name и type "
                        "(realtime|scheduled)"}), 400
    if ptype == "realtime" and not config.get("source", {}).get("stream"):
        return jsonify({"code": 400,
                        "error": "realtime: config.source.stream"}), 400
    if ptype == "scheduled" and not config.get("query"):
        return jsonify({"code": 400, "error": "scheduled: config.query"}), 400
    pid = re.sub(r"[^a-z0-9_]+", "_", name.lower()).strip("_")
    if not pid:
        # кириллица → уникальный суффикс (иначе конвейеры перетирают друг друга)
        pid = f"pipe_{time.time_ns()}"
    with _db["db_lock"]:
        conn = _db["get_db"]()
        cur = conn.cursor()
        cur.execute("""INSERT INTO _pipelines
                       (id, name, type, config, enabled, created_at)
                       VALUES (?, ?, ?, ?, ?, ?)
                       ON CONFLICT(id) DO UPDATE SET
                       name = excluded.name, type = excluded.type,
                       config = excluded.config,
                       enabled = excluded.enabled""",
                    (pid, name, ptype, json.dumps(config, ensure_ascii=False),
                     1 if data.get("enabled", True) else 0, int(time.time())))
        conn.commit()
        row = _pipeline_row(cur, pid)
        conn.close()
    return jsonify({"code": 200, "pipeline": row}), 200


@o2wf.route("/api/<org>/pipelines/<pid>", methods=["PUT"])
def update_pipeline(org, pid):
    data = request.get_json(silent=True) or {}
    with _db["db_lock"]:
        conn = _db["get_db"]()
        cur = conn.cursor()
        cur.execute("SELECT id FROM _pipelines WHERE id = ?", (pid,))
        if not cur.fetchone():
            conn.close()
            return jsonify({"code": 404, "error": "нет такого конвейера"}), 404
        if "enabled" in data:
            cur.execute("UPDATE _pipelines SET enabled = ? WHERE id = ?",
                        (1 if data["enabled"] else 0, pid))
        if "config" in data:
            cur.execute("UPDATE _pipelines SET config = ? WHERE id = ?",
                        (json.dumps(data["config"], ensure_ascii=False), pid))
        conn.commit()
        row = _pipeline_row(cur, pid)
        conn.close()
    return jsonify({"code": 200, "pipeline": row}), 200


@o2wf.route("/api/<org>/pipelines/<pid>", methods=["DELETE"])
def delete_pipeline(org, pid):
    with _db["db_lock"]:
        conn = _db["get_db"]()
        cur = conn.cursor()
        cur.execute("DELETE FROM _pipelines WHERE id = ?", (pid,))
        conn.commit()
        conn.close()
    return jsonify({"code": 200}), 200


@o2wf.route("/api/<org>/pipelines/<pid>/run", methods=["POST"])
def run_pipeline_now(org, pid):
    """Немедленный прогон планового конвейера (для проверки и демонстрации)."""
    with _db["db_lock"]:
        conn = _db["get_db"]()
        cur = conn.cursor()
        p = _pipeline_row(cur, pid)
        conn.close()
    if not p:
        return jsonify({"code": 404, "error": "нет такого конвейера"}), 404
    if p["type"] != "scheduled":
        return jsonify({"code": 400,
                        "error": "run доступен для scheduled"}), 400
    result = run_scheduled(p)
    with _db["db_lock"]:
        conn = _db["get_db"]()
        cur = conn.cursor()
        cur.execute("""UPDATE _pipelines SET last_run = ?, runs_count =
                       runs_count + 1 WHERE id = ?""",
                    (int(time.time()), pid))
        conn.commit()
        conn.close()
    return jsonify({"code": 200, "result": result}), 200


# ── Alerts (правила + webhook-рефлексы) ─────────────────────────────────

@o2wf.route("/api/<org>/alerts", methods=["POST"])
def create_alert(org):
    """POST-правило алерта: rules (Condition) + webhook_url (рефлекс)."""
    data = request.get_json(silent=True) or {}
    aid = str(data.get("alert_id") or data.get("id") or "").strip() or \
        f"ALERT-{int(time.time())}"
    stream = str(data.get("stream", "")).strip()
    title = str(data.get("title", aid)).strip()
    rules = data.get("rules") or []
    if not stream or not rules:
        return jsonify({"code": 400, "error": "нужны stream и rules"}), 400
    with _db["db_lock"]:
        conn = _db["get_db"]()
        cur = conn.cursor()
        cur.execute("""INSERT INTO _alerts_config
                       (alert_id, stream_name, title, sql_condition,
                        severity, action, is_active, rules_json,
                        webhook_url, cooldown_s)
                       VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
                       ON CONFLICT(alert_id) DO UPDATE SET
                       stream_name = excluded.stream_name,
                       title = excluded.title,
                       severity = excluded.severity,
                       rules_json = excluded.rules_json,
                       webhook_url = excluded.webhook_url,
                       cooldown_s = excluded.cooldown_s,
                       is_active = 1""",
                    (aid, stream, title,
                     json.dumps(rules, ensure_ascii=False),
                     str(data.get("severity", "WARNING")).upper(),
                     str(data.get("action", "WEBHOOK")),
                     json.dumps(rules, ensure_ascii=False),
                     data.get("webhook_url"),
                     int(data.get("cooldown_s", 30))))
        conn.commit()
        conn.close()
    _CACHE_TS["alerts"] = 0.0
    return jsonify({"code": 200, "alert_id": aid}), 200


@o2wf.route("/api/<org>/alerts/<aid>", methods=["DELETE"])
def delete_alert(org, aid):
    with _db["db_lock"]:
        conn = _db["get_db"]()
        cur = conn.cursor()
        cur.execute("DELETE FROM _alerts_config WHERE alert_id = ?", (aid,))
        conn.commit()
        conn.close()
    _CACHE_TS["alerts"] = 0.0
    return jsonify({"code": 200}), 200


# ════════════════════════════════════════════════════════════════════════
# Регистрация в server.py
# ════════════════════════════════════════════════════════════════════════

def register(app, get_db, db_lock, ensure_stream_table,
             apply_vrl=None) -> None:
    _db.update({"get_db": get_db, "db_lock": db_lock,
                "ensure_stream_table": ensure_stream_table,
                "apply_vrl": apply_vrl})
    _init_tables()
    app.register_blueprint(o2wf)
    t = threading.Thread(target=_scheduler_loop, name="o2-scheduler",
                         daemon=True)
    t.start()
