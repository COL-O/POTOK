#!/usr/bin/env python3
"""Схема проекта и связей языком 4D Д-РА-КОН (слово основателя 15.12.2026).

Источник данных — module_catalog.json (опрос 84 модулей): семейства, стыки
(refs_out), готовность (тест/проба). Строит узлы с 4D-координатами
(X контур · Y сфера-ось семейства · Z когнитивный план · t готовность) и
рёбра с тритами {+1, 0, −1} — как в potok_grand_4d_tree.

Запуск:  python3 matryoshka4/core/drakon4d/gen_project_scheme.py
Результат: schemes/potok_project_map.drakon4d.json (виден в редакторе
:8003/drakon4d/editor.html и через /api/drakon4d/schemes).
"""
import json
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CATALOG = HERE.parent / "hub" / "module_catalog.json"
OUT = HERE / "schemes" / "potok_project_map.drakon4d.json"

# Семейство → (X контур, Z когнитивный план) — по смыслу FAMILY_PLACE:
# worldview — влево, tech/службы — вправо, холобионт сознательно вне сетки,
# дракон-4D — язык схем (гигантская правая зона).
FAM_XZ = {
    "службы":            (20, 30),
    "нано-вычисления":   (20, 40),
    "холобионт":         (-60, 95),
    "ядро":              (-20, 90),
    "конвейер-книга":    (-20, 60),
    "нано-цикл":         (-20, 50),
    "дракон-4D":         (60, 80),
    "бенчмарк":          (40, 20),
    "кортика":           (-20, 70),
    "прочее":            (0, 10),
}
FAM_ORDER = list(FAM_XZ)                      # Y = индекс*20 − 90

# Сервисы и «тела» (вне реестра84) — X по документу 4D Д-РА-КОН
SERVICES = [
    {"id": "organism",    "name": "Организм :8003 (нейросеть, Flask)",   "x": -30, "z": 70},
    {"id": "openobserve", "name": "OpenObserve :5080 (зрение, потоки)",  "x": -10, "z": 40},
    {"id": "reflex",      "name": "Рефлексы :8099 (алерт → функция)",    "x": -10, "z": 30},
    {"id": "okno",        "name": "Единое окно :8200 (пульт оператора)", "x": 0,   "z": 60},
    {"id": "cozo",        "name": "CozoDB :8002 + living.db (память)",   "x": 20,  "z": 90},
    {"id": "tbcore",      "name": "tb-core :3300 (паспорта, кооп)",      "x": -40, "z": 50},
    {"id": "cola",        "name": "COL-A (СОЛА) :9067 (реестр правды)",  "x": -10, "z": 80},
    {"id": "iota",        "name": "IOTA-SDK :8081 (витрина, отпочкование)", "x": -40, "z": 20},
    {"id": "inventree",   "name": "InvenTree :8001 (цех, склад)",        "x": -20, "z": 20},
    {"id": "vm",          "name": "VictoriaMetrics :8428 (телеметрия)",  "x": 0,   "z": 30},
    # найдено поиском потерянного (ПОРТЫ.md, факт curl): лежали «под чехлом»
    {"id": "silero_tts",  "name": "Silero Clean TTS v5.6 :8700 (6 дикторов)", "x": -30, "z": 15},
    {"id": "vosk_stt",    "name": "Vosk Clean STT ru-2026 :8702 (сленг цеха)", "x": -30, "z": 10},
    {"id": "field_harmonizer", "name": "Silero Field Harmonizer :8704 (слушатель 5 баз, 432 Гц)", "x": -50, "z": 85},
    {"id": "go_core",     "name": "Go Core Организм :8085 (шина L1/L2, HDC/KAN)", "x": -70, "z": 70},
    {"id": "sens_gateway", "name": "Sensory Gateway :9000 UDP (рецептор телеметрии)", "x": -70, "z": 60},
    {"id": "clickhouse",  "name": "ClickHouse/chdb :8123 (OLAP-гиперкуб)", "x": 20, "z": 45},
    {"id": "tolmach_go",  "name": "Толмачи Tolmach-Go (rubert312, models/tolmach_go)", "x": -40, "z": 25},
]
# Честные стыки модуль→сервис (по факту: что кого зовёт)
SERVICE_EDGES = [
    ("probe_harness", "openobserve", "пробы шлют события в O2"),
    ("module_symbiosis", "openobserve", "события организма в O2"),
    ("sleep_consolidator", "reflex", "ALERT-SLEEP-DUE → sleep_run"),
    ("symbiosis", "reflex", "ALERT-PULSE-CHECK → get_unified_pulse"),
    ("neural_mesh", "organism", "главный сервер организма"),
    ("project_memory", "cozo", "память-реестр в Cozo"),
    # найдено поиском потерянного (голос/толмачи/пред-ответ)
    ("voice_backend", "silero_tts", "синтез речи TTS v5.6"),
    ("voice_backend", "vosk_stt", "распознавание цеховых команд"),
    ("voice_backend", "tolmach_go", "толмачи rubert312: смысл и антиципация"),
    ("mycelium", "field_harmonizer", "слушатель 5/5 баз, ответ до вопроса"),
]


# ── Нано-сети проекта (слово основателя: 4 800 000 моделек разных видов) ──
# Хосты и числа — по docs/library (mycelium, upk_neural_trainer, биоценоз).
NANO_NETS = [
    {"id": "NANO_GOKAN",   "name": "GoKAN-сплайны — 200 000 (5 баз × 40k)",
     "host": "холобионт", "z": 55,
     "desc": "ковёр mycelium.py: 40k моделек на базу, такт опроса 6 мс"},
    {"id": "NANO_UPK",     "name": "УПК-ансамбль — 600 000+",
     "host": "ядро", "z": 85,
     "desc": "upk_neural_trainer: GoKAN, Цетлин, HDC, Хопфилд, Action Cortex"},
    {"id": "NANO_SENSORY", "name": "Сенсорный биоценоз — 220 000",
     "host": "холобионт", "z": 50,
     "desc": "WNN-вейвлеты, NG-RC резервуары, BAM, глия; признаки за 0.42 мс"},
    {"id": "NANO_HDC",     "name": "HDC-ячейки — 10 240-бит гипервекторы",
     "host": "ядро", "z": 80,
     "desc": "отпечатки чертежей DXF, триграммы Д-РА-КОН"},
    {"id": "NANO_TSETLIN", "name": "Автоматы Цетлина — логика подписей",
     "host": "ядро", "z": 75,
     "desc": "проверка каждой подписи Ed25519, нотариальный строй"},
    {"id": "NANO_SNN",     "name": "Импульсные SNN — 10 000 нейронов",
     "host": "холобионт", "z": 45,
     "desc": "спайкинг-сенсоры без GPU и облачных API"},
    {"id": "NANO_NCA",     "name": "NCA Мордвинцева — 4 096 клеток",
     "host": "холобионт", "z": 45,
     "desc": "клеточные автоматы роста структур"},
    {"id": "NANO_CFC",     "name": "Жидкие сети CfC — 1 000 нейронов",
     "host": "холобионт", "z": 50,
     "desc": "нелинейные дендриты, непрерывное время"},
    {"id": "NANO_EXEC",    "name": "Исполнительный ансамбль — 4 модели",
     "host": "холобионт", "z": 60,
     "desc": "Micro-JEPA + базальные ганглии + Liquid NCP + моторные примитивы"},
    {"id": "NANO_GUILD",   "name": "Гильдии — 20 000 специализированных",
     "host": "конвейер-книга", "z": 65,
     "desc": "кооперация обученных пачек по задачам конвейера"},
]


# ── Что ЕСТЬ дополнительно: Go-организм (концепт/документация) ──
# пакеты лежат в modules/ и flat/ (проверено по факту репозитория)
GO_ORGANS = [
    {"program": "bus",       "name": "Шина bus — 10 дорожек Zero-GC",      "z": 70},
    {"program": "front",     "name": "Front — 7 органов, HDC→Tsetlin",     "z": 65},
    {"program": "polygon",   "name": "Polygon — арбитраж, VetoMask",       "z": 60},
    {"program": "growth",    "name": "Growth — Adversarial Replay",        "z": 55},
    {"program": "stratos",   "name": "Stratos — append-only WAL",          "z": 50},
    {"program": "network",   "name": "Network — UDP-шлюз Tensor+Graph",    "z": 45},
    {"program": "bootstrap", "name": "bootstrap.sh + Makefile (живой запуск)", "z": 40},
    {"program": "cmd_org",   "name": "cmd/organism — дашборд :8080",       "z": 40},
    {"program": "workflows", "name": "Workflows — боты синтеза/сферы",     "z": 35},
]

# ── Что ПЛАНИРОВАЛОСЬ: полная документация + описания Русла (сборщика) ──
# state: "ura" — план и факт сошлись (УРА!!!); "partial" — частично; "gap" — нет факта.
# Смещение координаты дерева плана: X + 160.
# Оценка применимости к новой сборке (слово №90): новое лучше → идём дальше,
# пригодится → состыкуем.
VS_NEW = {
    "ura": "уже в новой сборке",
    "partial": "состыкуем пригодное",
    "gap": "по слову: новое лучше или состыкуем",
}
PLANNED = [
    {"program": "PLAN_BUS",    "name": "Шина: 10 дорожек Zero-GC",        "src": "13-roadmap",   "state": "ura",     "match": "bus"},
    {"program": "PLAN_FRONT",  "name": "Front: 7 органов и предохранители", "src": "13-roadmap",  "state": "ura",     "match": "front"},
    {"program": "PLAN_POLY",   "name": "Polygon: арбитраж через stratos",  "src": "13-roadmap",   "state": "ura",     "match": "polygon"},
    {"program": "PLAN_GROWTH", "name": "Growth: 5 предохранителей",        "src": "13-roadmap",   "state": "ura",     "match": "growth"},
    {"program": "PLAN_STRAT",  "name": "Stratos: WAL + RCU",               "src": "13-roadmap",   "state": "ura",     "match": "stratos"},
    {"program": "PLAN_NET",    "name": "Network: UDP Tensor+Graph, 128 базисов", "src": "13-roadmap", "state": "ura",  "match": "network"},
    {"program": "PLAN_RUN",    "name": "Первый живой запуск (RUN-LOG)",    "src": "ruslo-lab #5", "state": "ura",     "match": "bootstrap"},
    {"program": "PLAN_DASH",   "name": "Дашборд /health /metrics :8080",   "src": "ruslo-lab",    "state": "ura",     "match": "cmd_org"},
    {"program": "PLAN_CI",     "name": "Пробирник в CI (PR #151 Русла)",   "src": "#29 Русло",    "state": "ura",     "match": "probe_harness"},
    {"program": "PLAN_HUB",    "name": "Хаб: полные исходники (PR #152)",  "src": "#29 Русло",    "state": "ura",     "match": "okno"},
    {"program": "PLAN_BOTS",   "name": "Боты: synthes-potok и sfera-potok", "src": "PROJECT-PLAN", "state": "ura",    "match": "workflows"},
    {"program": "PLAN_MOD84",  "name": "Опрос84 модуля МАТРЁШКИ",          "src": "CONCEPT",      "state": "ura",     "match": "probe_harness"},
    {"program": "PLAN_DRAKON", "name": "Редактор схем Д-РА-КОН 4D",        "src": "library",      "state": "ura",     "match": "drakon4d_runtime"},
    {"program": "PLAN_NANO",   "name": "Нано-сети: 4 800 000 моделек",     "src": "полифон. биоценоз", "state": "ura",    "match": "autonomous_lifelong_pulse"},
    {"program": "PLAN_ORG55",  "name": "Органы: расширение 24 → 55",       "src": "models-55",    "state": "partial", "match": None},
    {"program": "PLAN_KUKA",   "name": "Роботы KUKA в цеху",               "src": "library",      "state": "partial", "match": "action_cortex"},
    {"program": "PLAN_LOAD",   "name": "Нагрузка: 100 000 пакетов/сек",    "src": "13-roadmap Э2", "state": "gap",    "match": None},
    {"program": "PLAN_SCEN",   "name": "Сценарии сбоев end-to-end",        "src": "13-roadmap Э3", "state": "gap",    "match": None},
    {"program": "PLAN_BOARD",  "name": "Доска «Круглый стол»",            "src": "PROJECT-PLAN", "state": "gap",     "match": None},
    {"program": "PLAN_FLAT",   "name": "Сверка modules/ ↔ flat/",          "src": "PROJECT-PLAN", "state": "gap",     "match": None},
    {"program": "PLAN_SYNTH",  "name": "synthes-potok: установка",         "src": "PROJECT-PLAN", "state": "gap",     "match": None},
    {"program": "PLAN_APK",    "name": "Факт ПОДБОРА: APK и релиз",        "src": "PROJECT-PLAN", "state": "gap",     "match": None},
    # поиск №91: фрактальность найдена, волна найдена, РА-МАШ-КИ — нет
    {"program": "PLAN_FRACTAL", "name": "Фрактальность МАТРЁШКА(и): 10 уровней 3^(k−1)", "src": "ФРАКТАЛЬНОСТЬ-ВЫЧИСЛЕНИЙ", "state": "ura", "match": "fractal_matryoshka"},
    {"program": "PLAN_NANOWAVE", "name": "Нано вживлены в базу: волна подсвечивает узел", "src": "ЕДИНЫЙ-ЖИВОЙ + ЯЗЫК-НАНО", "state": "ura", "match": "mycelium"},
    {"program": "PLAN_RAMASH64", "name": "РА-МАШ-КИ 6+4 (раскладка 4.8M группами)", "src": "поиск №91: не найдено", "state": "gap", "match": None},
]


def readiness(m: dict) -> tuple:
    """(trit, t, label) по готовности модуля — образное правило доски."""
    if m.get("missing"):
        return -1, 0.1, "offline"
    if not m.get("has_test") and not m.get("has_probe") and m.get("refs_in", 0) == 0:
        return -1, 0.2, "offline"
    if m.get("has_test") and m.get("has_probe"):
        return 1, 1.0, "ready"
    return 0, 0.6, "partial"


def main():
    cat = json.loads(CATALOG.read_text(encoding="utf-8"))
    mods = cat["modules"]
    nodes, edges = [], []

    # ── Корень и диагностическая трилемма ──
    avg_t = round(sum(readiness(m)[1] for m in mods) / len(mods), 3)
    n_ready = sum(1 for m in mods if readiness(m)[0] == 1)
    n_part = sum(1 for m in mods if readiness(m)[0] == 0)
    n_off = sum(1 for m in mods if readiness(m)[0] == -1)

    nodes.append({"id": 0, "name": "КОРНЬ ПРОЕКТА: ПОТОК / МАТРЁШКА-4.0 — воля и замысел основателя",
                  "type": "kon_root", "branch": "ROOT_AXIS", "program": "Manifesto",
                  "x": 0, "y": 0, "z": 100, "t": 0.0,
                  "desc": "Исток:84 модуля,9 семейств (+прочее), сервисы и тела. Отсюда растёт всё."})
    nodes.append({"id": 1, "name": "ТРИЛЕММА СТЫКИ84: модуль в строю?",
                  "type": "trilemma", "branch": "ROOT_AXIS", "program": "module board :8200",
                  "x": 0, "y": 0, "z": 95, "t": avg_t, "condition_param": "readiness",
                  "desc": "+1 тест И проба · 0 хотя бы одно/ссылки · −1 ничего"})
    nodes.append({"id": 2, "name": f"+1 В СТРОЮ: {n_ready}", "type": "verdict_pos",
                  "branch": "ROOT_AXIS", "program": "ГОТОВ", "x": 30, "y": 0, "z": 92, "t": 1.0,
                  "desc": "Дышит и покрыт тестами — эталон участия"})
    nodes.append({"id": 3, "name": f"0 ЧАСТИЧНО: {n_part}", "type": "verdict_mid",
                  "branch": "ROOT_AXIS", "program": "ЧАСТИЧНО", "x": 0, "y": 0, "z": 92, "t": 0.6,
                  "desc": "Есть тест ИЛИ проба ИЛИ на него ссылаются"})
    nodes.append({"id": 4, "name": f"−1 НЕ ПОДКЛЮЧЁН: {n_off}", "type": "verdict_neg",
                  "branch": "ROOT_AXIS", "program": "НЕ ПОДКЛЮЧЁН", "x": -30, "y": 0, "z": 92, "t": 0.2,
                  "desc": "Живёт вне организма — кандидат на подключение"})
    edges += [
        {"source": 0, "target": 1, "trit": "+1", "desc": "замысел → диагностика стыков"},
        {"source": 1, "target": 2, "trit": "+1", "desc": "вердикт: в строю"},
        {"source": 1, "target": 3, "trit": "0", "desc": "вердикт: частично"},
        {"source": 1, "target": 4, "trit": "-1", "desc": "вердикт: не подключён"},
    ]

    # ── Семейства (10 ветвей) ──
    fam_nodes, fam_ids = {}, {}
    for i, fam in enumerate(FAM_ORDER):
        fm = [m for m in mods if m["family"] == fam]
        if not fm:
            continue
        fid = 10 + i
        y = i * 20 - 90
        x, z = FAM_XZ[fam]
        f_ready = sum(1 for m in fm if readiness(m)[0] == 1)
        f_off = sum(1 for m in fm if readiness(m)[0] == -1)
        f_t = round(sum(readiness(m)[1] for m in fm) / len(fm), 3)
        f_trit = -1 if f_off else (1 if f_ready == len(fm) else 0)
        fam_ids[fam] = fid
        fam_nodes[fam] = (x, y, z, f_t)
        place = fm[0].get("place", "")
        nodes.append({"id": fid, "name": f"ВЕТВЬ «{fam}»: {len(fm)} модулей",
                      "type": "family", "branch": f"FAM_{fam.upper().replace(' ', '_')}",
                      "program": f"{f_ready}/{len(fm)} в строю",
                      "x": x, "y": y, "z": z, "t": f_t,
                      "desc": place or fam})
        edges.append({"source": 0, "target": fid, "trit": {1: "+1", 0: "0", -1: "-1"}[f_trit],
                      "desc": f"семейство {fam}: {f_ready} готово" + (f", {f_off} не подключено" if f_off else "")})

    # ── Модули (84 юнита) ──
    mod_ids = {}
    by_fam_idx = {f: 0 for f in FAM_ORDER}
    for i, m in enumerate(sorted(mods, key=lambda x: (FAM_ORDER.index(x["family"]), x["id"]))):
        fam = m["family"]
        x, y, z, _ = fam_nodes[fam]
        k = by_fam_idx[fam]
        by_fam_idx[fam] += 1
        spread = (k % 7) - 3                      # ±3 позиции вокруг оси ветви
        trit, t, label = readiness(m)
        mid = 100 + i
        mod_ids[m["id"]] = mid
        nodes.append({
            "id": mid, "name": m["id"], "type": "module", "branch": f"FAM_{fam.upper().replace(' ', '_')}",
            "program": m["id"], "readiness": label,
            "x": x + spread * 4, "y": y + (k // 7) * 6 - (len(m["id"]) % 5), "z": z, "t": t,
            "desc": (m.get("purpose") or "")[:160],
            "has_test": m["has_test"], "has_probe": m["has_probe"], "api": len(m["api"]),
            "refs_in": m["refs_in"],
        })
        edges.append({"source": fam_ids[fam], "target": mid,
                      "trit": {1: "+1", 0: "0", -1: "-1"}[trit],
                      "desc": f"{label}: тест={'✓' if m['has_test'] else '—'} проба={'✓' if m['has_probe'] else '—'}"})

    # ── Стыки модуль → модуль (308 реальных вызовов из опроса) ──
    seen = set()
    for m in mods:
        for r in m.get("refs_out_names", []):
            if r in mod_ids and (m["id"], r) not in seen:
                seen.add((m["id"], r))
                tgt = next(x for x in mods if x["id"] == r)
                tt = readiness(tgt)[0]
                edges.append({"source": mod_ids[m["id"]], "target": mod_ids[r],
                              "trit": {1: "+1", 0: "0", -1: "-1"}[tt],
                              "desc": "вызов API (опрос)"})

    # ── Сервисы и тела вне реестра ──
    for i, s in enumerate(SERVICES):
        sid = 200 + i
        nodes.append({"id": sid, "name": s["name"], "type": "service",
                      "branch": "EXTERNAL_BODIES", "program": s["id"],
                      "x": s["x"], "y": -95, "z": s["z"], "t": 1.0,
                      "desc": "Вне реестра84 — стык по слову; health-чек на доске :8200"})
        edges.append({"source": 0, "target": sid, "trit": "0",
                      "desc": "тело/сервис: связь обслуживается, не через опрос"})
    svc_ids = {s["id"]: 200 + i for i, s in enumerate(SERVICES)}
    # сервис-ссылки: имя модуля → какой сервис (по факту TARGETS/цепочек)
    alias = {"module_symbiosis": "symbiosis", "symbiosis": "symbiosis"}
    for src, dst, desc in SERVICE_EDGES:
        s_id = mod_ids.get(src) or mod_ids.get(alias.get(src, ""))
        if s_id and dst in svc_ids:
            edges.append({"source": s_id, "target": svc_ids[dst], "trit": "+1", "desc": desc})

    # ── Нано-сети: ветвь FAM_НАНО-СЕТИ + юниты-сети + стыки хост→сеть ──
    nano_fam_id = 300
    nodes.append({"id": nano_fam_id, "name": "FAM_НАНО-СЕТИ",
                  "type": "family", "branch": "FAM_НАНО-СЕТИ",
                  "x": 40, "y": 60, "z": 55, "t": 1.0,
                  "desc": ("нано-мир проекта: по слову основателя "
                           "4 800 000 моделек разных видов; хосты — "
                           "ядро/холобионт/конвейер")})
    fam_ids["НАНО-СЕТИ"] = nano_fam_id
    fam_nodes["НАНО-СЕТИ"] = (40, 60, 55, 1.0)
    nano_ids = {}
    for i, n in enumerate(NANO_NETS):
        nid = 310 + i
        nano_ids[n["id"]] = nid
        kx, ky = (i % 5) - 2, (i // 5) * 8 - 4
        nodes.append({"id": nid, "name": n["name"], "type": "nanonet",
                      "branch": "FAM_НАНО-СЕТИ", "program": n["id"],
                      "readiness": "ready",
                      "x": 40 + kx * 9, "y": 60 + ky, "z": n["z"],
                      "t": 1.0, "desc": n["desc"]})
        host_fam = n["host"].upper().replace(" ", "_")
        host_id = fam_ids.get(n["host"])
        if host_id:
            edges.append({"source": host_id, "target": nid, "trit": "+1",
                          "desc": f"хост {n['host']}: {n['desc'][:60]}"})

    # ── Дерево «ЧТО ЕСТЬ»: дополнение — Go-организм (по документации) ──
    go_fam_id = 60
    nodes.append({"id": go_fam_id, "name": "FAM_GO-ОРГАНИЗМ",
                  "type": "family", "branch": "FAM_GO-ОРГАНИЗМ",
                  "x": -90, "y": -40, "z": 70, "t": 1.0,
                  "desc": "Go-часть концепта: пакеты modules/ и flat/ "
                          "(по docs/13-roadmap и факту репозитория)"})
    fam_ids["Go-организм"] = go_fam_id
    for i, g in enumerate(GO_ORGANS):
        nodes.append({"id": 70 + i, "name": g["name"], "type": "goorgan",
                      "branch": "FAM_GO-ОРГАНИЗМ", "program": g["program"],
                      "readiness": "ready",
                      "x": -90 + (i % 3) * 10 - 10, "y": -40 + (i // 3) * 12,
                      "z": g["z"], "t": 1.0,
                      "desc": "существует в репозитории (факт: find/ls)"})
        edges.append({"source": go_fam_id, "target": 70 + i, "trit": "+1",
                      "desc": "есть: пакет собран и опробован"})

    # ── Дерево «ЧТО ПЛАНИРОВАЛОСЬ» — со смещённой координатой X+160 ──
    planned_root = 400
    nodes.append({"id": planned_root, "name": "ЧТО ПЛАНИРОВАЛОСЬ (дерево, X+160)",
                  "type": "planned_root", "branch": "PLANNED",
                  "x": 160, "y": 0, "z": 60, "t": 0.5,
                  "desc": ("планы из полной документации (13-roadmap, "
                           "PROJECT-PLAN, registry/models-55) и описаний "
                           "Русла-сборщика; смещение X+160 от дерева факта")})
    edges.append({"source": 0, "target": planned_root, "trit": "0",
                  "desc": "второе дерево: параллельно факту, координата сдвинута"})

    # поиск целей совмещения: program/name → id узла факта
    by_key = {}
    for n in nodes:
        for k in (n.get("program"), n.get("name")):
            if k and k not in by_key:
                by_key[k] = n["id"]

    n_ura, n_partial, n_gap = 0, 0, 0
    ura_event_id = 405
    for i, pl in enumerate(PLANNED):
        pid = 410 + i
        y = (i % 11) * 8 - 40
        x = 160 + (i // 11) * 30
        trit = {"ura": "+1", "partial": "0", "gap": "-1"}[pl["state"]]
        if pl["state"] == "ura":
            n_ura += 1
        elif pl["state"] == "partial":
            n_partial += 1
        else:
            n_gap += 1
        nodes.append({"id": pid, "name": pl["name"], "type": "planned",
                      "branch": "PLANNED", "program": pl["program"],
                      "readiness": pl["state"],
                      "x": x, "y": y, "z": 55, "t": {"ura": 1.0,
                      "partial": 0.5, "gap": 0.1}[pl["state"]],
                      "desc": "источник: " + pl["src"] + "; состояние: " + pl["state"] + "; к новой сборке: " + VS_NEW[pl["state"]]})
        edges.append({"source": planned_root, "target": pid, "trit": trit,
                      "desc": f"план по {pl['src']}"})
        tgt = by_key.get(pl["match"]) if pl["match"] else None
        if tgt:
            if pl["state"] == "ura":
                edges.append({"source": pid, "target": tgt, "trit": "+1",
                              "desc": f"УРА!!! совмещение: «{pl['name']}» "
                                      f"— план и факт сошлись"})
            elif pl["state"] == "partial":
                edges.append({"source": pid, "target": tgt, "trit": "0",
                              "desc": f"частично: «{pl['name']}» — есть "
                                      f"фрагмент, план не весь закрыт"})

    # событие УРА!!! — точка совмещения двух деревьев
    nodes.append({"id": ura_event_id, "name": "СОБЫТИЕ УРА!!!",
                  "type": "event", "branch": "PLANNED",
                  "program": "EVENT_URA",
                  "x": 80, "y": 0, "z": 75, "t": 1.0,
                  "desc": (f"совмещение дерева плана и дерева факта: "
                           f"{n_ura} совпало, {n_partial} частично, "
                           f"{n_gap} ещё в плане")})
    edges.append({"source": planned_root, "target": ura_event_id, "trit": "+1",
                  "desc": f"УРА!!! совмещений: {n_ura}; частично: {n_partial}; "
                          f"ждут плана: {n_gap}"})

    scheme = {
        "id": "potok_project_map",
        "title": "ПОТОК — Два дерева Д-РА-КОН: что есть и что планировалось (УРА!!!)",
        "description": ("Два дерева на языке 4D Д-РА-КОН. ДЕРЕВО ФАКТА: "
                        "корень → трилемма стыки84 → ветви-семейства → юниты-"
                        "модули → стыки опроса → Go-организм → нано-сети "
                        "(4.8 млн моделек по слову основателя) → сервисы. "
                        "ДЕРЕВО ПЛАНА (смещение X+160): планы из полной "
                        "документации (13-roadmap, PROJECT-PLAN, models-55) "
                        "и описаний Русла-сборщика; при совмещении с фактом "
                        "— событие УРА!!! (n совпало). X — контур, Y — ось, "
                        "Z — когнитивный план, t — готовность/статус плана."),
        "target_model": "ПОТОК / МАТРЁШКА-4.0 (software project map)",
        "version": "1.0",
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "source": "module_catalog.json (опрос84) + Д-РА-КОН 4D",
        "dimensions": {
            "X": "Программный Контур (worldview −20 · сервисы +20 · холобионт −60 · дракон +60)",
            "Y": "Ось семейства (10 ветвей от −90 до +90 — «сферы» стыка соратников)",
            "Z": "Когнитивный план (10 физика … 90 сознание/КОНы)",
            "t": "Готовность модуля/ветви (1.0 тест+проба … 0.0 не подключён)",
        },
        "ternary_logic": {
            "+1": "В СТРОЮ — тест и проба, дышит в организме",
            "0": "ЧАСТИЧНО — есть тест или проба или на него ссылаются",
            "-1": "НЕ ПОДКЛЮЧЁН — живёт вне организма, кандидат на стыковку",
        },
        "stats": {"nodes": len(nodes), "edges": len(edges),
                  "modules": len(mods), "nanonets": len(NANO_NETS),
                  "go_organs": len(GO_ORGANS),
                  "planned": len(PLANNED), "ura": n_ura,
                  "planned_partial": n_partial, "planned_gap": n_gap,
                  "refs": len(seen),
                  "ready": n_ready, "partial": n_part, "offline": n_off},
        "nodes": nodes,
        "edges": edges,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(scheme, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"схема: {OUT.name} — узлов {len(nodes)}, рёбер {len(edges)} "
          f"(модулей {len(mods)}, стыков {len(seen)}; +1={n_ready} 0={n_part} −1={n_off})")


if __name__ == "__main__":
    main()
