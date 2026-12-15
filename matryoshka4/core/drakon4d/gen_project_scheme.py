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
]
# Честные стыки модуль→сервис (по факту: что кого зовёт)
SERVICE_EDGES = [
    ("probe_harness", "openobserve", "пробы шлют события в O2"),
    ("module_symbiosis", "openobserve", "события организма в O2"),
    ("sleep_consolidator", "reflex", "ALERT-SLEEP-DUE → sleep_run"),
    ("symbiosis", "reflex", "ALERT-PULSE-CHECK → get_unified_pulse"),
    ("neural_mesh", "organism", "главный сервер организма"),
    ("project_memory", "cozo", "память-реестр в Cozo"),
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

    scheme = {
        "id": "potok_project_map",
        "title": "ПОТОК — Схема проекта и связей (84 модуля, 10 ветвей, нано-сети, сервисы)",
        "description": ("Образная карта проекта языком 4D Д-РА-КОН: корень-замысел → "
                        "трилемма стыки84 → ветви-семейства → юниты-модули → реальные "
                        "стыки опроса (308) → нано-сети (4.8 млн моделек по слову "
                        "основателя: GoKAN 200k, УПК 600k+, биоценоз 220k…) → "
                        "сервисы и тела. X — контур, Y — ось "
                        "семейства, Z — когнитивный план, t — готовность. Триты: "
                        "+1 в строю / 0 частично / −1 не подключён."),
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
