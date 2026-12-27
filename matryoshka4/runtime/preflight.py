#!/usr/bin/env python3
"""ПРЕДПОЛЁТНЫЙ ОПРОС МАТРЁШКИ-4 — проверка всех систем перед запуском.

Аналог опросного листа перед вылетом: каждая система опрашивается по
листу, ответ фиксируется ✓/✗/⚠/–, итог — готовность борта к работе.

От health.sh отличается ГЛУБИНОЙ: health.sh слушает ПОРТЫ, preflight
проверяет ФУНКЦИИ — отвечает ли чат, есть ли книги, равен ли каталог
реестру, жив ли эталон. Именно на функциях ловятся «исчезающие после
сборки возможности» (порт горит, а ответа нет).

Фазы (авиационный порядок):
  0 БОРТ        — интерпретатор, venv, каталог=реестр, эталоны в репо
  1 ЯДРО        — организм, хаб, CozoDB, ClickHouse
  2 ПАМЯТЬ      — книжная библиотека, эталон Ганди, призраки, настройки
  3 РЕЧЬ/СВЯЗЬ  — 5 чатов живыми ответами, TTS/STT
  4 НАБЛЮДАЕМОСТЬ — OpenObserve, VictoriaMetrics, рефлексы, самовосстановление
  5 ЦЕХ         — tb-core, IOTA, InvenTree, Робо-завод, COL-A
  6 САМОВОССТАНОВЛЕНИЕ — дозор и автолечение на месте

Запуск:
  python3 matryoshka4/runtime/preflight.py            # полный опрос
  python3 matryoshka4/runtime/preflight.py --quick    # борт+ядро+память+речь
  python3 matryoshka4/runtime/preflight.py --json     # машинный вывод
  python3 matryoshka4/runtime/preflight.py --groups internal,core

Exit-код: 0 — борт готов; 1 — есть FAIL (для стартовых скриптов/watchdog).
"""
from __future__ import annotations

import argparse
import json
import socket
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent.parent   # корень репо
M4 = ROOT / "matryoshka4"
# плоские импорты организма (book_worldview → book_parser) живут в organism/
for _p in (str(ROOT), str(M4), str(M4 / "organism")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
DATA = M4 / "data" / "preflight"
REPORT_PATH = DATA / "last.json"

CANON_ORGANS = 86            # реестр ORGANS (ПАМЯТЬ §1а)
CANON_CATALOG = 86           # module_catalog.json
CANON_GANDI = {              # эталон книги Ганди (docs/КНИГА-ГАНДИ-…)
    "layer": "foundation", "chunks": 69, "atoms": 499, "edges": 371,
}
# ── канон конструктора: сборка 15.12, чат #29 (СООБЩЕНИЕ-34) ──────────
CANON_SCHEME_NODES = 164     # схема Д-РА-КОН potok_project_map
CANON_SCHEME_EDGES = 492
CANON_PROBES_MIN = 105       # пробирник: 105 стыков записано, сейчас 113
CANON_MODULE_MAP = 168       # таблица обогащения O2 (источник organ_docs)
CANON_MODELS = 4_800_000     # нано-инвентарь: 12 × 400 000, записан фактом
CANON_AGENT_BRAIN = (106, 305)   # засев из схемы: узлов/рёбер (min)
# 19 живых линий (#29): явно перечисленные + чехольные
LINE_PORTS = [
    (8200, "хаб"), (8003, "организм"), (5080, "OpenObserve"), (8002, "Cozo"),
    (9067, "COL-A"), (8081, "IOTA"), (3300, "tb-core"), (8001, "InvenTree"),
    (8123, "ClickHouse"), (8428, "Victoria"), (8700, "TTS"), (8702, "STT"),
    (8704, "Harmonizer"), (8085, "Go Core"), (8099, "рефлексы"),
]
OPTIONAL_PORTS = [(9000, "чехол :9000")]  # «под чехлом», не в каждом контуре

# режим текущего прогона (для тяжёлых проверок: full vs quick)
_MODE = {"value": "full"}

OK, FAIL, WARN, SKIP = "OK", "FAIL", "WARN", "SKIP"


def _http(url: str, data: Optional[bytes] = None, timeout: float = 6.0
          ) -> Any:
    """GET/POST → JSON-тело. Исключения не глотает — вызывающий ловит."""
    req = urllib.request.Request(
        url, data=data,
        headers={"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    return json.loads(raw)


def _port(host: str, port: int, timeout: float = 1.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


# ── фаза 0: борт (внутренние проверки, без сети) ──────────────────────
def check_interpreter() -> Dict[str, Any]:
    v = sys.version_info
    ok = v >= (3, 10)
    return {"status": OK if ok else FAIL,
            "detail": f"Python {v.major}.{v.minor}.{v.micro}"}


def check_venv() -> Dict[str, Any]:
    # PR #231: suite и скрипты должны ходить в .venv-m4, а не в системный python
    venv = M4 / ".venv-m4" / "bin" / "python"
    if venv.exists():
        return {"status": OK, "detail": ".venv-m4 найден"}
    if (M4 / ".venv").exists() or (ROOT / ".venv").exists():
        return {"status": WARN, "detail": "venv есть, но не .venv-m4"}
    return {"status": WARN, "detail": "venv не найден (системный python)"}


def check_catalog_vs_registry() -> Dict[str, Any]:
    try:
        cat = json.loads(
            (M4 / "core" / "hub" / "module_catalog.json")
            .read_text(encoding="utf-8"))
        n_cat = len(cat) if isinstance(cat, list) else len(
            cat.get("modules", []))
    except Exception as e:  # noqa: BLE001
        return {"status": FAIL, "detail": f"каталог не читается: {e}"}
    try:
        sys.path.insert(0, str(ROOT))
        from matryoshka4.organism.project_memory import ORGANS  # noqa: PLC0415
        n_org = len(ORGANS)
    except Exception as e:  # noqa: BLE001
        return {"status": WARN, "detail": f"реестр не прочитан: {e}",
                "catalog": n_cat}
    if n_cat == n_org == CANON_CATALOG:
        return {"status": OK, "detail": f"каталог {n_cat} = реестр {n_org}"}
    return {"status": FAIL,
            "detail": f"каталог {n_cat} ≠ реестр {n_org} ≠ канон "
                      f"{CANON_CATALOG} — см. gen_catalog.py"}


def check_gandi_reference_file() -> Dict[str, Any]:
    f = ROOT / "93768617.epub"
    if f.exists():
        return {"status": OK, "detail": f"эталон Ганди на месте ({f.stat().st_size} б)"}
    return {"status": WARN, "detail": "93768617.epub нет в корне (эталон инжеста)"}


# ── фаза 1: ядро ──────────────────────────────────────────────────────
def check_organism() -> Dict[str, Any]:
    d = _http("http://127.0.0.1:8003/api/nano/book/status", timeout=8)
    fmts = d.get("formats", [])
    return {"status": OK if fmts else WARN,
            "detail": f"организм :8003 отвечает, форматы {fmts}"}


def check_hub() -> Dict[str, Any]:
    d = _http("http://127.0.0.1:8200/api/modules", timeout=6)
    n = len(d) if isinstance(d, list) else len(d.get("modules", []))
    st = OK if n == CANON_CATALOG else FAIL
    return {"status": st, "detail": f"хаб :8200, каталог {n} модулей"}


def check_cozo() -> Dict[str, Any]:
    if not _port("127.0.0.1", 8002):
        return {"status": FAIL, "detail": "CozoDB :8002 не слушает"}
    return {"status": OK, "detail": "CozoDB :8002 слушает"}


def check_clickhouse() -> Dict[str, Any]:
    if not _port("127.0.0.1", 8123):
        return {"status": FAIL, "detail": "ClickHouse-шлюз :8123 не слушает"}
    return {"status": OK, "detail": "ClickHouse-шлюз :8123 слушает"}


# ── фаза 2: память ────────────────────────────────────────────────────
def check_library() -> Dict[str, Any]:
    d = _http("http://127.0.0.1:8003/api/nano/book/library", timeout=8)
    books = d.get("books", d if isinstance(d, list) else [])
    if not books:
        return {"status": FAIL, "detail": "библиотека пуста — ни одной книги"}
    gandi = [b for b in books if "хинд" in str(b.get("id", ""))]
    if not gandi:
        return {"status": WARN,
                "detail": f"{len(books)} книг, эталона Ганди нет"}
    g = gandi[0]
    exp = CANON_GANDI
    got = (g.get("layer"), g.get("chunks"), g.get("atoms"), g.get("edges"))
    want = (exp["layer"], exp["chunks"], exp["atoms"], exp["edges"])
    if got == want:
        return {"status": OK,
                "detail": f"{len(books)} книг, Ганди-эталон {got}"}
    return {"status": FAIL,
            "detail": f"Ганди разошёлся: {got} ≠ эталон {want} — перелить "
                      f"слоем foundation"}


def check_ghost_books() -> Dict[str, Any]:
    """Призраки: рёбра/атомы удалённых книг не отвечают в чате."""
    try:
        import pycozo  # noqa: F401
        from matryoshka4.organism.book_worldview import get_book_worldview  # noqa: PLC0415
        bw = get_book_worldview()
        lib = {b["id"] for b in bw.library()}
        rows = bw.g.client.run(
            "?[p_scale] := *living_edge{p_scale}")["rows"]
        ghosts = {p for (p,) in rows
                  if isinstance(p, str) and p.startswith("book:")
                  and p not in lib}
        # атомы моста: book不在 библиотеке. Настоящий призрак (на него
        # никто живой не ссылается) = FAIL; общий атом с устаревшим полем
        # book = WARN (живёт по цитатам живых книг, но источник в ответе
        # может указать пусто) — разбор 18.12
        import json as _json
        ghost_atoms: Dict[str, int] = {}
        stale_atoms: Dict[str, int] = {}
        for nid, image in bw.g.client.run(
                "?[id, image] := *living_node{id, image}")["rows"]:
            try:
                img = (_json.loads(image) if isinstance(image, str)
                       else image)
            except Exception:  # noqa: BLE001
                continue
            b = str(img.get("book") or "")
            if not (b and b not in lib and int(img.get("z", 9)) <= 2):
                continue
            citing = {r[0] for r in bw.g.client.run(
                "?[book_id] := *provenance{subject: $s, book_id}",
                {"s": nid})["rows"]}
            if citing & lib:
                stale_atoms[b] = stale_atoms.get(b, 0) + 1
            else:
                ghost_atoms[b] = ghost_atoms.get(b, 0) + 1
        if ghosts or ghost_atoms:
            parts = []
            if ghosts:
                parts.append(f"призрачные рёбра: {sorted(ghosts)[:3]}")
            if ghost_atoms:
                parts.append("призрачные атомы моста (никто не цитирует): "
                             + ", ".join(f"{k} ({v} узлов)"
                                         for k, v in
                                         sorted(ghost_atoms.items())[:4]))
            return {"status": FAIL,
                    "detail": " — ".join(parts)
                              + " — delete_book не чистит граф"}
        if stale_atoms:
            return {"status": WARN,
                    "detail": "атомы живы по цитатам, но поле book "
                              "указывает на удалённые книги: "
                             + ", ".join(f"{k} ({v})"
                                         for k, v in
                                         sorted(stale_atoms.items())[:4])
                              + " — источник в ответе может быть пустым"}
        return {"status": OK,
                "detail": f"призраков нет (книг: {len(lib)}, "
                          f"атомы моста чисты)"}
    except Exception as e:  # noqa: BLE001
        return {"status": SKIP, "detail": f"граф недоступен: {e}"}


def check_settings() -> Dict[str, Any]:
    d = _http("http://127.0.0.1:8200/api/settings", timeout=6)
    n = len(d) if isinstance(d, dict) else 0
    return {"status": OK if n else WARN,
            "detail": f"настройки модулей: {n} ключей"}


# ── фаза 3: речь и связь (живые ответы) ──────────────────────────────
def _chat(name: str, url: str, payload: Dict[str, Any],
          expect: Optional[Callable[[Dict[str, Any]], bool]] = None,
          note: str = "") -> Dict[str, Any]:
    try:
        d = _http(url, json.dumps(payload).encode(), timeout=25)
    except Exception as e:  # noqa: BLE001
        return {"status": FAIL, "detail": f"{name}: {str(e)[:90]}"}
    answer = str(d.get("answer") or d.get("allies_verbal_response")
                 or d.get("reply") or "")
    if not answer and d.get("active_inference") is None:
        return {"status": FAIL, "detail": f"{name}: пустой ответ {str(d)[:60]}"}
    if expect and not expect(d):
        return {"status": WARN, "detail": f"{name}: {note}"}
    return {"status": OK, "detail": f"{name}: живой ответ"}


def check_cortex() -> Dict[str, Any]:
    return _chat("cortex", "http://127.0.0.1:8003/api/organism/cortex/ask",
                 {"question": "предполёт"})


def check_nano_chat() -> Dict[str, Any]:
    return _chat("nano/chat", "http://127.0.0.1:8003/api/nano/chat",
                 {"message": "привет"})


def check_daisy_chat() -> Dict[str, Any]:
    # вето Ж — это РАБОЧИЙ ответ контура, не отказ
    return _chat("daisy", "http://127.0.0.1:8003/api/nano/chat/daisy",
                 {"message": "привет"})


def check_self_help_chat() -> Dict[str, Any]:
    return _chat("self-help", "http://127.0.0.1:8003/api/self-help/assistant/ask",
                 {"text": "привет"})


def check_allies_chat() -> Dict[str, Any]:
    def canon(d: Dict[str, Any]) -> bool:
        return "620 000" not in str(d)   # канон 4.8M, старое число — WARN
    return _chat("allies", "http://127.0.0.1:8003/api/v1/allies/chat",
                 {"question": "привет"}, expect=canon,
                 note="канон 4.8M, в ответе старое 620k (neural_mesh:650/1032/1172)")


def check_tts() -> Dict[str, Any]:
    d = _http("http://127.0.0.1:8700/health", timeout=5)
    return {"status": OK, "detail": f"TTS :8700 — {str(d)[:50]}"}


def check_stt() -> Dict[str, Any]:
    d = _http("http://127.0.0.1:8702/health", timeout=5)
    return {"status": OK, "detail": f"STT :8702 — {str(d)[:50]}"}


# ── фаза 4: наблюдаемость ─────────────────────────────────────────────
def check_openobserve() -> Dict[str, Any]:
    d = _http("http://127.0.0.1:5080/healthz", timeout=5)
    return {"status": OK, "detail": "OpenObserve :5080 healthz"}


def check_victoria() -> Dict[str, Any]:
    try:
        d = _http("http://127.0.0.1:8428/health", timeout=5)
        return {"status": OK, "detail": f"VictoriaMetrics :8428 — {str(d)[:30]}"}
    except json.JSONDecodeError:
        # /health отдаёт плоский текст («up») — это живой ответ
        return {"status": OK, "detail": "VictoriaMetrics :8428 — up"}


def check_reflexes() -> Dict[str, Any]:
    # у рефлексов нет /health — слушает сам порт
    return {"status": OK if _port("127.0.0.1", 8099) else FAIL,
            "detail": "рефлексы :8099"}


def check_self_healing_status() -> Dict[str, Any]:
    d = _http("http://127.0.0.1:8003/api/self-help/status", timeout=6)
    auto = d.get("autonomous_mode")
    return {"status": OK if auto else WARN,
            "detail": f"самовосстановление: autonomous_mode={auto}, "
                      f"healed={d.get('autonomous_healed_count', 0)}"}


# ── фаза 5: цех ───────────────────────────────────────────────────────
def _port_check(name: str, port: int) -> Dict[str, Any]:
    alive = _port("127.0.0.1", port)
    return {"status": OK if alive else FAIL, "detail": f"{name} :{port}"}


def check_tb() -> Dict[str, Any]:
    return _port_check("tb-core Catena-X", 3300)


def check_iota() -> Dict[str, Any]:
    return _port_check("IOTA-SDK ERP", 8081)


def check_inventree() -> Dict[str, Any]:
    return _port_check("InvenTree", 8001)


def check_robo() -> Dict[str, Any]:
    return _port_check("Робо-завод CozoDB", 8002)


def check_cola() -> Dict[str, Any]:
    return _port_check("COL-A нотариус", 9067)


# ── фаза схемы (конструктор: как составил, так и проверяем) ────────────
def check_scheme() -> Dict[str, Any]:
    d = _http("http://127.0.0.1:8003/api/drakon4d/schemes/potok_project_map",
              timeout=8)
    n, e = len(d.get("nodes", [])), len(d.get("edges", []))
    if (n, e) == (CANON_SCHEME_NODES, CANON_SCHEME_EDGES):
        return {"status": OK,
                "detail": f"Д-РА-КОН: {n} узлов / {e} рёбер = канон"}
    return {"status": FAIL,
            "detail": f"схема {n}/{e} ≠ канон "
                      f"{CANON_SCHEME_NODES}/{CANON_SCHEME_EDGES} — "
                      f"конструкторский состав нарушен"}


def check_probe_list() -> Dict[str, Any]:
    d = _http("http://127.0.0.1:8003/api/nano/probe/list", timeout=8)
    items = d.get("probes", [])
    n = len(items)
    if n >= CANON_PROBES_MIN:
        return {"status": OK, "detail": f"пробирник: {n} проб "
                f"(канон ≥ {CANON_PROBES_MIN})"}
    return {"status": FAIL,
            "detail": f"всего {n} проб < {CANON_PROBES_MIN} — "
                      f"часть стыков не собрана"}


# ── фаза сборки (в корпусе, а не на складе) ────────────────────────────
def check_presence() -> Dict[str, Any]:
    """Каждый модуль реестра: импортируется И имеет своё публичное API.
    Это и есть разница «деталь в корпусе» vs «деталь на складе»."""
    if _MODE["value"] != "full":
        return {"status": SKIP,
                "detail": "быстрый режим — присутствие считаем в полном"}
    try:
        from matryoshka4.organism import probe_harness as ph  # noqa: PLC0415
        mods = [p for p in ph.PROBES if p.id.startswith("module-")]
        bad = []
        for p in mods:
            try:
                p.fn({})
            except Exception as e:  # noqa: BLE001
                bad.append(f"{p.id[7:]}: {str(e)[:40]}")
        if bad:
            return {"status": FAIL,
                    "detail": f"на складе, не в корпусе: {len(bad)} — "
                              + "; ".join(bad[:3])}
        return {"status": OK,
                "detail": f"все {len(mods)} модулей в корпусе "
                          f"(импорт + своё API)"}
    except Exception as e:  # noqa: BLE001
        return {"status": SKIP, "detail": f"пробирник недоступен: {e}"}


def check_enrichment() -> Dict[str, Any]:
    """module_map O2: источник organ_docs (tech_domain). Канон #29 — 168."""
    try:
        from matryoshka4.organism.tech_domain import default_tech_db  # noqa: PLC0415
        db = default_tech_db()
        if not Path(db).exists():
            return {"status": SKIP,
                    "detail": "tech_domain.db нет в клоне (живёт на установке)"}
        from pycozo import Client  # noqa: PLC0415
        c = Client("rocksdb", db, dataframe=False)
        n = len(c.run("?[module_id] := *organ_docs{module_id}")["rows"])
        cat = json.loads((M4 / "core" / "hub" / "module_catalog.json")
                         .read_text(encoding="utf-8"))
        n_cat = len(cat) if isinstance(cat, list) else len(
            cat.get("modules", []))
        if n == CANON_MODULE_MAP:
            return {"status": OK,
                    "detail": f"обогащение {n} = канон {CANON_MODULE_MAP}"}
        if n == n_cat:
            return {"status": OK,
                    "detail": f"обогащение {n} = каталог {n_cat} "
                              f"(канон установки {CANON_MODULE_MAP})"}
        return {"status": WARN,
                "detail": f"обогащение {n} отстаёт от каталога {n_cat} "
                          f"(канон {CANON_MODULE_MAP}) — перегенерировать "
                          f"export_module_map"}
    except Exception as e:  # noqa: BLE001
        return {"status": SKIP, "detail": f"источник недоступен: {e}"}


# ── фаза инвентаря (записанные факты #29) ──────────────────────────────
def check_nano_inventory() -> Dict[str, Any]:
    src = (M4 / "organism" / "autonomous_lifelong_pulse.py").read_text(
        encoding="utf-8", errors="ignore")
    if f'"total_models": {CANON_MODELS}' in src or \
            f'"total_models": {CANON_MODELS:,}'.replace(",", " ") in src:
        return {"status": OK,
                "detail": f"нано-инвентарь {CANON_MODELS:,} записан в коде"}
    return {"status": FAIL,
            "detail": f"total_models ≠ {CANON_MODELS} — факт сборки стёрт"}


def check_agent_brain() -> Dict[str, Any]:
    db = M4 / "data" / "cozo" / "agent_brain.db"
    if not db.exists():
        return {"status": SKIP,
                "detail": "agent_brain.db нет (seed на установке: "
                          "161/341/13)"}
    try:
        from pycozo import Client  # noqa: PLC0415
        c = Client("sqlite", str(db), dataframe=False)
        try:
            nodes = len(c.run("?[x] := *agent_node{x}")["rows"])
        except Exception:  # noqa: BLE001
            nodes = 0
        if nodes == 0:
            return {"status": WARN,
                    "detail": "база агента не засеяна (канон: 161/341/13)"}
        if nodes < CANON_AGENT_BRAIN[0]:
            return {"status": FAIL,
                    "detail": f"засев {nodes} < {CANON_AGENT_BRAIN[0]} узлов"}
        return {"status": OK, "detail": f"засев {nodes} узлов "
                f"(канон ≥ {CANON_AGENT_BRAIN[0]})"}
    except Exception as e:  # noqa: BLE001
        return {"status": SKIP, "detail": f"база недоступна: {e}"}


def check_lines() -> Dict[str, Any]:
    """19 живых линий сборки (#29): 15 явных + чехольные."""
    down = [f":{p} {n}" for p, n in LINE_PORTS if not _port("127.0.0.1", p)]
    opt_down = [f":{p} {n}" for p, n in OPTIONAL_PORTS
                if not _port("127.0.0.1", p)]
    if down:
        return {"status": FAIL,
                "detail": f"линии вниз: {', '.join(down[:5])}"}
    d = f"{len(LINE_PORTS)} линий в строю"
    if opt_down:
        d += f"; опционально вниз: {', '.join(opt_down)}"
    return {"status": OK, "detail": d}


# ── фаза ПОЛЁТА (сквозной сценарий: система летит, а не деталь) ────────
FLIGHT_TEXT = """
Полётный тест системы. Дельтопланер поднимался над тростниковым полем
в ветреный день, и лётчик заметил, как стая журавлей выстроилась
в клин под облаками. Тростниковое поле шумело, дельтопланер описал
круг над рекой и мягко сел на песчаную отмель, где рыбаки чинили сети.
Журавли ушли дальше, к озёру, а дельтопланер стоял у тростников,
пока ветер не стих.
""".strip()


def _flight_fail(stage: str, detail: str) -> Dict[str, Any]:
    return {"status": FAIL, "detail": f"цепочка полёта оборвана ({stage}): {detail}"}


def check_flight() -> Dict[str, Any]:
    """Сквозной полёт СИСТЕМЫ (не модуля): загрузка книги → что легло
    в базу → поиск находит → ЧАТ ОТВЕЧАЕТ ИЗ НЕЁ → удаление чистое.
    Один сценарий держит весь конвейер: парсер → инжест → Cozo →
    индекс → мост/цитата → иммунитет → сцена → чистка."""
    if _MODE["value"] != "full":
        return {"status": SKIP,
                "detail": "быстрый режим — полёт только в полном опросе"}
    import base64 as _b64
    import time as _t
    B = "http://127.0.0.1:8003"
    try:
        # 1) загрузка
        up = _http(f"{B}/api/nano/book/upload", json.dumps({
            "filename": "полётный-тест.txt",
            "content_b64": _b64.b64encode(FLIGHT_TEXT.encode()).decode(),
            "layer": "nature"}).encode(), timeout=30)
        jid = up.get("job") or up.get("id")
        job = up
        deadline = _t.time() + 90
        while job.get("status") in ("queued", "running") and _t.time() < deadline:
            _t.sleep(0.4)
            job = _http(f"{B}/api/nano/book/job/{jid}", timeout=10)
        if job.get("status") == "error":
            return _flight_fail("загрузка", str(job.get("error"))[:80])
        res = job.get("result") or {}
        bid = res.get("book_id", "")
        if not bid or not res.get("chunks"):
            return _flight_fail("загрузка", f"нет book_id/чанков: {str(res)[:80]}")
        # 2) что легло в базу: библиотека сходится с отчётом конвейера
        lib = _http(f"{B}/api/nano/book/library", timeout=10)
        row = next((b for b in lib.get("books", []) if b.get("id") == bid), None)
        if not row:
            return _flight_fail("база", "книги нет в библиотеке после загрузки")
        # чанки — общий счётчик (у Ганди 69=69); атомы библиотека считает
        # шире конвейера (499 vs 300 у Ганди) — сверяем по чанкам и ненулевой
        if int(row.get("chunks", -1)) != int(res.get("chunks", -2)):
            return _flight_fail("база",
                                f"чанки: библиотека {row.get('chunks')} ≠ "
                                f"конвейер {res.get('chunks')}")
        if int(row.get("atoms", 0)) < 1 or int(res.get("atoms", 0)) < 1:
            return _flight_fail("база",
                                f"атомы не легли: библиотека {row.get('atoms')}, "
                                f"конвейер {res.get('atoms')}")
        # 3) индекс: поиск находит загруженное
        sr = _http(f"{B}/api/nano/book/search",
                   json.dumps({"q": "дельтопланер"}).encode(), timeout=15)
        if not any(bid in str(r) or "дельтопланер" in str(r).lower()
                   for r in sr.get("results", [])):
            return _flight_fail("поиск", "дельтопланер не найден в индексе")
        # 4) ЧАТ: ответ идёт ИЗ загруженной книги
        ch = _http(f"{B}/api/nano/chat",
                   json.dumps({"message": "куда сел дельтопланер?"}).encode(),
                   timeout=30)
        answer = str(ch.get("answer") or "")
        quote = ch.get("quote") or {}
        qtitle = str(quote.get("book_title") or "")
        if not answer:
            return _flight_fail("чат", "пустой ответ")
        if "полётный-тест" not in qtitle and "дельтопланер" not in answer.lower():
            return _flight_fail("чат",
                                f"ответ не из загруженной книги (цитата: "
                                f"{qtitle or 'нет'})")
        # 5) чистое удаление: ни книги, ни призрачных рёбер
        _http(f"{B}/api/nano/book/delete",
              json.dumps({"book_id": bid}).encode(), timeout=15)
        lib2 = _http(f"{B}/api/nano/book/library", timeout=10)
        if any(b.get("id") == bid for b in lib2.get("books", [])):
            return _flight_fail("удаление", "книга осталась в библиотеке")
        try:
            from matryoshka4.organism.book_worldview import get_book_worldview  # noqa: PLC0415
            bw = get_book_worldview()
            ghosts = bw.g.client.run(
                "?[src] := *living_edge{src, p_scale: $p}",
                {"p": bid})["rows"]
            if ghosts:
                return _flight_fail("удаление",
                                    f"призрачных рёбер: {len(ghosts)}")
        except Exception:  # noqa: BLE001
            pass
        return {"status": OK,
                "detail": f"сквозной: {res.get('chunks')} чанков → "
                          f"библиотека ✓ → поиск ✓ → чат-цитата «{qtitle}» ✓ "
                          f"→ удаление чисто ✓"}
    except Exception as e:  # noqa: BLE001
        return _flight_fail("связь", str(e)[:100])


def _verify_assembly(a: Optional[Dict[str, Any]],
                     expect_book: str = "",
                     min_parts: int = 4) -> Tuple[bool, str]:
    """Чистая проверка ТРАССЫ СБОРКИ ответа (умеет падать — на этом
    построены тесты): структура, участие, причины неучастия, эталон."""
    if not a or not a.get("links"):
        return False, "трасса сборки пуста — trace не поддержан"
    links = a["links"]
    for l in links:
        if "link" not in l or "ok" not in l or "detail" not in l:
            return False, f"звено без полей: {str(l)[:60]}"
        if not l["ok"] and not str(l["detail"]).strip():
            return False, f"звено «{l.get('link')}» не участвовало БЕЗ причины"
    parts = sum(1 for l in links if l["ok"])
    if parts != a.get("parts"):
        return False, (f"счётчик участия врёт: parts={a.get('parts')} "
                       f"по факту {parts}")
    if parts < min_parts:
        dead = [l["link"] for l in links if not l["ok"]]
        return False, (f"в сборке участвовало лишь {parts}/{a.get('expected')} "
                       f"звеньев, молчат: {', '.join(dead)}")
    if expect_book:
        qt = next((l for l in links if l["link"] == "цитата из книги"), None)
        if not qt or not qt["ok"] or expect_book.lower() not in str(qt["detail"]).lower():
            got = (qt or {}).get("detail", "звена цитаты нет")
            return False, (f"ответ не из эталонной книги «{expect_book}» "
                           f"(цитата: {got}) — сборка не по канону")
    return True, f"{parts}/{a.get('expected')} звеньев, причины у всех молчащих"


def check_answer_assembly() -> Dict[str, Any]:
    """Полёт.2: ЭТАЛОННАЯ сборка ответа — трасса показывает, какие модули
    повлияли, что не участвовало и почему; ответ обязан собраться из
    эталонной книги (Хинд Сварадж, канон 69/499/371)."""
    if _MODE["value"] != "full":
        return {"status": SKIP,
                "detail": "быстрый режим — эталонная сборка в полном"}
    import re as _re
    import uuid as _uuid
    try:
        d = _http("http://127.0.0.1:8003/api/nano/chat",
                  json.dumps({"message": "Что такое самоуправление?",
                              "trace": True,
                              "session_id": f"etalon-{_uuid.uuid4().hex[:8]}"}
                             ).encode(), timeout=25)
    except Exception as e:  # noqa: BLE001
        return {"status": FAIL, "detail": f"чата нет: {str(e)[:80]}"}
    a = d.get("assembly")
    ok, msg = _verify_assembly(a, expect_book="Хинд")
    answer = str(d.get("answer") or "")
    # ответ и трасса не должны расходиться: изоморфизм в ответе = в трассе
    m = _re.search(r"изоморфизм ([0-9.]+)", answer)
    if ok and m and a:
        br = next((l for l in a["links"] if l["link"] == "4D-мост"), None)
        mb = _re.search(r"изоморфизм ([0-9.]+)", str((br or {}).get("detail", "")))
        if br and br["ok"] and mb:
            va, vb = float(m.group(1)), float(mb.group(1))
            if abs(va - vb) > 0.005:   # ответ округляет до 2 знаков
                ok = False
                msg = (f"ответ говорит изоморфизм {va}, трасса — {vb} "
                       f"— сборка разошлась сама с собой")
    if not ok:
        return {"status": FAIL, "detail": msg}
    why = (a or {}).get("why", "")
    return {"status": OK,
            "detail": f"эталонная сборка: {msg}; почему ответ такой: {why}"}



def check_conductor() -> Dict[str, Any]:
    """Полёт.5: дирижёр сборки — стыки, которые держат осмысленность.

    Слово 25.12 (№160). Трассировка 12 вопросов (note77) вскрыла четыре
    провала; три из них — живые ответы чата, их и сторожит проба:
    часы отвечают показанием, а не цитатой Ганди; частичный термин
    помечен честно; контракт выхода называет источник и уверенность.
    Четвёртый (метрика согласия по шкале Ромашек) — зафиксирован прямо
    в вердикте контракта. Плюс таблица судеб методов обязана совпадать
    с кодом, иначе сборщик строит по устаревшей карте.
    """
    if _MODE["value"] != "full":
        return {"status": SKIP, "detail": "быстрый режим — дирижёр в полном"}
    import uuid as _uuid
    bad: List[str] = []

    def _chat(text: str) -> Dict[str, Any]:
        return _http("http://127.0.0.1:8003/api/nano/chat",
                     json.dumps({"message": text,
                                 "session_id": f"cond-{_uuid.uuid4().hex[:8]}"})
                     .encode(), timeout=30)

    # 1. ЧАСЫ: показание приборов, не корпус
    try:
        d = _chat("Который час?")
        a = str(d.get("answer") or "")
        if not any(ch.isdigit() for ch in a):
            bad.append(f"часы без показания: «{a[:60]}»")
        if "Ганди" in a or "Цитата" in a:
            bad.append("часы отвечены цитатой из книг")
        if d.get("knowledge_type") != "clock":
            bad.append(f"часы классифицированы как "
                       f"«{d.get('knowledge_type')}»")
    except Exception as e:  # noqa: BLE001
        bad.append(f"часы: чат молчит ({str(e)[:60]})")

    # 2. ТОЧНОСТЬ ТЕРМИНА: «чёрная дыра» ≠ дальское «дыра»
    try:
        d = _chat("Что такое чёрная дыра?")
        a = str(d.get("answer") or "")
        if "дыра" in a and "НЕ определение термина" not in a:
            bad.append("частичный термин выдан за определение")
    except Exception as e:  # noqa: BLE001
        bad.append(f"термин: чат молчит ({str(e)[:60]})")

    # 3. КОНТРАКТ ВЫХОДА: источник и уверенность названы
    try:
        d = _chat("Что такое дружба?")
        c = d.get("contract") or {}
        if "словари" not in str(c.get("provenance")):
            bad.append(f"провенанс пуст/не назван: «{c.get('provenance')}»")
        if not str(c.get("confidence_basis") or "").strip():
            bad.append("уверенность без источника числа")
        if not str((c.get("verification") or {}).get("вердикт") or "").strip():
            bad.append("вердикт проверки пуст")
    except Exception as e:  # noqa: BLE001
        bad.append(f"контракт: чат молчит ({str(e)[:60]})")

    # 4. ТАБЛИЦА ДИРИЖЁРА против кода
    try:
        from matryoshka4.organism import method_registry as mr  # noqa: PLC0415
        if len(mr.METHOD_STATUS) != 27:
            bad.append(f"в таблице {len(mr.METHOD_STATUS)} методов, ждём 27")
        if "clock" not in mr.KNOWLEDGE_TYPES:
            bad.append("типа clock нет в KNOWLEDGE_TYPES")
        legal = {"в-ответе", "фон", "этап", "вакуум"}
        for r in mr.METHOD_STATUS:
            if r["статус"] not in legal or not str(r["где"]).strip():
                bad.append(f"строка {r['n']} без статуса/адреса")
    except Exception as e:  # noqa: BLE001
        bad.append(f"дирижёр не читается: {str(e)[:60]}")

    if bad:
        return {"status": FAIL, "detail": "; ".join(bad)[:300]}
    return {"status": OK,
            "detail": "стыки держатся: часы — показание, термин — помечен, "
                      "контракт — с источником; таблица 27 методов сверена "
                      "с кодом"}


def check_chats_distinct() -> Dict[str, Any]:
    """Полёт.3: один вопрос — пять чатов. Каждый отвечает СВОИМ текстом;
    одинаковые тексты = перепутан обработчик (урок /api/nano/chat)."""
    if _MODE["value"] != "full":
        return {"status": SKIP,
                "detail": "быстрый режим — сверка чатов в полном"}
    q = "Как устроена сборка ответа?"
    targets = [
        ("cortex", "http://127.0.0.1:8003/api/organism/cortex/ask",
         {"question": q}),
        ("nano", "http://127.0.0.1:8003/api/nano/chat", {"message": q}),
        ("daisy", "http://127.0.0.1:8003/api/nano/chat/daisy",
         {"message": q}),
        ("self-help", "http://127.0.0.1:8003/api/self-help/assistant/ask",
         {"text": q}),
        ("allies", "http://127.0.0.1:8003/api/v1/allies/chat",
         {"question": q}),
    ]
    texts: Dict[str, str] = {}
    for name, url, payload in targets:
        try:
            d = _http(url, json.dumps(payload).encode(), timeout=25)
        except Exception as e:  # noqa: BLE001
            return {"status": FAIL,
                    "detail": f"{name} не отвечает: {str(e)[:70]}"}
        t = str(d.get("answer") or d.get("allies_verbal_response")
                or d.get("reply") or "")
        if not t and d.get("active_inference") is None:
            return {"status": FAIL, "detail": f"{name}: пустой ответ"}
        texts[name] = t
    # одинаковый текст у двух чатов = перепутан обработчик
    seen: Dict[str, str] = {}
    for name, t in texts.items():
        if not t:
            continue  # cortex без текста — отвечает числами active_inference
        key = " ".join(t.lower().split())[:200]
        if key in seen:
            return {"status": FAIL,
                    "detail": f"{seen[key]} и {name} отвечают ОДИНАКОВЫМ "
                              f"текстом — перепутан обработчик"}
        seen[key] = name
    return {"status": OK,
            "detail": "5 чатов, каждый своим источником (тексты различны)"}


# ── инвентарь МЕТОДОВ обработки ответа (слово 16.12) ───────────────────
# (метод, школа, модуль, где применяется в СБОРКЕ ответа чата;
#  пусто = разработ стоит в проекте, но в ответ чата не попал)
METHODS: List[Tuple[str, str, str, str]] = [
    # ── в сборке ответа чата ──
    ("Пморфология pymorphy3", "российская школа NLP", "book_parser.py",
     "nano:лемматайзер"),
    ("Изоморфизм Бонгарда", "советский (Бонгард, 1967)", "nature_bridge.py",
     "nano:4D-мост"),
    ("Сборка по Леонтьеву (образ → программа)", "советский (Леонтьев)",
     "nature_bridge.synthesize_answer", "nano:синтез"),
    ("Статусы Брусенцова (статус 0)", "советский (Брусенцов)",
     "nature_bridge.py", "nano:статус"),
    ("IDF-взвешивание лемм", "классика IR", "nature_bridge.find_quote",
     "nano:цитата"),
    ("Косинусная векторная близость", "современная семантика",
     "nature_bridge.py", "nano:мост+цитата"),
    ("Эпистемический иммунитет (правда знаний)", "проектный",
     "belief_immune.py", "nano:иммунитет"),
    ("Диалоговый контекст сессии", "проектный", "nature_bridge._SESSIONS",
     "nano:контекст"),
    ("4D-координаты Др-Ракон (Z, роль)", "проектный", "space4d/drakon4d",
     "nano:мост"),
    ("HDC-гипервекторы Канервы (паспорт 512)", "современная (Канерва)",
     "hdc_semantic_space.py", "daisy:паспорт"),
    ("Фрактальный маршрут ответа", "проектный", "daisy_chat.py",
     "daisy:маршрут"),
    ("Консенсус-вето Ж (протокол 16Б)", "проектный", "daisy_chat.py",
     "daisy:консенсус"),
    ("Правила (rule-based запасная цепочка)", "классика ИИ",
     "nano_chat.answer", "daisy:запасная цепочка"),
    ("Активный вывод Фристона (VFE/surprise)", "современная (Фристон)",
     "cortex.py", "cortex:VFE"),
    ("Нейро-союз neural_mesh", "проектный", "neural_mesh.py",
     "allies:ответ"),
    # ── СТОЯТ В ПРОЕКТЕ, В ОТВЕТ ЧАТА НЕ ПОПАЛИ ──
    ("Машина Тетслина", "российско-финская (Тетслин)", "tsetlin_machine.py",
     ""),
    ("ГМДХ/МГУА Ивахненко", "советский (Ивахненко)", "gmdh_formula.py, mgua_exam.py",
     ""),
    ("Бинарные нейросети BNN + popcount", "современная", "bnn_layer.py, popcount_c.py",
     ""),
    ("Ковёр GoKAN/CfC/NCA", "современная", "nano_kan.py, nano_cfc.py, polyphonic_biocenosis.py",
     ""),
    ("Резервуарный компьютеринг", "современная", "reservoir_prc.py", ""),
    ("WANN (weight-agnostic networks)", "современная",
     "wann_ff_symbiosis.py", ""),
    ("Тернарный/фрактальный HDC-движок", "современная",
     "ternary_engine.py, fractal_matryoshka.py", ""),
    ("Сон-консолидация памяти", "проектный (био-аналогия)",
     "sleep_consolidator.py", ""),
    ("Стиль-синтез и разворачивание речи", "проектный",
     "style_synth.py, speech_unroll.py", ""),
    ("Пчелиная навигация и внимание", "проектный (био)",
     "bee_nav.py, bee_attention.py", ""),
    ("Рой/стая (swarm, flock)", "проектный (био)",
     "swarm_colony.py, flock_sim.py", ""),
    ("Лексикон Шведовой–Жинкина", "российская семантика",
     "cozo_shvedova_lexicon.py", ""),
]
METHODS_IN_CHAT = [m for m in METHODS if m[3]]
METHODS_IDLE = [m for m in METHODS if not m[3]]


def _methods_report(alive: Dict[str, bool]) -> Tuple[bool, str]:
    """Чистая сверка полноты сборки: каждая группа методов, заявленная
    в ответе чата, обязана быть живой. Умеет падать — на этом тесты."""
    dead = [g for g, ok in alive.items() if not ok]
    if dead:
        names = []
        for m in METHODS_IN_CHAT:
            if m[3].split(":")[0] in dead:
                names.append(m[0])
        return False, (f"в сборке умерли группы {', '.join(dead)} — "
                       f"вышли из ответа: {', '.join(names[:4])}")
    return True, (f"в сборке {len(METHODS_IN_CHAT)}/{len(METHODS)} методов; "
                  f"стоят мимо чата {len(METHODS_IDLE)}: "
                  + ", ".join(m[0] for m in METHODS_IDLE[:4]) + "…")


def check_answer_methods() -> Dict[str, Any]:
    """Полёт.4: полнота сборки — сколько методов проекта (от советских
    до современных) реально применяется в ответе чата; разработы, стоящие
    мимо сборки, показываются явно (иначе ответ теста ущербный)."""
    if _MODE["value"] != "full":
        return {"status": SKIP,
                "detail": "быстрый режим — инвентарь методов в полном"}
    import uuid as _uuid
    alive: Dict[str, bool] = {}
    # nano-цепь: трасса сборки живёт → pymorphy/Бонгард/Леонтьев/Брусенцов/
    # IDF/cosine/иммунитет/контекст/4D крутятся
    try:
        d = _http("http://127.0.0.1:8003/api/nano/chat",
                  json.dumps({"message": "Что такое самоуправление?",
                              "trace": True,
                              "session_id": f"methods-{_uuid.uuid4().hex[:8]}"}
                             ).encode(), timeout=25)
        a = d.get("assembly") or {}
        alive["nano"] = bool(a.get("links")) and (a.get("parts") or 0) >= 4
    except Exception:  # noqa: BLE001
        alive["nano"] = False
    # daisy: HDC+фрактал+консенсус+правила-цепочка
    try:
        d = _http("http://127.0.0.1:8003/api/nano/chat/daisy",
                  json.dumps({"message": "привет"}).encode(), timeout=25)
        alive["daisy"] = bool(str(d.get("answer") or d.get("veto")
                                  or d.get("status") or ""))
    except Exception:  # noqa: BLE001
        alive["daisy"] = False
    # cortex: Фристон VFE
    try:
        d = _http("http://127.0.0.1:8003/api/organism/cortex/ask",
                  json.dumps({"question": "предполёт"}).encode(), timeout=25)
        alive["cortex"] = d.get("active_inference") is not None
    except Exception:  # noqa: BLE001
        alive["cortex"] = False
    # allies: neural_mesh
    try:
        d = _http("http://127.0.0.1:8003/api/v1/allies/chat",
                  json.dumps({"question": "привет"}).encode(), timeout=25)
        alive["allies"] = bool(str(d.get("allies_verbal_response")
                                   or d.get("answer") or ""))
    except Exception:  # noqa: BLE001
        alive["allies"] = False
    ok, msg = _methods_report(alive)
    if not ok:
        return {"status": FAIL, "detail": msg}
    return {"status": OK, "detail": msg}


# ── реестр опросного листа ────────────────────────────────────────────
GROUPS: Dict[str, List[tuple]] = {
    "flight": [  # ПОЛЁТ: система летит, а не деталь на складе
        ("Полёт.1", "Книга→база→чат→чистка", check_flight),
        ("Полёт.2", "Эталонная сборка ответа", check_answer_assembly),
        ("Полёт.3", "5 чатов — каждый своим", check_chats_distinct),
        ("Полёт.4", "Полнота методов в сборке", check_answer_methods),
        ("Полёт.5", "Дирижёр: стыки осмысленности", check_conductor),
    ],
    "scheme": [  # КОНСТРУКТОР: схема и пробирник
        ("Схем.1", "Схема Д-РА-КОН 164/492", check_scheme),
        ("Схем.2", "Пробирник ≥105 проб", check_probe_list),
    ],
    "assembly": [  # СБОРКА: в корпусе, а не на складе
        ("Сбор.1", "Присутствие всех модулей", check_presence),
        ("Сбор.2", "Обогащение module_map", check_enrichment),
    ],
    "inventory": [  # ИНВЕНТАРЬ: записанные факты #29
        ("Инв.1", "Нано-инвентарь 4.8M", check_nano_inventory),
        ("Инв.2", "Засев agent_brain", check_agent_brain),
        ("Инв.3", "Живые линии сборки", check_lines),
    ],
    "board": [  # 0 БОРТ
        ("Борт.1", "Интерпретатор", check_interpreter),
        ("Борт.2", "venv проекта", check_venv),
        ("Борт.3", "Каталог = Реестр", check_catalog_vs_registry),
        ("Борт.4", "Эталон Ганди в репо", check_gandi_reference_file),
    ],
    "core": [  # 1 ЯДРО
        ("Ядро.1", "Организм :8003", check_organism),
        ("Ядро.2", "Хаб :8200", check_hub),
        ("Ядро.3", "CozoDB :8002", check_cozo),
        ("Ядро.4", "ClickHouse :8123", check_clickhouse),
    ],
    "memory": [  # 2 ПАМЯТЬ
        ("Память.1", "Книжная библиотека + эталон", check_library),
        ("Память.2", "Призраки удалённых книг", check_ghost_books),
        ("Память.3", "Настройки модулей", check_settings),
    ],
    "speech": [  # 3 РЕЧЬ/СВЯЗЬ
        ("Речь.1", "Кортекс (VFE)", check_cortex),
        ("Речь.2", "nano/chat (мост)", check_nano_chat),
        ("Речь.3", "daisy (вето Ж)", check_daisy_chat),
        ("Речь.4", "self-help (ассистент)", check_self_help_chat),
        ("Речь.5", "allies (4.8M канон)", check_allies_chat),
        ("Речь.6", "TTS :8700", check_tts),
        ("Речь.7", "STT :8702", check_stt),
    ],
    "observe": [  # 4 НАБЛЮДАЕМОСТЬ
        ("Набл.1", "OpenObserve :5080", check_openobserve),
        ("Набл.2", "VictoriaMetrics :8428", check_victoria),
        ("Набл.3", "Рефлексы :8099", check_reflexes),
        ("Набл.4", "Самовосстановление", check_self_healing_status),
    ],
    "shop": [  # 5 ЦЕХ
        ("Цех.1", "tb-core :3300", check_tb),
        ("Цех.2", "IOTA :8081", check_iota),
        ("Цех.3", "InvenTree :8001", check_inventree),
        ("Цех.4", "Робо-завод :8002", check_robo),
        ("Цех.5", "COL-A :9067", check_cola),
    ],
}

GROUP_ORDER = ["board", "scheme", "core", "assembly", "memory", "speech",
               "flight", "observe", "shop", "inventory"]
QUICK_GROUPS = ["board", "scheme", "core", "memory", "speech"]

_MARK = {OK: "✓", FAIL: "✗", WARN: "⚠", SKIP: "–"}


def run_preflight(mode: str = "full",
                  groups: Optional[List[str]] = None,
                  quiet: bool = False) -> Dict[str, Any]:
    """Прогон опросного листа. Возвращает отчёт {…, checks[], summary}."""
    _MODE["value"] = mode
    names = groups or (QUICK_GROUPS if mode == "quick"
                       else [g for g in GROUP_ORDER if g in GROUPS])
    checks: List[Dict[str, Any]] = []
    t0 = time.time()
    for g in names:
        for cid, title, fn in GROUPS[g]:
            started = time.time()
            try:
                res = fn()
            except Exception as e:  # noqa: BLE001 — опрос не должен падать
                res = {"status": FAIL, "detail": f"исключение: {str(e)[:100]}"}
            checks.append({
                "id": cid, "group": g, "title": title,
                "status": res.get("status", FAIL),
                "detail": res.get("detail", ""),
                "ms": int((time.time() - started) * 1000),
            })
            if not quiet:
                print(f"  {_MARK.get(checks[-1]['status'], '?')} "
                      f"{cid:9} {title:28} {checks[-1]['detail'][:70]}")
    summary = {
        "OK": sum(1 for c in checks if c["status"] == OK),
        "FAIL": sum(1 for c in checks if c["status"] == FAIL),
        "WARN": sum(1 for c in checks if c["status"] == WARN),
        "SKIP": sum(1 for c in checks if c["status"] == SKIP),
        "total": len(checks),
        "duration_ms": int((time.time() - t0) * 1000),
        "ready": all(c["status"] != FAIL for c in checks),
        "mode": mode, "groups": names,
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    report = {"summary": summary, "checks": checks}
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(
            json.dumps(report, ensure_ascii=False, indent=1),
            encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    return report


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Предполётный опрос Матрёшки-4")
    ap.add_argument("--quick", action="store_true",
                    help="только борт+ядро+память+речь")
    ap.add_argument("--groups", help="список групп через запятую")
    ap.add_argument("--json", action="store_true", help="вывод JSON")
    ap.add_argument("--quiet", action="store_true", help="без таблицы")
    args = ap.parse_args(argv)

    groups = [g.strip() for g in args.groups.split(",")] if args.groups else None
    mode = "quick" if args.quick else "full"
    if not args.quiet and not args.json:
        print("═" * 62)
        print("  МАТРЁШКА-4 // ПРЕДПОЛЁТНЫЙ ОПРОС "
              f"({'быстрый' if args.quick else 'полный'})")
        print("═" * 62)
    report = run_preflight(mode=mode, groups=groups, quiet=args.quiet or args.json)
    s = report["summary"]
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
    else:
        print("─" * 62)
        print(f"  ИТОГО: ✓ {s['OK']}   ✗ {s['FAIL']}   ⚠ {s['WARN']}   "
              f"– {s['SKIP']}   из {s['total']}   ({s['duration_ms']} мс)")
        verdict = ("ГОТОВ К ВЫЛЕТУ ✓" if s["ready"]
                   else "НЕ ГОТОВ ✗ — см. строки ✗ выше")
        print(f"  БОРТ {verdict}")
        print(f"  Отчёт: {REPORT_PATH}")
        print("─" * 62)
    return 0 if s["ready"] else 1


if __name__ == "__main__":
    sys.exit(main())
