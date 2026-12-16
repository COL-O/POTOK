#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Рефлекс-приёмник OpenObserve (webhook-назначение алертов).

Алерт O2 (см. workflows.create_alert) шлёт POST сюда → приёмник вызывает
нужный модуль проекта и оставляет след в потоке organism_events.

    POST http://127.0.0.1:8099/reflex/<module>/<func>
    body: JSON-kwargs для функции (или {"payload": {...}})

Модуль ищется в matryoshka4.organism.<module>, затем matryoshka4.observe.<module>.
Это и есть «рефлексы» проекта без удалённых из OpenObserve Actions:
направление данных → мышечная реакция organа.

Запуск:  python3 -m matryoshka4.observe.reflex   (порт REFLEX_PORT, 8099)
"""

from __future__ import annotations

import importlib
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from flask import Flask, jsonify, request  # noqa: E402

app = Flask(__name__)
_LOG: list = []


def _record_event(module: str, kind: str, payload: dict) -> None:
    """След рефлекса в O2 (не роняет приёмник при недоступности)."""
    try:
        from matryoshka4.organism.symbiosis import record_event
        record_event(module, kind, payload)
    except Exception:
        pass


def resolve(module: str, func: str):
    last_err = None
    for pkg in ("matryoshka4.organism", "matryoshka4.observe"):
        try:
            mod = importlib.import_module(f"{pkg}.{module}")
            fn = getattr(mod, func)
            if callable(fn):
                return fn
        except Exception as exc:  # noqa: BLE001
            last_err = exc
    raise AttributeError(f"нет {module}.{func}: {last_err}")


@app.route("/healthz")
def healthz():
    return jsonify({"service": "o2-reflex", "status": "ok",
                    "calls": len(_LOG)}), 200


# Карта целей по кодам алертов O2: alert_id → (module, func).
# Рефлекс: событие в потоке → алерт → webhook → функция модуля.
TARGETS = {
    "ALERT-SLEEP-DUE": ("sleep_consolidator", "sleep_run"),
    "ALERT-PULSE-CHECK": ("symbiosis", "get_unified_pulse"),
}


@app.route("/reflex/dispatch", methods=["POST"])
def dispatch():
    """Маршрутизатор webhook O2: тело события → цель по имени алерта.

    Настоящий OpenObserve присылает в теле `alert_name` (проверено на живом
    O2 v1.1.2 webhook-сниффером), а `alert_id` — только в совместимом клоне.
    Берём оба поля: сначала `alert_name`, затем `alert_id`.
    """
    body = request.get_json(silent=True) or {}
    alert = str(body.get("alert_name") or body.get("alert_id") or "unknown")
    target = TARGETS.get(alert)
    if not target:
        # замыкаем петлю: событие-рефлекс возвращается в O2
        _record_event("reflex", "webhook",
                      {"alert": alert, "title": body.get("title")})
        _LOG.append({"ts": time.time(), "target": f"dispatch:{alert}",
                     "ok": True, "err": None, "ms": 0.0})
        _LOG[:] = _LOG[-200:]
        return jsonify({"code": 200, "route": "log_only"}), 200
    return reflex(target[0], target[1])


@app.route("/reflex/<module>/<func>", methods=["POST"])
def reflex(module, func):
    body = request.get_json(silent=True) or {}
    kwargs = body.get("kwargs") if isinstance(body.get("kwargs"), dict) \
        else body
    started = time.time()
    try:
        fn = resolve(module, func)
        try:
            result = fn(**kwargs)
        except TypeError:
            try:
                result = fn(kwargs)
            except TypeError:
                result = fn()
        ok, err = True, None
    except Exception as exc:  # noqa: BLE001
        result, ok, err = None, False, str(exc)
    entry = {"ts": time.time(), "target": f"{module}.{func}",
             "ok": ok, "err": err,
             "ms": round((time.time() - started) * 1000, 1)}
    _LOG.append(entry)
    _LOG[:] = _LOG[-200:]
    _record_event("reflex", f"{module}.{func}",
                  {"ok": ok, "err": err, "ms": entry["ms"],
                   "alert": body.get("alert_id")})
    return jsonify({"code": 200 if ok else 500, **entry}), (200 if ok else 500)


if __name__ == "__main__":
    import os
    port = int(os.environ.get("REFLEX_PORT", 8099))
    print(f"=== РЕФЛЕКС-ПРИЁМНИК O2 (порт {port}) ===")
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
