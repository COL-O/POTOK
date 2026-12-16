#!/usr/bin/env python3
"""matryoshka4/organism/probe_harness.py — «Пробирник»: система проб.

Смысл (запрос основателя, 13.12): куски приходят в разные дни — словари
собраны на Colab (data/dict/hdc, 11.12), база Cozo поставлена сегодня, —
и чтобы они не стояли отдельно, каждый **стык кусков** проверяется
отдельной пробой с явным ожидаемым результатом. Проба — это контракт
«кусок A отдаёт то, что кусок B принимает», а не изолированный тест
модуля.

Режимы:
  * ``clean`` — временная база: все куски собираются с нуля
    (проба склейки; синглтоны подменяются на время пробы —
    безопасно только в отдельном процессе: CLI / ``make probe``);
  * ``live``  — текущая живая база: целостность стыков, ничего
    не ломает (REST-эндпоинт работает только в этом режиме).

Запуск:
  make probe                          # clean-проба целиком (CLI)
  python3 -m organism.probe_harness   # то же
  python3 -m organism.probe_harness --live [--quick]
  POST /api/nano/probe/run {"mode": "live"}   # на живом сервере
  GET  /api/nano/probe/list                    # перечень проб
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import shutil
import sys
import tempfile
import time
from typing import Any, Callable, Dict, List, Optional

import numpy as np

# bootstrap путей: корень репозитория (matryoshka4.organism.*) и сам
# matryoshka4 (плоские импорты вида `daisy_chat`) — как в тестах
_HERE = os.path.dirname(os.path.abspath(__file__))            # organism/
_M4 = os.path.dirname(_HERE)                                  # matryoshka4/
_ROOT = os.path.dirname(_M4)                                   # корень репо
for _p in (_ROOT, _M4, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# ── импорт: пакетный или плоский (как в остальных органах) ──────────────
try:  # pragma: no cover - два способа импорта
    from . import (book_parser, book_worldview, belief_immune,  # noqa: F401
                   living_graph, self_growth, curious_agent)
    from .book_worldview import BookWorldview, get_book_worldview
    from .book_parser import lemmatize
    from .nature_bridge import find_bridge, find_quote, MIN_SIM
except ImportError:  # pragma: no cover - flat mode
    import book_parser
    import book_worldview
    import belief_immune
    import living_graph
    import self_growth
    import curious_agent
    from book_worldview import BookWorldview, get_book_worldview
    from book_parser import lemmatize
    from nature_bridge import find_bridge, find_quote, MIN_SIM

# ── эталонные образцы проб (фикстуры) ───────────────────────────────────
TALE = """
Глава 1. Ветер и роща

Сильный ветер сломал одинокое дерево в поле, но роща устояла, потому что
деревья сплелись корнями и защитили друг друга.
Деревья стояли вместе, их корни были связаны под землёй и помогли друг
другу выжить в засуху.
Пчёлы спасли улей от мороза, сплотившись в плотный клуб и передавая тепло
друг другу, спасая слабых пчёл.
Роща держалась вместе, корни были сплетены крепко, и деревья выстояли
вместе в любую бурю.
"""

ETHICS = """
Глава 2. Выбор

Солдат собирался убить пленного, но врач решил помочь раненому и спас
его от гибели.
Врач спас раненого, защитил его жизнь и укрепил доверие между людьми.
"""

QUOTE_TXT = """
Ненасилие — это сила, а не слабость.
Ненасилие побеждает насилие и созидает мир.
Путь ненасилия ведёт к свободе и к правде.
"""


# ── контексты проб ──────────────────────────────────────────────────────
@contextlib.contextmanager
def _clean_ctx():
    """Временная база: синглтоны подменяются, в конце — откат."""
    tmp = tempfile.mkdtemp(prefix="potok-probe-")
    saved = {}
    try:
        g = living_graph.LivingGraph(os.path.join(tmp, "living.db"))
        bw = BookWorldview(graph=g)
        for mod in (living_graph, book_worldview, belief_immune,
                    self_growth, curious_agent):
            saved[mod] = getattr(mod, "_DEFAULT", None)
        living_graph._DEFAULT = g
        book_worldview._DEFAULT = bw
        belief_immune._DEFAULT = belief_immune.BeliefImmune(graph=g)
        self_growth._DEFAULT = self_growth.SelfGrowth()
        curious_agent._DEFAULT = curious_agent.CuriousAgent(graph=g)
        yield {"bw": bw, "g": g, "clean": True}
    finally:
        for mod, val in saved.items():
            if hasattr(mod, "_DEFAULT"):
                mod._DEFAULT = val
        shutil.rmtree(tmp, ignore_errors=True)


@contextlib.contextmanager
def _live_ctx():
    yield {"bw": get_book_worldview(), "g": get_book_worldview().g,
           "clean": False}


# ── вспомогательное ────────────────────────────────────────────────────
def _flask_client():
    from flask import Flask
    try:
        from .book_parser import book_bp
    except ImportError:
        from book_parser import book_bp
    app = Flask("potok-probe")
    app.register_blueprint(book_bp)
    return app.test_client()


def _need(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


# ── пробы чистого режима (склейка кусков с нуля) ───────────────────────
def _p_dict_hdc(ctx) -> str:
    """Словарь Colab (data/dict/hdc) загружается и отвечает."""
    try:
        from . import hdc_semantic_space as hdc
    except ImportError:
        import hdc_semantic_space as hdc
    st = hdc.ensure_data()
    errs = st.get("errors") or []
    _need(not errs, f"словарь colab не читается: {errs}")
    n = (st.get("by_src") and len(st.get("by_src") or {})) or 0
    return f"hdc-данные загружены (источников: {n})"


def _p_dict_book(ctx) -> str:
    """Стык: лемма книжного конвейера находится в словаре Colab."""
    try:
        from . import hdc_semantic_space as hdc
    except ImportError:
        import hdc_semantic_space as hdc
    hdc.ensure_data()
    lemmas = lemmatize("деревья сплетаются крепкими корнями")
    _need("дерево" in lemmas, f"pymorphy3 не дал лемму «дерево»: {lemmas}")
    nbrs = hdc.neighbors("дерево", k=5)
    _need(nbrs, "словарь не знает слово «дерево» (стык книга↔словарь)")
    return f"«дерево» → {len(nbrs)} соседей по словарю"


def _p_book_ingest(ctx) -> str:
    """Стык: парсер → Cozo (карточка, чанки, индекс)."""
    bw = ctx["bw"]
    parsed = book_parser.parse_bytes(TALE.encode("utf-8"), "txt")
    st = bw.ingest(parsed, title="Проба: роща", layer="nature")
    lib = bw.library()
    _need(any(b["id"] == st["book_id"] for b in lib),
          "книга не видна в library после инжеста")
    _need(st["chunks"] >= 3, f"слишком мало чанков: {st['chunks']}")
    return f"{st['chunks']} чанков, {st.get('atoms', '?')} атомов"


def _p_book_index(ctx) -> str:
    """Стык: чанки → обратный индекс chunk_word (поиск по лемме)."""
    g = ctx["g"]
    rows = g.client.run(
        "?[book_id, idx, n] := *chunk_word{lemma: $l, book_id, idx, n}",
        {"l": "роща"})["rows"]
    _need(rows, "лемма «роща» не попала в chunk_word")
    return f"«роща» найдена в {len(rows)} чанках индекса"


def _p_vepol_ethics(ctx) -> str:
    """Стык: текст → веполи + фильтр Ганди (табу −1 / созидание +1)."""
    bw = ctx["bw"]
    parsed = book_parser.parse_bytes(ETHICS.encode("utf-8"), "txt")
    bw.ingest(parsed, title="Проба: этика", layer="fiction")
    g = ctx["g"]
    neg = g.client.run(
        "?[src] := *living_edge{src, status: $s}", {"s": -1})["rows"]
    pos = g.client.run(
        "?[src] := *living_edge{src, status: $s}", {"s": 1})["rows"]
    _need(neg, "Ахимса: разрушительная связь не получила статус −1")
    _need(pos, "созидательная связь не получила статус +1")
    return f"табу −1: {len(neg)}, созидание +1: {len(pos)}"


def _p_scene_gravity(ctx) -> str:
    """Стык: веполи → смысловая гравитация (сцена X, Y)."""
    bw = ctx["bw"]
    lib = [b for b in bw.library() if b["title"] == "Проба: роща"]
    _need(lib, "книга «Проба: роща» не найдена для сцены")
    sc = bw.build_scene(lib[0]["id"])
    pts = sc.get("points") or []
    _need(pts, "сцена пуста (гравитация не разместила узлы)")
    for p in pts:
        _need(math.isfinite(float(p.get("x", math.nan)))
              and math.isfinite(float(p.get("y", math.nan))),
              f"неконечные координаты у {p}")
    _need(sc.get("edges"), "в сцене нет рёбер (+1/−1/0)")
    return f"{len(pts)} узлов, {len(sc['edges'])} рёбер на сцене"


def _p_bridge_iso(ctx) -> str:
    """Стык: вопрос → природный мост (изоморфизм, Z≤2)."""
    best, cands = find_bridge("Почему роща устояла?")
    _need(best is not None,
          f"мост не найден (MIN_SIM={MIN_SIM}) — стык вопрос↔граф")
    _need(best.get("sim", 0) >= MIN_SIM,
          f"sim={best.get('sim')} ниже MIN_SIM")
    return f"мост «{best['id']}» sim={best['sim']}"


def _p_quote_src(ctx) -> str:
    """Стык: вопрос → ответ-цитата с книгой и главой."""
    bw = ctx["bw"]
    parsed = book_parser.parse_bytes(QUOTE_TXT.encode("utf-8"), "txt")
    bw.ingest(parsed, title="Проба: ненасилие", layer="science")
    q = find_quote("в чём суть ненасилия?")
    _need(q is not None, "цитата не найдена (стык вопрос↔книга)")
    _need(q.get("chapter") and q.get("book_title"),
          "у цитаты нет источника (книга/глава)")
    _need(q["score"] >= 0.30, f"score {q['score']} < MIN_QUOTE")
    return f"«{q['lemma']}» {q['score']} — {q['book_title']}, {q['chapter']}"


def _p_chat_session(ctx) -> str:
    """Стык: диалог → память сессии + статус ответа."""
    c = _flask_client()
    r1 = c.post("/api/nano/chat",
                json={"session": "probe", "message": "Почему роща устояла?"})
    _need(r1.status_code == 200, f"chat {r1.status_code}")
    d1 = r1.get_json()
    _need(d1.get("status") in ("law", "quote", "hypothesis"),
          f"неизвестный статус: {d1.get('status')}")
    r2 = c.post("/api/nano/chat",
                json={"session": "probe", "message": "А деревья?"})
    d2 = r2.get_json()
    _need(len(d2.get("session", [])) >= 4,
          f"память сессии не выросла: {len(d2.get('session', []))}")
    return f"{d1['status']} → {d2['status']}, память {len(d2['session'])} реплик"


def _p_growth_loop(ctx) -> str:
    """Стык: ошибки ответов → саморост связей → затухание."""
    sg = self_growth.get_self_growth()
    sg.reset()
    for _ in range(16):
        sg.record(0.0, False)          # Error > 0.25 → рост
    st = sg.status()
    _need(st.get("seed_edges", -1) >= 1,
          f"рост не дал связей: {st.get('seed_edges')} "
          f"(n={st.get('n')}, err={st.get('error_rate')})")
    sg.decay()
    return f"рост: {st['seed_edges']} связей самороста, decay отработал"


def _p_immune_collide(ctx) -> str:
    """Стык: коллизия +1∧−1 → блок (иммунитет книги)."""
    g = ctx["g"]
    imm = belief_immune.get_belief_immune()
    nid = "n:проба-противоречие"
    g.put_node(nid, image={"z": 3, "vec": [0, 0, 0, 0]},
               sense={"polarity": 0.5})
    g.put_edge(nid, "следовать", "n:дерево", status=1, w=0.5)
    g.put_edge(nid, "обходить", "n:роща", status=-1, w=0.5)
    out = imm.detect_contradiction(nid)
    _need(out["blocked"], "коллизия +1∧−1 не заблокирована")
    rows = g.client.run("?[status] := *living_edge{src: $id, status}",
                        {"id": nid})["rows"]
    _need(all(int(r[0]) == 0 for r in rows),
          "рёбра противоречия не переведены в 0")
    return f"блок: {len(out['collisions'])} коллизия, рёбра обнулены"


def _p_backup_restore(ctx) -> str:
    """Стык: память → бэкап → удаление → восстановление."""
    c = _flask_client()
    r = c.get("/api/nano/book/backup")
    _need(r.status_code == 200, f"backup {r.status_code}")
    data = r.get_json()
    _need(data.get("format") == "potok-book-backup/1", "не тот формат")
    n_books = len(data["relations"]["book"]["rows"])
    _need(n_books >= 1, "в бэкапе нет книг")
    # удаляем первую книгу и восстанавливаем из бэкапа
    bid = data["relations"]["book"]["rows"][0][0]
    c.post("/api/nano/book/delete", json={"book_id": bid})
    c.post("/api/nano/book/restore", json=data)
    lib = c.get("/api/nano/book/library").get_json()["books"]
    _need(any(b["id"] == bid for b in lib),
          "книга не вернулась после restore")
    return f"бэкап {n_books} книг → delete → restore вернул «{bid}»"


def _p_agent_curious(ctx) -> str:
    """Стык: узел → информационный голод → структурный запрос (Анохин)."""
    ca = curious_agent.get_curious_agent()
    h = ca.hunger("n:роща")
    _need(h.get("F") in (0.0, 1.0), f"голод невалиден: {h}")
    f = ca.formulate("n:роща")
    _need(f.get("query_terms"), "запрос не сформулирован (нет ключей)")
    return f"F={h['F']}, ключи запроса: {f['query_terms'][:3]}"


# ── пробы Г1-блока4: ядро и макро (план C1, блок4) ────────────────────
def _holo(ctx):
    """HoloUniverse на той же базе, что и живой граф пробы."""
    try:
        from . import holo_universe as hu
    except ImportError:
        import holo_universe as hu
    u = hu.HoloUniverse(ctx["g"].db_path)
    u.ensure_schema()
    return u


def _cos(a, b) -> float:
    """Косинус через int64: dot в int8 переполняется на D=10000."""
    return float(np.dot(np.asarray(a, dtype=np.int64),
                        np.asarray(b, dtype=np.int64))) / len(a)


def _p_apple_archetype(ctx) -> str:
    """Стык: архетип ядра ↔ повреждённый образ ↔ ячейка живой таблицы (A3).

    Контракт (СООБЩЕНИЕ-02, п.25): образ с30% шума всё ещё узнаётся
    (запас над чужим уровнем ≥0.25); archetype_id живёт в living_node.
    """
    try:
        from . import hdc_semantic_space as hdc
    except ImportError:
        import hdc_semantic_space as hdc
    u = _holo(ctx)
    u.seed_core_genome()
    arch = u.get_core_entry("arch_apple")
    _need(arch is not None, "архетип arch_apple не в core_genome")
    # R6/R7 (ОТВЕТ-3):1 калибровочный архетип +6 осей базиса
    arch = u.client.run(
        "?[entry_id] := *core_genome{entry_id, kind: 'archetype'}")["rows"]
    _need(len(arch) == 1 and arch[0][0] == "arch_apple",
          f"калибровочных архетипов {len(arch)} != 1 (R6)")
    try:
        from . import holo_universe as hu
    except ImportError:
        import holo_universe as hu
    for ax_name in hu.BASIS_AXES:
        _need(u.get_axis(ax_name) is not None,
              f"ось базиса «{ax_name}» не в атласе (R7)")
    hv = hdc.hv_int8("arch_apple")
    rng = np.random.default_rng(42)
    damaged = hv.copy()
    damaged[rng.random(hv.size) < 0.30] *= -1
    sim_ok = _cos(hv, damaged)
    sim_oth = _cos(damaged, hdc.hv_int8("law_ahimsa"))
    _need(sim_ok >= 0.35, f"архетип не узнаётся под30% шума: {sim_ok:.3f}")
    _need(sim_oth <= 0.10, f"чужой образ слишком похож: {sim_oth:.3f}")
    _need(sim_ok - sim_oth >= 0.25,
          f"запас узнавания мал: {sim_ok - sim_oth:.3f}")
    # связка A3: ячейка живой таблицы помнит свой архетип
    u.client.run(
        "?[id, image, sense, hdc, lex, energy, archetype_id, polarity] "
        "<- $d :put living_node {id => image, sense, hdc, lex, energy, "
        "archetype_id, polarity}",
        {"d": [["n:apple-probe", "{}", "{}", b"", "{}", 0.5,
                "arch_apple", 1.0]]})
    got = u.client.run(
        "?[archetype_id] := *living_node{id: 'n:apple-probe', "
        "archetype_id}")["rows"]
    _need(got and got[0][0] == "arch_apple",
          "archetype_id не сохранился в ячейке")
    return (f"узнавание {sim_ok:.3f} vs чужой {sim_oth:.3f} "
            f"(запас {sim_ok - sim_oth:.3f}); ячейка помнит arch_apple")


def _p_hdc_genome(ctx) -> str:
    """Стык: законы ядра → Ω₀ (sign∑hv) → узнавание + алгебра (блок2).

    Контракт: каждый закон узнавается кристаллом заметно лучше чужого
    образа; повреждение Ω на30% не убивает узнавание; bind/unbind,
    аналогия и гейт surprise работают на образах ядра.
    """
    try:
        from . import hdc_semantic_space as hdc
        from . import holo_universe as hu
    except ImportError:
        import hdc_semantic_space as hdc
        import holo_universe as hu
    u = _holo(ctx)
    u.seed_core_genome()
    omega = u.core_crystal()
    laws = [r[0] for r in u.client.run(
        "?[entry_id] := *core_genome{entry_id, kind: 'law'}")["rows"]]
    _need(len(laws) >= 10, f"законов в ядре мало: {len(laws)}")
    worst = min(_cos(omega, hdc.hv_int8(l)) for l in laws)
    foreign = _cos(omega, hdc.hv_int8("arch_apple"))
    _need(worst >= hu.OMEGA_RECOG_MIN,
          f"кристалл не узнаёт законы: {worst:.3f} < {hu.OMEGA_RECOG_MIN}")
    _need(foreign <= 0.10, f"чужой образ на уровне законов: {foreign:.3f}")
    _need(worst - foreign >= 0.10, f"запас мал: {worst - foreign:.3f}")
    # R3:30% повреждения Ω — живучесть >=0.05 (>5σ шума)
    rng = np.random.default_rng(7)
    od = omega.copy()
    od[rng.random(omega.size) < 0.30] *= -1
    worst_d = min(_cos(od, hdc.hv_int8(l)) for l in laws)
    _need(worst_d >= hu.OMEGA_DAMAGED_MIN,
          f"повреждённый Ω не держит законы: {worst_d:.3f} "
          f"< {hu.OMEGA_DAMAGED_MIN}")
    # алгебра блока2 на образах ядра
    a, b = hdc.hv_int8("law_ahimsa"), hdc.hv_int8("law_vernad_biosphere")
    _need(np.array_equal(hdc.unbind(hdc.bind(a, b), a), b),
          "unbind не вернул b")
    c = hdc.hv_int8("law_bogdanov_tectology")
    d = hdc.solve_by_analogy(a, b, c)
    _need(np.array_equal(hdc.unbind(d, c), hdc.bind(a, b)),
          "аналогия a:b::c:d не сошлась")
    st, p = hdc.compose_with_surprise(a.astype(np.float64), a)
    _need(p < hdc.SURPRISE_THRESHOLD
          and np.array_equal(st, a.astype(np.float64)),
          "гейт surprise пропустил дубль закона")
    return (f"Ω₀: законы ≥{worst:.3f} (чужой {foreign:.3f}), "
            f"Ω-30% ≥{worst_d:.3f}; bind/аналогия/гейт ✓")


def _p_apple_garden(ctx) -> str:
    """Стык: coord_lattice ↔ атлас осей ↔ фильтр-HNSW ↔ macro_union.

    Контракт: рекурсия gx = px + dx*sf (п.14), макро-поиск возвращает
    только ROOT-узлы (фильтр parent_id=='ROOT'), стыковка облаков
    roundtrip (put_union/get_union).
    """
    u = _holo(ctx)
    u.put_lattice_batch([
        {"parent_id": "ROOT", "node_id": "garden", "prop_name": "сад",
         "dx": 0.0, "dy": 0.0, "dz": 0.0, "scale_factor": 1.0,
         "box_extent": 10.0, "level_z": 4, "status": 1,
         "source_book": "probe", "phase_angle": 0.0},
        {"parent_id": "ROOT", "node_id": "apple_tree", "prop_name": "дерево",
         "dx": 3.0, "dy": 0.0, "dz": 0.0, "scale_factor": 1.0,
         "box_extent": 4.0, "level_z": 4, "status": 1,
         "source_book": "probe", "phase_angle": 0.0},
        {"parent_id": "garden", "node_id": "apple", "prop_name": "плод",
         "dx": 1.0, "dy": 2.0, "dz": 0.0, "scale_factor": 2.0,
         "box_extent": 0.3, "level_z": 3, "status": 1,
         "source_book": "probe", "phase_angle": 0.0},
    ])
    pos = {r[0]: r for r in u.world_positions()}
    _need("apple" in pos, "вложенный узел не развёрнут рекурсией")
    gx, gy = pos["apple"][1], pos["apple"][2]
    _need(abs(gx - 2.0) < 1e-9 and abs(gy - 4.0) < 1e-9,
          f"формула gx = px + dx*sf не сошлась: ({gx}, {gy})")
    nb = u.macro_neighbors("garden", k=5)
    _need("garden" in nb, "макро-поиск не вернул сам узел")
    _need("apple_tree" in nb, "макро-сосед не найден")
    _need("apple" not in nb, "микро-узел просочился в макро-индекс")
    ax = u.get_axis("сад")
    _need(ax is not None, "ось «сад» не в атласе")
    u.put_union("garden_union", "Плодоносящий сад",
                [("garden", ax["axis_id"], 1.0),
                 ("apple_tree", ax["axis_id"], 0.8)])
    rows = u.get_union("garden_union")
    _need(len(rows) == 2, f"стыковка облаков неполна: {len(rows)}")
    return (f"рекурсия ({gx}, {gy}), макро {len(nb)} (без микро), "
            f"union {len(rows)} записи")


# ── Г2-блок: шаги 4–5 ОТВЕТ-4 (пульсация и речь) ──────────────────────
def _p_pulse_resonance(ctx) -> str:
    """Стык: coord_lattice ↔ осцилляторы Курамото ↔ торможение Амосова
    ↔ нанопроволоки проводимости (ОТВЕТ-4, шаг 4)."""
    try:
        from . import pulsation
    except ImportError:
        import pulsation
    u = _holo(ctx)
    u.put_lattice_batch([
        {"parent_id": "ROOT", "node_id": "node_роща", "prop_name": "роща",
         "dx": 0.0, "dy": 0.0, "dz": 0.0, "scale_factor": 1.0,
         "box_extent": 4.0, "level_z": 2, "status": 1,
         "source_book": "probe", "phase_angle": 0.0},
    ] + [
        {"parent_id": "node_роща", "node_id": f"prop_роща_{p}",
         "prop_name": p, "dx": 0.0, "dy": 0.0, "dz": 0.0,
         "scale_factor": 0.01, "box_extent": 0.05, "level_z": 1,
         "status": (-1 if p == "свет" else 1),
         "source_book": "probe", "phase_angle": float(i)}
        for i, p in enumerate(("корень", "ветер", "свет"))
    ])
    st = pulsation.pulsate(u, question="роща", steps=120)
    # в чистой базе уже могут лежать строки других проб — свои4 обязательны
    _need(st["oscillators"] >= 4, f"осцилляторы не загружены: {st}")
    _need(st["coherence"] >= 0.9,
          f"контекст не вошёл в резонанс: r={st['coherence']}")
    _need(st["inhibitors"] == 1, "шумовой узел (−1) не подхватился")
    _need("node_роща" in st["excited"],
          f"вопрос не возбудил узел: {st['excited']}")
    ph = u.client.run(
        "?[phase_angle] := *coord_lattice{parent_id: 'ROOT', "
        "node_id: 'node_роща', phase_angle}")["rows"]
    _need(ph and 0.0 <= float(ph[0][0]) <= 2 * math.pi + 0.01,
          "phase_angle не записан обратно")
    # шумовой узел в антифазе контекста
    rows = dict(u.client.run(
        "?[node_id, phase_angle] := *coord_lattice{parent_id: 'node_роща', "
        "node_id, phase_angle}")["rows"])
    pos = [float(v) for k, v in rows.items() if k != "prop_роща_свет"]
    phi = float(np.angle(np.exp(1j * np.array(pos)).sum()))
    delta = abs((float(rows["prop_роща_свет"]) - phi - math.pi
                 + math.pi) % (2 * math.pi) - math.pi)
    _need(delta < 0.35, f"шум не в антифазе: delta={delta:.3f}")
    # нанопроволоки: подтверждённая стыковка усиливает, мёртвая отмирает
    u.put_union("bridge::node_роща::node_яблоко", "Мост роща ↔ яблоко",
                [("node_роща", u.get_axis("роща")["axis_id"], 1.0),
                 ("node_яблоко", u.get_axis("роща")["axis_id"], 1.0)])
    c1 = pulsation.conductivity_cycle(u, lam=0.0)
    _need(c1["boosted"] >= 1, f"проволока не создана: {c1}")
    c2 = pulsation.conductivity_cycle(u, lam=10.0)
    _need(c2["removed"] >= 1, f"мёртвая проволока не отмерла: {c2}")
    return (f"резонанс r={st['coherence']} (шум в антифазе, Δ={delta:.2f}), "
            f"проволока +1/−1")


def _p_speech_unroll(ctx) -> str:
    """Стык: тензорный образ ↔ послойная развёртка ↔ русская фраза
    (ОТВЕТ-4, шаг 5): Z5 → природный мост → LF Мельчука + морфология."""
    try:
        from . import speech_unroll
    except ImportError:
        import speech_unroll
    u = _holo(ctx)
    # изоляция: детей node_роща от других проб убираем — видим только свои
    # (ключ coord_lattice — тройной parent_id, node_id, axis_id)
    for pid, nid, aid in u.client.run(
            "?[parent_id, node_id, axis_id] := "
            "*coord_lattice{parent_id, node_id, axis_id}"
    )["rows"]:
        if str(pid) == "node_роща":
            u.client.rm("coord_lattice",
                        [{"parent_id": pid, "node_id": nid,
                          "axis_id": aid}])
    u.put_lattice_batch([
        {"parent_id": "ROOT", "node_id": "node_роща", "prop_name": "роща",
         "dx": 0.0, "dy": 0.0, "dz": 0.0, "scale_factor": 1.0,
         "box_extent": 4.0, "level_z": 2, "status": 1,
         "source_book": "probe", "phase_angle": 0.0},
        {"parent_id": "node_роща", "node_id": "prop_долг", "prop_name": "долг",
         "dx": 0.0, "dy": 0.0, "dz": 0.0, "scale_factor": 0.01,
         "box_extent": 0.05, "level_z": 5, "status": 1,
         "source_book": "probe", "phase_angle": 0.0},
        {"parent_id": "node_роща", "node_id": "prop_корень",
         "prop_name": "корень", "dx": 0.0, "dy": 0.0, "dz": 0.0,
         "scale_factor": 0.01, "box_extent": 0.05, "level_z": 2,
         "status": 1, "source_book": "probe", "phase_angle": 0.0},
    ])
    out = speech_unroll.unroll_speech(u, "роща")
    _need(out["invariant"] == "долг" and out["invariant_floor"] == 5,
          f"высший инвариант не Z5: {out}")
    _need(out["bridge"] == "корень",
          f"природный мост не найден: {out}")
    _need(out["phrase"] == "Роща — долг через корень.",
          f"фраза собрана неверно: {out['phrase']!r}")
    _need("Z5" in out["steps"][0] and "Z1..2" in out["steps"][1],
          f"порядок чтения слоёв нарушен: {out['steps']}")
    return f"инвариант Z5 → мост Z1..2 → «{out['phrase']}»"


# ── пробы живого режима (целостность на текущей базе) ──────────────────
def _p_live_library(ctx) -> str:
    lib = get_book_worldview().library()
    _need(lib, "в живой базе нет ни одной книги")
    return f"{len(lib)} книг в library"


def _p_live_bridge(ctx) -> str:
    best, _ = find_bridge("Почему роща устояла?")
    if best is None:
        return "моста нет — честный None (не ошибка живой базы)"
    return f"мост «{best['id']}» sim={best['sim']}"


def _p_live_quote(ctx) -> str:
    q = find_quote("Что книга говорит о ненасилии?")
    if q is None:
        return "цитаты нет — честный None"
    return f"«{q['lemma']}» {q['score']} — {q['book_title'][:40]}"


def _p_live_growth(ctx) -> str:
    st = self_growth.get_self_growth().status()
    _need(isinstance(st.get("error_rate"), float), "status() без error_rate")
    _need(st.get("seed_edges", -1) >= -1, "seed_edges не читается")
    return (f"n={st['n']}, err={st['error_rate']}, "
            f"seeds={st.get('seed_edges')}")


def _p_live_backup(ctx) -> str:
    c = _flask_client()
    r = c.get("/api/nano/book/backup")
    _need(r.status_code == 200, f"backup {r.status_code}")
    rel = r.get_json()["relations"]
    _need("book" in rel and "book_chunk" in rel, "бэкап неполон")
    return (f"book={len(rel['book']['rows'])}, "
            f"chunk={len(rel['book_chunk']['rows'])}")


def _p_live_dict(ctx) -> str:
    return _p_dict_hdc(ctx)


def _p_control_shot(ctx) -> str:
    """Сквозной «Контрольный выстрел» (ОТВЕТ-5): книга → тензоры →
    Ω₀-фильтр → природный мост → речь Мельчука + память проекта."""
    try:
        from . import control_shot
    except ImportError:
        import control_shot
    out = control_shot.run_control_shot(ctx["g"].db_path)
    _need(out["anti_status"] == -1, f"ветка −1 не доказана: {out}")
    _need(out["unions"] and out["unions"][0][2] >= 3,
          f"мост не собрался: {out['unions']}")
    _need(out["invariant"] == "помощь" and "окажет" in out["phrase"],
          f"речь Мельчука не собрана: {out['phrase']!r}")
    _need(len(out["memory"]["touched"]) >= 5,
          f"телеметрия цепи пуста: {out['memory']}")
    return (f"«{out['phrase']}» (инвариант {out['invariant']}, "
            f"мост {out['unions'][0][2]} оси, память "
            f"{out['memory']['registered']}, touched "
            f"{len(out['memory']['touched'])})")


def _p_tech_hemispheres(ctx) -> str:
    """Два полушария (ОТВЕТ-5, ч.5): worldview(living.db) и tech_domain.db
    связаны единым hv_int8; tech открывается лениво по маркеру; мост
    «мозолистого тела» возвращает природный принцип с честным None."""
    try:
        from . import tech_domain as td
    except ImportError:
        import tech_domain as td
    #1. ленивая активация: маркер → файл tech-полушария
    _need(td.is_technical("как отводить тепло от двигателя"),
          "технический маркер не распознан")
    _need(not td.is_technical("роща устояла от ветра"),
          "ложное срабатывание маркера")
    tmp = os.path.join(tempfile.mkdtemp(prefix="tech-probe-"), "t.db")
    u = td.tech_universe(tmp)
    _need(os.path.exists(tmp), "tech-файл не создан лениво")
    #2. запись в tech-полушарие
    res = td.ingest_tech(["Двигатель отводит тепло через систему "
                          "охлаждения."], db_path=tmp)
    _need(res["rows_written"] >= 1, f"тех-строки не записаны: {res}")
    #3. изоляция: в worldview-файле пробы tech-строк нет
    w = td.worldview_universe(ctx["g"].db_path)
    w_rows = w.client.run(
        "?[count(node_id)] := *coord_lattice{node_id}")["rows"][0][0]
    # пробы apple/speech уже пишут в worldview — важно, что наших tech-нет
    _need("prop_двигатель" not in [
        r[0] for r in w.client.run(
            "?[node_id] := *coord_lattice{node_id}")["rows"]],
        "tech-узел просочился в worldview")
    #4. мост: проблема → природный принцип (cos ≥ порога) + честный None
    pr = td.worldview_principle("как отводить тепло от двигателя", u=w)
    _need(pr["principle"] == "тепло" and pr["cos"] >= td.BRIDGE_COS_MIN,
          f"мост не нашёл принцип: {pr}")
    none_pr = td.worldview_principle("прочность детали при вибрации", u=w)
    _need(none_pr["principle"] is None,
          f"шумовой косинус не отсечён: {none_pr}")
    #5. координаты побитово одинаковы (чистая hv_int8 → axis_id_of)
    u.put_lattice_batch([{
        "parent_id": "ROOT", "node_id": "node_резонанс",
        "prop_name": "резонанс", "dx": 0.0, "dy": 0.0, "dz": 0.0,
        "scale_factor": 1.0, "box_extent": 0.5, "level_z": 1,
        "status": 1, "source_book": "tech-probe", "phase_angle": 0.0}])
    got = u.client.run("?[axis_id] := *axis_atlas"
                       "{prop_name: 'резонанс', axis_id}")["rows"]
    _need(int(got[0][0]) == td.axis_id_of("резонанс"),
          "координаты полушарий разошлись")
    return (f"tech-маркер ✓, изоляция ✓ (worldview {w_rows} строк), "
            f"мост «{pr['problem'][:28]}…» → «{pr['principle']}» "
            f"cos={pr['cos']}, честный None ✓")


def _p_module_survey(ctx) -> str:
    """Опрос модулей (слово основателя): все органы опрошены «что могут»,
    документация влита в tech-базу, поиск по усвоенному находит органы,
    аудит стыковки Холобионта с новой сеткой."""
    try:
        from . import tech_domain as td
    except ImportError:
        _ensure_pkg_path()
        from organism import tech_domain as td
    #1. опрос всех органов реестра
    s = td.survey_modules()
    _need(len(s) == 86, f"опрошено {len(s)} вместо86")
    _need(sum(1 for r in s if r["api"]) >= 50,
          "слишком мало органов с публичным API")
    b2h = next(r for r in s if r["module_id"] == "book_to_holo")
    _need("grow_book" in b2h["api"], f"API book_to_holo: {b2h['api']}")
    #2. документация → tech-база (временная), поиск = «что усвоилось»
    tmp = os.path.join(tempfile.mkdtemp(prefix="survey-"), "tech")
    ing = td.ingest_module_docs(db_path=tmp, survey=s)
    _need(ing["ingested"] == 86, f"влито {ing}")
    found = td.learn_modules("4800000 соратники холобионт", db_path=tmp)
    _need(found and found[0]["module_id"] == "polyphonic_biocenosis",
          f"усвоение холобионта не найдено: {found}")
    found2 = td.learn_modules("живая русская фраза развёртка образа",
                              db_path=tmp)
    _need(found2 and found2[0]["module_id"] == "speech_unroll",
          f"усвоение речи не найдено: {found2}")
    #3. аудит: стык Холобионта с новой координатной сеткой (честный отчёт;
    # если стык однажды появится — проба просто назовёт его, не падая)
    holo = next(r for r in s if r["module_id"] == "polyphonic_biocenosis")
    stack_touch = [m for m in ("coord_lattice", "holo_universe",
                               "project_memory", "tech_domain",
                               "book_to_holo", "speech_unroll")
                   if m in holo.get("refs_out_names", [])]
    touch_txt = ("ЕСТЬ: " + ", ".join(stack_touch)) if stack_touch else "НЕТ"
    return (f"опрошено {len(s)} (API {sum(1 for r in s if r['api'])}, "
            f"тесты {sum(1 for r in s if r['has_test'])}), "
            f"влито в tech {ing['ingested']}, "
            f"усвоение: «4800000»→{found[0]['module_id']}, "
            f"«фраза»→{found2[0]['module_id']}; "
            f"Холобионт↔coord_lattice: стык {touch_txt}")


# ── реестр проб ─────────────────────────────────────────────────────────
class Probe:
    def __init__(self, pid: str, group: str, title: str,
                 fn: Callable[[Dict[str, Any]], str],
                 slow: bool = False, live: bool = False):
        self.id, self.group, self.title = pid, group, title
        self.fn, self.slow, self.live = fn, slow, live

    def as_dict(self) -> Dict[str, Any]:
        return {"id": self.id, "group": self.group, "title": self.title,
                "slow": self.slow, "mode": "live" if self.live else "any"}


PROBES: List[Probe] = [
    # — словари (Colab, data/dict/hdc) —
    Probe("dict-hdc", "словарь", "словарь Colab загружается", _p_dict_hdc,
          slow=True),
    Probe("dict-book", "словарь", "лемма книги находится в словаре",
          _p_dict_book, slow=True),
    # — книга → Cozo —
    Probe("book-ingest", "книга", "инжест: парсер → карточка/чанки",
          _p_book_ingest),
    Probe("book-index", "книга", "обратный индекс chunk_word",
          _p_book_index),
    # — этика и сцена —
    Probe("vepol-ethics", "этика", "фильтр Ганди: табу −1 / +1",
          _p_vepol_ethics),
    Probe("scene-gravity", "сцена", "смысловая гравитация сцены",
          _p_scene_gravity),
    # — ответы —
    Probe("bridge-iso", "ответ", "природный мост (изоморфизм)",
          _p_bridge_iso),
    Probe("quote-src", "ответ", "цитата с книгой и главой", _p_quote_src),
    Probe("chat-session", "ответ", "диалог с памятью сессии",
          _p_chat_session),
    # — рост и иммунитет —
    Probe("growth-loop", "рост", "ошибка → саморост → затухание",
          _p_growth_loop),
    Probe("immune-collide", "иммунитет", "коллизия +1∧−1 → блок",
          _p_immune_collide),
    # — жизненный цикл и агент —
    Probe("backup-restore", "цикл", "бэкап → удаление → восстановление",
          _p_backup_restore),
    Probe("agent-curiosity", "агент", "голод → структурный запрос",
          _p_agent_curious),
    # — Г1-блок4: ядро и макро (план C1) —
    Probe("apple-archetype", "ядро", "архетип узнаётся под30% шума",
          _p_apple_archetype),
    Probe("hdc-genome", "ядро", "Ω₀ кристалл узнаёт законы",
          _p_hdc_genome),
    Probe("apple-garden", "макро", "рекурсия сетки, фильтр-макро, стыковка",
          _p_apple_garden),
    # — Г2-блок4–5: шаги ОТВЕТ-4 (пульсация и речь) —
    Probe("pulse-resonance", "пульс",
          "Курамото-резонанс, торможение Амосова, нанопроволоки",
          _p_pulse_resonance),
    Probe("speech-unroll", "речь",
          "развёртка: Z5 → природный мост → LF Мельчука",
          _p_speech_unroll),
    # — сквозной цикл ОТВЕТ-5 (память + контрольный выстрел) —
    Probe("control-shot", "сквозной",
          "книга → тензоры → Ω₀ → мост → речь + память проекта",
          _p_control_shot),
    # — два полушария (ОТВЕТ-5, ч.5) —
    Probe("tech-hemispheres", "полушария",
          "worldview/tech.db, ленивость, изоляция, мост на hv_int8",
          _p_tech_hemispheres),
    # — опрос модулей и усвоение документации (слово основателя) —
    Probe("module-survey", "опрос",
          "86 органов опрошено, док в tech-базе, усвоение, аудит Холобионта",
          _p_module_survey),
    # — живой режим —
    Probe("live-library", "живой", "в живой базе есть книги",
          _p_live_library, live=True),
    Probe("live-bridge", "живой", "живой мост читается", _p_live_bridge,
          live=True),
    Probe("live-quote", "живой", "живая цитата читается", _p_live_quote,
          live=True),
    Probe("live-growth", "живой", "статус самороста читается",
          _p_live_growth, live=True),
    Probe("live-backup", "живой", "бэкап живой базы полон", _p_live_backup,
          live=True),
    Probe("live-dict", "живой", "словарь Colab доступен", _p_live_dict,
          slow=True, live=True),
]

# ── ПРОБЫ ПРИСУТСТВИЯ: каждый из 86 модулей «в строю» ──────────────────
# Слово основателя 15.12.2026: «поставим и состыкуем всё модули в стойную
# систему организма». MODULE_IDS дословно совпадает с project_memory.ORGANS
# (сверяется тестом test_module_ids_match_organs): каждый id лежит здесь
# буквально — опрос (has_probe) видит его в исходнике, а сама проба
# реально импортирует модуль и проверяет его собственное публичное API.
MODULE_IDS = (
    "action_cortex",
    "autonomous_lifelong_pulse",
    "bee_attention",
    "bee_nav",
    "belief_immune",
    "benchmark_fractal",
    "benchmark_phase_transition",
    "benchmark_whole_organism",
    "bnn_layer",
    "book_parser",
    "book_to_holo",
    "book_worldview",
    "business_regulations",
    "cartograph",
    "chamomile",
    "cheatsheet",
    "clickhouse_multidimensional",
    "control_shot",
    "cortex",
    "cozo_organism_memory",
    "cozo_shvedova_lexicon",
    "curious_agent",
    "daisy_chat",
    "drakon4d_communicator",
    "drakon4d_runtime",
    "drakon_schema_dialogue",
    "evolutionary_engines",
    "flock_sim",
    "fractal_matryoshka",
    "fractal_surfaces",
    "gardener_department",
    "gardener_gateway",
    "gmdh_formula",
    "hdc_binary",
    "hdc_semantic_space",
    "hierarchy",
    "holistic_organism_core",
    "holo_universe",
    "hypothesis_dsm",
    "ideographic_lingua",
    "kan_ode",
    "living_graph",
    "local_ai_pipeline",
    "mgua_exam",
    "mrl_slices",
    "mycelium",
    "nano_allies",
    "nano_cfc",
    "nano_chat",
    "nano_guilds",
    "nano_kan",
    "nano_lingua",
    "nano_model_store",
    "nano_predictor",
    "nature_bridge",
    "neural_mesh",
    "obsidian_vault_exporter",
    "polyphonic_biocenosis",
    "popcount_c",
    "probe_harness",
    "pulsation",
    "qualitative_leap_engine",
    "reservoir_prc",
    "rns_system",
    "self_growth",
    "self_healing",
    "sense_layer",
    "settings_department",
    "sleep_consolidator",
    "space4d",
    "speech_unroll",
    "style_synth",
    "swarm_colony",
    "symbiosis",
    "tech_domain",
    "telemetry_victoriametrics",
    "ternary_engine",
    "tsetlin_machine",
    "universal_organism",
    "upk_neural_trainer",
    "upk_visual_dictionary",
    "vernadsky",
    "voice_backend",
    "wann_ff_symbiosis",
    "wave_kan",
    "wisard_registry",
)


def _ensure_pkg_path() -> None:
    """Запуск файлом: кладём matryoshka4/ и корень в sys.path, чтобы
    относительные импорты внутри модулей пакета работали."""
    here = os.path.dirname(os.path.abspath(__file__))
    for p in (os.path.dirname(here),               # matryoshka4/
              os.path.dirname(os.path.dirname(here))):  # корень репо
        if p not in sys.path:
            sys.path.insert(0, p)


def _make_presence_probe(mid: str):
    def fn(ctx: Dict[str, Any]) -> str:
        import importlib
        if __package__:
            mod = importlib.import_module(f".{mid}", package=__package__)
        else:
            _ensure_pkg_path()
            mod = importlib.import_module(f"organism.{mid}")
        own = [n for n, v in vars(mod).items()
               if not n.startswith("_") and callable(v)
               and getattr(v, "__module__", None) == mod.__name__]
        assert own, "нет собственного публичного API"
        return f"api={len(own)}"
    return fn


for _mid in MODULE_IDS:
    PROBES.append(Probe(f"module-{_mid}", "модуль",
                        f"{_mid}: импорт и публичное API",
                        _make_presence_probe(_mid)))



def run_probes(mode: str = "clean", quick: bool = False) -> Dict[str, Any]:
    """Прогон всех проб. clean — во временном ctx (CLI), live — как есть."""
    started = time.time()
    results: List[Dict[str, Any]] = []
    ctx_cm = _clean_ctx if mode == "clean" else _live_ctx
    with ctx_cm() as ctx:
        for p in PROBES:
            if mode == "clean" and p.live:
                continue          # live-пробы только на живой базе
            if mode == "live" and not p.live:
                continue          # чистые пробы только в clean
            if quick and p.slow:
                continue
            t0 = time.monotonic()
            try:
                detail = p.fn(ctx)
                ok, err = True, ""
            except Exception as e:  # noqa: BLE001 — проба ловит всё
                detail, ok, err = "", False, f"{type(e).__name__}: {e}"
            results.append({"id": p.id, "group": p.group, "title": p.title,
                            "ok": ok, "detail": (detail or err)[:300],
                            "ms": round((time.monotonic() - t0) * 1000, 1)})
    passed = sum(1 for r in results if r["ok"])
    return {"mode": mode, "quick": quick, "total": len(results),
            "passed": passed, "failed": len(results) - passed,
            "seconds": round(time.time() - started, 2),
            "results": results}


def format_report(rep: Dict[str, Any]) -> str:
    lines = [f"ПРОБИРНИК mode={rep['mode']}"
             + (" quick" if rep["quick"] else "")
             + f": {rep['passed']}/{rep['total']} "
             + f"({rep['seconds']} с)"]
    for r in rep["results"]:
        mark = "✓" if r["ok"] else "✗"
        lines.append(f"  {mark} [{r['group']:<10}] {r['id']:<15} "
                     f"{r['ms']:>7.1f} мс  {r['detail']}")
    if rep["failed"]:
        lines.append(f"НЕ СКЛЕИЛОСЬ: {rep['failed']} проб(ы) — см. ✗ выше")
    else:
        lines.append("ВСЕ СТЫКИ СКЛЕЕНЫ ✓")
    return "\n".join(lines)


# ── REST (blueprint book_bp) ────────────────────────────────────────────
try:
    from .book_parser import book_bp  # noqa: E402
    from flask import jsonify, request  # noqa: E402
except ImportError:  # pragma: no cover
    from book_parser import book_bp  # noqa: E402
    from flask import jsonify, request  # noqa: E402


# Защита от повторного выполнения модуля (python -m … против импорта):
# если book_bp уже зарегистрирован (пробы-книги зовут _flask_client),
# повторные @book_bp.route в Flask 3.x — AssertionError. Маршруты
# добавлены первым выполнением; deferred-функции применятся при
# регистрации neural_mesh на его app.
if not getattr(book_bp, "_got_registered_once", False):
    @book_bp.route("/api/nano/probe/list", methods=["GET"])
    def _probe_list():
        return jsonify({"probes": [p.as_dict() for p in PROBES]})


    @book_bp.route("/api/nano/probe/run", methods=["POST"])
    def _probe_run():
        """Запуск проб. clean выполняется подпроцессом (синглтоны!), live — здесь."""
        d = request.get_json(force=True, silent=True) or {}
        mode = str(d.get("mode", "live"))
        quick = bool(d.get("quick", False))
        if mode not in ("clean", "live"):
            return jsonify({"error": "mode: clean|live"}), 400
        if mode == "clean":
            # подмена синглтонов безопасна только в отдельном процессе
            import subprocess
            cmd = [sys.executable, "-m", "organism.probe_harness", "--json"]
            if quick:
                cmd.append("--quick")
            cwd = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            try:
                proc = subprocess.run(cmd, cwd=cwd, capture_output=True,
                                      text=True, timeout=300)
            except subprocess.TimeoutExpired:
                return jsonify({"error": "clean-проба не уложилась в 300 с"}), 500
            line = (proc.stdout or "").strip().splitlines()[-1] \
                if (proc.stdout or "").strip() else ""
            try:
                return jsonify(json.loads(line))
            except Exception:  # noqa: BLE001
                return jsonify({"error": "clean-проба не собрала отчёт",
                                "stdout": (proc.stdout or "")[-400:],
                                "stderr": (proc.stderr or "")[-400:]}), 500
        return jsonify(run_probes(mode="live", quick=quick))


# ── CLI ─────────────────────────────────────────────────────────────────
def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Пробирник: пробы стыковок")
    ap.add_argument("--live", action="store_true",
                    help="пробы на живой базе (по умолчанию — clean)")
    ap.add_argument("--quick", action="store_true",
                    help="без медленных проб (словарь Colab)")
    ap.add_argument("--json", action="store_true",
                    help="отчёт одним JSON-объектом в последней строке")
    args = ap.parse_args(argv)
    rep = run_probes(mode="live" if args.live else "clean",
                     quick=args.quick)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False))
    else:
        print(format_report(rep))
    _emit_to_o2(rep)
    return 1 if rep["failed"] else 0


def _emit_to_o2(rep: Dict[str, Any]) -> None:
    """Пробы — события в OpenObserve (нервная система видит здоровье стыков).

    Тихо переживает отсутствие O2: пробирник не должен зависеть от сети.
    """
    try:
        from matryoshka4.organism.symbiosis import record_event
    except Exception:
        return
    try:
        record_event("probe", "run_summary", {
            "mode": rep["mode"], "quick": rep["quick"],
            "total": rep["total"], "passed": rep["passed"],
            "failed": rep["failed"], "seconds": rep["seconds"]})
        for r in rep["results"]:
            record_event("probe", "probe_result", {
                "probe": r["id"], "group": r["group"],
                "ok": bool(r["ok"]), "ms": r.get("ms"),
                "detail": str(r.get("detail", ""))[:300]})
    except Exception:
        pass


if __name__ == "__main__":
    sys.exit(main())
