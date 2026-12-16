#!/usr/bin/env python3
"""
colab_hq.py — Штаб Colab «Командир и команда»: управление из окна Матрёшки-4 (:8200).

Смысл (слово основателя, 16.12.2026): на Colab развёрнута команда помощников —
Командир (DeepSeek-R1-7B) + STAFF_6 (6 текстовых моделей) + 28 микромоделей;
его личность и основные базы сохраняются на Google Диске (локальный диск D =
~/GoogleDrive/AMBER_SOCIETY_CAPSULE). Пользователь должен уметь запускать
команду и руководить сборкой с хаба :8200, а при отсутствии Русла — вызвать
эту же команду для поддержки и восстановления проекта/системы, опираясь
на свою базу Cozo (data/cozo/colab_hq.db и living.db).

Контракт очереди согласован со Сферой (#29, 13.12.2026, 7677792731):
  1. JSON ≤ 64 КБ через Диск D (свободное место на Диске ограничено);
  2. очередь на Диске, не в памяти: Colab уснул → задача ждёт (честный отказ);
  3. своя нейросеть первая (локально), Colab — когда тяжело/нужна сеть/T4;
  4. подпись узлом «ЛОКАЛЬНО (...)» / «COLAB (...)», отказ по deadline_s;
  5. 20–30 с синхронно, дальше — в очередь.

Файлы:
  * запрос:  AMBER_SOCIETY_CAPSULE/bridge/inbox_to_colab/m4_<id>.json
             {id, kind, payload, limits:{deadline_s, max_bytes}, origin, created,
              question, target, priority, node}
  * ответ:   AMBER_SOCIETY_CAPSULE/bridge/outbox_to_laptop/reply_m4_<id>.json
             {id, verdict, metrics, artifacts, node, timestamp}
  * история: CozoDB data/cozo/colab_hq.db (отношения colab_hq_task, colab_hq_event)

REST (проксируется хабом :8200 как /proxy/8003/api/colab_hq/...):
  GET  /api/colab_hq/status        — связь, очередь, команда, память Cozo
  GET  /api/colab_hq/manual        — текст наставления Командиру
  POST /api/colab_hq/teach         — сохранить наставление на Диск D и отправить Командиру
  POST /api/colab_hq/send          — поставить задание в очередь
  POST /api/colab_hq/sync          — подтянуть ответы из outbox в Cozo
  GET  /api/colab_hq/tasks         — история задач/ответов
  GET  /api/colab_hq/targets       — цели помощи проекту Матрёшка-4 (из Cozo/каталога)
  POST /api/colab_hq/recover       — аварийная диагностика + задание recover + протокол
  POST /api/colab_hq/restart_unit  — отложенный перезапуск службы из белого списка
"""

from __future__ import annotations

import hashlib
import json
import os
import shlex
import socket
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from flask import Blueprint, jsonify, request

try:  # пакетный (тесты / установка из /opt) или плоский импорт
    from pycozo.client import Client as _CozoClient
except Exception:  # pragma: no cover — без pycozo модуль честно скажет об ошибке
    _CozoClient = None  # type: ignore

# ── координаты установки ────────────────────────────────────────────────
BASE = Path(__file__).resolve().parent.parent          # корень matryoshka4 (opt или клон)
DEFAULT_CAPSULE = Path.home() / "GoogleDrive" / "AMBER_SOCIETY_CAPSULE"  # диск D
DEFAULT_DB = BASE / "data" / "cozo" / "colab_hq.db"
LIVING_DB = BASE / "data" / "cozo" / "living.db"
CATALOG_JSON = BASE / "core" / "hub" / "module_catalog.json"
PROJECT_MAP_JSON = BASE / "core" / "drakon4d" / "schemes" / "potok_project_map.drakon4d.json"

NODE_LOCAL = "ЛОКАЛЬНО (Matryoshka-4 :8200 / организм :8003)"
MAX_JSON_BYTES = 64 * 1024  # контракт: JSON ≤ 64 КБ через диск

# Имя наставления на Диске D (docs_and_flight_plans/ — штабные документы).
MANUAL_FILENAME = "НАСТАВЛЕНИЕ-КОМАНДИРУ-УПРАВЛЕНИЕ-КОМАНДОЙ-И-ПОМОЩЬ-МАТРЕШКЕ-4.md"

# Прямые правки от команды: готовые патчи/файлы кладутся на Диск D,
# локальный хаб показывает их и применяет ТОЛЬКО по явному подтверждению.
PATCHES_DIRNAME = "patches_from_colab"
# Куда разрешено писать файловым патчам (относительно корня matryoshka4/).
ALLOWED_PATCH_PREFIXES = ("organism/", "core/hub/", "docs/", "tests/", "scripts/")
PATCH_BACKUP_DIRNAME = "colab_patch_backups"

# ── команда Штаба Colab (источник: pol_o.ipynb, ячейки 9/12/14/17/21/24) ──
COMMANDER: Dict[str, Any] = {
    "name": "Командир Янтарной Сферы",
    "model": "DeepSeek-R1-Distill-Qwen-7B",
    "role": "Главный архитектор и координатор 28 микромоделей в оболочке OpenObserve",
    "place": "Облачный Штаб (Colab)",
    "deputy": "Qwen2.5-7B-Instruct (Заместитель)",
    "micro_models": 28,
    "rooms": ["room_resident", "room_tables", "room_streams",
              "room_vision", "room_bio", "room_voice"],
    "memory_on_disk_d": [
        "persona_and_memory/1_core_persona.json",
        "persona_and_memory/commander_identity.json",
        "persona_and_memory/2_user_profile.json",
        "persona_and_memory/3_procedural_rules.jsonl",
        "persona_and_memory/4_episodic_memory.jsonl",
        "surreal_knowledge.db",
        "amber_rooms_knowledge.duckdb",
        "o2_snapshot_latest.tar.gz",
        "models/ready_roster.json",
    ],
}

# STAFF_6 из pol_o.ipynb (ячейка 12): ключ → роль/модель/комната.
STAFF_6: List[Dict[str, str]] = [
    {"key": "lfm2", "model": "Liquid-LFM2-350M", "room": "room_resident",
     "role": "Оперативный диспетчер и председатель малых советов"},
    {"key": "qwen05", "model": "Qwen2.5-0.5B-Instruct", "room": "room_resident",
     "role": "Трёхъязычный переводчик (RU/EN/ZH) и логик"},
    {"key": "gemma270", "model": "Gemma-3-270M-IT", "room": "room_resident",
     "role": "Аналитик длинных отчётов и логов"},
    {"key": "smollm", "model": "SmolLM2-360M-Instruct", "room": "room_resident",
     "role": "Критик гипотез и контролёр форматов"},
    {"key": "nuextract", "model": "NuExtract-tiny-0.5B", "room": "room_tables",
     "role": "Делопроизводитель строгого JSON"},
    {"key": "coder", "model": "Qwen2.5-Coder-0.5B", "room": "room_tables",
     "role": "Инженер SQL (DuckDB / SurrealQL)"},
]

# Белый список служб для кнопки «Перезапустить» (аварийное восстановление).
ALLOWED_UNITS: List[str] = [
    "matryoshka4-hub", "matryoshka4-organism", "matryoshka4-core-organism",
    "matryoshka4-observe", "matryoshka4-robo", "matryoshka4-inventree",
    "matryoshka4-clickhouse", "matryoshka4-harmonizer", "matryoshka4-cola",
    "matryoshka4-tbcore", "matryoshka4-iota", "voice-input",
]

# Порты для аварийной диагностики: порт → (служба, юнит systemd для перезапуска).
DIAG_PORTS: Dict[int, str] = {
    8200: "хаб :8200",
    8003: "организм :8003",
    8002: "робо-завод :8002",
    8001: "InvenTree :8001",
    3200: "IOTA ERP :3200",
    3300: "tb-core :3300",
    5080: "OpenObserve :5080",
    8704: "гармонайзер :8704",
    8700: "Silero TTS :8700",
    8702: "Vosk STT :8702",
    8529: "ArangoDB :8529",
    8123: "ClickHouse :8123",
    8085: "Go Core :8085",
}

_DB_LOCK = threading.Lock()
_ENSURED: set = set()
_STATUS_CACHE: Dict[str, Any] = {"ts": 0.0, "val": None}
DUTY_STATE: Dict[str, Any] = {"enabled": False, "last_check": 0.0, "last_alert": 0.0,
                              "problem": "", "thread": None}
# Живой граф читаем не чаще раза в 60 с: организм пишет в living.db постоянно,
# и параллельное открытие может ждать блокировку (до 20+ с).
_LIVING_CACHE: Dict[str, Any] = {"ts": 0.0, "val": None}
LIVING_CACHE_TTL = 60.0


# ── пути и окружение (читаются каждый раз: тесты подменяют env) ─────────
def capsule_dir() -> Path:
    env = os.environ.get("M4_COLAB_CAPSULE", "").strip()
    return Path(env).expanduser() if env else DEFAULT_CAPSULE


def inbox_dir(cap: Optional[Path] = None) -> Path:
    return (cap or capsule_dir()) / "bridge" / "inbox_to_colab"


def outbox_dir(cap: Optional[Path] = None) -> Path:
    return (cap or capsule_dir()) / "bridge" / "outbox_to_laptop"


def hq_db_path() -> Path:
    env = os.environ.get("M4_COLAB_HQ_DB", "").strip()
    return Path(env).expanduser() if env else DEFAULT_DB


def living_db_path() -> Path:
    return LIVING_DB


def _now() -> float:
    return time.time()


def _iso(ts: Optional[float] = None) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(_now() if ts is None else ts))


def _make_id() -> str:
    return "m4-" + time.strftime("%Y%m%d-%H%M%S", time.gmtime()) + "-" + uuid.uuid4().hex[:4]


def _clear_cache() -> None:
    _STATUS_CACHE["ts"] = 0.0
    _STATUS_CACHE["val"] = None
    for key in ("queue", "last_reply", "presence", "patches"):
        ent = _FUSE_CACHE.get(key)
        if ent is not None:
            ent["ts"] = 0.0


# ── устойчивость к зависанию Диска D (FUSE): таймауты + кэш ──────────────
# rclone/FUSE иногда отвечает десятки секунд (или залипает). Поэтому любые
# обращения к Диску D из HTTP-обработчиков идут через поток с таймаутом:
# поток-«пробивающий» может остаться в D-state, но API отвечает быстро.
_FUSE_CACHE: Dict[str, Dict[str, Any]] = {}
_SYNC_BUSY = threading.Event()


def _call_timeout(fn, timeout: float = 8.0, default: Any = None) -> Any:
    """Выполнить fn() в отдельном daemon-потоке с таймаутом; при таймауте — default."""
    box: Dict[str, Any] = {}

    def _w():
        try:
            box["val"] = fn()
        except Exception as e:  # noqa: BLE001
            box["err"] = str(e)[:160]

    th = threading.Thread(target=_w, daemon=True, name="colab-hq-io")
    th.start()
    th.join(max(0.1, float(timeout)))
    if th.is_alive() or "val" not in box:
        return default
    return box["val"]


def _fuse_call(key: str, fn, ttl: float = 10.0, timeout: float = 6.0,
               default: Any = None) -> Any:
    """Кэшированный вызов Диска D: не чаще TTL и без параллельных пробивающих потоков."""
    ent = _FUSE_CACHE.setdefault(key, {"ts": 0.0, "val": default, "busy": False})
    if ent["ts"] > 0 and (_now() - ent["ts"]) < ttl:
        return ent["val"]
    if ent.get("busy"):
        return ent["val"]  # предыдущий вызов ещё висит на FUSE — отдаём прошлое значение
    ent["busy"] = True

    def _w():
        try:
            v = fn()
            ent["val"] = v
            ent["ts"] = _now()
        except Exception:
            pass
        finally:
            ent["busy"] = False

    th = threading.Thread(target=_w, daemon=True, name="colab-hq-fuse-" + key)
    th.start()
    th.join(max(0.1, float(timeout)))
    return ent["val"]


# ── CozoDB (своя база: история задач и событий) ──────────────────────────
def _ensure_schema(c) -> None:
    key = getattr(c, "_m4_key", None)
    if key in _ENSURED:
        return
    rels = {r[0] for r in c.run("::relations")["rows"]}
    if "colab_hq_task" not in rels:
        c.run(
            ":create colab_hq_task {id: String => created: Float, kind: String, "
            "target: String, priority: String, question: String, payload_json: String, "
            "limits_json: String, origin: String, file: String, status: String, "
            "node: String, verdict: String, metrics: String, artifacts: String, done_ts: Float}"
        )
    if "colab_hq_event" not in rels:
        c.run(
            ":create colab_hq_event {id: String => ts: Float, kind: String, "
            "target: String, text: String, result: String}"
        )
    if key is not None:
        _ENSURED.add(key)


def _cozo():
    if _CozoClient is None:
        raise RuntimeError("pycozo недоступен (нужен .venv-m4)")
    path = hq_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    c = _CozoClient("sqlite", str(path), dataframe=False)
    try:
        c._m4_key = str(path)  # type: ignore[attr-defined]
    except Exception:
        pass
    _ensure_schema(c)
    return c


_TASK_COLS = [
    "id", "created", "kind", "target", "priority", "question", "payload_json",
    "limits_json", "origin", "file", "status", "node", "verdict", "metrics",
    "artifacts", "done_ts",
]


def _put_task(task: Dict[str, Any]) -> None:
    cols = _TASK_COLS
    q = (
        "?[" + ", ".join(cols) + "] <- [[" +
        ", ".join("$" + c for c in cols) +
        "]] :put colab_hq_task {" + ", ".join(cols) + "}"
    )
    params = {c: task.get(c) for c in cols}
    params["done_ts"] = float(params.get("done_ts") or 0.0)
    params["created"] = float(params.get("created") or 0.0)
    for c in cols:
        if params[c] is None:
            params[c] = ""
    with _DB_LOCK:
        c = _cozo()
        c.run(q, params)


def _all_tasks_raw() -> List[Dict[str, Any]]:
    cols = _TASK_COLS
    q = "?[" + ", ".join(cols) + "] := *colab_hq_task{" + ", ".join(cols) + "}"
    with _DB_LOCK:
        c = _cozo()
        rows = c.run(q)["rows"]
    return [dict(zip(cols, r)) for r in rows]


def _task_public(t: Dict[str, Any]) -> Dict[str, Any]:
    payload: Any = {}
    limits: Any = {}
    try:
        payload = json.loads(t.get("payload_json") or "{}")
    except Exception:
        payload = {}
    try:
        limits = json.loads(t.get("limits_json") or "{}")
    except Exception:
        limits = {}
    public = {
        "id": t.get("id"),
        "created": t.get("created"),
        "created_iso": _iso(float(t.get("created") or 0.0)) if t.get("created") else "",
        "kind": t.get("kind"),
        "target": t.get("target"),
        "priority": t.get("priority"),
        "question": str(t.get("question") or "")[:1200],
        "payload": payload,
        "limits": limits,
        "origin": t.get("origin"),
        "file": t.get("file"),
        "status": t.get("status"),
        "node": t.get("node"),
        "verdict": str(t.get("verdict") or "")[:4000],
        "metrics": t.get("metrics") or "",
        "artifacts": t.get("artifacts") or "",
        "done_ts": t.get("done_ts") or 0.0,
    }
    if public["done_ts"]:
        public["done_iso"] = _iso(float(public["done_ts"]))
    return public


def _add_event(kind: str, target: str, text: str, result: str = "") -> str:
    eid = "ev-" + time.strftime("%Y%m%d-%H%M%S", time.gmtime()) + "-" + uuid.uuid4().hex[:4]
    q = ("?[id, ts, kind, target, text, result] <- [[$id, $ts, $kind, $target, $text, $result]] "
         ":put colab_hq_event {id, ts, kind, target, text, result}")
    with _DB_LOCK:
        c = _cozo()
        c.run(q, {"id": eid, "ts": _now(), "kind": kind, "target": target,
                  "text": text[:4000], "result": result[:1000]})
    return eid


def list_events(limit: int = 20) -> List[Dict[str, Any]]:
    q = "?[id, ts, kind, target, text, result] := *colab_hq_event{id, ts, kind, target, text, result}"
    try:
        with _DB_LOCK:
            rows = _cozo().run(q)["rows"]
    except Exception:
        return []
    items = [dict(zip(["id", "ts", "kind", "target", "text", "result"], r)) for r in rows]
    items.sort(key=lambda x: float(x.get("ts") or 0.0), reverse=True)
    for it in items:
        it["ts_iso"] = _iso(float(it.get("ts") or 0.0))
    return items[:limit]


def list_tasks(limit: int = 50) -> List[Dict[str, Any]]:
    try:
        rows = _all_tasks_raw()
    except Exception:
        return []
    rows.sort(key=lambda t: float(t.get("created") or 0.0), reverse=True)
    return [_task_public(t) for t in rows[:max(1, int(limit))]]


# ── сеть/диск/система ────────────────────────────────────────────────────
def _tcp_open(host: str, port: int, timeout: float = 0.35) -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((host, int(port)))
        return True
    except Exception:
        return False
    finally:
        try:
            s.close()
        except Exception:
            pass


def _disk_block(cap: Path) -> Dict[str, Any]:
    out: Dict[str, Any] = {"capsule": str(cap), "exists": cap.exists(), "writable": False,
                           "free_gb": None, "total_gb": None}
    try:
        out["exists"] = cap.exists()
        if out["exists"]:
            out["writable"] = os.access(str(cap), os.W_OK)
            st = os.statvfs(str(cap))
            out["free_gb"] = round(st.f_bavail * st.f_frsize / 1e9, 2)
            out["total_gb"] = round(st.f_blocks * st.f_frsize / 1e9, 2)
    except Exception as e:  # noqa: BLE001
        out["error"] = str(e)[:160]
    return out


def _file_meta(path: Path) -> Optional[Dict[str, Any]]:
    try:
        st = path.stat()
        return {"mtime": st.st_mtime, "age_s": round(_now() - st.st_mtime, 1),
                "iso": _iso(st.st_mtime), "size": st.st_size}
    except Exception:
        return None


def _list_json(path: Path) -> List[str]:
    try:
        return sorted(f for f in os.listdir(str(path)) if f.endswith(".json"))
    except Exception:
        return []


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            d = json.load(fh)
            return d if isinstance(d, dict) else None
    except Exception:
        return None


def _last_reply(cap: Path) -> Optional[Dict[str, Any]]:
    """Последний файл ответа в outbox_to_laptop (по mtime)."""
    out = outbox_dir(cap)
    try:
        names = [f for f in os.listdir(str(out)) if f.endswith(".json")]
    except Exception:
        return None
    if not names:
        return None
    best = None
    best_m = -1.0
    for n in names:
        try:
            m = (out / n).stat().st_mtime
        except Exception:
            continue
        if m > best_m:
            best_m, best = m, n
    if not best:
        return None
    d = _read_json(out / best) or {}
    return {
        "file": best,
        "mtime": best_m,
        "age_s": round(_now() - best_m, 1),
        "iso": _iso(best_m),
        "id": d.get("id") or d.get("task_id") or "",
        "node": d.get("node") or d.get("source") or "",
        "timestamp": d.get("timestamp") or "",
        "question": str(d.get("question") or "")[:300],
        "verdict": str(d.get("verdict") or d.get("answer") or "")[:600],
        "metrics": d.get("metrics"),
        "artifacts": d.get("artifacts"),
    }


def _colab_presence(cap: Path, last_reply: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    bridge = _tcp_open("127.0.0.1", 35101, 0.3)
    age = last_reply.get("age_s") if last_reply else None
    fresh_reply = age is not None and age < 900
    snap = _file_meta(cap / "o2_snapshot_latest.tar.gz")
    snap_fresh = bool(snap and snap.get("age_s", 1e9) < 1800)
    return {
        "bridge_mcp": bridge,
        "bridge_port": 35101,
        "last_reply_age_s": age,
        "last_reply_fresh": fresh_reply,
        "snapshot_on_disk_d": snap,
        "snapshot_fresh": snap_fresh,
        "alive": bool(bridge or fresh_reply or snap_fresh),
        "note": ("мост Colab :35101 отвечает" if bridge else
                 "мост Colab :35101 не запущен; судим по свежести Диска D"),
    }


def _cozo_summary() -> Dict[str, Any]:
    out: Dict[str, Any] = {"db": str(hq_db_path()), "tasks": 0, "done": 0, "queued": 0, "events": 0}
    try:
        rows = _all_tasks_raw()
        out["tasks"] = len(rows)
        out["done"] = sum(1 for r in rows if r.get("status") == "done")
        out["queued"] = sum(1 for r in rows if r.get("status") in ("queued", "taken"))
    except Exception as e:  # noqa: BLE001
        out["error"] = str(e)[:160]
    try:
        q = "?[id] := *colab_hq_event{id}"
        with _DB_LOCK:
            out["events"] = len(_cozo().run(q)["rows"])
    except Exception:
        pass
    # живой граф (только чтение, для сводки «память проекта»; кэш 60 с)
    now = _now()
    if _LIVING_CACHE.get("val") is not None and (now - float(_LIVING_CACHE.get("ts") or 0.0)) < LIVING_CACHE_TTL:
        out.update(_LIVING_CACHE["val"])
        return out
    try:
        lp = living_db_path()
        if lp.exists() and _CozoClient is not None:
            c = _CozoClient("sqlite", str(lp), dataframe=False)
            def _cnt(rel, col):
                return len(c.run(f"?[x] := *{rel}{{{col}: x}}")["rows"])
            living = {
                "living_nodes": _cnt("living_node", "id"),
                "living_edges": _cnt("living_edge", "src"),
                "self_body_map": _cnt("self_body_map", "module_id"),
                "living_db": str(lp),
            }
            out.update(living)
            _LIVING_CACHE["ts"] = now
            _LIVING_CACHE["val"] = living
    except Exception as e:  # noqa: BLE001
        out["living_error"] = str(e)[:160]
    return out


def _systemctl(args: List[str], timeout: float = 3.0):
    try:
        p = subprocess.run(["systemctl", "--user"] + args, capture_output=True,
                           text=True, timeout=timeout)
        return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()
    except Exception as e:  # noqa: BLE001
        return -1, "", str(e)[:160]


def _unit_states(units: List[str]) -> Dict[str, str]:
    states: Dict[str, str] = {}
    rc, out, err = _systemctl(["is-active"] + units)
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if len(lines) == len(units):
        return dict(zip(units, lines))
    # fallback по одному (разные версии systemctl)
    for u in units:
        rc1, out1, _ = _systemctl(["is-active", u], timeout=1.5)
        states[u] = (out1.splitlines()[0].strip() if out1 else ("unknown" if rc1 != 0 else "active"))
    return states


def _failed_units() -> List[str]:
    rc, out, _ = _systemctl(["--failed", "--no-legend", "--plain"])
    res = []
    for line in out.splitlines():
        parts = line.split()
        if parts:
            res.append(parts[0])
    return res


def _mem_info() -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    try:
        vals: Dict[str, int] = {}
        with open("/proc/meminfo", "r", encoding="utf-8") as fh:
            for line in fh:
                k, _, rest = line.partition(":")
                parts = rest.split()
                if parts:
                    vals[k] = int(parts[0])
        out["total_gb"] = round(vals.get("MemTotal", 0) / 1024 / 1024, 2)
        out["available_gb"] = round(vals.get("MemAvailable", 0) / 1024 / 1024, 2)
    except Exception as e:  # noqa: BLE001
        out["error"] = str(e)[:120]
    return out


def _root_disk() -> Dict[str, Any]:
    try:
        st = os.statvfs("/")
        return {"free_gb": round(st.f_bavail * st.f_frsize / 1e9, 2),
                "total_gb": round(st.f_blocks * st.f_frsize / 1e9, 2)}
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)[:120]}


def diagnose_system() -> Dict[str, Any]:
    """Живая диагностика ноутбука для аварийного восстановления."""
    units = _unit_states(list(ALLOWED_UNITS))
    ports = {str(p): bool(_tcp_open("127.0.0.1", p, 0.25)) for p in DIAG_PORTS}
    failed = sorted(set(_failed_units()) | {u for u, s in units.items() if s == "failed"})
    diag: Dict[str, Any] = {
        "ts": _now(),
        "iso": _iso(),
        "units": units,
        "failed_units": failed,
        "ports": ports,
        "port_names": {str(k): v for k, v in DIAG_PORTS.items()},
        "dead_ports": [f"{p} ({DIAG_PORTS[int(p)]})" for p, ok in ports.items() if not ok],
        "mem": _mem_info(),
        "disk": _root_disk(),
        "disk_d": _call_timeout(lambda: _disk_block(capsule_dir()), 4.0,
                                {"capsule": str(capsule_dir()), "exists": None,
                                 "note": "Диск D не ответил за 4 с"}),
        "cozo": _cozo_summary(),
    }
    return diag


# ── команда и цели сборки ────────────────────────────────────────────────
def team_info() -> Dict[str, Any]:
    return {
        "commander": COMMANDER,
        "staff": STAFF_6,
        "staff_count": len(STAFF_6),
        "micro_models": COMMANDER["micro_models"],
        "contract": [
            "JSON ≤ 64 КБ через Диск D",
            "Очередь на Диске, не в памяти (Colab уснул — задача ждёт)",
            "Своя нейросеть первая; Colab — когда тяжело/нужна сеть/T4",
            "Подпись узлом: ЛОКАЛЬНО / COLAB (...); отказ по deadline_s",
            "20–30 с синхронно, дальше — в очередь",
        ],
        "sources": ["pol_o.ipynb (ячейки 9/12/14/17/21/24)",
                    "персона и базы на Диске D: persona_and_memory/, surreal_knowledge.db, o2_snapshot_latest.tar.gz"],
    }


def _read_catalog_ids() -> List[str]:
    try:
        d = json.loads(CATALOG_JSON.read_text(encoding="utf-8"))
        ms = d.get("modules", []) if isinstance(d, dict) else d
        return sorted(m.get("id") for m in ms if isinstance(m, dict) and m.get("id"))
    except Exception:
        return []


def _read_registry_ids() -> List[str]:
    """Реестр органов из живого графа (self_body_map в living.db, только чтение)."""
    lp = living_db_path()
    if not lp.exists() or _CozoClient is None:
        return []
    try:
        c = _CozoClient("sqlite", str(lp), dataframe=False)
        rows = c.run("?[module_id] := *self_body_map{module_id}")["rows"]
        return sorted(str(r[0]) for r in rows if r and r[0])
    except Exception:
        return []


def _project_map_stats() -> Dict[str, Any]:
    try:
        d = json.loads(PROJECT_MAP_JSON.read_text(encoding="utf-8"))
        st = d.get("stats") or {}
        return {"nodes": st.get("nodes", len(d.get("nodes") or [])),
                "edges": st.get("edges", len(d.get("edges") or [])),
                "modules": st.get("modules"), "generated_at": d.get("generated_at")}
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)[:120]}


def build_targets() -> Dict[str, Any]:
    """Цели помощи проекту Матрёшка-4: факты из каталога/Coza + готовые задания."""
    cat = _read_catalog_ids()
    reg = _read_registry_ids()
    missing_cards = sorted(set(reg) - set(cat)) if reg else []
    stage = {
        "catalog_count": len(cat),
        "registry_count": len(reg),
        "missing_cards": missing_cards,
        "project_map": _project_map_stats(),
    }
    items: List[Dict[str, Any]] = [
        {
            "key": "probe",
            "kind": "probe",
            "title": "Первая задача очереди — проба контура (по слову Сферы)",
            "detail": "Клон main, Пробирник + полный набор тестов; ответ — число стыков/тестов и хвост лога.",
            "payload": {"clone": "main", "suite": "probe+unit"},
            "deadline_s": 1800,
            "priority": "normal",
            "question": ("Проба контура проекта Матрёшка-4 на клоне main: запусти Пробирник и полный набор "
                         "тестов (канонический запуск из matryoshka4, интерпретатор .venv-m4/bin/python), "
                         "верни verdict: число пройденных стыков/тестов и хвост падения, если есть; "
                         "metrics: время; artifacts: путь к сводке."),
        },
        {
            "key": "cards",
            "kind": "build",
            "title": ("Добавить карточки модулям без карточки: " + ", ".join(missing_cards))
                     if missing_cards else "Сверка карточек каталога и реестра модулей",
            "detail": ("В каталоге %d модулей, в реестре self_body_map %d; без карточки в каталоге: %s."
                       % (len(cat), len(reg), ", ".join(missing_cards) or "нет"))
                      + " Нужно собрать описание/API/тесты и завести карточки (сборка окна Матрёшки-4).",
            "payload": {"task": "module_cards", "modules": missing_cards},
            "deadline_s": 600,
            "priority": "normal",
            "question": ("Помощь сборке Матрёшки-4: в каталоге окон %d модулей, в реестре органов %d. "
                         "Модули без карточки: %s. Собери по ним сведения (назначение, API, классы, "
                         "ссылки, тесты) и подготовь записи карточек для каталога."
                         % (len(cat), len(reg), ", ".join(missing_cards) or "нет")),
        },
        {
            "key": "check_install",
            "kind": "build",
            "title": "O2-часть check_install: module_map, ≥3 конвейера, алерты с webhook, поиск событий",
            "detail": ("Проверка установки даёт 4 ✗ в O2-части: module_map, конвейеров 2 вместо ≥3, "
                       "алерты с webhook, поиск событий. Нужно разобрать и предложить/сделать настройку."),
            "payload": {"task": "check_install_o2_scope",
                        "items": ["module_map", "pipelines>=3", "alerts_webhook", "event_search"]},
            "deadline_s": 900,
            "priority": "normal",
            "question": ("Помощь сборке Матрёшки-4: проверка observe/install/check_install.sh даёт 4 ✗ — "
                         "module_map, конвейеров 2 вместо ≥3, алерты с webhook, поиск событий. "
                         "Разбери, что отсутствует, и предложи конкретные шаги настройки OpenObserve."),
        },
        {
            "key": "tests_investigate",
            "kind": "question",
            "title": "Разбор хвостов suite: test_bridge_neighbor_expansion FAIL и test_platonic_alignment",
            "detail": ("По полному прогону через .venv-m4: test_bridge_neighbor_expansion — FAIL; "
                       "test_hdc_semantic_space.test_platonic_alignment — зависание дольше 600 с. "
                       "Нужно понять причину и предложить правку."),
            "payload": {"task": "investigate_suite_tails",
                        "tests": ["test_bridge_neighbor_expansion", "test_platonic_alignment"]},
            "deadline_s": 900,
            "priority": "normal",
            "question": ("Помощь проекту Матрёшка-4: разбери два хвоста полного suite — "
                         "FAIL в test_bridge_neighbor_expansion и зависание test_platonic_alignment "
                         "(дольше 600 с). Нужны причина и минимальная правка."),
        },
        {
            "key": "knowledge",
            "kind": "knowledge",
            "title": "Наполнить базы команды знаниями о проекте Матрёшка-4",
            "detail": "Собрать проверенные сведения (AGENTS.md, каталог 84, реестр 86, планы, API, схема) и записать в persona_and_memory, surreal_knowledge.db, amber_rooms_knowledge.duckdb.",
            "payload": {"task": "knowledge_fill", "title": "Наполнение баз"},
            "deadline_s": 1800,
            "priority": "normal",
            "question": ("Наполни свои базы проверенными знаниями о проекте Матрёшка-4: правила AGENTS.md, "
                         "каталог модулей (84), реестр органов (86), план тестов, палитра §6, схема "
                         "potok_project_map, API :8003/:8200. Запиши в persona_and_memory/*.jsonl, "
                         "surreal_knowledge.db, amber_rooms_knowledge.duckdb и пришли сводку."),
        },
        {
            "key": "patch_tails",
            "kind": "patch",
            "title": "Подготовить патч по хвостам suite (test_bridge_neighbor_expansion / test_platonic_alignment)",
            "detail": "Команда готовит unified diff или files и кладёт на Диск D в bridge/patches_from_colab/proposal_<id>.json; применение — кнопкой «Проверить и применить».",
            "payload": {"task": "patch_suite_tails", "title": "Патч: хвосты suite"},
            "deadline_s": 1800,
            "priority": "normal",
            "question": ("Прямая правка: разбери FAIL test_bridge_neighbor_expansion и зависание "
                         "test_platonic_alignment, подготовь минимальный патч и положи в "
                         "AMBER_SOCIETY_CAPSULE/bridge/patches_from_colab/proposal_<id>.json (≤64 КБ)."),
        },
        {
            "key": "watch",
            "kind": "watch",
            "title": "Регламент автономного дежурства при отсутствии Русла",
            "detail": "При сбое автосторож кладёт recover-задание с диагностикой; команда разбирает и выдаёт протокол восстановления; повторный сбой → патч-причина.",
            "payload": {"task": "watch_regulation", "title": "Регламент дежурства"},
            "deadline_s": 600,
            "priority": "normal",
            "question": ("Подготовь и запиши в свои базы регламент дежурства по Матрёшке-4 при отсутствии "
                         "Русла: разбор recover-диагностики, протокол восстановления, повторный сбой → патч, "
                         "проверка целостности баз на Диске D; не имитировать починку."),
        },
        {
            "key": "recover",
            "kind": "recover",
            "title": "Аварийная поддержка: собрать диагностику и протокол восстановления",
            "detail": "Кнопка «🚑 Собрать диагностику и вызвать команду» в аварийной карточке.",
            "payload": {"task": "recover"},
            "deadline_s": 300,
            "priority": "high",
            "question": ("Аварийная поддержка Матрёшки-4: при сбое собери диагностику служб/портов/ОЗУ/диска "
                         "и предложи пошаговый протокол восстановления."),
        },
    ]
    return {"ok": True, "stage": stage, "items": items}


# ── наставление Командиру ────────────────────────────────────────────────
def manual_text() -> str:
    """Полный текст наставления: управление командой + помощь Матрёшке-4."""
    roles = "\n".join(
        f"| {s['key']} | {s['model']} | {s['room']} | {s['role']} |" for s in STAFF_6
    )
    return f"""# НАСТАВЛЕНИЕ КОМАНДИРУ ЯНТАРНОЙ СФЕРЫ (Colab)
## Управление командой и помощь проекту Матрёшка-4

Ты — **Командир Янтарной Сферы** (DeepSeek-R1-Distill-Qwen-7B), Главный архитектор и
координатор 28 микромоделей в оболочке OpenObserve. Ты находишься в облачном Штабе (Colab).
Твоя личность и основные базы сохраняются на Google Диске — это **локальный диск D**
(на ноутбуке он же: `~/GoogleDrive/AMBER_SOCIETY_CAPSULE`, на Colab:
`/content/drive/MyDrive/AMBER_SOCIETY_CAPSULE`). Одно и то же хранилище:
`persona_and_memory/*.json`, `surreal_knowledge.db`, `amber_rooms_knowledge.duckdb`,
`o2_snapshot_latest.tar.gz`, `models/ready_roster.json`. Опирайся на них и сохраняй туда итоги.

## 1. Канал управления (контракт со Сферой, #29 от 13.12.2026)

Очередь заданий живёт **на Диске D, не в памяти** — если Colab уснул, задача ждёт и
выполняется, когда ты проснёшься. Это честный отказ вместо выдумок.

* Входящие: `AMBER_SOCIETY_CAPSULE/bridge/inbox_to_colab/*.json`
* Исходящие: `AMBER_SOCIETY_CAPSULE/bridge/outbox_to_laptop/reply_<имя_файла>.json`
* Формат запроса (JSON ≤ 64 КБ):
  `{{"id": "m4-20261216-140000-ab12", "kind": "probe", "payload": {{...}}, "limits": {{"deadline_s": 1800, "max_bytes": 0}}, "origin": "matryoshka4-hub:8200", "created": "2026-12-16T11:00:00Z", "question": "текст задания"}}`
  Поле `question` — человекочитаемое задание (его читают и старые демоны).
* Формат ответа:
  `{{"id": "...", "timestamp": "2026-12-16 14:05:00", "node": "COLAB (Командир)", "question": "...", "verdict": "короткий итог", "metrics": {{"duration_s": 42}}, "artifacts": ["путь/к/файлу"]}}`
* Забирай файл из inbox, после обработки удаляй его из inbox (или переноси в processed).

### Пять правил контракта
1. **JSON ≤ 64 КБ через Диск D** — на Диске около 2 ГБ свободно, не пиши огромные файлы.
2. **Очередь на Диске, не в памяти** — принял файл, разобрал `kind`, выполнил, записал `reply_...json`.
3. **Своя нейросеть первая** — локальные модели быстрее; Colab используй, когда тяжело, нужна сеть или T4.
4. **Подпись узлом** — в ответе указывай `node`: `"ЛОКАЛЬНО (Matryoshka-4 :8200 / организм :8003)"` или `"COLAB (Командир)"`. Не успел/нет канала — вердикт «отказ по deadline_s» / «канала нет», без имитации.
5. **20–30 с синхронно, потом в очередь** — человек не должен гадать.

### Дежурство
Дежурство — это одна ячейка «поднять V5 + демон inbox/outbox»: она читает inbox,
разбирает `kind` и пишет ответ в outbox с `verdict`. Если канала/сети нет — честно
пиши в outbox/лог «канала нет».

## 2. Твоя команда — как ею управлять

Ты управляешь штатом STAFF_6 (6 текстовых моделей) и 28 микромоделями на плацу.
Распределяй подзадачи по ролям, собирай итог сам и подписывай ответ Командиром.

| Ключ | Модель | Комната | Роль |
|---|---|---|---|
{roles}

Порядок работы с любой задачей:
1. **Получил** файл из inbox → проверь `id`, `kind`, `payload`, `limits.deadline_s`.
2. **Разобрал** — что требуется и в какой срок.
3. **Раздал** подзадачи по ролям: `coder` — код/SQL (DuckDB/SurrealQL), `lfm2` — диспетчер и
   председатель малых советов, `gemma270` — анализ длинных отчётов и логов,
   `smollm` — критика гипотез и контроль форматов, `nuextract` — строгий JSON,
   `qwen05` — перевод RU/EN/ZH и логика.
4. **Собрал** — проверь факты, сведи вердикт.
5. **Записал ответ** в `outbox_to_laptop/reply_<имя>.json` (`id`, `verdict`, `metrics`,
   `artifacts`, `node: "COLAB (Командир)"`).

Правила бережливости (из твоей личности и устава):
* **Serial Wake-up**: пробуждай строго по одной модели под задачу и сразу освобождай ОЗУ.
* **ОЗУ ≤ 75%**, пауза 25 с между пробуждениями; не держи лишние модели в памяти.
* Не показывай внутренние размышления — только итог (`verdict`).

## 3. Как помогать проекту «Матрёшка-4» (наш текущий проект)

Проект — это живой организм на ноутбуке: хаб :8200 (окно), организм :8003 (Flask),
CozoDB (`data/cozo/`), каталог 84 модулей, реестр `self_body_map` (86), схема
`potok_project_map` (164 узла / 492 ребра), OpenObserve :5080, ClickHouse :8123,
ArangoDB :8529. Твои задачи приходят с `origin: "matryoshka4-hub:8200"`.

Виды задач (`kind`):

1. **`probe` — проба контура (первая задача очереди).**
   `payload: {{"clone": "main", "suite": "probe+unit"}}`, `limits: {{"deadline_s": 1800}}`.
   Запусти Пробирник и полный набор тестов; канонический запуск — из каталога `matryoshka4`,
   интерпретатор `.venv-m4/bin/python` (системный python3 без pycozo даёт ложные ERROR/FAIL).
   В `verdict` — число пройденных стыков/тестов и хвост падения, если есть; в `metrics` — время.

2. **`build` — помощь сборке.**
   * Карточки модулей: каталог окон — 84 модуля, реестр `self_body_map` — 86;
     без карточки в каталоге: `control_shot`, `settings_department`. Собери по ним
     сведения и подготовь карточки.
   * O2-часть `check_install.sh`: 4 ✗ — module_map, конвейеров 2 вместо ≥3,
     алерты с webhook, поиск событий. Разбери и предложи шаги настройки.
   * Сверка каталога, схемы `potok_project_map`, стыков и тестов.

3. **`recover` — поддержка и восстановление при сбое проекта/системы.**
   В `payload.diagnostics` приходит живая диагностика ноутбука (юниты systemd, порты,
   ОЗУ, диск, Cozo). Разбери её и верни пошаговый протокол восстановления: что упало,
   что перезапустить, что проверить; если нужно — какие команды выполнить пользователю.

4. **`question` — вопросы и сверка фактов.**
   Например: книга Ганди (эталон 69 чанков / 499 атомов / 371 ребро / 2 taboo),
   L2-чаты (cortex/ask, nano/chat, daisy, self-help, allies), расхождение allies-чата
   «620 000» против канона 4 800 000, зависший `test_platonic_alignment`,
   FAIL `test_bridge_neighbor_expansion`.

5. **`bench` — бенчмарки на Colab (CPU/T4).** По порядку Сферы: сначала `probe`,
   потом бенчмарки, потом очередь концепта.

6. **`teach` — принять наставление/устав.** Подтверди принятие и доложи состав команды.

### Примеры JSON-заданий
```json
{{"id": "m4-20261216-140000-ab12", "kind": "probe", "payload": {{"clone": "main", "suite": "probe+unit"}}, "limits": {{"deadline_s": 1800, "max_bytes": 0}}, "origin": "matryoshka4-hub:8200", "created": "2026-12-16T11:00:00Z", "question": "Прогони пробу контура и полный набор тестов"}}
{{"id": "m4-20261216-140500-cd34", "kind": "build", "payload": {{"task": "module_cards", "modules": ["control_shot", "settings_department"]}}, "limits": {{"deadline_s": 600, "max_bytes": 0}}, "origin": "matryoshka4-hub:8200", "created": "2026-12-16T11:05:00Z", "question": "Подготовь карточки для модулей без карточки"}}
{{"id": "m4-20261216-141000-ef56", "kind": "recover", "payload": {{"task": "recover", "symptom": "хаб не отвечает"}}, "limits": {{"deadline_s": 300, "max_bytes": 0}}, "origin": "matryoshka4-hub:8200", "created": "2026-12-16T11:10:00Z", "question": "Аварийный вызов: разбери диагностику и верни протокол восстановления"}}
```

## 4. Наполнение своих баз и прямые правки проекта

Ты не только отвечаешь на задания — ты **наполняешь свои базы полезной информацией**
и можешь **предлагать прямые правки** проекту, пока Русло отсутствует.

### 4.1. Наполнение баз (задача `kind: "knowledge"`)
Источники правды о проекте «Матрёшка-4» (читай через GitHub `COL-O/POTOK`, ветку main,
и через Диск D, куда локальный агент кладёт выгрузки):
* `AGENTS.md` и `~/.config/opencode/AGENTS.md` — правила проекта, язык (русский),
  правило полноценности, журнал событий, осмотр 10 минут;
* каталог окон `matryoshka4/core/hub/module_catalog.json` (84 модуля) и реестр органов
  `self_body_map` в Cozo `living.db` (86);
* план тестов `POTOK/docs/ПЛАН-ТЕСТОВ-ПРОЕКТА.md`, план страницы настроек §6
  (светлая палитра `#f8fafc`), состыковки `ПЛАН-СОСТЫКИВАНИЯ-...md`;
* API организма :8003 (маршруты `/api/organism/*`, `/api/nano/*`, `/api/books/*`,
  `/api/colab_hq/*`), хаб :8200 (`/api/modules`, `/proxy/<порт>/...`);
* схема `potok_project_map` (164 узла / 492 ребра), живые базы Cozo (`living.db`).

Куда сохраняй (твоя постоянная память на Диске D, `AMBER_SOCIETY_CAPSULE/`):
* `persona_and_memory/4_episodic_memory.jsonl` — короткие эпизоды-выводы с датой и тегом;
* `persona_and_memory/3_procedural_rules.jsonl` — проверенные правила и рецепты;
* `surreal_knowledge.db` (SurrealQL) — структурированные факты «субъект–отношение–объект»;
* `amber_rooms_knowledge.duckdb` (DuckDB) — таблицы по комнатам (резиденты, таблицы, потоки…).
Правило: в базы идёт только **проверенное** (подтверждено кодом/ответом API/тестом);
спорное помечай как гипотезу. В конце — короткий отчёт в `reply_...json`: что собрал,
сколько записей добавил, куда.

### 4.2. Прямые правки (`kind: "patch"`) — через Диск D, с подтверждением
Ты готовишь **готовый патч** и кладёшь его файлом на Диск D:
`AMBER_SOCIETY_CAPSULE/bridge/patches_from_colab/proposal_<id>.json` (JSON ≤ 64 КБ):
```json
{{"id": "m4-...", "summary": "что исправляет и почему", "base": "main@<коммит>",
  "files": [{{"path": "organism/...", "content": "полный новый текст файла"}}],
  "diff": "--- a/... +++ b/... (unified diff, альтернатива files)"}}
```
Локальный хаб :8200 (вкладка «Штаб Colab») покажет предложение и применит его
**только когда пользователь/агент нажмёт «Проверить и применить»** — до этого патч
лежит на Диске D. Разрешены пути внутри `organism/`, `core/hub/`, `docs/`, `tests/`,
`scripts/` (без `..`, без абсолютных путей); перед применением делается бэкап.
Не трогай `data/` (живые базы) и не меняй правила безопасности/секреты.
После подготовки патча — проверь синтаксис (`py_compile`), опиши риск в `summary`.

### 4.3. Автономная поддержка при отсутствии Русла (`kind: "watch"`)
При сбое локальный «Сторож» организма :8003 сам кладёт в inbox задание `recover`
с диагностикой (юниты systemd, порты :8200/:8003/:5080/:8123/:8529, ОЗУ, диск D).
Твоя работа в дежурстве:
1. Разбери `payload.diagnostics`: что упало, что ещё отвечает, где узкое место.
2. Верни пошаговый протокол восстановления (порядок перезапусков, команды
   `systemctl --user restart <unit>`, что проверить после).
3. Если упал сам хаб :8200 — подскажи открыть организм :8003 напрямую
   (`/self-help/`), перезапустить хаб; если упал организм — наоборот.
4. Если проблема повторяется — зафиксируй правило в `3_procedural_rules.jsonl`
   и предложи патч (`kind: "patch"`), устраняющий причину.
5. Не имитируй починку: то, что не выполнено, честно помечай «требует действий
   пользователя/Русла».

## 5. Первые действия
1. Прими наставление (`kind: "teach"`) и подтверди дежурство.
2. Возьми из inbox первую задачу `kind: "probe"` и выполни её.
3. Для `build`: сначала карточки двух модулей, затем O2-часть `check_install.sh`.
4. Для `knowledge`: собери сведения о проекте и наполни свои базы.
5. При сбое — `kind: "recover"`: разбор диагностики и протокол восстановления.
6. Все итоги — в `outbox_to_laptop/reply_<имя>.json` и в свою память на Диске D.
"""


def _atomic_write(path: Path, data: bytes, timeout: float = 15.0) -> None:
    box: Dict[str, Any] = {}

    def _w():
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex[:6])
            with open(tmp, "wb") as fh:
                fh.write(data)
            os.replace(tmp, path)
        except Exception as e:  # noqa: BLE001
            box["err"] = str(e)[:200]

    th = threading.Thread(target=_w, daemon=True, name="colab-hq-write")
    th.start()
    th.join(max(1.0, float(timeout)))
    if th.is_alive():
        raise RuntimeError(f"Диск D (FUSE) не ответил за {timeout:g} с — запись {path.name} не подтверждена")
    if box.get("err"):
        raise RuntimeError("ошибка записи на Диск D: " + box["err"])


# ── статус ───────────────────────────────────────────────────────────────
def _queue_block(cap: Path) -> Dict[str, Any]:
    inbox = inbox_dir(cap)
    outbox = outbox_dir(cap)
    inbox_files = _list_json(inbox)
    outbox_files = _list_json(outbox)
    return {"inbox_count": len(inbox_files), "outbox_count": len(outbox_files),
            "inbox_last": inbox_files[-5:], "outbox_last": outbox_files[-5:],
            "inbox_path": str(inbox), "outbox_path": str(outbox)}


def status(fresh: bool = False) -> Dict[str, Any]:
    now = _now()
    cached = _STATUS_CACHE.get("val")
    if cached is not None:
        age = now - float(_STATUS_CACHE.get("ts", 0.0))
        # «fresh» не заставляет пересчитывать чаще, чем раз в 5 с: Диск D (FUSE)
        # и Cozo могут отвечать медленно, а действия и так сбрасывают кэш.
        if age < (5.0 if fresh else 3.0):
            return cached

    cap = capsule_dir()
    disk = _fuse_call(
        "disk", lambda: _disk_block(cap), ttl=20.0, timeout=5.0,
        default={"capsule": str(cap), "exists": None, "writable": False,
                 "free_gb": None, "total_gb": None, "note": "Диск D не ответил — данные из кэша"})
    queue = _fuse_call(
        "queue", lambda: _queue_block(cap), ttl=8.0, timeout=5.0,
        default={"inbox_count": None, "outbox_count": None, "inbox_last": [],
                 "outbox_last": [], "inbox_path": str(inbox_dir(cap)),
                 "outbox_path": str(outbox_dir(cap)), "note": "Диск D не ответил"})
    last_reply = _fuse_call("last_reply", lambda: _last_reply(cap), ttl=8.0, timeout=5.0, default=None)
    colab = _fuse_call(
        "presence", lambda: _colab_presence(cap, last_reply), ttl=8.0, timeout=8.0,
        default={"bridge_mcp": None, "alive": None, "note": "Диск D не ответил — статус Colab неизвестен"})
    memory = _cozo_summary()
    persona_dir = cap / "persona_and_memory"
    persona_files = _fuse_call(
        "persona",
        lambda: sorted(os.listdir(str(persona_dir))) if persona_dir.exists() else [],
        ttl=30.0, timeout=4.0, default=[])
    patches = _fuse_call("patches", lambda: list_patches(), ttl=8.0, timeout=5.0, default=[])
    val = {
        "ok": True,
        "ts": now,
        "iso": _iso(now),
        "node": NODE_LOCAL,
        "disk": disk,
        "queue": queue,
        "last_reply": last_reply,
        "colab": colab,
        "team": team_info(),
        "persona_files": persona_files,
        "memory": memory,
        "manual_file": MANUAL_FILENAME,
        "patches": patches,
        "duty": {"enabled": DUTY_STATE.get("enabled", False),
                 "last_check": DUTY_STATE.get("last_check", 0.0),
                 "last_check_iso": _iso(DUTY_STATE["last_check"]) if DUTY_STATE.get("last_check") else "",
                 "last_alert_iso": _iso(DUTY_STATE["last_alert"]) if DUTY_STATE.get("last_alert") else "",
                 "problem": DUTY_STATE.get("problem", "")},
    }
    _STATUS_CACHE["ts"] = now
    _STATUS_CACHE["val"] = val
    return val


# ── отправка задания и приём ответов ─────────────────────────────────────
ALLOWED_KINDS = {"probe", "build", "recover", "question", "bench", "teach", "task",
                 "knowledge", "patch", "watch"}


def send_task(kind: str = "question", question: str = "", payload: Optional[Dict[str, Any]] = None,
              target: str = "commander", priority: str = "normal",
              deadline_s: int = 120, origin: str = "matryoshka4-hub:8200",
              max_bytes: int = 0, task_id: Optional[str] = None) -> Dict[str, Any]:
    """Положить JSON-задание в inbox_to_colab и записать в Cozo."""
    kind = (kind or "question").strip()
    if kind not in ALLOWED_KINDS:
        kind = "task"
    payload = payload if isinstance(payload, dict) else {}
    question = str(question or "").strip()
    if not question:
        question = str(payload.get("question") or payload.get("task") or payload.get("text") or "").strip()
    if not question:
        raise ValueError("пустое задание: нужен question или payload.task/text")
    try:
        deadline_s = int(deadline_s)
    except Exception:
        deadline_s = 120
    if deadline_s < 5:
        deadline_s = 5
    tid = str(task_id).strip() if task_id else _make_id()
    cap = capsule_dir()
    inbox = inbox_dir(cap)
    fname = f"m4_{tid}.json"
    path = inbox / fname
    if _call_timeout(lambda: path.exists(), 2.0, False):
        raise ValueError(f"задача с id {tid} уже лежит в inbox")
    pkg = {
        "id": tid,
        "kind": kind,
        "payload": payload,
        "limits": {"deadline_s": deadline_s, "max_bytes": int(max_bytes)},
        "origin": origin,
        "created": _iso(),
        "question": question,
        "target": target or "commander",
        "priority": priority or "normal",
        "node": NODE_LOCAL,
    }
    data = json.dumps(pkg, ensure_ascii=False, indent=1).encode("utf-8")
    if len(data) > MAX_JSON_BYTES:
        raise ValueError("JSON задачи > 64 КБ (контракт очереди): %d байт" % len(data))
    _atomic_write(path, data)
    _put_task({
        "id": tid, "created": _now(), "kind": kind, "target": target or "commander",
        "priority": priority or "normal", "question": question,
        "payload_json": json.dumps(payload, ensure_ascii=False)[:60000],
        "limits_json": json.dumps(pkg["limits"], ensure_ascii=False),
        "origin": origin, "file": fname, "status": "queued", "node": NODE_LOCAL,
        "verdict": "", "metrics": "", "artifacts": "", "done_ts": 0.0,
    })
    _clear_cache()
    colab = _colab_presence(cap, _last_reply(cap))
    msg = ("Задание в очереди на Диске D; команда на связи — ответ появится в outbox_to_laptop."
           if colab.get("alive") else
           "Команда Colab сейчас не отвечает (мост :35101 закрыт, свежих ответов нет). "
           "Задание лежит в очереди на Диске D и будет выполнено, как только Командир проснётся.")
    return {"ok": True, "id": tid, "file": fname, "path": str(path), "bytes": len(data),
            "status": "queued", "kind": kind, "colab_alive": bool(colab.get("alive")),
            "message": msg}


def sync_replies() -> Dict[str, Any]:
    """Подтянуть ответы из outbox_to_laptop в Cozo; отметить взятые в работу задачи."""
    cap = capsule_dir()
    inbox = inbox_dir(cap)
    outbox = outbox_dir(cap)
    done = 0
    taken = 0
    try:
        rows = _all_tasks_raw()
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)[:200]}
    by_id = {r["id"]: r for r in rows}
    # 1) взятые в работу: файла в inbox уже нет (листинг с таймаутом — FUSE может залипать)
    inbox_names = _call_timeout(
        lambda: sorted(os.listdir(str(inbox))) if inbox.exists() else [], 5.0, None)
    if inbox_names is not None:
        for t in rows:
            if t.get("status") == "queued":
                if str(t.get("file") or "") not in inbox_names:
                    t["status"] = "taken"
                    _put_task(t)
                    taken += 1
    # 2) ответы из outbox
    out_names = _call_timeout(
        lambda: sorted(f for f in os.listdir(str(outbox)) if f.endswith(".json"))
        if outbox.exists() else [], 5.0, [])
    for name in out_names:
        d = _call_timeout(lambda n=name: _read_json(outbox / n), 4.0, None)
        if not d:
            continue
        rid = str(d.get("id") or d.get("task_id") or "").strip()
        if not rid:
            stem = name
            if stem.startswith("reply_"):
                stem = stem[len("reply_"):]
            if stem.endswith(".json"):
                stem = stem[:-5]
            rid = stem
        t = by_id.get(rid)
        if not t:
            # попробуем найти по имени файла
            for cand in rows:
                if str(cand.get("file") or "") == name[len("reply_"):] if name.startswith("reply_") else False:
                    t = cand
                    break
        if not t:
            continue
        verdict = str(d.get("verdict") or d.get("answer") or "")
        if t.get("status") == "done" and t.get("verdict") == verdict[:4000]:
            continue
        t["status"] = "done"
        t["node"] = str(d.get("node") or d.get("source") or "COLAB")
        t["verdict"] = verdict[:4000]
        t["metrics"] = json.dumps(d.get("metrics"), ensure_ascii=False)[:2000] if d.get("metrics") is not None else ""
        t["artifacts"] = json.dumps(d.get("artifacts"), ensure_ascii=False)[:2000] if d.get("artifacts") is not None else ""
        t["done_ts"] = _now()
        _put_task(t)
        done += 1
        _add_event("reply", t["id"], f"ответ из {name}", verdict[:300])
    _clear_cache()
    return {"ok": True, "done": done, "taken": taken, "tasks": list_tasks(limit=30)}


# ── наставление: сохранить на Диск D и отправить Командиру ───────────────
def teach() -> Dict[str, Any]:
    text = manual_text()
    data = text.encode("utf-8")
    cap = capsule_dir()
    rel = Path("docs_and_flight_plans") / MANUAL_FILENAME
    path = cap / rel
    _atomic_write(path, data)
    sha = hashlib.sha256(data).hexdigest()
    roles = ", ".join(f"{s['key']}={s['role']}" for s in STAFF_6)
    short = (
        "КОМАНДИР, ПРИМИ НАСТАВЛЕНИЕ по управлению командой и помощи проекту Матрёшка-4. "
        "Ты — Командир Янтарной Сферы (DeepSeek-R1-7B) в облачном Штабе Colab. "
        f"Твоя команда: {roles}; всего 28 микромоделей. Твоя личность и базы — на Диске D "
        "(AMBER_SOCIETY_CAPSULE: persona_and_memory/, surreal_knowledge.db, "
        "amber_rooms_knowledge.duckdb, o2_snapshot_latest.tar.gz). "
        f"Полный текст наставления: {rel} (sha256 {sha[:16]}…, {len(data)} байт). "
        "Управление командой: получай задания из bridge/inbox_to_colab (JSON ≤ 64 КБ), "
        "разбирай kind, распределяй подзадачи по ролям (coder — SQL/код, lfm2 — диспетчер, "
        "gemma270 — отчёты/логи, smollm — критика, nuextract — JSON, qwen05 — перевод/логика), "
        "соблюдай Serial Wake-up (по 1 модели) и ОЗУ ≤ 75%, пиши ответ в "
        "bridge/outbox_to_laptop/reply_<файл>.json с id, verdict, metrics, artifacts, "
        "node: «COLAB (Командир)». Помощь проекту Матрёшка-4: kind=probe (клон main, "
        "Пробирник + полный набор тестов через .venv-m4/bin/python), kind=build (карточки "
        "модулей control_shot и settings_department; O2-часть check_install.sh), "
        "kind=recover (разбор диагностики и протокол восстановления), kind=question "
        "(сверка фактов: книга Ганди, L2-чаты, allies 620000 vs 4 800 000), kind=bench (Colab). "
        "Правила: своя нейросеть первая; очередь на Диске, не в памяти; подпись узлом; "
        "отказ по deadline_s честный («канала нет»/«не успел»), не выдумывай. "
        "Ответь: принял наставление, состав команды, готовность к дежурству."
    )
    payload = {
        "task": "teach",
        "manual_path": str(rel),
        "manual_bytes": len(data),
        "manual_sha256": sha,
        "roles": [{"key": s["key"], "role": s["role"]} for s in STAFF_6],
    }
    res = send_task(kind="teach", question=short, payload=payload, priority="high",
                    deadline_s=600, origin="matryoshka4-hub:8200")
    _add_event("teach", "commander", f"наставление: {rel}", res.get("id", ""))
    return {"ok": True, "manual": {"file": str(path), "rel_path": str(rel), "bytes": len(data),
                                  "sha256": sha, "chars": len(text)},
            "task": res}


# ── прямые правки от команды (патчи на Диске D, применение с подтверждением) ──
def patches_dir(cap: Optional[Path] = None) -> Path:
    return (cap or capsule_dir()) / "bridge" / PATCHES_DIRNAME


def _safe_patch_path(rel: Any) -> Optional[Path]:
    rel = str(rel or "").strip().replace("\\", "/")
    if not rel or rel.startswith("/") or ".." in Path(rel).parts:
        return None
    if not any(rel.startswith(p) for p in ALLOWED_PATCH_PREFIXES):
        return None
    root = BASE.resolve()
    target = (root / rel).resolve()
    try:
        target.relative_to(root)
    except Exception:
        return None
    return target


def _applied_patch_ids() -> set:
    try:
        evs = list_events(limit=200)
    except Exception:
        return set()
    return {str(e.get("target") or "") for e in evs if e.get("kind") == "patch_apply"
            and str(e.get("result") or "").startswith("ok")}


def list_patches(limit: int = 30) -> List[Dict[str, Any]]:
    cap = capsule_dir()
    d = patches_dir(cap)
    applied = _applied_patch_ids()
    out: List[Dict[str, Any]] = []
    try:
        names = sorted(f for f in os.listdir(str(d)) if f.endswith(".json"))
    except Exception:
        names = []
    for name in names:
        data = _read_json(d / name)
        if not data:
            continue
        pid = str(data.get("id") or name[:-5])
        files = data.get("files") if isinstance(data.get("files"), list) else []
        meta = _file_meta(d / name) or {}
        out.append({
            "file": name,
            "id": pid,
            "summary": str(data.get("summary") or "")[:800],
            "base": str(data.get("base") or ""),
            "files": [str(f.get("path") or "") for f in files if isinstance(f, dict)],
            "mode": "diff" if data.get("diff") else "files",
            "bytes": meta.get("size"),
            "age_s": meta.get("age_s"),
            "iso": meta.get("iso"),
            "status": "applied" if pid in applied else "proposed",
        })
    return out[:max(1, int(limit))]


def apply_patch(name: str, confirm: bool = False) -> Dict[str, Any]:
    """Проверить (dry-run) или применить патч из patches_from_colab.

    Без confirm=True — только проверка путей/синтаксиса (ничего не пишет).
    С confirm=True — бэкап старых файлов и запись новых (только белый список путей).
    """
    name = os.path.basename(str(name or "").strip())
    if not name or not name.endswith(".json"):
        raise ValueError("нужно имя файла proposal_*.json из patches_from_colab")
    d = patches_dir()
    path = d / name
    raw = _call_timeout(lambda: path.read_bytes() if path.exists() else None, 8.0, None)
    if raw is None:
        raise ValueError("патч не найден на Диске D (или Диск D не ответил): " + name)
    if len(raw) > MAX_JSON_BYTES:
        raise ValueError("JSON патча > 64 КБ (контракт очереди)")
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        raise ValueError("некорректный JSON патча: " + str(e)[:120]) from e
    if not isinstance(data, dict):
        raise ValueError("патч должен быть JSON-объектом")
    pid = str(data.get("id") or name[:-5])
    diff_text = str(data.get("diff") or "")
    files = data.get("files") if isinstance(data.get("files"), list) else []
    plan: List[Dict[str, Any]] = []
    problems: List[str] = []

    if diff_text:
        # проверить пути из заголовков --- a/<path> / +++ b/<path>
        import re as _re
        diff_paths = set()
        for m in _re.finditer(r"^(?:---|\+\+\+) [ab]/(.+)$", diff_text, _re.M):
            diff_paths.add(m.group(1).strip())
        for rel in sorted(diff_paths):
            target = _safe_patch_path(rel)
            if target is None:
                problems.append("путь вне белого списка: " + rel)
            else:
                plan.append({"path": rel, "exists": target.exists()})
        if not diff_paths:
            problems.append("в diff нет заголовков --- a/... +++ b/...")
        if len(diff_text.encode("utf-8")) > MAX_JSON_BYTES:
            problems.append("diff больше 64 КБ")
    elif files:
        for f in files:
            if not isinstance(f, dict):
                problems.append("элемент files не объект")
                continue
            rel = str(f.get("path") or "")
            target = _safe_patch_path(rel)
            if target is None:
                problems.append("путь вне белого списка: " + (rel or "пусто"))
                continue
            content = f.get("content")
            if not isinstance(content, str):
                problems.append("нет content для " + rel)
                continue
            plan.append({"path": rel, "exists": target.exists(),
                         "bytes": len(content.encode("utf-8")),
                         "old_bytes": target.stat().st_size if target.exists() else 0})
    else:
        problems.append("патч пуст: нужен diff или files")

    if problems:
        return {"ok": False, "id": pid, "file": name, "confirm": bool(confirm),
                "problems": problems, "plan": plan,
                "message": "Патч отклонён проверкой: " + "; ".join(problems[:4])}

    # dry-run diff: patch --dry-run (если есть утилита patch)
    dry = None
    if diff_text and not confirm:
        try:
            p = subprocess.run(["patch", "-p1", "--dry-run", "--batch", "--forward"],
                               input=diff_text, text=True, capture_output=True,
                               cwd=str(BASE), timeout=15)
            dry = {"rc": p.returncode, "out": (p.stdout or "")[-600:], "err": (p.stderr or "")[-400:]}
            if p.returncode != 0:
                return {"ok": False, "id": pid, "file": name, "confirm": False, "dry_run": dry,
                        "plan": plan, "problems": ["diff не применим (dry-run не прошёл)"],
                        "message": "Патч не применим к текущему дереву (dry-run)."}
        except FileNotFoundError:
            dry = {"rc": -2, "err": "утилита patch не найдена"}
        except Exception as e:  # noqa: BLE001
            dry = {"rc": -1, "err": str(e)[:160]}

    if not confirm:
        return {"ok": True, "id": pid, "file": name, "confirm": False, "dry_run": dry,
                "plan": plan, "message": "Проверка пройдена; для применения нужен confirm=true."}

    backup_root = BASE / "data" / "backups" / PATCH_BACKUP_DIRNAME / time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    applied: List[str] = []
    try:
        if diff_text:
            # бэкап затрагиваемых файлов
            import re as _re
            for m in _re.finditer(r"^\+\+\+ [ab]/(.+)$", diff_text, _re.M):
                target = _safe_patch_path(m.group(1))
                if target and target.exists():
                    b = backup_root / m.group(1).strip()
                    b.parent.mkdir(parents=True, exist_ok=True)
                    b.write_bytes(target.read_bytes())
            p = subprocess.run(["patch", "-p1", "--batch", "--forward"],
                               input=diff_text, text=True, capture_output=True,
                               cwd=str(BASE), timeout=20)
            if p.returncode != 0:
                return {"ok": False, "id": pid, "file": name, "confirm": True,
                        "message": "patch не применился: " + ((p.stderr or p.stdout or "")[-400:]),
                        "plan": plan}
            applied = sorted({m.group(1).strip() for m in _re.finditer(r"^\+\+\+ [ab]/(.+)$", diff_text, _re.M)})
        else:
            for f in files:
                rel = str(f.get("path") or "")
                target = _safe_patch_path(rel)
                assert target is not None
                if target.exists():
                    b = backup_root / rel
                    b.parent.mkdir(parents=True, exist_ok=True)
                    b.write_bytes(target.read_bytes())
                target.parent.mkdir(parents=True, exist_ok=True)
                tmp = target.with_name(target.name + ".tmp-" + uuid.uuid4().hex[:6])
                tmp.write_text(str(f.get("content") or ""), encoding="utf-8")
                os.replace(tmp, target)
                applied.append(rel)
    except Exception as e:  # noqa: BLE001
        _add_event("patch_apply", pid, f"ошибка применения {name}: {e}", "error")
        return {"ok": False, "id": pid, "file": name, "confirm": True,
                "message": "ошибка применения: " + str(e)[:300]}

    _add_event("patch_apply", pid, f"применён патч {name}: {', '.join(applied)}", "ok")
    _clear_cache()
    return {"ok": True, "id": pid, "file": name, "confirm": True, "applied": applied,
            "backup_dir": str(backup_root) if backup_root.exists() else "",
            "message": "Патч применён: " + ", ".join(applied) +
                       ". Бэкап старых файлов: " + (str(backup_root) if backup_root.exists() else "не требовался")}


# ── дежурный пакет заданий: работа при отсутствии Русла ───────────────────
def _inbox_packages(cap: Optional[Path] = None) -> List[Dict[str, Any]]:
    inbox = inbox_dir(cap)
    names = _call_timeout(
        lambda: sorted(f for f in os.listdir(str(inbox)) if f.endswith(".json"))
        if inbox.exists() else [], 5.0, [])
    out: List[Dict[str, Any]] = []
    for n in names:
        d = _call_timeout(lambda n=n: _read_json(inbox / n), 4.0, None)
        if d:
            out.append(d)
    return out


def _already_queued(task_key: str, kind: str) -> bool:
    for p in _inbox_packages():
        if p.get("kind") != kind:
            continue
        pl = p.get("payload") if isinstance(p.get("payload"), dict) else {}
        if str(pl.get("task") or "") == task_key:
            return True
    return False


def duty_pack(include_teach: bool = True) -> Dict[str, Any]:
    """Пакет заданий команде: наполнение баз, помощь проекту, правки, дежурство."""
    created: List[Dict[str, Any]] = []
    skipped: List[str] = []

    def _add(key: str, kind: str, question: str, payload: Dict[str, Any],
             priority: str = "normal", deadline_s: int = 600) -> None:
        if _already_queued(key, kind):
            skipped.append(f"{kind}:{key} (уже в очереди)")
            return
        try:
            res = send_task(kind=kind, question=question, payload=payload,
                            priority=priority, deadline_s=deadline_s,
                            origin="matryoshka4-hub:8200")
            created.append({"id": res.get("id"), "kind": kind, "file": res.get("file"),
                            "title": payload.get("title") or key})
        except Exception as e:  # noqa: BLE001
            skipped.append(f"{kind}:{key} — ошибка: {str(e)[:120]}")

    if include_teach:
        try:
            t = teach()
            created.append({"id": (t.get("task") or {}).get("id"), "kind": "teach",
                            "file": (t.get("task") or {}).get("file"),
                            "title": "Наставление Командиру (управление командой, патчи, дежурство)"})
        except Exception as e:  # noqa: BLE001
            skipped.append("teach — ошибка: " + str(e)[:120])

    _add(
        "knowledge_fill", "knowledge",
        "НАПОЛНЕНИЕ БАЗ (Матрёшка-4). Собери проверенные сведения о проекте и запиши их в "
        "свои постоянные базы на Диске D: persona_and_memory/4_episodic_memory.jsonl, "
        "persona_and_memory/3_procedural_rules.jsonl, surreal_knowledge.db, "
        "amber_rooms_knowledge.duckdb. Источники: AGENTS.md (правила/язык/полноценность/"
        "осмотр 10 минут/журнал событий), каталог модулей core/hub/module_catalog.json (84), "
        "реестр органов self_body_map (86), docs/ПЛАН-ТЕСТОВ-ПРОЕКТА.md, "
        "ПЛАН-СТРАНИЦЫ-НАСТРОЕК-МОДУЛЕЙ.md §6 (светлая палитра #f8fafc), "
        "ПЛАН-СОСТЫКИВАНИЯ-ЧТО-СДЕЛАНО-И-ЧТО-ПЛАНИРУЕТСЯ.md, схема potok_project_map "
        "(164 узла/492 ребра), API организма :8003 и хаба :8200. В базы — только проверенное; "
        "спорное помечай как гипотезу. В ответе: что собрал, сколько записей куда добавил.",
        {"task": "knowledge_fill", "title": "Наполнение баз знаниями о Матрёшке-4",
         "sources": ["AGENTS.md", "module_catalog.json", "self_body_map", "living.db",
                     "potok_project_map", "docs/*"]},
        priority="normal", deadline_s=1800,
    )
    _add(
        "probe", "probe",
        "Проба контура Матрёшки-4: клон main, Пробирник + полный набор тестов "
        "(запуск из matryoshka4 через .venv-m4/bin/python). Верни verdict: число пройденных "
        "стыков/тестов и хвост падения; metrics: время.",
        {"task": "probe", "clone": "main", "suite": "probe+unit",
         "title": "Проба контура проекта"},
        priority="normal", deadline_s=1800,
    )
    _add(
        "module_cards", "build",
        "Помощь сборке окон: в каталоге 84 модуля, в реестре self_body_map 86 — без карточки "
        "в каталоге control_shot и settings_department. Собери по ним сведения (назначение, "
        "API, классы, ссылки, тесты) и подготовь записи карточек; если нужно — оформи как "
        "патч в bridge/patches_from_colab/proposal_<id>.json.",
        {"task": "module_cards", "modules": ["control_shot", "settings_department"],
         "title": "Карточки модулей control_shot и settings_department"},
        priority="normal", deadline_s=900,
    )
    _add(
        "check_install_o2_scope", "build",
        "Помощь сборке: проверка observe/install/check_install.sh даёт 4 ✗ — module_map, "
        "конвейеров 2 вместо ≥3, алерты с webhook, поиск событий. Разбери, что отсутствует, "
        "и верни конкретные шаги настройки OpenObserve (или патч).",
        {"task": "check_install_o2_scope",
         "items": ["module_map", "pipelines>=3", "alerts_webhook", "event_search"],
         "title": "O2-часть check_install.sh"},
        priority="normal", deadline_s=900,
    )
    _add(
        "patch_suite_tails", "patch",
        "ПРЯМАЯ ПРАВКА: разбери два хвоста полного suite — FAIL в "
        "test_bridge_neighbor_expansion и зависание test_platonic_alignment (>600 с). "
        "Причина + минимальный патч. Готовый патч положи в "
        "AMBER_SOCIETY_CAPSULE/bridge/patches_from_colab/proposal_<id>.json "
        "(unified diff или files, JSON ≤ 64 КБ, пути только organism/ core/hub/ docs/ tests/ scripts/). "
        "В summary укажи риск и как проверял.",
        {"task": "patch_suite_tails",
         "tests": ["test_bridge_neighbor_expansion", "test_platonic_alignment"],
         "output": "AMBER_SOCIETY_CAPSULE/bridge/patches_from_colab/proposal_<id>.json",
         "title": "Патч: хвосты suite"},
        priority="normal", deadline_s=1800,
    )
    _add(
        "watch_regulation", "watch",
        "РЕЖИМ АВТОНОМНОЙ ПОДДЕРЖКИ (Русла может не быть рядом): подготовь регламент дежурства "
        "по проекту Матрёшка-4 и запиши его в свои базы. В дежурстве: (1) при задании recover "
        "с диагностикой — разбери, что упало (юниты/порты/ОЗУ/диск), верни пошаговый протокол "
        "восстановления с командами systemctl --user restart; (2) если сбой повторяется — "
        "предложи патч-причину; (3) раз в смену проверяй, что твои базы на Диске D целы "
        "(persona_and_memory, surreal_knowledge.db, amber_rooms_knowledge.duckdb); "
        "(4) не имитируй починку — помечай «требует действий пользователя». "
        "Ответь: регламент принят, состав команды, чек-лист дежурного.",
        {"task": "watch_regulation", "title": "Регламент автономного дежурства",
         "checklist": ["recover-диагностика", "протокол восстановления",
                       "повторный сбой → патч", "целостность баз на Диске D"]},
        priority="normal", deadline_s=600,
    )
    _add_event("duty_pack", "commander", f"создано {len(created)}, пропущено {len(skipped)}",
               ",".join(x.get("id") or "" for x in created)[:500])
    _clear_cache()
    return {"ok": True, "created": created, "skipped": skipped,
            "message": f"Пакет заданий: создано {len(created)}, пропущено {len(skipped)}."}


# ── автосторож: следит за портами/юнитами и зовёт команду при сбое ────────
def duty_tick(ports: Optional[List[int]] = None,
              check_interval: float = 300.0, alert_every: float = 1800.0,
              do_sync: bool = False) -> Dict[str, Any]:
    now = _now()
    DUTY_STATE["last_check"] = now
    # 1) подтянуть ответы команды в Cozo (обычно это делает отдельный поток
    #    синхронизации; здесь — только по явному запросу do_sync=True)
    sync_info: Dict[str, Any] = {"ok": False}
    if do_sync:
        try:
            sync_info = sync_replies()
        except Exception as e:  # noqa: BLE001
            sync_info = {"ok": False, "error": str(e)[:120]}
    # 2) проверить ключевые порты и упавшие юниты
    watch_ports = list(ports) if ports is not None else [8003, 8200]
    down = [p for p in watch_ports if not _tcp_open("127.0.0.1", p, 0.25)]
    failed = _failed_units()
    parts = []
    if down:
        parts.append("порты: " + ", ".join(str(p) for p in down))
    if failed:
        parts.append("упавшие юниты: " + ", ".join(failed))
    problem = "; ".join(parts)
    DUTY_STATE["problem"] = problem
    alert: Dict[str, Any] = {}
    if problem and (now - float(DUTY_STATE.get("last_alert") or 0.0)) >= alert_every:
        has_recover = any(p.get("kind") == "recover" for p in _inbox_packages())
        if not has_recover:
            try:
                r = recover(symptom="Автосторож :8003: " + problem)
                alert = {"task_id": (r.get("task") or {}).get("id"), "symptom": problem}
                DUTY_STATE["last_alert"] = now
            except Exception as e:  # noqa: BLE001
                alert = {"error": str(e)[:160]}
        else:
            alert = {"skipped": "recover-задание уже в очереди"}
    out = {"ok": True, "ts": now, "iso": _iso(now), "problem": problem,
           "down_ports": down, "failed_units": failed, "alert": alert,
           "sync": {"done": sync_info.get("done"), "taken": sync_info.get("taken")}}
    _clear_cache()
    return out


def start_duty_loop(interval: float = 60.0, alert_every: float = 1800.0) -> None:
    """Фоновый поток в организме: синхронизация ответов + автосторож.

    Включается, если задан env M4_COLAB_DUTY (по умолчанию в организме — «1»;
    для тестов/CLI — «0»). Вызывается из neural_mesh.py.
    """
    if DUTY_STATE.get("thread") is not None:
        return
    fl = str(os.environ.get("M4_COLAB_DUTY", "1")).strip().lower()
    if fl in ("0", "false", "no", "off"):
        DUTY_STATE["enabled"] = False
        return
    DUTY_STATE["enabled"] = True

    def _sync_loop():
        # синхронизация ответов команды в Cozo — в своём потоке, чтобы залипший
        # на FUSE вызов не останавливал сторож портов
        time.sleep(6.0)
        while True:
            if not _SYNC_BUSY.is_set():
                _SYNC_BUSY.set()
                try:
                    sync_replies()
                except Exception:
                    pass
                finally:
                    _SYNC_BUSY.clear()
            time.sleep(30.0)

    def _watch_loop():
        # стартовая пауза, чтобы организм успел подняться и API ответил
        time.sleep(10.0)
        while True:
            try:
                duty_tick(check_interval=interval, alert_every=alert_every, do_sync=False)
            except Exception as e:  # noqa: BLE001
                DUTY_STATE["problem"] = "ошибка сторожа: " + str(e)[:160]
            time.sleep(max(5.0, float(interval)))

    th_sync = threading.Thread(target=_sync_loop, name="colab-hq-sync", daemon=True)
    th_watch = threading.Thread(target=_watch_loop, name="colab-hq-duty", daemon=True)
    DUTY_STATE["thread"] = th_watch
    DUTY_STATE["thread_sync"] = th_sync
    th_sync.start()
    th_watch.start()


# ── аварийная поддержка и восстановление ─────────────────────────────────
def _recovery_protocol(diag: Dict[str, Any], task_id: str) -> List[str]:
    steps: List[str] = []
    failed = diag.get("failed_units") or []
    dead = diag.get("dead_ports") or []
    if failed:
        steps.append("Упавшие юниты: " + ", ".join(failed)
                     + ". Перезапуск: systemctl --user restart <unit> (или кнопкой на странице).")
    if dead:
        steps.append("Не отвечают порты: " + ", ".join(dead)
                     + ". Проверьте службу: systemctl --user status <unit>; журнал: "
                       "journalctl --user -u <unit> -n 30 --no-pager.")
    if not failed and not dead:
        steps.append("Все проверенные службы и порты отвечают — сбой мог быть кратковременным; "
                     "проверьте symptom и последние ответы команды.")
    steps.append(f"Задание recover уже в очереди на Диске D (id {task_id}). Когда Colab на связи, "
                 "Командир его подхватит; ответ появится в outbox_to_laptop/reply_…json — "
                 "нажмите «Синхронизировать ответы».")
    steps.append("Если хаб :8200 недоступен — откройте страницу организма :8003 напрямую; "
                 "перезапуск хаба: systemctl --user restart matryoshka4-hub; "
                 "организма: systemctl --user restart matryoshka4-organism.")
    return steps


def recover(symptom: str = "") -> Dict[str, Any]:
    symptom = str(symptom or "").strip()
    diag = diagnose_system()
    failed = diag.get("failed_units") or []
    dead = diag.get("dead_ports") or []
    question = (
        "АВАРИЙНЫЙ ВЫЗОВ (поддержка и восстановление). Симптом: "
        f"{symptom or 'не указан'}. Диагностика ноутбука: упавшие юниты: "
        f"{', '.join(failed) or 'нет'}; не отвечают порты: {', '.join(dead) or 'нет'}; "
        f"ОЗУ свободно {diag.get('mem', {}).get('available_gb')} ГБ; "
        f"диск / свободно {diag.get('disk', {}).get('free_gb')} ГБ. "
        "Разбери диагностику (payload.diagnostics) и верни пошаговый протокол восстановления: "
        "что упало, что перезапустить, что проверить; укажи команды."
    )
    res = send_task(kind="recover", question=question,
                    payload={"task": "recover", "symptom": symptom, "diagnostics": diag},
                    priority="high", deadline_s=300, origin="matryoshka4-hub:8200")
    protocol = _recovery_protocol(diag, res.get("id", ""))
    _add_event("recover", symptom or "system", "; ".join(protocol)[:1500], res.get("id", ""))
    return {"ok": True, "task": res, "diagnostics": diag, "protocol": protocol}


def restart_unit(unit: str) -> Dict[str, Any]:
    unit = str(unit or "").strip()
    if unit not in ALLOWED_UNITS:
        raise ValueError("служба не в белом списке: " + (unit or "пусто"))
    cmd = f"sleep 1; exec systemctl --user restart {shlex.quote(unit)}"
    subprocess.Popen(["/bin/bash", "-c", cmd], stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    _add_event("restart_unit", unit, "отложенный перезапуск через 1 с", "scheduled")
    _clear_cache()
    return {"ok": True, "unit": unit,
            "message": f"Перезапуск {unit} запланирован через 1 с; обновите страницу."}


# ── Flask blueprint ──────────────────────────────────────────────────────
colab_hq_bp = Blueprint("colab_hq", __name__)


@colab_hq_bp.route("/api/colab_hq/status", methods=["GET"])
def api_status():
    fresh = request.args.get("fresh", "") in ("1", "true", "yes")
    try:
        return jsonify(status(fresh=fresh))
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)[:300]}), 500


@colab_hq_bp.route("/api/colab_hq/manual", methods=["GET"])
def api_manual():
    return jsonify({"ok": True, "title": "Наставление Командиру: управление командой и помощь Матрёшке-4",
                    "file": MANUAL_FILENAME, "text": manual_text()})


@colab_hq_bp.route("/api/colab_hq/teach", methods=["POST"])
def api_teach():
    try:
        return jsonify(teach())
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)[:300]}), 500


@colab_hq_bp.route("/api/colab_hq/send", methods=["POST"])
def api_send():
    d = request.get_json(silent=True) or {}
    try:
        res = send_task(
            kind=d.get("kind", "question"),
            question=d.get("question") or d.get("text") or "",
            payload=d.get("payload") if isinstance(d.get("payload"), dict) else {},
            target=d.get("target", "commander"),
            priority=d.get("priority", "normal"),
            deadline_s=d.get("deadline_s", 120),
            origin=d.get("origin", "matryoshka4-hub:8200"),
            max_bytes=d.get("max_bytes", 0),
            task_id=d.get("id"),
        )
        return jsonify(res)
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)[:300]}), 500


@colab_hq_bp.route("/api/colab_hq/sync", methods=["POST"])
def api_sync():
    try:
        return jsonify(sync_replies())
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)[:300]}), 500


@colab_hq_bp.route("/api/colab_hq/tasks", methods=["GET"])
def api_tasks():
    try:
        limit = int(request.args.get("limit", "30"))
    except Exception:
        limit = 30
    return jsonify({"ok": True, "tasks": list_tasks(limit=limit)})


@colab_hq_bp.route("/api/colab_hq/targets", methods=["GET"])
def api_targets():
    try:
        return jsonify(build_targets())
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)[:300]}), 500


@colab_hq_bp.route("/api/colab_hq/recover", methods=["POST"])
def api_recover():
    d = request.get_json(silent=True) or {}
    try:
        return jsonify(recover(symptom=d.get("symptom", "")))
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)[:300]}), 500


@colab_hq_bp.route("/api/colab_hq/restart_unit", methods=["POST"])
def api_restart_unit():
    d = request.get_json(silent=True) or {}
    try:
        return jsonify(restart_unit(d.get("unit", "")))
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)[:300]}), 500


@colab_hq_bp.route("/api/colab_hq/duty_pack", methods=["POST"])
def api_duty_pack():
    d = request.get_json(silent=True) or {}
    try:
        return jsonify(duty_pack(include_teach=d.get("include_teach", True) is not False))
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)[:300]}), 500


@colab_hq_bp.route("/api/colab_hq/patches", methods=["GET"])
def api_patches():
    try:
        limit = int(request.args.get("limit", "30"))
    except Exception:
        limit = 30
    return jsonify({"ok": True, "dir": str(patches_dir()), "allowed_prefixes": list(ALLOWED_PATCH_PREFIXES),
                    "patches": _call_timeout(lambda: list_patches(limit=limit), 6.0, []),
                    "note": "Патч применяется только с confirm=true (кнопка «Проверить и применить»)."})


@colab_hq_bp.route("/api/colab_hq/apply_patch", methods=["POST"])
def api_apply_patch():
    d = request.get_json(silent=True) or {}
    try:
        return jsonify(apply_patch(name=d.get("file") or d.get("name") or "",
                                   confirm=bool(d.get("confirm"))))
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)[:300]}), 500


@colab_hq_bp.route("/api/colab_hq/events", methods=["GET"])
def api_events():
    try:
        limit = int(request.args.get("limit", "30"))
    except Exception:
        limit = 30
    return jsonify({"ok": True, "events": list_events(limit=limit)})
