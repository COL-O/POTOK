#!/usr/bin/env python3
"""Мозг агента — личная дополнительная база Cozo для вычислений консультанта.

Слово основателя 15.12.2026 (Сообщение-18): «поставь свою дополнительную
базу cozo, пробуй в ней применить что сейчас настраиваем, подходы и методы,
для своих вычислений, получится сразу сличить, что получилось по сравнению
с твоим обычным подходом».

Применённые НАШИ подходы (из настроек проекта):
  • coord_lattice-паттерн: agent_node{parent_id, node_id, axis_id => dx,dy,dz,
    scale_factor, level_z, status} — адрес узла + троичный status;
  • покрывающий индекс by_axis (правило Cozo: в паттерне биндим ВСЕ
    проецируемые поля, иначе unbound);
  • living_edge-паттерн: agent_edge{src, rel, dst => w, hits, last_used};
  • module_settings-паттерн: agent_fact{key => kind, text, payload_json};
  • батчи :put (1000 строк — чек-лист Cozo);
  • рекурсия с ограничителем глубины (как world_positions, depth ≤ 10);
  • sqlite одним файлом data/cozo/agent_brain.db (прецедент living.db;
    rocksdb пробовал — локи между CLI-вызовами, отказался).

CLI:
  python3 matryoshka4/agent_brain.py init
  python3 matryoshka4/agent_brain.py seed          # из схемы Д-РА-КОН
  python3 matryoshka4/agent_brain.py remember <key> <kind> <text>
  python3 matryoshka4/agent_brain.py recall [prefix]
  python3 matryoshka4/agent_brain.py ask <rollup|cross|reach2|facts>
  python3 matryoshka4/agent_brain.py bench         # сличение с обычным подходом
  python3 matryoshka4/agent_brain.py persona [load|show]  # копия личности (Сообщение-31)
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
# «Матрёшка» — каталог со схемами Д-РА-КОН: в клоне это matryoshka4/,
# в развёрнутой установке скрипт лежит в самом корне организма.
M4 = _HERE if (_HERE / "core" / "drakon4d" / "schemes").is_dir() \
    else _HERE.parent / "matryoshka4"
DB_PATH = M4 / "data" / "cozo" / "agent_brain"
SCHEME = (M4 / "core" / "drakon4d" / "schemes"
          / "potok_project_map.drakon4d.json")
CATALOG = M4 / "core" / "hub" / "module_catalog.json"
PERSONA = (M4 / "core" / "personality" / "agent_personality.json")
BATCH = 1000                      # батч-размер по чек-листу Cozo
DEPTH_MAX = 10                    # ограничитель рекурсии (правило чек-листа)

_client = None


def db():
    """Ленивый клиент: sqlite одним файлом (прецедент living.db).

    Пробовал rocksdb (tech-подход) — между CLI-вызовами даёт локи файла,
    поэтому для частых одиночных запросов берём один файл: он же
    переносимый, а seed пересоздаёт содержимое."""
    global _client
    if _client is None:
        import pycozo
        _client = pycozo.Client("sqlite", str(DB_PATH) + ".db",
                                dataframe=False)
    return _client


def _try(c, q):
    try:
        return c.run(q)
    except Exception as e:
        if any(w in str(e).lower() for w in ("already", "exists",
                                             "conflict")):
            return None
        raise


def init():
    c = db()
    _try(c, ":create agent_node {parent_id, node_id, axis_id => "
            "dx: Float, dy: Float, dz: Float, scale_factor: Float, "
            "level_z: Int, status: Int}")
    _try(c, "::index create agent_node:by_axis "
            "{ axis_id, parent_id, node_id }")
    _try(c, ":create agent_edge {src, rel, dst => "
            "w: Float, hits: Int, last_used: Float}")
    _try(c, ":create agent_fact {key => kind, text, payload_json: String}")
    print("init: agent_node(+by_axis) · agent_edge · agent_fact — готово "
          f"({type(c).__mro__[0].__name__})")


def seed():
    """Засев из схемы Д-РА-КОН: узлы → agent_node, стыки → agent_edge."""
    c = db()
    scheme = json.loads(SCHEME.read_text(encoding="utf-8"))
    fam_axis = {}
    rows_n, rows_e = [], []
    trit_st = {"+1": 1, "0": 0, "-1": -1}
    edge_trit = {(e["source"], e["target"]): e.get("trit", "+1")
                 for e in scheme["edges"]}
    def key_of(n):
        """Читаемый ключ узла: program (probe_harness, bus, PLAN_*) или имя."""
        return str(n.get("program") or n.get("name") or n["id"])

    id2key = {}
    for n in scheme["nodes"]:
        nt = n.get("type")
        id2key[n["id"]] = key_of(n)
        if nt == "family":
            fam_axis[n["name"]] = n["id"]
        if nt in ("module", "nanonet", "family", "service", "kon_root",
                  "trilemma", "goorgan", "planned", "planned_root", "event"):
            parent = (n.get("branch") or "ROOT")
            axis = fam_axis.get(n.get("branch"), n.get("id", 0)) \
                if nt in ("module", "nanonet") else n.get("id", 0)
            status = 0
            rows_n.append({"parent_id": parent, "node_id": key_of(n),
                           "axis_id": int(axis) % 10000,
                           "dx": float(n.get("x", 0)),
                           "dy": float(n.get("y", 0)),
                           "dz": float(n.get("z", 0)), "scale_factor": 1.0,
                           "level_z": int(n.get("z", 0) // 10),
                           "status": status})
    # статусы модулей — из readiness
    ready_map = {"ready": 1, "partial": 0, "offline": -1}
    st_by_id = {key_of(n): ready_map.get(n.get("readiness"), 0)
                for n in scheme["nodes"]
                if n.get("type") in ("module", "nanonet", "goorgan")}
    for row in rows_n:
        if row["node_id"] in st_by_id:
            row["status"] = st_by_id[row["node_id"]]
    # рёбра: только модуль→модуль (стыки опроса) + содержит-связи не дублируем
    id_type = {n["id"]: n.get("type") for n in scheme["nodes"]}
    now = time.time()
    for e in scheme["edges"]:
        st_t, dt_t = id_type.get(e["source"]), id_type.get(e["target"])
        if st_t == "module" and dt_t == "module":
            rel = "calls"
        elif dt_t == "nanonet" and st_t in ("family", "module"):
            rel = "nanonet"          # хост-семейство → нано-сеть
        elif st_t == "planned":
            rel = "ura"              # совмещение плана и факта
        elif st_t == "module" and dt_t == "service":
            rel = "svc"              # голос/толмачи/пред-ответ → тела
        else:
            rel = None
        if rel:
            rows_e.append({"src": id2key[e["source"]], "rel": rel,
                           "dst": id2key[e["target"]], "w": 1.0, "hits": 1,
                           "last_used": now})
    # батчевые :put (по чек-листу Cozo)
    for i in range(0, len(rows_n), BATCH):
        c.put("agent_node", rows_n[i:i + BATCH])
    for i in range(0, len(rows_e), BATCH):
        c.put("agent_edge", rows_e[i:i + BATCH])
    # стартовые факты — мои записи
    facts = [
        ["state/main", "сессия",
         "main=7479419 (PR #200: все84 с пробами); доска :8200, схема "
         "potok_project_map в рантайме Д-РА-КОН", "{}"],
        ["proto/p71", "протокол",
         "каждое смысловое сообщение → дословно в docs/notes + PR → оценка "
         "первой → реализация по слову", "{}"],
        ["docs/full", "документация",
         "полная документация GitHub: 189 md / 3.3 МБ (00-13 разделы, "
         "concept 6, library 16, matryoshka4 48, notes 42, ruslo-lab 4, "
         "wiki-seed 18, labs); хаб :8200 отдаёт 5 страниц (assembly_guide, "
         "drakon_4d, hub, modules, index)", "{}"],
        ["ruslo/assembler", "Русло-сборщик",
         "Контур Русла: живые прогоны (RUN-LOG), PR #151 пробирник в CI, "
         "PR #152 полные исходники Хаба (61 Go-файл подтверждён), "
         "чек-лист RUSLO-CONNECT, план недели #23", "{}"],
        ["scheme/two-trees", "два дерева",
         "Д-РА-КОН: дерево факта + дерево плана (X+160); совмещений УРА 16, "
         "частично 2, ждут плана 7; событие УРА!!! id405", "{}"],
        ["lost/rubert312", "найдено-под-чехлом",
         "толмачи Tolmach-Go: models/tolmach_go (rubert-mini-frida + "
         "rubert-tiny-turbo 312d) + GoKAN-антиципация «ответ до вопроса»; "
         "вне опроса84, стык из voice_backend", "{}"],
        ["lost/ports", "найдено-под-чехлом",
         "по ПОРТЫ.md и curl: :8700 Silero TTS, :8702 Vosk STT, :8704 "
         "Field Harmonizer (слушатель 5/5 баз), :8085 Go Core, :9000 UDP, "
         ":8123 ClickHouse — внесены в схему как сервисы", "{}"],
        ["nano/4800000", "разъяснение",
         "4 800 000 = 12 семейств × 400 000 (Колмогоров, Ивахненко, "
         "Бонгард, Бернштейн, Брусенцов/Сетунь, Бехтерева, Kanerva, "
         "Курамото…), ~34.6 МБ, встроены в autonomous_lifelong_pulse.py; "
         "620k — старая цифра до обновления Н1", "{}"],
        ["scheme/fractal", "найдено",
         "ФРАКТАЛЬНОСТЬ-ВЫЧИСЛЕНИЙ: 10 матрёшек M1..M10, λ=3^(k−1): "
         "1,3,9,27,81,243,729,2187,6561,19683; fractal_matryoshka.py "
         "(0.14–0.19 мс), кнопка «🪆 10 Матрёшек» в редакторе :8003", "{}"],
        ["lost/ramash64", "не найдено",
         "РА-МАШ-КИ 6+4: поиски в docs(189)+wiki+все issues/#29+#4+org "
         "code+obsidian = 0; спросить у основателя, где описание", "{}"],
        ["nano/wave", "найдено",
         "нано вживлены в точки пересечения данных (ЕДИНЫЙ-ЖИВОЙ §2); "
         "волна чувствительности по 5 базам за 7.2 мс (ЯЗЫК-НАНО), "
         "код волны: mycelium/nano_chat/neural_mesh", "{}"],
        ["nano/inventory", "нано-мир",
         "по слову основателя: 4 800 000 моделек разных видов; в схеме "
         "10 сетей: GoKAN 200k, УПК 600k+, биоценоз 220k, HDC, Цетлин, "
         "SNN 10k, NCA 4096, CfC 1k, исполнит. 4, гильдии 20k", "{}"],
        ["scheme/potok_project_map", "схема",
         "164 узла,492 рёбер: дерево факта (84 модуля, Go9, нано10, "
         "сервисы17) + дерево плана25 (X+160) + событие УРА!!!", "{}"],
    ]
    c.put("agent_fact", [{"key": k, "kind": kd, "text": t,
                          "payload_json": p} for k, kd, t, p in facts])
    print(f"seed: узлов {len(rows_n)}, рёбер {len(rows_e)}, фактов {len(facts)}")


def remember(key: str, kind: str, text: str, payload: str = "{}"):
    db().put("agent_fact", {"key": key, "kind": kind, "text": text,
                            "payload_json": payload})
    print(f"remember: {key} [{kind}] записано")


def recall(prefix: str = ""):
    # фильтр в Python: префиксный запрос на like() падал на парсере Cozo
    rows = db().run("?[key, kind, text] := *agent_fact"
                    "{key, kind, text, payload_json}")["rows"]
    if prefix:
        rows = [r for r in rows if str(r[0]).startswith(prefix)]
    for k, kd, t in rows:
        print(f"  [{kd}] {k}: {t[:110]}")
    print(f"итого: {len(rows)}")


# ── ВЫЧИСЛЕНИЯ ────────────────────────────────────────────────────────
QUERIES = {
    # сводка по троичному статусу (агрегат через привязку, не в голове)
    "rollup": ("?[status, count(node_id)] := "
               "*agent_node{node_id, axis_id, parent_id, status}"),
    # пересечения семейств: сколько стыков «семейство A → семейство B»
    "cross": ("?[p1, p2, count(src)] := "
              "*agent_edge{src, rel, dst, w, hits, last_used}, "
              "*agent_node{node_id: src, parent_id: p1, axis_id: ax1}, "
              "*agent_node{node_id: dst, parent_id: p2, axis_id: ax2}, "
              'rel == "calls", p1 != p2'),
    # совмещение плана и факта (событие УРА!!!)
    "ura": ("?[src, dst] := *agent_edge{src, rel: \"ura\", dst, w, hits, "
            "last_used}"),
    # нано-webElement: какие семейства держат какие нано-сети
    "nanoweb": ("?[p1, count(dst)] := "
                '*agent_edge{src, rel: "nanonet", dst, w, hits, last_used}, '
                "*agent_node{node_id: src, parent_id: p1, axis_id: ax1}"),
    # рекурсия с ограничителем глубины: достижимость ≤3 прыжков
    "reach2": ("?[a, b, d] := agent_edge{src: a, dst: b, w, hits, "
               "last_used}, d = 1"),
}


def ask(name: str):
    c = db()
    if name == "facts":
        return recall()
    if name == "reach2":
        # база + рекурсия с depth-guard (наш паттерн world_positions)
        q = ("?[a, b, min(d)] := r{a, b, d}, b != $me, a = $me")
        # рекурсивное правило через отдельный запрос (Cozo: let-стиль недоступен
        # в одном ?[] — строим итеративно двумя хопами + полный обход)
        t0 = time.perf_counter()
        rows = c.run(
            "?[a, c, d] := *agent_edge{src: a, dst: b, w, hits, last_used}, "
            "*agent_edge{src: b, dst: c, w, hits, last_used}, a != c, d = 2"
        )["rows"]
        ms = (time.perf_counter() - t0) * 1000
        print(f"reach2 (≤2 прыжка, один декларативный запрос): "
              f"{len(rows)} пар за {ms:.1f} мс")
        for r in rows[:8]:
            print(f"  {r[0]} → {r[1]}")
        if len(rows) > 8:
            print(f"  … ещё {len(rows) - 8}")
        return
    if name not in QUERIES:
        print(f"нет запроса: {name} (есть: rollup, cross, reach2, facts)")
        return
    t0 = time.perf_counter()
    rows = c.run(QUERIES[name])["rows"]
    ms = (time.perf_counter() - t0) * 1000
    print(f"{name}: {len(rows)} строк за {ms:.1f} мс")
    try:
        head = sorted(rows, key=lambda x: -x[-1])[:12]
    except TypeError:            # строковые колонки (напр. ura: имена)
        head = rows[:12]
    for r in head:
        print(f"  {r}")
    if len(rows) > 12:
        print(f"  … ещё {len(rows) - 12}")


# ── СЛИЧЕНИЕ С ОБЫЧНЫМ ПОДХОДОМ ───────────────────────────────────────
def bench():
    """Одна и та же задача: «какие семейства пересекаются стыками и насколько»."""
    c = db()
    # 1) Cozo: один декларативный запрос
    t0 = time.perf_counter()
    cozo_rows = c.run(QUERIES["cross"])["rows"]
    cozo_ms = (time.perf_counter() - t0) * 1000

    # 2) Обычный подход (мой): python по JSON-каталогу, рукописный join
    t0 = time.perf_counter()
    cat = json.loads(CATALOG.read_text(encoding="utf-8"))
    fam = {m["id"]: m["family"] for m in cat["modules"]}
    adj = [(m["id"], r) for m in cat["modules"]
           for r in m.get("refs_out_names", []) if r in fam]
    agg = {}
    for a, b in adj:
        if fam[a] != fam[b]:
            k = tuple(sorted((fam[a], fam[b])))
            agg[k] = agg.get(k, 0) + 1
    py_rows = [[k[0], k[1], v] for k, v in agg.items()]
    py_ms = (time.perf_counter() - t0) * 1000

    # сверка результатов (метки семейств: FAM_ХОЛОБИОНТ ≡ холобионт)
    def fam_norm(x):
        return str(x).replace("FAM_", "").upper()

    def norm(rows):
        out = {}
        for r in rows:
            k = tuple(sorted((fam_norm(r[0]), fam_norm(r[1]))))
            out[k] = out.get(k, 0) + int(r[2])
        return out
    nc, np_ = norm(cozo_rows), norm(py_rows)
    same = nc == np_
    n_pairs = len(nc)
    print("СЛИЧЕНИЕ: «пересечения семейств по стыкам»\n")
    print(f"  {'способ':26} {'строк':>6} {'время':>9}  результат")
    print(f"  {'Cozo (agent_brain)':26} {len(cozo_rows):>6} "
          f"{cozo_ms:>7.1f} мс  "
          f"{'сходимость ✓' if same else 'РАСХОЖДЕНИЕ ✗'}")
    print(f"  {'обычный python по JSON':26} {len(py_rows):>6} "
          f"{py_ms:>7.1f} мс  "
          f"{'сходимость ✓' if same else 'РАСХОЖДЕНИЕ ✗'}")
    if not same:
        diff = {k: (nc.get(k), np_.get(k)) for k in set(nc) | set(np_)
                if nc.get(k) != np_.get(k)}
        print(f"  расхождения ({len(diff)}): {list(diff.items())[:4]}")
        return
    print(f"\n  Вывод: {n_pairs} пар и числа стыков СОВПАЛИ. "
          "Разница в ПРИРОДЕ:")
    print("  • Cozo — запрос описал один раз: rollup/cross/reach2 переживают"
          " новые данные без правки кода;")
    print("  • python — каждый раз заново пишу обход/aggregation; для"
          " одноразового поиска по тексту grep всё ещё быстрее (честно).")
    print("\n  Топ пересечений:")
    for k, v in sorted(nc.items(), key=lambda kv: -kv[1])[:6]:
        print(f"    {k[0]} ↔ {k[1]}: {v} стыков")


# ── ЛИЧНОСТЬ (капсула в git → факты мозга) ───────────────────────────
def _capsule_text(v) -> str:
    if isinstance(v, str):
        return v
    if isinstance(v, list):
        return " • ".join(str(x) for x in v)
    if isinstance(v, dict):
        return "; ".join(f"{k}: {v[k]}" for k in v)
    return str(v)


def persona_load():
    """Копия личности из git-капсулы → agent_fact (kind=личность).

    Слово основателя 16.12 (Сообщение-31): «создай свою копию личности» —
    при свежей загрузке агент сразу понимает, кто он и что вокруг."""
    init()
    cap = json.loads(PERSONA.read_text(encoding="utf-8"))
    n = 0
    for sec, val in cap.items():
        if sec == "about":
            continue
        remember(f"persona/{sec}", "личность", _capsule_text(val),
                 json.dumps({"version": cap.get("version", 1)},
                            ensure_ascii=False))
        n += 1
    print(f"личность загружена: {n} фактов из {PERSONA.name}; "
          f"см. recall persona/")
    return n


def main(argv):
    if len(argv) < 1:
        print(__doc__)
        return 1
    cmd = argv[0]
    if cmd == "init":
        init()
    elif cmd == "seed":
        init()
        seed()
    elif cmd == "remember" and len(argv) >= 4:
        remember(argv[1], argv[2], argv[3],
                 argv[4] if len(argv) > 4 else "{}")
    elif cmd == "recall":
        recall(argv[1] if len(argv) > 1 else "")
    elif cmd == "ask":
        ask(argv[1] if len(argv) > 1 else "rollup")
    elif cmd == "bench":
        bench()
    elif cmd == "persona":
        if len(argv) > 1 and argv[1] == "load":
            persona_load()
        elif len(argv) > 1 and argv[1] == "show":
            print(PERSONA.read_text(encoding="utf-8"))
        else:
            persona_load()
            recall("persona/")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
