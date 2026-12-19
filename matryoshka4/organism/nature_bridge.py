#!/usr/bin/env python3
"""matryoshka4/organism/nature_bridge.py — «Книжная память»: мосты между
этажами (концепт: изоморфизм Бонгарда–Богданова + сборка речи).

Вопрос человека (этаж Z ≥ 3) → структурный скелет (4D-вектор
[устойчивость, связность, давление, мощность]) → поиск природного
прототипа (Z ≤ 2, оба полюса созидательны, role-совпадение) → образный
ответ с источником-книгой и координатами (прозрачность!).

  * фильтры: природный атом не в карантине, sign(polarity) = +,
    косинус vec ≥ порога (0.55 по4D — малая размерность, порог честный);
  * роль-бонус: «ингрессия_мост» +0.2 (мосты стыкуют этажи);
  * если природного аналога нет — честный «Статус 0 (Брусенцов)».

Цитаты: если природного прототипа нет (или как дополнение) — поиск
лучшего чанка библиотеки по леммам вопроса + 4D-косинус → ответ-цитата
с книгой и главой (статус «quote»). Каждый ответ пишется в наблюдения
самороста (`self_growth.record`).

REST (blueprint `book_bp`):
  POST /api/nano/bridge/answer {question, context?} → {answer, bridge,
      quote, candidates}
  POST /api/nano/chat {session, message} → диалог с памятью сессии
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Tuple

from flask import jsonify, request

try:  # package mode
    from .belief_immune import get_belief_immune
    from .book_parser import lemmatize
    from .book_worldview import _vec_from_text, get_book_worldview
    from .self_growth import get_self_growth
except ImportError:  # pragma: no cover — flat mode
    from belief_immune import get_belief_immune
    from book_parser import lemmatize
    from book_worldview import _vec_from_text, get_book_worldview
    from self_growth import get_self_growth

MIN_SIM = 0.55


def _cos(a: List[float], b: List[float]) -> float:
    num = sum(x * y for x, y in zip(a, b))
    da = math.sqrt(sum(x * x for x in a))
    db = math.sqrt(sum(x * x for x in b))
    if da == 0 or db == 0:
        return 0.0
    return num / (da * db)


def _nature_atoms(bw) -> List[Dict[str, Any]]:
    """Природные атомы (Z ≤ 2): vec, роль, полярность, без карантина."""
    res = bw.g.client.run(
        "?[id, image, sense] := *living_node{id, image, sense}")
    out = []
    for nid, image, sense in res["rows"]:
        try:
            import json
            img = json.loads(image) if isinstance(image, str) else image
            sen = json.loads(sense) if isinstance(sense, str) else sense
        except Exception:
            continue
        if int(img.get("z", 9)) <= 2 and not sen.get("quarantined") \
                and float(sen.get("polarity", 0)) >= 0:
            out.append({"id": nid, "vec": img.get("vec") or [0, 0, 0, 0],
                        "role": img.get("role", "граница"),
                        "z": int(img.get("z", 2)),
                        "polarity": float(sen.get("polarity", 0)),
                        "book": img.get("book", "")})
    return out


def find_bridge(question: str,
                top_k: int = 5) -> Tuple[Optional[Dict[str, Any]],
                                         List[Dict[str, Any]]]:
    """Вопрос → (лучший природный мост, кандидаты)."""
    bw = get_book_worldview()
    q_lemmas = set(lemmatize(question))
    # скелет вопроса: либо vec узлов базы по леммам, либо маркеры текста
    vecs: List[List[float]] = []
    matched: List[str] = []
    for lem in q_lemmas:
        node = bw.g.get_node(f"n:{lem}")
        if node and node["image"].get("vec"):
            vecs.append(node["image"]["vec"])
            matched.append(lem)
    if not vecs:
        vecs = [_vec_from_text(question)]

    immune = get_belief_immune()
    scored: List[Dict[str, Any]] = []
    for atom in _nature_atoms(bw):
        sim = max(_cos(v, atom["vec"]) for v in vecs)
        bonus = 0.2 if atom["role"] == "ингрессия_мост" else 0.0
        truth = immune.truth_weight(atom["id"])["weight"]
        score = sim + bonus + 0.1 * max(0.0, truth)
        if sim >= MIN_SIM:
            scored.append({**atom, "sim": round(sim, 4),
                           "score": round(score, 4)})
    scored.sort(key=lambda a: -a["score"])
    return (scored[0] if scored else None), scored[:top_k]


def _source_info(bridge: Dict[str, Any]) -> Dict[str, Any]:
    bw = get_book_worldview()
    b = bridge["book"]
    res = bw.g.client.run(
        "?[title, chapter] := "
        "*chunk_word{lemma: $l, book_id: $b, idx: i}, "
        "*book_chunk{book_id: $b, idx: i, chapter}, "
        "*book{id: $b, title}",
        {"b": b, "l": bridge["id"][2:]})
    title, chapter = "", ""
    if res["rows"]:
        title, chapter = res["rows"][0][0], res["rows"][0][1]
    else:
        # атом пережил свою книгу (общий) или книга удалена —
        # берём живой источник из провенанса, а не мёртвый id
        live = bw.g.client.run(
            "?[title, book_id] := *provenance{subject, book_id}, "
            "*book{id: book_id, title}, subject == $s",
            {"s": bridge["id"]})["rows"]
        if live:
            title, b = live[0][0], live[0][1]
            ch = bw.g.client.run(
                "?[chapter] := *chunk_word{lemma: $l, book_id: $b, idx: i}, "
                "*book_chunk{book_id: $b, idx: i, chapter}",
                {"b": b, "l": bridge["id"][2:]})["rows"]
            chapter = ch[0][0] if ch else ""
    # координаты сцены (прозрачность: X, Y, Z)
    res2 = bw.g.client.run(
        "?[x, y, z, role] := *scene_node{scene_id: $b, node_id: $n, "
        "x, y, z, role}", {"b": b, "n": bridge["id"]})
    coords = None
    if res2["rows"]:
        r = res2["rows"][0]
        coords = {"x": round(float(r[0]), 3), "y": round(float(r[1]), 3),
                  "z": int(r[2]), "role": r[3]}
    # фрагмент-источник (микросцена с леммой)
    excerpt = ""
    res3 = bw.g.client.run(
        "?[idx] := *chunk_word{lemma: $l, book_id: $b, idx}",
        {"l": bridge["id"][2:], "b": b})
    if res3["rows"]:
        idx = int(res3["rows"][0][0])
        res4 = bw.g.client.run(
            "?[text] := *book_chunk{book_id: $b, idx: $i, text}",
            {"b": b, "i": idx})
        if res4["rows"]:
            excerpt = str(res4["rows"][0][0])[:240]
    return {"book_title": title, "chapter": chapter, "coords": coords,
            "excerpt": excerpt}


MIN_QUOTE = 0.30   # порог ответа-цитаты (0.6·покрытие лемм + 0.4·4D)


def find_quote(text: str) -> Optional[Dict[str, Any]]:
    """Лучший чанк библиотеки под леммы текста → ответ-цитата.

    Скоринг: 0.6 · (сколько лемм вопроса нашлось в чанке) +
             0.4 · max(0, косинус 4D-скелетов).
    """
    bw = get_book_worldview()
    # служебные слова не могут быть предметом цитаты («что» из оглавления
    # не должно побеждать содержательную лемму)
    stop = {"что", "это", "как", "но", "или", "для", "при", "из", "по",
            "к", "о", "об", "от", "до", "же", "бы", "ли", "не", "ни",
            "вы", "мы", "они", "он", "она", "оно", "я", "ты", "в", "на",
            "с", "у", "и", "е", "их", "мне", "мой", "твой", "свой",
            "этот", "тот", "такой", "весь", "все", "можно", "надо",
            "уже", "еще", "ещё", "быть", "есть", "тут", "там", "здесь",
            "теперь", "потом", "когда", "где", "куда", "чтобы", "если"}
    q_lemmas = [l for l in dict.fromkeys(lemmatize(text))
                if len(l) > 2 and l not in stop][:25]
    if not q_lemmas:
        return None
    rows_by_lem: Dict[str, List[Tuple[str, int, int]]] = {}
    for lem in q_lemmas:
        try:
            rows_by_lem[lem] = [
                (str(b), int(i), int(n)) for b, i, n in bw.g.client.run(
                    "?[book_id, idx, n] := "
                    "*chunk_word{lemma: $l, book_id, idx, n}",
                    {"l": lem})["rows"]]
        except Exception:  # noqa: BLE001
            rows_by_lem[lem] = []
    hits: Dict[Tuple[str, int], Dict[str, int]] = {}
    for lem, rows in rows_by_lem.items():
        for b, i, n in rows:
            hits.setdefault((b, i), {})[lem] = n
    if not hits:
        return None
    # IDF: редкая содержательная лемма («ненасилие») весит больше
    # частотной («книга») — иначе частота давит содержание
    n_chunks = len(bw.g.client.run(
        "?[book_id, idx] := *book_chunk{book_id, idx}")["rows"]) or 1
    w = {lem: math.log(1.0 + n_chunks / (1.0 + len(rows)))
         for lem, rows in rows_by_lem.items()}
    w_sum = sum(w.values()) or 1.0
    qv = _vec_from_text(text)
    best: Optional[Dict[str, Any]] = None
    for (b, i), hm in hits.items():
        wcover = sum(w.get(l, 0.0) for l in hm) / w_sum
        try:
            res = bw.g.client.run(
                "?[text, chapter] := "
                "*book_chunk{book_id: $b, idx: $i, text, chapter}",
                {"b": b, "i": i})
            if not res["rows"]:
                continue
            chunk_text, chapter = str(res["rows"][0][0]), str(res["rows"][0][1])
            # оглавление/служебные разделы — не источник цитаты
            if chapter.lower().startswith(("contentnotes", "оглавл",
                                           "содержание")):
                continue
            bt = bw.g.client.run(
                "?[title, layer] := *book{id: $b, title, layer}", {"b": b})
            title = str(bt["rows"][0][0]) if bt["rows"] else b
            layer = str(bt["rows"][0][1]) if bt["rows"] else ""
        except Exception:  # noqa: BLE001
            continue
        cos = max(0.0, _cos(qv, _vec_from_text(chunk_text)))
        # IDF-покрытие вопроса + масса попаданий + 4D-близость
        score = 0.6 * wcover + 0.4 * cos
        if best is None or score > best["score"]:
            top_lem = max(hm, key=lambda l: hm[l] * w.get(l, 0.0))
            best = {"score": round(score, 4), "cover": round(wcover, 3),
                    "hits": sum(hm.values()),
                    "lemma": top_lem, "text": chunk_text[:320],
                    "chapter": chapter, "book_title": title,
                    "book_id": b, "layer": layer, "idx": i}
    if best and best["score"] >= MIN_QUOTE:
        return best
    return None


# ── словари Colab (data/dict/hdc) в поиске и сборке ответа ──────────────
# Слово 19.12: merged_dictionary.csv (~87 тыс. статей с толкованиями,
# Ожегов/Викисловарь) лежал рядом, но не участвовал в ответе организмом —
# ставим: поиск толкования по леммам вопроса + блок «[Словарь]» в ответе.
_DICT_PATH = (__import__("pathlib").Path(__file__).resolve().parent.parent
              / "data" / "dict" / "hdc" / "merged_dictionary.csv")
_DICT_CACHE: Optional[Dict[str, Dict[str, str]]] = None


def _load_dict() -> Dict[str, Dict[str, str]]:
    """Ленивая загрузка толкований: {lemma: {definition, sources}}."""
    global _DICT_CACHE
    if _DICT_CACHE is not None:
        return _DICT_CACHE
    table: Dict[str, Dict[str, str]] = {}
    try:
        import csv as _csv
        with open(_DICT_PATH, newline="", encoding="utf-8") as fh:
            for row in _csv.DictReader(fh):
                lem = (row.get("lemma") or "").strip().lower()
                defs = (row.get("definitions") or "").strip()
                if lem and defs and lem not in table:
                    table[lem] = {
                        "definition": defs.split(" ||| ")[0].strip()[:400],
                        "sources": (row.get("sources") or "").strip()[:60]}
    except Exception:  # noqa: BLE001 — словарь молчит, ответ не ломаем
        pass
    _DICT_CACHE = table
    return table


# служебные леммы-вопросшики: толкование «ЧТО» не отвечает на вопрос
_DICT_STOP = {
    "что", "кто", "как", "где", "когда", "почему", "зачем", "чего",
    "чем", "этот", "это", "тот", "та", "те", "те", "весь", "все",
    "мой", "твой", "наш", "ваш", "его", "её", "их", "он", "она",
    "оно", "они", "я", "ты", "мы", "вы", "бы", "ли", "не", "ни",
    "а", "и", "или", "но", "да", "нет", "по", "к", "у", "о", "в",
    "на", "с", "для", "до", "от", "из", "за", "до", "при", "об",
}


def dict_meaning(lems: List[str]) -> Optional[Dict[str, str]]:
    """Поиск по словарю: толкование содержательной леммы вопроса
    (служебные вопросшики в топ не ставим — «ЧТО» не отвечает)."""
    table = _load_dict()
    lowered = [str(l).strip().lower() for l in lems if str(l).strip()]
    ordered = ([l for l in lowered if l not in _DICT_STOP]
               + [l for l in lowered if l in _DICT_STOP])
    for lem in ordered:
        hit = table.get(lem)
        if hit:
            return {"lemma": lem, **hit}
    return None


def synthesize_answer(question: str,
                      context: str = "") -> Dict[str, Any]:
    """Сборка ответа (Леонтьев: образ → программа высказывания).

    context — предыдущие реплики диалога (ищем с учётом контекста,
    отвечаем на текущий вопрос).
    """
    search_q = (f"{context} {question}").strip() if context else question
    bridge, cands = find_bridge(search_q)
    # цитата — по сути текущего вопроса (контекст разбавил бы покрытие);
    # при пустом результате пробуем с контекстом («А деревья?» → тема)
    quote = find_quote(question) or (find_quote(search_q) if context else None)
    growth = get_self_growth()
    # словарь Colab: толкование лемм вопроса (поиск + блок в ответе)
    try:
        q_lems = list(dict.fromkeys(lemmatize(question)))
    except Exception:  # noqa: BLE001
        q_lems = []
    dm = dict_meaning(q_lems)
    dict_block = ""
    if dm:
        dict_block = (f"\n[Словарь | «{dm['lemma']}» | {dm['sources']}]\n"
                      f"{dm['definition']}")

    if not bridge and not quote:
        growth.record(0.0, False)
        return {
            "status": "hypothesis",
            "answer": ("Статус 0 (Брусенцов): в библиотеке пока нет "
                       "подтверждённых природных аналогов и цитат — "
                       "загрузите книгу и повторите." + dict_block),
            "bridge": None, "quote": None, "candidates": [],
            "dict": dm,
        }

    # ── ответ-цитата (книга-источник: философия, основания, худ. и т.д.)
    quote_block = ""
    if quote:
        quote_block = (
            f"\n[Цитата | совпадение {quote['score']} | "
            f"«{quote['lemma']}»]\n"
            f"«{quote['text']}»\n"
            f"— «{quote['book_title']}», {quote['chapter']}.")

    if not bridge:
        growth.record(quote["score"], True)
        answer = (
            f"[Ответ найден в книгах | совпадение {quote['score']}]\n"
            f"Ваш вопрос: «{question}».\n{quote_block}\n"
            f"Вывод: источник — сам текст книги; цитата приведена с "
            f"указанием главы (прозрачность, без счётчика толпы).")
        return {"status": "quote", "answer": answer + dict_block,
                "bridge": None, "quote": quote, "candidates": cands,
                "dict": dm}

    info = _source_info(bridge)
    lemma = bridge["id"][2:]
    coords = info.get("coords") or {}
    z = coords.get("z", bridge.get("z", 2))
    role = coords.get("role", bridge.get("role", "граница"))
    excerpt = info.get("excerpt", "")
    book_title = info.get("book_title", "") or "»"
    chapter = info.get("chapter", "")

    answer = (
        f"[Найдено пересечение смыслов | изоморфизм {bridge['sim']:.2f} | "
        f"роль: {role} | этаж Z={z}]\n"
        f"Ваш вопрос: «{question}».\n"
        f"Природный прототип (этаж Z≤2): «{lemma}» — {chapter}, "
        f"«{book_title}».\n"
        f"«{excerpt}»\n"
        f"Вывод: та же структура работает и в вашей ситуации — "
        f"мощность связи подтверждена самой природой, а не числом "
        f"повторяющих голосов."
    )
    growth.record(bridge["sim"], True)
    return {"status": "law", "answer": answer + quote_block + dict_block,
            "bridge": {"atom": bridge["id"], "sim": bridge["sim"],
                       "role": role, "z": z, "book": bridge["book"],
                       "book_title": book_title, "chapter": chapter,
                       "coords": coords},
            "quote": quote, "candidates": cands[1:], "dict": dm}


def build_assembly(question: str, ctx: str,
                   out: Dict[str, Any]) -> Dict[str, Any]:
    """Трасса СБОРКИ ответа (слово 16.12): какие звенья участвовали,
    сколько модулей повлияло, что не участвовало и ПОЧЕМУ ответ такой.
    Диагностика не меняет сам ответ — читает его поля и дешёвые
    повторные срезы тех же источников."""
    links: List[Dict[str, Any]] = []
    # 1 лемматайзер
    try:
        lems = list(dict.fromkeys(lemmatize(question)))
    except Exception:  # noqa: BLE001
        lems = []
    links.append({"link": "лемматайзер", "ok": bool(lems),
                  "detail": f"{len(lems)} лемм" if lems
                  else "леммы не выделились"})
    # 2 вектора нод книги (или текстовый фолбэк)
    node_vec = False
    try:
        bw = get_book_worldview()
        for l in lems[:12]:
            n = bw.g.get_node(f"n:{l}")
            if n and n["image"].get("vec"):
                node_vec = True
                break
    except Exception:  # noqa: BLE001
        pass
    links.append({"link": "вектора нод книги", "ok": True,
                  "detail": "ноды по леммам" if node_vec
                  else "текстовый вектор (фолбэк)"})
    # 3 иммунитет — правда знаний лучшего кандидата
    truth_detail = "не считался"
    truth_ok = False
    try:
        immune = get_belief_immune()
        atom_id = ((out.get("bridge") or {}).get("atom")
                   or (out.get("quote") or {}).get("lemma"))
        if atom_id:
            tw = immune.truth_weight(atom_id)["weight"]
            truth_detail, truth_ok = f"truth={tw:.2f}", True
    except Exception:  # noqa: BLE001
        pass
    links.append({"link": "иммунитет (правда знаний)", "ok": truth_ok,
                  "detail": truth_detail})
    # 4 мост 4D
    br = out.get("bridge")
    if br:
        links.append({"link": "4D-мост", "ok": True,
                      "detail": f"изоморфизм {br.get('sim')}, роль "
                                f"{br.get('role')}, Z={br.get('z')}"})
    else:
        links.append({"link": "4D-мост", "ok": False,
                      "detail": "не найден: sim < MIN_SIM или нет "
                                "природных атомов под вопрос"})
    # 5 цитата
    qt = out.get("quote")
    if qt:
        links.append({"link": "цитата из книги", "ok": True,
                      "detail": f"score {qt.get('score')}, "
                                f"«{qt.get('book_title')}»"})
    else:
        links.append({"link": "цитата из книги", "ok": False,
                      "detail": f"не набрала MIN_QUOTE ({MIN_QUOTE}) "
                                f"или книг нет"})
    # 5б словарь толкований (Colab data/dict/hdc — слово 19.12)
    dm = out.get("dict")
    links.append({"link": "словарь толкований", "ok": bool(dm),
                  "detail": (f"«{dm.get('lemma')}» — {dm.get('sources')}"
                             if dm
                             else "леммы не найдены в merged_dictionary")})
    # 6 контекст сессии
    links.append({"link": "контекст сессии", "ok": bool(ctx),
                  "detail": f"{len(ctx)} симв. контекста" if ctx
                  else "первый ход — контекста ещё нет"})
    # 7 итоговый статус — почему ответ ИМЕННО такой
    status = out.get("status", "?")
    why = {"law": "ответ собран как закон: мост + цитата",
           "quote": "моста нет — ответ из цитаты книги",
           "hypothesis": "нет ни моста, ни цитаты — честный статус 0",
           }.get(status, status)
    parts = sum(1 for l in links if l["ok"])
    return {"links": links, "parts": parts, "expected": len(links),
            "why": why, "status": status}


# ── REST ────────────────────────────────────────────────────────────────
try:
    from .book_parser import book_bp  # noqa: E402
except ImportError:  # pragma: no cover
    from book_parser import book_bp  # noqa: E402


@book_bp.route("/api/nano/bridge/answer", methods=["POST"])
def _bridge_answer():
    d = request.get_json(force=True, silent=True) or {}
    question = str(d.get("question", "")).strip()
    if not question:
        return jsonify({"error": "нужен question"}), 400
    return jsonify(synthesize_answer(question))


@book_bp.route("/api/nano/bridge/status", methods=["GET"])
def _bridge_status():
    return jsonify({
        "concept": ("изоморфизм Бонгарда: геометрия, а не слова; "
                    "оба полюса созидательны; роль-бонус за "
                    "ингрессию; цитаты из книг при нет моста"),
        "min_sim": MIN_SIM, "min_quote": MIN_QUOTE,
    })


# ── чат с памятью сессии ───────────────────────────────────────────────
import threading as _threading  # noqa: E402

_SESSIONS: Dict[str, List[Dict[str, str]]] = {}
_SESS_LOCK = _threading.Lock()
_SESS_TURNS = 20


@book_bp.route("/api/nano/chat", methods=["POST"])
def _chat():
    """Диалог с памятью: контекст последних реплик участвует в поиске."""
    d = request.get_json(force=True, silent=True) or {}
    sess_in = d.get("session")
    # session: строка = id сессии (как в UI), массив = лента реплик
    sid = str(d.get("session_id")
              or (sess_in if isinstance(sess_in, str) else "default"))[:64]
    msg = str(d.get("message", "")).strip()
    if not msg:
        return jsonify({"error": "нужен message"}), 400
    with _SESS_LOCK:
        hist = _SESSIONS.setdefault(sid, [])
        if isinstance(sess_in, list):
            # клиент прислал ленту реплик — контекст берём из неё
            ctx = " ".join(str(t.get("text", "")) for t in sess_in[-4:]
                           if isinstance(t, dict)
                           and t.get("role") == "user")[-400:]
        else:
            ctx = " ".join(t["text"] for t in hist[-2:]
                           if t.get("role") == "user")
    out = synthesize_answer(msg, context=ctx)
    if d.get("trace"):
        # трасса сборки: что участвовало, сколько звеньев, почему такой ответ
        out["assembly"] = build_assembly(msg, ctx, out)
    with _SESS_LOCK:
        hist.append({"role": "user", "text": msg})
        hist.append({"role": "bot", "text": out["answer"],
                     "status": out["status"]})
        del hist[:-_SESS_TURNS]
        # лента клиенту: его массив, иначе серверная история
        out["session"] = (sess_in[-20:] if isinstance(sess_in, list)
                          else list(hist))
    out["session_id"] = sid
    return jsonify(out)
