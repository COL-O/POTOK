#!/usr/bin/env python3
"""
settings_department.py — Отдел настроек организма (Матрёшка-4).

Одно место, где живут настройки дома:
  * `data/settings.json` — то, что переживает перезапуск (в .gitignore);
  * белый список ключей — писать можно только известные ключи, и только RW;
  * значения «только чтение» (порты, канон, пути) берутся из окружения и кода
    при каждом запросе, а не из файла — их нельзя «залипнуть» неверным значением.

API (Blueprint `settings_bp`, регистрируется в neural_mesh.py):
  GET  /api/organism/settings          — схема + текущие значения + census
  POST /api/organism/settings          — частичное обновление (белый список)
  GET  /api/organism/settings/schema   — только схема (для UI)

Правила (по ТЗ Сферы «ОТДЕЛ-НАСТРОЕК-ИНВЕНТАРИЗАЦИЯ-И-ПЛАН»):
  1. Неизвестные ключи — отклоняются с пояснением.
  2. Ключи RO — отклоняются: порты и пути меняются только через env.sh и перезапуск.
  3. Канон паритета 12 × 400 000 защищён: размер семейства — RO.
  4. Изменения RW применяются без перезапуска (пульс читает значение каждый такт).
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from flask import Blueprint, jsonify, request

settings_bp = Blueprint("settings", __name__)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
STORE = DATA_DIR / "settings.json"
_LOCK = threading.RLock()


# --------------------------------------------------------------------- схема
# type: int | float | str | bool
# access: "rw" — можно менять, "ro" — только показ
# source: "store" (значение в settings.json) | "env:NAME" | "const:VALUE"
SCHEMA: list[dict] = [
    # ---------------- Общие
    {"key": "general.viz_profile", "group": "general", "label": "Профиль визуализации",
     "type": "str", "access": "rw", "source": "store", "default": "auto",
     "options": ["auto", "simple", "normal"],
     "help": "auto — по числу ядер; simple — лёгкий режим; normal — полный.",
     "unit": ""},
    {"key": "general.test_threshold_profile", "group": "general",
     "label": "Профиль порогов тестов", "type": "str", "access": "rw",
     "source": "store", "default": "formula", "options": ["formula", "low_end"],
     "help": "formula — канон 50+15×(4−nproc); low_end — ручной override.",
     "unit": ""},
    {"key": "general.language", "group": "general", "label": "Язык интерфейса",
     "type": "str", "access": "ro", "source": "const:ru", "unit": "",
     "help": "Только русский — канон дома."},
    {"key": "general.theme", "group": "general", "label": "Тема",
     "type": "str", "access": "ro", "source": "const:light", "unit": "",
     "help": "Только светлая (канон OpenObserve)."},

    # ---------------- Нейросети Организма
    {"key": "nanonet.pulse_interval_sec", "group": "nanonet",
     "label": "Такт пульса", "type": "float", "access": "rw", "source": "store",
     "default": 3.0, "min": 0.5, "max": 60.0, "unit": "с",
     "help": "Интервал сердцебиения организма. 3.0 с = 20 bpm. Применяется без перезапуска."},
    {"key": "nanonet.hdc_dim", "group": "nanonet", "label": "Размер образа HDC",
     "type": "int", "access": "ro", "source": "const:10000", "unit": "элементов",
     "help": "Один образ для всех сетей проекта. Смена требует пересчёта словаря."},
    {"key": "nanonet.hdc_seed", "group": "nanonet", "label": "Зерно HDC",
     "type": "int", "access": "ro", "source": "const:42", "unit": "",
     "help": "Кодовая книга образов должна совпадать у всех сетей."},
    {"key": "canon.family_size", "group": "nanonet", "label": "Размер семейства (канон)",
     "type": "int", "access": "ro", "source": "const:400000", "unit": "нейронов",
     "help": "КАНОН: 12 семейств × 400 000 = 4 800 000. Индивидуально не меняется."},

    # ---------------- Голос (озвучка и слух)
    {"key": "voice.speaker", "group": "voice", "label": "Голос озвучки",
     "type": "str", "access": "rw", "source": "store", "default": "baya",
     "options": ["baya", "aidar", "kseniya", "xenia", "eugene", "random"],
     "help": "Диктор Silero. Baya — диспетчер цеха, Aidar — наставник-бас.",
     "unit": ""},
    {"key": "voice.emotion", "group": "voice", "label": "Эмоция",
     "type": "str", "access": "rw", "source": "store", "default": "neutral",
     "options": ["neutral", "cheerful", "serious", "calm"],
     "help": "Окраска речи Silero v5.6.", "unit": ""},
    {"key": "voice.muted", "group": "voice", "label": "Озвучка выключена",
     "type": "bool", "access": "rw", "source": "store", "default": False,
     "help": "Тишина в интерфейсе, пока не включат обратно.", "unit": ""},
    {"key": "voice.tts_url", "group": "voice", "label": "Сервер озвучки",
     "type": "str", "access": "ro", "source": "env:M4_VOICE_TTS_URL",
     "fallback": "http://127.0.0.1:8700", "unit": "",
     "help": "Единый голосовой узел корпорации (Silero)."},
    {"key": "voice.stt_url", "group": "voice", "label": "Сервер слуха",
     "type": "str", "access": "ro", "source": "env:M4_VOICE_STT_URL",
     "fallback": "http://127.0.0.1:8702", "unit": "",
     "help": "Vosk small-ru: распознавание русской речи."},

    # ---------------- Система (порты — только показ)
    {"key": "system.port.hub", "group": "system", "label": "Хаб",
     "type": "int", "access": "ro", "source": "env:M4_PORT_HUB", "unit": "порт",
     "help": "Светлый Хаб и живые экраны."},
    {"key": "system.port.organism", "group": "system", "label": "Организм",
     "type": "int", "access": "ro", "source": "env:M4_PORT_ORGANISM", "unit": "порт",
     "help": "Flask-ядро: пульс, HDC, пространство 4D."},
    {"key": "system.port.core_bus", "group": "system", "label": "Go Core",
     "type": "int", "access": "ro", "source": "env:M4_PORT_CORE_BUS", "unit": "порт",
     "help": "Шина событий и решатель."},
    {"key": "system.port.observe", "group": "system", "label": "OpenObserve",
     "type": "int", "access": "ro", "source": "env:M4_PORT_OBSERVE", "unit": "порт",
     "help": "Наблюдаемость (Rust v0.14.5)."},
    {"key": "system.port.iota", "group": "system", "label": "IOTA",
     "type": "int", "access": "ro", "source": "env:M4_PORT_IOTA", "unit": "порт",
     "help": "Узел IOTA."},
    {"key": "system.port.tb", "group": "system", "label": "tb-core",
     "type": "int", "access": "ro", "source": "env:M4_PORT_TB", "unit": "порт",
     "help": "Технологическая база."},
    {"key": "system.port.odk", "group": "system", "label": "ODK",
     "type": "int", "access": "ro", "source": "env:M4_PORT_ODK", "unit": "порт",
     "help": "Производственный контур ODK."},
    {"key": "system.port.cola_rest", "group": "system", "label": "COL-A REST",
     "type": "int", "access": "ro", "source": "env:M4_PORT_COLA_REST", "unit": "порт",
     "help": "Нотариус COL-A."},
    {"key": "system.port.tts", "group": "system", "label": "Голос (TTS)",
     "type": "int", "access": "ro", "source": "env:M4_PORT_TTS", "unit": "порт",
     "help": "Синтез речи Silero."},
    {"key": "system.port.stt", "group": "system", "label": "Слух (STT)",
     "type": "int", "access": "ro", "source": "env:M4_PORT_STT", "unit": "порт",
     "help": "Распознавание речи Vosk."},

    # ---------------- Наблюдаемость
    {"key": "observe.victoria_url", "group": "observe", "label": "VictoriaMetrics",
     "type": "str", "access": "ro", "source": "env:M4_HOST_VICTORIA",
     "fallback": "http://127.0.0.1:8428", "unit": "",
     "help": "Адрес хранилища метрик."},
    {"key": "observe.health_url", "group": "observe", "label": "health.sh",
     "type": "str", "access": "ro", "source": "const:runtime/health.sh", "unit": "",
     "help": "58 проверок дома; запуск — вручную из терминала."},

    # ---------------- Ресурсы и остановка (записка дома)
    {"key": "resources.sleep_profile", "group": "resources", "label": "Профиль остановки",
     "type": "str", "access": "rw", "source": "store", "default": "light",
     "options": ["light", "deep"], "unit": "",
     "help": "light — гасим тяжёлое (ERP, OLAP, наблюдаемость), дом живёт; "
             "deep — только хаб + организм + шина. Будит wake.sh."},
    {"key": "resources.idle_stop.enabled", "group": "resources",
     "label": "Останавливать по простою", "type": "bool", "access": "rw",
     "source": "store", "default": True, "unit": "",
     "help": "Если дом долго без запросов — уходит в сон, чтобы освободить "
             "процессор и память ноутбука."},
    {"key": "resources.idle_stop.after_min", "group": "resources",
     "label": "Простой до остановки", "type": "int", "access": "rw",
     "source": "store", "default": 30, "min": 5, "max": 720, "unit": "мин",
     "help": "Сколько минут без обращений ждать, прежде чем уснуть."},
    {"key": "resources.watchdog_interval_min", "group": "resources",
     "label": "Обход сторожа", "type": "int", "access": "ro",
     "source": "const:2", "unit": "мин",
     "help": "Как часто watchdog проверяет порты и поднимает упавшие службы."},
    {"key": "resources.lifecycle_note", "group": "resources",
     "label": "Записка: как остановить проект", "type": "str", "access": "ro",
     "source": "const:runtime/sleep.sh light|deep [причина] — сон и освобождение "
             "оборудования; runtime/wake.sh — пробуждение; runtime/health.sh — "
             "проверка 58 узлов; сторож — matryoshka4-watchdog.timer (2 мин), "
             "веха роста — matryoshka4-growth.timer (03:40 UTC). Данные не удаляются.",
     "unit": "",
     "help": "Памятка в самих настройках: остановка — это сон, а не смерть дома."},
]

GROUPS = [
    {"key": "general", "label": "Общие", "description": "Профиль визуализации, язык, тема."},
    {"key": "nanonet", "label": "Нейросети Организма",
     "description": "Пульс, образный слой HDC, канон паритета семейств."},
    {"key": "voice", "label": "Голос",
     "description": "Озвучка Silero и слух Vosk: диктор, эмоция, тишина."},
    {"key": "system", "label": "Система",
     "description": "Порты служб — только просмотр: меняются через env.sh и перезапуск."},
    {"key": "observe", "label": "Наблюдаемость",
     "description": "Метрики и проверки здоровья дома."},
    {"key": "resources", "label": "Ресурсы и остановка",
     "description": "Сон дома для освобождения оборудования, обход сторожа и веха роста. "
                    "Записка с командами — в ключе resources.lifecycle_note."},
]

_BY_KEY = {item["key"]: item for item in SCHEMA}


# ------------------------------------------------------------------ хранилище
def _defaults() -> dict:
    return {k: v["default"] for k, v in _BY_KEY.items() if v["source"] == "store"}


def _read_store() -> dict:
    """Прочитать settings.json; неизвестные и RO-ключи отбросить."""
    vals = _defaults()
    if not STORE.is_file():
        return vals
    try:
        raw = json.loads(STORE.read_text(encoding="utf-8"))
    except Exception:
        return vals
    for k, v in (raw or {}).items():
        item = _BY_KEY.get(k)
        if not item or item["source"] != "store":
            continue
        try:
            vals[k] = _coerce(item, v)
        except ValueError:
            continue
    return vals


def _write_store(vals: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STORE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(vals, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STORE)


def _coerce(item: dict, value):
    """Привести значение к типу схемы и проверить диапазон/опции."""
    t = item["type"]
    if t == "int":
        if isinstance(value, bool):
            raise ValueError("ожидается целое")
        try:
            value = int(value)
        except (TypeError, ValueError):
            raise ValueError("ожидается целое")
    elif t == "float":
        try:
            value = float(value)
        except (TypeError, ValueError):
            raise ValueError("ожидается число")
    elif t == "bool":
        if isinstance(value, str):
            value = value.strip().lower() in ("1", "true", "да", "yes", "on")
        else:
            value = bool(value)
    elif t == "str":
        value = str(value).strip()
    if item.get("options") and value not in item["options"]:
        raise ValueError(f"допустимо: {', '.join(item['options'])}")
    if "min" in item and value < item["min"]:
        raise ValueError(f"не меньше {item['min']}")
    if "max" in item and value > item["max"]:
        raise ValueError(f"не больше {item['max']}")
    return value


def _runtime_value(item: dict):
    """Значение RO-ключа: из окружения, иначе запасное (fallback) или константа."""
    src = item["source"]
    if src.startswith("env:"):
        name = src[4:]
        raw = os.environ.get(name)
        if raw is None:
            raw = item.get("fallback")
            if raw is None:
                return None
        try:
            return int(raw)
        except ValueError:
            return raw
    if src.startswith("const:"):
        raw = src[6:]
        try:
            return int(raw)
        except ValueError:
            try:
                return float(raw)
            except ValueError:
                return raw
    return None


def get_setting(key: str, default=None):
    """Для других модулей организма: текущее значение RW-настройки."""
    item = _BY_KEY.get(key)
    if not item:
        return default
    if item["source"] != "store":
        v = _runtime_value(item)
        return default if v is None else v
    with _LOCK:
        return _read_store().get(key, item.get("default", default))


def _describe() -> list[dict]:
    """Схема для UI: без служебных полей, с подсказками."""
    out = []
    for item in SCHEMA:
        row = {k: item[k] for k in
               ("key", "group", "label", "type", "access", "unit", "help") if k in item}
        for k in ("min", "max", "options"):
            if k in item:
                row[k] = item[k]
        out.append(row)
    return out


def _all_values() -> dict:
    store_vals = _read_store()
    out = {}
    for item in SCHEMA:
        k = item["key"]
        out[k] = store_vals.get(k) if item["source"] == "store" else _runtime_value(item)
    return out


def _census(values: dict) -> dict:
    rw = sum(1 for i in SCHEMA if i["access"] == "rw")
    ro = sum(1 for i in SCHEMA if i["access"] == "ro")
    filled = sum(1 for i in SCHEMA if i["source"] == "store" and values.get(i["key"]) is not None)
    return {
        "keys_total": len(SCHEMA),
        "rw": rw,
        "ro": ro,
        "store_keys": sum(1 for i in SCHEMA if i["source"] == "store"),
        "store_filled": filled,
        "store_file": str(STORE),
        "store_exists": STORE.is_file(),
    }


# ----------------------------------------------------------------------- API
@settings_bp.route("/api/organism/settings", methods=["GET"])
def settings_get():
    with _LOCK:
        values = _all_values()
        return jsonify({
            "ok": True,
            "groups": GROUPS,
            "schema": _describe(),
            "values": values,
            "census": _census(values),
            "rule": "Запись — только белый список; RO-ключи меняются через env.sh и перезапуск.",
        })


@settings_bp.route("/api/organism/settings/schema", methods=["GET"])
def settings_schema():
    return jsonify({"ok": True, "groups": GROUPS, "schema": _describe()})


@settings_bp.route("/api/organism/settings", methods=["POST"])
def settings_post():
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not body:
        return jsonify({"ok": False, "error": "нужен объект {ключ: значение}"}), 400
    # допускаем обёртку {"values": {...}}
    if isinstance(body.get("values"), dict):
        body = body["values"]

    applied, rejected = {}, {}
    with _LOCK:
        current = _read_store()
        for key, value in body.items():
            item = _BY_KEY.get(key)
            if not item:
                rejected[key] = "неизвестный ключ (белый список)"
                continue
            if item["access"] != "rw" or item["source"] != "store":
                rejected[key] = "только просмотр: меняется через env.sh и перезапуск"
                continue
            try:
                current[key] = _coerce(item, value)
                applied[key] = current[key]
            except ValueError as e:
                rejected[key] = str(e)
        if applied:
            _write_store(current)

    # «на лету»: пульс сразу подхватывает новый интервал
    if "nanonet.pulse_interval_sec" in applied:
        try:
            from organism.autonomous_lifelong_pulse import autonomous_pulse
            autonomous_pulse.pulse_interval_sec = float(applied["nanonet.pulse_interval_sec"])
        except Exception:
            try:
                from matryoshka4.organism.autonomous_lifelong_pulse import autonomous_pulse
                autonomous_pulse.pulse_interval_sec = float(applied["nanonet.pulse_interval_sec"])
            except Exception:
                pass

    values = _all_values()
    code = 200 if applied or not rejected else 400
    return jsonify({
        "ok": bool(applied),
        "applied": applied,
        "rejected": rejected,
        "groups": GROUPS,
        "schema": _describe(),
        "values": values,
        "census": _census(values),
        "rule": "Запись — только белый список; RO-ключи меняются через env.sh и перезапуск.",
    }), code
