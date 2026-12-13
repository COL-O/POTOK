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
    return 1 if rep["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
