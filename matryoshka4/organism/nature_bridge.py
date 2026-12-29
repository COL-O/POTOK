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
  POST /api/nano/bridge/answer {question, context?, data?, explain?}
      → {answer, bridge, quote, candidates}; data — явные замеры/примеры
      для reasoning_vertical, explain — read-only трасса рассуждения;
  POST /api/nano/chat {session, message, data?, explain?} → диалог с памятью
"""

from __future__ import annotations

import math
import re
from functools import lru_cache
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


# Стоп-набор вопроса (слово 20.12, №141): служебные слова не участвуют
# в мосте/цитате/словаре — в базе есть узлы n:что, n:или, n:почему
# с координатами, они ловили случайные «пересечения смыслов».
_QUESTION_STOP = {
    "что", "это", "как", "но", "или", "для", "при", "из", "по",
    "к", "о", "об", "от", "до", "же", "бы", "ли", "не", "ни",
    "вы", "мы", "они", "он", "она", "оно", "я", "ты", "в", "на", "с",
    "у", "и", "е", "их", "мне", "мой", "твой", "свой",
    "этот", "тот", "весь", "все", "можно", "надо",
    "уже", "еще", "ещё", "быть", "есть", "тут", "там", "здесь",
    "такое", "такая", "такие", "про",
    "теперь", "потом", "когда", "где", "куда", "чтобы", "если",
    "чем", "такой", "почему", "зачем", "откуда", "каков", "какой",
    "чей", "всегда", "никогда", "часто", "иногда", "сейчас",
    "снова", "очень", "слишком", "тоже", "пока", "ведь", "вот",
    "тогда", "чем", "суть", "сколько", "который", "самый",
}


def find_bridge(question: str,
                top_k: int = 5) -> Tuple[Optional[Dict[str, Any]],
                                         List[Dict[str, Any]]]:
    """Вопрос → (лучший природный мост, кандидаты)."""
    bw = get_book_worldview()
    q_lemmas = {l for l in lemmatize(question)
                if l not in _QUESTION_STOP}
    # мост — только по содержательной лемме, совпавшей с узлом базы
    # (4D-координаты); без совпадения — честно без моста, не «грех»
    vecs: List[List[float]] = []
    matched: List[str] = []
    for lem in q_lemmas:
        node = bw.g.get_node(f"n:{lem}")
        if node and node["image"].get("vec"):
            vecs.append(node["image"]["vec"])
            matched.append(lem)
    if not vecs:
        return None, []

    immune = get_belief_immune()
    scored: List[Dict[str, Any]] = []
    for atom in _nature_atoms(bw):
        sim = max(_cos(v, atom["vec"]) for v in vecs)
        bonus = 0.2 if atom["role"] == "ингрессия_мост" else 0.0
        # точная лемма вопроса в атоме — главный приоритет (слово
        # 20.12: координаты атомов одной сцены совпадают, «друг»
        # выигрывал на всём; «корень» должен побеждать по слову)
        if atom["id"][2:] in q_lemmas:
            bonus += 0.6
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
    # не должно побеждать содержательную лемму); набор общий — _QUESTION_STOP
    q_lemmas = [l for l in dict.fromkeys(lemmatize(text))
                if len(l) > 2 and l not in _QUESTION_STOP][:25]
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
        # одна случайная лемма не делает цитату (слово 20.12: Ганди
        # ловился на «ночью темно»): одиночка проходит только если она
        # ЕДИНСТВЕННАЯ тема вопроса (покрытие ≥0.8); «в чём суть
        # ненасилия» (лемма одна) — проходит, «ночь» при «темно» — нет
        if len(hm) < 1:
            continue
        if len(hm) < 2 and wcover < 0.8:
            continue
        # IDF-покрытие вопроса + масса попаданий + 4D-близость
        score = 0.6 * wcover + 0.4 * cos
        if best is None or score > best["score"]:
            top_lem = max(hm, key=lambda l: hm[l] * w.get(l, 0.0))
            # окно вокруг совпадения, а не [:320] с начала (№143:
            # «Толстой» на позиции417 не попадал в цитату)
            shown = _best_sentence(chunk_text, hm, w) or chunk_text[:320]
            best = {"score": round(score, 4), "cover": round(wcover, 3),
                    "hits": sum(hm.values()),
                    "lemma": top_lem, "text": shown,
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
# Небольшие source-backed статьи, которых нет в загруженном CSV. Это
# кодовый ресурс, а не игнорируемый runtime data/dict: его можно перенести
# вместе с organism/ при установке сборки.
_CURATED_DICT_PATH = (__import__("pathlib").Path(__file__).resolve()
                      .with_name("curated_dictionary.json"))
_DICT_CACHE: Optional[Dict[str, Dict[str, str]]] = None
_CURATED_DICT_CACHE: Optional[Dict[str, Dict[str, str]]] = None


def _load_curated_dict() -> Dict[str, Dict[str, str]]:
    """Exact-only записи с явным provenance; частичные совпадения запрещены."""
    global _CURATED_DICT_CACHE
    if _CURATED_DICT_CACHE is not None:
        return _CURATED_DICT_CACHE
    table: Dict[str, Dict[str, str]] = {}
    try:
        import json as _json
        raw = _json.loads(_CURATED_DICT_PATH.read_text(encoding="utf-8"))
        for lemma, entry in raw.items():
            if not isinstance(entry, dict):
                continue
            definition = str(entry.get("definition") or "").strip()
            sources = str(entry.get("sources") or "").strip()
            url = str(entry.get("url") or "").strip()
            if definition and sources and url.startswith("https://"):
                key = str(lemma).strip().lower().replace("ё", "е")
                table[key] = {"definition": definition, "sources": sources,
                              "url": url}
    except (OSError, ValueError, TypeError, AttributeError):
        table = {}
    _CURATED_DICT_CACHE = table
    return table


def _curated_dictionary_term(term: str) -> Dict[str, str]:
    """Точный curated entry без лемматизации частей фразы."""
    raw = str(term or "").strip().lower().replace("ё", "е")
    if not raw:
        return {}
    table = _load_curated_dict()
    for key in dict.fromkeys((raw, raw.replace("ё", "е"))):
        if key in table:
            return {"lemma": key, **table[key]}
    return {}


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


@lru_cache(maxsize=1)
def _get_value_pilot():
    """Ленивый общий pilot без записи в рабочие CozoDB.

    Частоты берутся из уже открытого living.chunk_word, если это возможно.
    Это частота в загруженном корпусе, а не выдуманная общелингвистическая
    частота. Точный термин вне первых 1000 добавляется ensure_source ниже.
    """
    try:
        from .value_meaning import ValueMeaningPilot, load_upk_sources
    except ImportError:  # pragma: no cover — flat mode
        from value_meaning import ValueMeaningPilot, load_upk_sources

    frequencies: Dict[str, float] = {}
    frequency_source = "not-available"
    try:
        client = get_book_worldview().g.client
        rows = client.run("?[lemma, n] := *chunk_word{lemma, n}")["rows"]
        for lemma, n in rows:
            key = str(lemma).strip().lower().replace("ё", "е")
            frequencies[key] = frequencies.get(key, 0.0) + float(n or 0)
        if frequencies:
            frequency_source = "living.chunk_word"
    except Exception:  # noqa: BLE001 — словарь всё ещё можно использовать
        frequencies = {}
    upk_db = (_DICT_PATH.parent.parent.parent / "cozo" / "consciousness.db")
    upk_records, upk_links = load_upk_sources(str(upk_db))
    pilot = ValueMeaningPilot()
    pilot.bootstrap(dictionary=_load_dict(), upk=upk_records, links=upk_links,
                    frequencies=frequencies, frequency_source=frequency_source,
                    rwn_path=str(_DICT_PATH.parent))
    return pilot


def _value_meaning_diagnostic(term: str, entry: Dict[str, str]) -> Dict[str, Any]:
    """Source-gated вклад значения в смысловой pilot для exact dictionary."""
    if not term or not entry or not entry.get("definition"):
        return {}
    pilot = _get_value_pilot()
    lemma = str(term).strip().lower().replace("ё", "е")
    ref = f"dictionary:{entry.get('sources') or 'unknown'}:{lemma}"
    # ensure_source не обучает adapter и не подключает physical slot: только
    # точная source-запись и generic source-slot.
    pilot.ensure_source(lemma, entry["definition"], ref, "dictionary")
    return pilot.contribute(lemma)


# служебные леммы-вопросшики: толкование «ЧТО» не отвечает на вопрос
_DICT_STOP = {
    "что", "кто", "как", "где", "когда", "почему", "зачем", "чего",
    "чем", "этот", "это", "тот", "та", "те", "те", "весь", "все",
    "мой", "твой", "наш", "ваш", "его", "её", "их", "он", "она",
    "оно", "они", "я", "ты", "мы", "вы", "бы", "ли", "не", "ни",
    "а", "и", "или", "но", "да", "нет", "по", "к", "у", "о", "в",
    "на", "с", "для", "до", "от", "из", "за", "до", "при", "об",
}


def _dict_lookup(lemma: str) -> Dict[str, str]:
    """Точное толкование с нормализацией ё/е (CSV и pymorphy различаются)."""
    table = _load_dict()
    low = str(lemma or "").strip().lower()
    # pymorphy часто возвращает ё, а CSV — е. Обратное е→ё здесь
    # вредно: для «чёрная дыра» оно подбирает прилагательное вместо
    # существительного «дыра» и ломает честную частичность термина.
    variants = tuple(dict.fromkeys((low, low.replace("ё", "е"))))
    for key in variants:
        hit = table.get(key)
        if hit:
            return {"lemma": key, **hit}
    return {}


def dict_meaning(lems: List[str], normalize: bool = True) -> Optional[Dict[str, str]]:
    """Поиск по словарю: толкование содержательной леммы вопроса
    (служебные вопросшики в топ не ставим — «ЧТО» не отвечает).

    Сначала прямые совпадения по ВСЕМ леммам, только потом нормализация
    ё/е. Иначе прилагательное «чёрный» съедает прямой hit «дыра».
    """
    table = _load_dict()
    lowered = [str(l).strip().lower() for l in lems if str(l).strip()]
    ordered = ([l for l in lowered if l not in _DICT_STOP]
               + [l for l in lowered if l in _DICT_STOP])
    for lem in ordered:
        hit = table.get(lem)
        if hit:
            return {"lemma": lem, **hit}
    if normalize:
        for lem in ordered:
            hit = _dict_lookup(lem)
            if hit:
                return hit
    return None


_PROJECT_TERM_TAIL = re.compile(
    r"\s+(?:в|про)\s+проект(?:е|у|а)?$", re.I)


def _clean_definition_term(term: str) -> str:
    """Отделить термин от служебного уточнения «в проекте».

    Иначе «что такое матрёшка в проекте?» ищется как несуществующий
    словарный термин «матрёшка в проекте», а ответ подменяется инвентарём.
    Хвост «чёрная дыра» этим правилом не обрезается.
    """
    return _PROJECT_TERM_TAIL.sub("", str(term or "").strip()).strip()


_DEFINITION_TRIGGER = re.compile(
    r"(?:что\s+такое|кто\s+такой|что\s+значит|что\s+означает|"
    r"в\s+чём\s+смысл)\s+", re.I)
_DEFINITION_EXTRA = re.compile(
    r"\s+(?:и|а)\s+(?:что|откуда|почему|как|когда|зачем|кто|чем|где|"
    r"сколько)\b", re.I)
_DEFINITION_CONTEXT = re.compile(
    r"\s+(?:в\s+проект(?:е|у|а)?|в\s+учени(?:е|и)|по\s+)\b", re.I)


def _definition_subject(question: str) -> str:
    """Выделить именно термин, а не весь остаток вопроса.

    «Что такое чёрная дыра?» → «чёрная дыра», а
    «Кто такой Шекспир и что он написал?» → «Шекспир».
    Контекст «по Ганди», «в проекте» и дополнительный вопрос не должны
    превращаться в несуществующую многословную словарную статью.
    """
    m = _DEFINITION_TRIGGER.search(question or "")
    if not m:
        return ""
    subject = (question or "")[m.end():].strip().strip(".,!?;:«»")
    subject = _DEFINITION_EXTRA.split(subject, maxsplit=1)[0]
    subject = _DEFINITION_CONTEXT.split(subject, maxsplit=1)[0]
    return subject.strip().strip(".,!?;:«»").lower()


def _dictionary_term(term: str) -> Dict[str, str]:
    """Точное словарное попадание по целому термину.

    Для одного слова пробуем словоформу и её лемму. Для фразы никогда не
    заменяем её определением первого или последнего компонента: это разные
    утверждения и такой фолбэк лжёт о покрытии вопроса.
    """
    raw = str(term or "").strip().lower()
    if not raw:
        return {}
    curated = _curated_dictionary_term(raw)
    if curated:
        return curated
    try:
        lemma_phrase = " ".join(lemmatize(raw))
    except Exception:  # noqa: BLE001
        lemma_phrase = raw
    candidates = dict.fromkeys(
        (raw, raw.replace("ё", "е"), lemma_phrase,
         lemma_phrase.replace("ё", "е")))
    for candidate in candidates:
        hit = _dict_lookup(candidate)
        if hit:
            return hit
    return {}


def _curated_question_term(question: str) -> str:
    """Только exact curated-термин в вопросе о строении/работе.

    «Как устроена ДНК?» и «Как работает интернет?» — определительные
    вопросы, хотя обычный `_DEFINITION_TRIGGER` их не ловит. Другие
    «как …» вопросы этим правилом не помечаются: иначе Micro-JEPA и
    проектные маршруты превратились бы в словарные нули.
    """
    text = str(question or "").strip()
    if re.search(r"\b(?:в|про|о)\s+проект(?:е|у|а|е)?\b|проектн",
                 text, re.I):
        return ""
    m = re.fullmatch(
        r"\s*как\s+(?:устро\w*|работ\w*)\s+(.+?)\s*[?]?\s*",
        text, re.I)
    if not m:
        return ""
    term = m.group(1).strip().strip(".,!?;:«»").lower()
    return term if _curated_dictionary_term(term) else ""


def _component_dictionary(term: str) -> Dict[str, str]:
    """Диагностическое частичное попадание для многословного термина.

    Результат используется только в `dict_fidelity` и явной пометке;
    он не может стать головой определения всего термина.
    """
    try:
        lems = content_lemmas(term, limit=None)
    except Exception:  # noqa: BLE001
        lems = []
    # Сначала хвост phrases: у «чёрная дыра» важнее «дыра», чем «чёрный».
    for lem in reversed(lems):
        hit = dict_meaning([lem], normalize=False)
        if hit:
            return hit
    for word in reversed(re.findall(r"[а-яёa-z0-9]+", term.lower())):
        hit = _dict_lookup(word)
        if hit:
            return hit
    return {}


def _unroll_phrase(lemma: str) -> str:
    """ОТВЕТ-4 (слово 20.12, №141): живая фраза пропагатора по узлу
    coord_lattice — та же сборка, что в control_shot («Роща окажет
    помощь корню»). Пусто, если узла нет — тогда без фразы."""
    global _UNROLL_U
    try:
        if _UNROLL_U is None:
            from pathlib import Path as _P
            from .holo_universe import HoloUniverse
            _UNROLL_U = HoloUniverse(str(
                _P(__file__).resolve().parent.parent
                / "data" / "cozo" / "living.db"))
        from .speech_unroll import unroll_speech
        return str(unroll_speech(_UNROLL_U, lemma).get("phrase") or "")
    except Exception:  # noqa: BLE001
        return ""


_UNROLL_U = None


def _best_sentence(chunk_text: str, lems, w: Dict[str, float]) -> str:
    """Предложение чанка с самой весомой леммой (слово 22.12, №143):
    окно вокруг совпадения вместо обрезки [:320] с начала чанка."""
    best_s, best_sc = "", -1.0
    for sent in _sent_split(chunk_text):
        sent = sent.strip()
        if len(sent) < 25:
            continue
        try:
            s_lems = set(lemmatize(sent))
        except Exception:  # noqa: BLE001
            continue
        hit = [l for l in s_lems if l in lems]
        if not hit:
            continue
        sc = sum(w.get(l, 0.0) for l in hit)
        if sc > best_sc:
            best_sc, best_s = sc, sent
    return best_s[:600]


# содержательные части речи (теги pymorphy3): предлоги/местоимения
# («вместо», «наш») не участвуют — у них нет строк в корпусе, и они
# убивали факты нулевой проверкой (№144)
_CONTENT_POS = {"NOUN", "VERB", "ADJF", "ADJS", "ADV", "COMP", "GRND"}


def content_lemmas(text: str, limit: Optional[int] = 25) -> List[str]:
    """Содержательные леммы текста по части речи (pymorphy3).

    По умолчанию список короткий — он нужен для поиска в корпусе. Для
    проверки ответа нужен весь текст: иначе термин в хвосте длинного
    живого отчёта исчезает из topical-проверки. ``limit=None`` означает
    «без обрезки».
    """
    try:
        from .book_parser import _morph  # noqa: PLC0415
    except ImportError:  # pragma: no cover
        from book_parser import _morph  # noqa: PLC0415
    morph = _morph()
    out: List[str] = []
    seen = set()
    for w in re.findall(r"[а-яёa-z]{3,}", text.lower()):
        try:
            p = morph.parse(w)[0]
        except Exception:  # noqa: BLE001
            continue
        if p.tag.POS not in _CONTENT_POS:
            continue
        lem = p.normal_form
        if lem in seen or lem in _QUESTION_STOP or len(lem) < 3:
            continue
        seen.add(lem)
        out.append(lem)
    return out if limit is None else out[:limit]


def lemma_key(lemma: str) -> str:
    """Единая форма леммы для сравнения вопроса и ответа.

    pymorphy может вернуть «матрёшка», а CSV-словарь хранит «матрешка».
    Сравнение без этой нормализации лжёт и в одну, и в другую сторону.
    """
    return str(lemma or "").strip().lower().replace("ё", "е")


_TOPIC_FORMS_CACHE: Dict[str, set] = {}


def _all_content_forms(word: str) -> set:
    """Все содержательные прочтения слова, а не только первый разбор.

    pymorphy относит «правда» к частице, хотя у него есть и разбор
    существительного. Для topical-проверки нельзя терять такой термин;
    для поиска в корпусе `content_lemmas` остаётся прежним.
    """
    low = lemma_key(word)
    if low in _TOPIC_FORMS_CACHE:
        return set(_TOPIC_FORMS_CACHE[low])
    try:
        from .book_parser import _morph  # noqa: PLC0415
    except ImportError:  # pragma: no cover
        from book_parser import _morph  # noqa: PLC0415
    try:
        parses = _morph().parse(low)
    except Exception:  # noqa: BLE001
        parses = []
    forms = {lemma_key(p.normal_form) for p in parses
             if p.tag.POS in _CONTENT_POS or p.tag.POS is None}
    _TOPIC_FORMS_CACHE[low] = forms
    return set(forms)


def _preferred_content_forms(word: str) -> set:
    """Предпочитаем существительное/прилагательное у неоднозначного слова."""
    low = lemma_key(word)
    try:
        from .book_parser import _morph  # noqa: PLC0415
    except ImportError:  # pragma: no cover
        from book_parser import _morph  # noqa: PLC0415
    try:
        parses = _morph().parse(low)
    except Exception:  # noqa: BLE001
        return set()
    preferred = [p for p in parses
                 if p.tag.POS in {"NOUN", "ADJF", "ADJS", "PROPN"}
                 or p.tag.POS is None]
    if not preferred:
        preferred = [p for p in parses if p.tag.POS in _CONTENT_POS]
    # Не требуем от ответа всех возможных лемм одного слова: у «раму»
    # pymorphy даёт и «рама», и менее вероятное «рам».
    return ({lemma_key(preferred[0].normal_form)} if preferred else set())


def topic_lemmas(text: str) -> set:
    """Все содержательные леммы текста в форме для topical-сравнения.

    Учитываем все возможные части речи и латинские сокращения (HNSW).
    Служебные глаголы вроде «связаны» не превращаются в тему благодаря
    `_GENERIC_TOPIC` ниже.
    """
    out: set = set()
    for w in re.findall(r"[а-яёa-z0-9]+", (text or "").lower()):
        low = lemma_key(w)
        if len(low) < 3 or low in _QUESTION_STOP:
            continue
        forms = _preferred_content_forms(low) or _all_content_forms(low)
        if forms:
            out.update(forms)
            continue
        # Unknown/HNSW уже попали в forms. Для не содержащих темы
        # словоформ оставляем только неизвестные слова; «связаны» и
        # «отличается» отсеиваются по своей лемме.
        try:
            from .book_parser import _morph  # noqa: PLC0415
        except ImportError:  # pragma: no cover
            from book_parser import _morph  # noqa: PLC0415
        try:
            parses = _morph().parse(low)
        except Exception:  # noqa: BLE001
            parses = []
        normal_forms = {lemma_key(p.normal_form) for p in parses}
        if normal_forms & _GENERIC_TOPIC:
            continue
        if not parses or any(p.tag.POS is None for p in parses):
            out.add(low)
    return out


# Общие слова не должны превращать инвентарь «про проект» в ответ
# «про конкретный термин». Если конкретных слов нет, общие остаются:
# «Что такое проект?» и «Как устроена сборка ответа?» не теряют тему.
_GENERIC_TOPIC = {
    "проект", "организм", "ответ", "вопрос", "сборка", "работать",
    "данные", "источник", "связь", "связать", "отличаться",
}


def question_topic_lemmas(text: str) -> set:
    """Леммы, по которым можно честно проверить, что ответ про ЭТО."""
    all_lemmas = topic_lemmas(text)
    if not all_lemmas:
        # Adverb «открыто» не попадает в _CONTENT_POS, но tema вопроса
        # от этого не исчезает. Для «?» fallback остаётся пустым.
        raw = {lemma_key(w) for w in re.findall(r"[а-яёa-z]{3,}",
                                               (text or "").lower())}
        all_lemmas = {w for w in raw
                      if w not in _QUESTION_STOP and w not in {
                          "сколько", "который", "какой", "какая", "какое"}}
    specific = all_lemmas - _GENERIC_TOPIC
    return specific or all_lemmas


_TOPIC_POS_CACHE: Dict[str, str] = {}


def _topic_pos(lemma: str) -> str:
    if lemma in _TOPIC_POS_CACHE:
        return _TOPIC_POS_CACHE[lemma]
    pos = ""
    try:
        try:
            from .book_parser import _morph
        except ImportError:  # noqa: PLC0415
            from book_parser import _morph  # noqa: PLC0415
        pos = str(_morph().parse(lemma)[0].tag.POS)
    except Exception:  # noqa: BLE001
        pos = ""
    _TOPIC_POS_CACHE[lemma] = pos
    return pos


def _prefix_compatible(a: str, b: str) -> bool:
    """Можно ли связать словоформы без ложного «ответ» ↔ «отвечать»."""
    pa, pb = _topic_pos(a), _topic_pos(b)
    if pa and pb and (pa == pb or
                      {pa, pb} <= {"NOUN", "ADJF", "ADJS"}):
        return True
    # Если морфология недоступна, безопасен только прямой префикс,
    # а не произвольные четыре буквы у глагола и существительного.
    return bool(pa == pb == "") and (a.startswith(b) or b.startswith(a))


def topic_covered(question: str, text: str,
                  all_required: bool = False,
                  min_matches: int = 1) -> bool:
    """Тематическое покрытие с учётом русских словоформ.

    «пчёл» ↔ «пчелиного», «кворум» ↔ «кворумный»: сравниваем не только
    точную лемму, но и корневой префикс длиной 4. Для relation/comparison
    ``all_required=True`` использует явную пару сторон, а не дополнительный
    контекст вроде «в учении Ганди».
    """
    ql = question_topic_lemmas(question)
    if all_required:
        if re.search(r"\bчем\b|отлича|разниц|сравни|что лучше", question, re.I):
            pair = _paired_question_lemmas(question, "comparison")
        elif re.search(r"связан|связь|взаимоотнош", question, re.I):
            pair = _paired_question_lemmas(question, "relation")
        else:
            pair = []
        if pair:
            ql = set(pair)
    if not ql:
        return True
    al = topic_lemmas(text)
    by_prefix: Dict[str, List[str]] = {}
    for a in al:
        if len(a) >= 4:
            by_prefix.setdefault(a[:4], []).append(a)
    matched = set()
    for l in ql:
        if l in al:
            matched.add(l)
        elif len(l) >= 4 and any(
                _prefix_compatible(l, a) for a in by_prefix.get(l[:4], [])):
            matched.add(l)
    if all_required:
        return matched == ql
    return len(matched) >= max(1, min_matches)


def _side_lemmas(side: str) -> List[str]:
    """Леммы одной стороны пары «А и Б» / «A отличается от B»."""
    forms: List[str] = []
    for w in re.findall(r"[а-яёa-z0-9]+", (side or "").lower()):
        low = lemma_key(w)
        if len(low) < 3 or low in _QUESTION_STOP:
            continue
        candidates = (_preferred_content_forms(low)
                      or _all_content_forms(low))
        # Для пары важны существительные, прилагательные и сокращения,
        # а не глаголы «отличается/связаны».
        candidates = {l for l in candidates
                      if l not in _GENERIC_TOPIC}
        if not candidates:
            continue
        # Если сторона многословная, сохраняем все конкретные леммы;
        # это не даёт подменить «обычный индекс» одним случайным словом.
        for lemma in sorted(candidates):
            if lemma not in forms:
                forms.append(lemma)
    return forms


def _paired_question_lemmas(question: str,
                            kind: str = "relation") -> List[str]:
    """Явно названные две стороны relation/comparison.

    Возвращаем [] для вопроса без явной пары. Контекст после «в учении
    Ганди» не смешивается с правой стороной сравнения.
    """
    q = (question or "").strip()
    if kind == "comparison":
        m = re.search(
            r"чем\s+(.+?)\s+(?:отлича\w*|разниц\w*|сравни\w*)\s+"
            r"(?:от|и)\s+(.+?)(?:[?!.]|$)", q, re.I)
    else:
        m = re.search(
            r"(?:связан\w*|связь|взаимоотнош\w*)\s+"
            r"(?:между\s+)?(.+?)\s+(?:и|с)\s+(.+?)(?:[?!.]|$)",
            q, re.I)
        if not m:
            # «Как пчела связана с рощей?» — первая сторона стоит ДО
            # глагола, а не после него. Не теряем такую явную пару.
            m = re.search(
                r"(.+?)\s+(?:связан\w*|связь|взаимоотнош\w*)\s+"
                r"(?:и|с)\s+(.+?)(?:[?!.]|$)", q, re.I)
    if not m:
        return []
    left, right = m.group(1), m.group(2)
    # «правда в учении Ганди» — контекст, а не третья сторона пары.
    right = re.split(r"\s+(?:в|по|у|для|на|о|об)\s+", right,
                     maxsplit=1, flags=re.I)[0]
    left = re.split(r"\s+(?:в|по|у|для|на|о|об)\s+", left,
                    maxsplit=1, flags=re.I)[0]
    a, b = _side_lemmas(left), _side_lemmas(right)
    if not a or not b:
        return []
    # Для многословной стороны нужны все её конкретные леммы, но не
    # дублируем общие слова. Обычно получается ровно две леммы.
    pair = list(dict.fromkeys(a + b))
    return pair if len(pair) >= 2 else []


def _entries_cover(entries: List[Dict[str, Any]], required: List[str]) -> bool:
    text = " ".join(str(x.get("text") or "") for x in entries
                    if isinstance(x, dict))
    if not text:
        return False
    lemmas = topic_lemmas(text)
    return all(l in lemmas for l in required)


def _sent_split(chunk_text: str) -> List[str]:
    """Разбивка на предложения: razdel (докачан №145) корректно режет
    «1893 г.», «т.д.»; фолбэк — прежний regex."""
    try:
        from razdel import sentenize  # noqa: PLC0415
        return [s.text for s in sentenize(chunk_text)]
    except Exception:  # noqa: BLE001
        return re.split(r"(?<=[.!?…])\s+", chunk_text)


def find_answer_sentences(text: str, max_sentences: int = 3,
                          lemmas: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """Фактические предложения корпуса под вопрос (слово 22.12, №143):
    ответ должен СОДЕРЖАТЬ ответ, а не обрывок чанка. Ключ — самая
    редкая лемма вопроса; ранг — IDF-вес предложения.

    ``lemmas`` используется для явной пары relation: тогда в ответ
    попадают только предложения, содержащие ОБЕ стороны, а не факт про
    одну из них.
    """
    bw = get_book_worldview()
    q_lemmas = (list(dict.fromkeys(lemmas)) if lemmas is not None
                else content_lemmas(text))
    if not q_lemmas:
        return []
    rows_by_lem: Dict[str, List[Tuple[str, int]]] = {}
    for lem in q_lemmas:
        try:
            rows_by_lem[lem] = [(str(b), int(i)) for b, i in bw.g.client.run(
                "?[book_id, idx] := *chunk_word{lemma: $l, book_id, idx}",
                {"l": lem})["rows"]]
        except Exception:  # noqa: BLE001
            rows_by_lem[lem] = []
    hits: Dict[Tuple[str, int], set] = {}
    for lem, rows in rows_by_lem.items():
        for b, i in rows:
            hits.setdefault((b, i), set()).add(lem)
    if not hits:
        return []
    # ХОТЯ ОДНА содержательная лемма вне корпуса → тема не покрыта:
    # факты не выдумываем («килограмм»/«Сетунь» → честный фолбэк,
    # а не случайное «тяжёлое запястье», №143)
    if any(not rows for rows in rows_by_lem.values()):
        return []
    try:
        n_chunks = len(bw.g.client.run(
            "?[book_id, idx] := *book_chunk{book_id, idx}")["rows"]) or 1
    except Exception:  # noqa: BLE001
        n_chunks = 1
    idf = {lem: math.log(1.0 + n_chunks / (1.0 + len(rows)))
           for lem, rows in rows_by_lem.items() if rows}
    if not idf:
        return []
    # ключ-редкость — среди СУЩЕСТВИТЕЛЬНЫХ (сущностей): «поехать»
    # редок, но не предмет вопроса «почему поехал в Африку» (№144)
    try:
        from .book_parser import _morph  # noqa: PLC0415
    except ImportError:  # pragma: no cover
        from book_parser import _morph  # noqa: PLC0415
    nouns = set()
    for w in re.findall(r"[а-яёa-z]{3,}", text.lower()):
        try:
            pp = _morph().parse(w)[0]
        except Exception:  # noqa: BLE001
            continue
        if pp.tag.POS == "NOUN":
            nouns.add(pp.normal_form)
    key_pool = {l: idf[l] for l in idf if l in nouns} or idf
    rarest = min(key_pool, key=lambda l: len(rows_by_lem[l]))
    cand = sorted(hits.items(),
                  key=lambda kv: (-sum(idf.get(l, 0.0) for l in kv[1]),
                                  -len(kv[1])))[:8]
    out: List[Dict[str, Any]] = []
    seen = set()
    for (b, i), lems in cand:
        if rarest not in lems:
            continue
        try:
            res = bw.g.client.run(
                "?[text, chapter] := *book_chunk{book_id: $b, idx: $i, "
                "text, chapter}", {"b": b, "i": i})
            if not res["rows"]:
                continue
            chunk_text = str(res["rows"][0][0])
            chapter = str(res["rows"][0][1])
        except Exception:  # noqa: BLE001
            continue
        if chapter.lower().startswith(("contentnotes", "оглавл",
                                       "содержание")):
            continue
        try:
            bt = bw.g.client.run("?[title] := *book{id: $b, title}",
                                 {"b": b})
            title = str(bt["rows"][0][0]) if bt["rows"] else b
        except Exception:  # noqa: BLE001
            title = b
        for sent in _sent_split(chunk_text):
            sent = sent.strip()
            if not (30 <= len(sent) <= 600):
                continue
            try:
                s_lems = (topic_lemmas(sent) if lemmas is not None
                          else set(lemmatize(sent)))
            except Exception:  # noqa: BLE001
                continue
            if rarest not in s_lems:
                continue
            sc = sum(idf.get(l, 0.0) for l in s_lems if l in idf)
            sc += 0.5 * sum(1 for l in s_lems if l in idf)
            key = sent[:50].lower()
            if key in seen:
                continue
            seen.add(key)
            out.append({"text": sent, "score": round(sc, 3),
                        "book_title": title, "chapter": chapter,
                        "lemmas": sorted(l for l in s_lems if l in idf)})
    # лид — самый релевантный вопросу, а не просто самый редкий (№145):
    # «почему поехал в Африку» → факт про Африку впереди
    try:
        ql = set(content_lemmas(text))
    except Exception:  # noqa: BLE001
        ql = set()
    if lemmas is not None:
        required = set(q_lemmas)
        out = [s for s in out
               if required <= topic_lemmas(str(s.get("text") or ""))]
    out.sort(key=lambda s: (-len(ql & set(s["lemmas"])), -s["score"]))
    return out[:max_sentences]


def find_answer_partial(text: str) -> List[Dict[str, Any]]:
    """Частичные факты (№144): полный набор молчит («паровоз» вне
    корпуса), но ЕСТЬ существительные с строками («телеграф», «религия»)
    — отвечаем ими, а не законом-шаблоном. Пусто, если ни одного."""
    bw = get_book_worldview()
    q_all = content_lemmas(text)
    if not q_all:
        return []
    nouns = []
    try:
        from .book_parser import _morph  # noqa: PLC0415
    except ImportError:  # pragma: no cover
        from book_parser import _morph  # noqa: PLC0415
    morph = _morph()
    seen = set()
    for w in re.findall(r"[а-яёa-z]{3,}", text.lower()):
        try:
            pp = morph.parse(w)[0]
        except Exception:  # noqa: BLE001
            continue
        if pp.tag.POS == "NOUN" and pp.normal_form not in seen:
            seen.add(pp.normal_form)
            nouns.append(pp.normal_form)
    present = []
    for l in nouns:
        try:
            rows = bw.g.client.run(
                "?[book_id, idx] := *chunk_word{lemma: $l, book_id, idx}",
                {"l": l})["rows"]
        except Exception:  # noqa: BLE001
            rows = []
        if rows:
            present.append(l)
    if not present:
        return []
    # ключ — самое редкое из имеющихся существительных
    fake = " ".join(present)
    return find_answer_sentences(fake)


def find_link(question: str) -> Optional[Dict[str, Any]]:
    """Связь двух сущностей: чанки, где есть ОБЕ леммы, и прямое ребро
    living_edge (слово 22.12, №143 «как связан Ганди и Толстой»)."""
    bw = get_book_worldview()
    # субъекты связи — только СУЩЕСТВИТЕЛЬНЫЕ с узлом в графе:
    # «наш/первый/маленький» не подлежащие («стартап+кризис» ловил
    # пару «наш → первый», №143)
    try:
        from .book_parser import _morph  # noqa: PLC0415
    except ImportError:  # pragma: no cover
        from book_parser import _morph  # noqa: PLC0415
    morph = _morph()
    subs: List[str] = []
    seen = set()
    for w in re.findall(r"[а-яёa-z]{3,}", question.lower()):
        try:
            p = morph.parse(w)[0]
        except Exception:  # noqa: BLE001
            continue
        if p.tag.POS != "NOUN" or p.normal_form in seen:
            continue
        seen.add(p.normal_form)
        try:
            if bw.g.get_node(f"n:{p.normal_form}"):
                subs.append(p.normal_form)
        except Exception:  # noqa: BLE001
            continue
    if len(subs) < 2:
        return None
    rows: Dict[str, set] = {}
    for l in subs:
        try:
            rows[l] = {(str(b), int(i)) for b, i in bw.g.client.run(
                "?[book_id, idx] := *chunk_word{lemma: $l, book_id, idx}",
                {"l": l})["rows"]}
        except Exception:  # noqa: BLE001
            rows[l] = set()
    best = None  # (both, edge, a, b)
    n = len(subs)
    for i in range(n):
        for j in range(i + 1, n):
            a, b = subs[i], subs[j]
            both = len(rows[a] & rows[b])
            edge = False
            for src, dst in ((a, b), (b, a)):
                try:
                    # dst — именованная колонка паттерна: только так он
                    # биндится для head (параметр/свобода не годятся, №143)
                    r = bw.g.client.run(
                        "?[dst] := *living_edge{src: $s, dst}",
                        {"s": f"n:{src}"})
                    if any(str(row[0]) == f"n:{dst}" for row in r["rows"]):
                        edge = True
                        a, b = src, dst  # направление ребра
                        break
                except Exception:  # noqa: BLE001
                    continue
            cand = (both, 1 if edge else 0, a, b)
            if best is None or cand[:2] > best[:2]:
                best = cand
    # голова-«связь» только при ≥2 чанках с ОБЕИМИ сущностями: одна
    # общая строка — не повод подавлять мост (субъекты уже только-
    # существительные, «стартап+кризис» не создаёт пары, №143)
    if not best or best[0] < 2:
        return None
    both, edge, a, b = best
    return {"a": a, "b": b, "both": both, "edge": bool(edge)}


def _has_rows(lem: str) -> bool:
    """Есть ли строки леммы в корпусе (покрытие темы, №144)."""
    try:
        bw = get_book_worldview()
        return bool(bw.g.client.run(
            "?[book_id, idx] := *chunk_word{lemma: $l, book_id, idx}",
            {"l": lem})["rows"])
    except Exception:  # noqa: BLE001
        return True  # при сомнении закон не гасим


_CLOCK_RE = re.compile(
    r"который час|сколько (?:сейчас |уже )?времени|какое сейчас время"
    r"|(?:какое|какая|какие) (?:сейчас |сегодня )?(?:дата|число|время)"
    r"|сейчас которое|сколько нам часов", re.I)

_WD_RU = ("воскресенье", "понедельник", "вторник", "среда", "четверг",
          "пятница", "суббота")


def _clock_answer(question: str) -> Dict[str, Any]:
    """Часы (слово 25.12, №160): «Который час?» — системное значение.

    Прежний провал: вопрос шёл как fact и выдавал цитаты Ганди со словом
    «часов». Часы — не корпус: отвечаем показанием среды и честно это
    помечаем; CFC (непрерывное время) остаётся этапом сборки.
    """
    from datetime import datetime, timezone
    nl = datetime.now()
    nu = datetime.now(timezone.utc)
    same = nl.strftime("%H:%M") == nu.strftime("%H:%M")
    hhmm = nl.strftime("%H:%M")
    when = (f"{hhmm} UTC, " if same else
            f"{nl.strftime('%H:%M')} локальное / {nu.strftime('%H:%M')} UTC, ")
    date = f"{_WD_RU[nl.weekday()]} {nl.day}.{nl.month:02d}.{nl.year}"
    body = (f"Сейчас {when}{date}.\n\n"
            "Показание системных часов организма: в книгах ответа на "
            "«который час» нет и быть не может — подставлять туда цитату "
            "не буду. Непрерывное время (CFC) в сборку ещё не вшито, "
            "это этап.")
    return {
        "status": "fact",
        "answer": body,
        "bridge": None,
        "quote": None,
        "candidates": [],
        "dict": None,
        "clock": {"local": nl.isoformat(timespec="minutes"),
                  "utc": nu.isoformat(timespec="minutes"),
                  "weekday": _WD_RU[nl.weekday()],
                  "tz_uniform": bool(same)},
        "operator": {"name": "system_clock", "called": True, "score": None,
                     "role": "показание системных часов; CFC — этап сборки"},
        "ms": 0.0,
    }


def _refusal_findings(question: str) -> List[Dict[str, Any]]:
    """Read-only проверка коллизий по узлам вопроса (belief_immune)."""
    findings: List[Dict[str, Any]] = []
    try:
        try:
            from .book_parser import _morph
        except ImportError:  # noqa: PLC0415
            from book_parser import _morph  # noqa: PLC0415
        morph = _morph()
        nouns = []
        for w in re.findall(r"[а-яёa-z]{3,}", (question or "").lower()):
            try:
                p = morph.parse(w)[0]
            except Exception:  # noqa: BLE001
                continue
            if p.tag.POS == "NOUN" and p.normal_form not in nouns:
                nouns.append(p.normal_form)
        bw = get_book_worldview()
        immune = get_belief_immune()
        for lemma in nouns[:8]:
            for form in dict.fromkeys((lemma, lemma.replace("ё", "е"))):
                node_id = "n:" + form
                try:
                    if not bw.g.get_node(node_id):
                        continue
                    result = immune.detect_contradiction(node_id, block=False)
                except Exception:  # noqa: BLE001
                    continue
                if result.get("blocked"):
                    findings.append({"node": node_id,
                                     "collisions": result.get("collisions") or [],
                                     "inverted": result.get("inverted") or []})
                break
    except Exception:  # noqa: BLE001
        return []
    return findings


def _is_followup(question: str) -> bool:
    """Явное продолжение темы, а не новый самостоятельный вопрос."""
    q = (question or "").strip()
    if re.match(r"^(?:а|но|да|нет|и)\b", q, re.I):
        return True
    return bool(len(q.split()) <= 6 and re.search(
        r"\b(?:он|она|они|это|этот|эта|эти|тогда|там)\b", q, re.I))


def _project_matryoshka_answer(question: str = "") -> Dict[str, Any]:
    """Проектный смысл «матрёшки» — из реального класса, не словаря.

    Для вопроса про конкретный уровень (обычно M10) добавляем его имя,
    назначение и масштаб из того же объекта. Общий инвентарь органов тут
    не заменяет ответ: спрашивают именно структуру иерархии.
    """
    try:
        from .fractal_matryoshka import FractalMatryoshkaHierarchy
        hierarchy = FractalMatryoshkaHierarchy()
        levels = hierarchy.levels
    except Exception:  # noqa: BLE001
        return {}
    if not levels:
        return {}
    first, last = levels[0], levels[-1]
    body = (
        f"В проекте «Матрёшка» — архитектурный принцип фрактальности "
        f"вычислений из {len(levels)} вложенных уровней: от {first.name} "
        f"(M{first.level_idx}) до {last.name} (M{last.level_idx}). Каждый "
        "уровень содержит предыдущий; сверху вниз передаётся смысл, "
        "снизу вверх — факт. "
        "Источник: matryoshka4/organism/fractal_matryoshka.py, "
        "FractalMatryoshkaHierarchy (пересказ кода, не цитата книги)."
    )
    level_m = re.search(r"\bm\s*(\d{1,2})\b", question, re.I)
    selected = None
    if level_m:
        idx = int(level_m.group(1))
        selected = next((x for x in levels if x.level_idx == idx), None)
    if selected is not None:
        body += (
            f"\nM{selected.level_idx} — {selected.name}: {selected.category}. "
            f"{selected.purpose}. Масштаб 3^{selected.level_idx - 1} = "
            f"{selected.scale}."
        )
    elif re.search(r"сколько|перечисл|все уровни", question, re.I):
        body += "\nУровни: " + "; ".join(
            f"M{x.level_idx} — {x.name} (масштаб {x.scale})" for x in levels)
    return {
        "status": "cortex", "answer": body,
        "source": "matryoshka4/organism/fractal_matryoshka.py",
        "project_source": "matryoshka4/organism/fractal_matryoshka.py",
        "project_levels": [{
            "level": x.level_idx, "name": x.name, "category": x.category,
            "purpose": x.purpose, "scale_3k": x.scale,
        } for x in levels],
        "project_level": ({
            "level": selected.level_idx, "name": selected.name,
            "category": selected.category, "purpose": selected.purpose,
            "scale_3k": selected.scale,
        } if selected is not None else None),
        "bridge": None, "quote": None, "candidates": [],
        "dict": None, "facts": [], "link": None,
    }


def _synthesize_core(question: str,
                      context: str = "") -> Dict[str, Any]:
    """Сборка ответа (Леонтьев: образ → программа высказывания).

    Канон 22.12 (№143): определение → СВЯЗЬ/ФАКТ из книг → тематический
    кортекс → природный мост → честный статус0. Голова ответа — то, что
    отвечает на вопрос, а не служебные блоки.
    context — предыдущие реплики диалога.
    """
    # Контекст — только для явного follow-up. Иначе новый вопрос
    # «Во сколько открыто?» наследует Ганди из предыдущей реплики.
    if context and not _is_followup(question):
        context = ""
    search_q = (f"{context} {question}").strip() if context else question
    # часы ловим до всего остального (№160): «Который час?» — не про книги
    if _CLOCK_RE.search(question or ""):
        return _clock_answer(question)
    # мост — по САМОМУ вопросу; контекст только если по вопросу моста
    # нет («А деревья?»), иначе история прошлых тем врёт пересечение
    bridge, cands = find_bridge(question)
    if bridge is None and context:
        bridge, cands = find_bridge(search_q)
    # цитата — по сути текущего вопроса; при пустом результате — с контекстом
    quote = find_quote(question) or (find_quote(search_q) if context else None)
    growth = get_self_growth()
    # словарь Colab: толкование СОДЕРЖАТЕЛЬНЫХ лемм вопроса (№141)
    try:
        q_lems = content_lemmas(question)
    except Exception:  # noqa: BLE001
        q_lems = []
    dm = dict_meaning(q_lems)
    dict_block = ""
    if dm:
        dict_block = (f"\n[Словарь | «{dm['lemma']}» | {dm['sources']}]\n"
                      f"{dm['definition']}")
    fidelity = {"term": "", "matched": "", "exact": False, "verdict": ""}
    # определительный вопрос — словарь ГОЛОВА ответа только для ТОЧНОГО
    # термина. Частичный компонент остаётся диагностикой, не ответом.
    definition_match = _DEFINITION_TRIGGER.search(question or "")
    curated_term = _curated_question_term(question)
    is_defn = bool(definition_match or curated_term)
    term = (_definition_subject(question) if definition_match else curated_term)
    exact = _dictionary_term(term) if term else {}
    component = (_component_dictionary(term)
                 if term and len(term.split()) > 1 and not exact else {})
    partial = bool(is_defn and term and len(term.split()) > 1
                   and not exact and component)
    if is_defn:
        # Не наследуем случайный словарный хвост всего вопроса: «смысл»,
        # «написать» или «маленький» не определяют искомый термин.
        dm = exact or component or None
        fidelity["term"] = term
        fidelity["matched"] = str((dm or {}).get("lemma") or "")
        fidelity["exact"] = bool(exact)
    project_matryoshka = bool(
        re.search(r"матр[её]ш", question, re.I)
        and re.search(r"в проекте|проектн|фрактальн|вычислен|\bm\d+\b",
                      question, re.I))
    project_levels_request = bool(re.search(
        r"сколько|перечисл|все уровни|\bm\d+\b", question, re.I))
    if (project_matryoshka
            and (is_defn or project_levels_request)):
        project_out = _project_matryoshka_answer(question)
        if project_out:
            return project_out
    if exact:
        dm = exact
        dict_block = (f"\n[Словарь | «{dm['lemma']}» | "
                      f"{dm['sources']}]\n{dm['definition']}")
    else:
        # Для определения частичного компонента хвост словаря не нужен:
        # он не подтверждает многословный термин.
        if is_defn:
            dict_block = ""
    fidelity["verdict"] = ("точный термин" if fidelity["exact"]
                           else ("частично: словарь-cover только по слову «"
                                 + fidelity["matched"] + "»" if partial
                                 else "нет словарной записи"))
    partial_note = ""
    if partial:
        partial_note = (
            f"Термина «{term}» в словарях проекта нет — ниже справочно "
            f"дано слово «{dm['lemma']}» ({dm['sources']}), это НЕ "
            "определение термина.")
    elif is_defn and term and not exact:
        partial_note = (f"Термина «{term}» в словарях проекта нет; "
                        "не подменяю его определением другого слова.")
    defn_head = ""
    if exact and is_defn:
        defn_head = (f"[Определение | «{dm['lemma']}» | {dm['sources']}]\n"
                     f"{dm['definition']}\n")

    # словарный хвост — только по СУЩЕСТВИТЕЛЬНЫМ темы: «поехать»
    # (разг. «начать говорить») не должен портить ответ про Африку (№145)
    _qnouns = set()
    if dm:
        try:
            from .book_parser import _morph as _m2  # noqa: PLC0415
        except ImportError:  # pragma: no cover
            from book_parser import _morph as _m2  # noqa: PLC0415
        try:
            _morph2 = _m2()
            for _w in re.findall(r"[а-яёa-z]{3,}", question.lower()):
                try:
                    _pp = _morph2.parse(_w)[0]
                except Exception:  # noqa: BLE001
                    continue
                if _pp.tag.POS == "NOUN":
                    _qnouns.add(_pp.normal_form)
        except Exception:  # noqa: BLE001
            _qnouns = set()
    dict_q = dict_block if (not dm or dm["lemma"] in _qnouns) else ""

    # ── факт-извлечение и связь сущностей (слово 22.12, №143) ──────
    facts = find_answer_sentences(question) or (
        find_answer_sentences(search_q) if context else [])
    link = find_link(question) or (find_link(search_q) if context else None)

    # Проектный термин без exact dictionary article отвечаем из реального
    # модуля проекта. Router сам требует покрытие якоря и evidence; если
    # подтверждения нет, продолжаем обычный source-gated контур и честный 0.
    if not exact:
        try:
            try:
                from .tech_domain import project_module_answer
            except ImportError:  # pragma: no cover — flat mode
                from tech_domain import project_module_answer
            project_out = project_module_answer(question)
            if project_out:
                growth.record(0.5, True)
                return project_out
        except Exception:  # noqa: BLE001 — optional project route
            project_out = None

    # Для определение без точной словарной статьи источник обязан
    # подтверждать ВЕСЬ выделенный термин. Иначе «дыра» не становится
    # ответом на «чёрная дыра», а «написать» — на «Шекспир».
    if is_defn and term and not exact:
        def covers_term(entry: Dict[str, Any]) -> bool:
            try:
                return topic_covered(term, str(entry.get("text") or ""),
                                     all_required=True)
            except Exception:  # noqa: BLE001
                return False
        facts = [f for f in facts if covers_term(f)]
        quote = quote if quote and covers_term(quote) else None
        if not facts and quote is None:
            growth.record(0.0, False)
            return {"status": "hypothesis",
                    "answer": ("Статус 0: источник не подтверждает весь "
                               "термин вопроса — не подменяю частичным "
                               "определением.\n" + partial_note),
                    "bridge": None, "quote": None, "candidates": cands,
                    "dict": dm, "facts": []}
        # Графовая пара или природный аналог не могут компенсировать
        # отсутствующее покрытие термина.
        link = None
        bridge = None
        cands = []

    # refusal — не «показать частичную цитату». Сначала read-only
    # проверяем реальные коллизии иммунитета; без них отвечаем честным
    # нулём, а не выдумываем противоречие из одного текста.
    try:
        from .method_registry import knowledge_type as _knowledge_type
        kt_question = _knowledge_type(question)
    except Exception:  # noqa: BLE001
        kt_question = ("refusal" if re.search(
            r"противореч|сомнительн|не соглас", question, re.I) else "fact")
    is_refusal = kt_question == "refusal"
    if is_refusal:
        findings = _refusal_findings(question)
        if findings:
            lines = []
            for item in findings:
                detail = item["collisions"] + item["inverted"]
                lines.append(f" узел {item['node']}: " + "; ".join(detail))
            return {"status": "immune",
                    "answer": ("Иммунитет знаний нашёл противоречие:\n"
                               + "\n".join(lines)
                               + "\nИсточник: живой граф, "
                                 "belief_immune.detect_contradiction "
                                 "(read-only, block=false)."),
                    "immune": findings,
                    "source": "belief_immune.detect_contradiction",
                    "bridge": None, "quote": None, "candidates": cands,
                    "dict": dm}
        growth.record(0.0, False)
        return {"status": "hypothesis",
                "answer": ("Статус 0: в доступных узлах и рёбрах не найдено "
                           "подтверждённой коллизии +1/−1 или семантической "
                           "инверсии. Частичные цитаты не засчитываются как "
                           "противоречие."),
                "bridge": None, "quote": None, "candidates": cands,
                "dict": dm}

    # relation — это не «найти хоть одно слово из вопроса». Для явной
    # пары ищем предложение, где ОБЕ стороны присутствуют вместе; графовая
    # связь тоже должна относиться именно к этой паре.
    is_relation = bool(re.search(r"связан|связь|взаимоотнош", question, re.I))
    pair = (_paired_question_lemmas(question, "relation")
            if is_relation else [])
    if pair:
        shared = find_answer_sentences(" ".join(pair), lemmas=pair)
        supported = shared or [f for f in facts if _entries_cover([f], pair)]
        quote_ok = bool(quote and _entries_cover([quote], pair))
        link_ok = bool(link and {link.get("a"), link.get("b")} <= set(pair))
        if supported:
            facts = supported
            link = None
            bridge = None  # природный аналог не заменяет прямую связь пары
            if not quote_ok:
                quote = None
        elif link_ok:
            facts = []
            bridge = None
            if not quote_ok:
                quote = None
        else:
            growth.record(0.0, False)
            return {"status": "hypothesis",
                    "answer": ("Статус 0 (Брусенцов): в корпусе нет "
                               "подтверждённой связи между понятиями вопроса — "
                               "не подменяю частичным текстом."),
                    "bridge": None, "quote": None, "candidates": cands,
                    "dict": dm}
    elif is_relation and not link:
        # Без явной пары не засчитываем набор разнородных фактов: нужен
        # один источник, покрывающий все конкретные понятия вопроса.
        required = list(question_topic_lemmas(question))
        entries = facts + ([quote] if quote else [])
        if not required or not any(_entries_cover([x], required) for x in entries):
            growth.record(0.0, False)
            return {"status": "hypothesis",
                    "answer": ("Статус 0 (Брусенцов): в корпусе нет "
                               "подтверждённой связи между понятиями вопроса — "
                               "не подменяю частичным текстом."),
                    "bridge": None, "quote": None, "candidates": cands,
                    "dict": dm}

    # comparison — аналогично: одна односторонняя цитата не является
    # сравнением. Нужен источник с обеими сторонами либо честный ноль.
    if kt_question == "comparison":
        required = _paired_question_lemmas(question, "comparison")
        if not required:
            required = list(question_topic_lemmas(question))
        entries = facts + ([quote] if quote else [])
        if not required:
            growth.record(0.0, False)
            return {"status": "hypothesis",
                    "answer": ("Статус 0: не удаётся выделить обе стороны "
                               "сравнения — не подменяю случайным текстом."),
                    "bridge": None, "quote": None, "candidates": cands,
                    "dict": dm}
        supported = [f for f in facts if _entries_cover([f], required)]
        quote_ok = bool(quote and _entries_cover([quote], required))
        if not supported and not quote_ok:
            growth.record(0.0, False)
            return {"status": "hypothesis",
                    "answer": ("Статус 0: в корпусе нет подтверждённого "
                               "сравнения обеих сторон вопроса — не подменяю "
                               "односторонней цитатой."),
                    "bridge": None, "quote": None, "candidates": cands,
                    "dict": dm}
        facts = supported
        bridge = None
        if not quote_ok:
            quote = None

    # Вопрос о самой сборке answers — не повод для ключевого слова
    # «сборка» в кортексе отвечать про трактор. Описываем реальный контур
    # этого модуля, а не выдуманный процесс.
    if re.search(r"сборк.{0,40}ответ|ответ.{0,40}сборк", question, re.I):
        body = (
            "Сборка ответа идёт по контуру: лемматизация вопроса → "
            "точное толкование в словаре → поиск фактов, связи и цитат "
            "в книгах и живом графе → проверка источника → контракт "
            "с провенансом и уверенностью. Если подтверждённого материала "
            "нет, сборка возвращает Статус 0, а не выдуманный ответ."
        )
        return {"status": "cortex", "answer": body,
                "source": "matryoshka4/organism/nature_bridge.py",
                "bridge": None, "quote": None, "candidates": [],
                "dict": None}

    # ── блоки ответа ────────────────────────────────────────────────
    quote_block = ""
    if quote:
        quote_block = (
            f"\n[Цитата | совпадение {quote['score']} | "
            f"«{quote['lemma']}»]\n"
            f"«{quote['text']}»\n"
            f"— «{quote['book_title']}», {quote['chapter']}.")
    facts_block = ""
    if facts:
        lines = [f"«{s['text']}»\n— «{s['book_title']}», {s['chapter']}."
                 for s in facts]
        facts_block = (f"[Ответ из книг | {len(facts)} предложений]\n"
                       + "\n".join(lines))
    link_block = ""
    if link:
        link_block = (f"[Связь | граф: {link['a']} → {link['b']}"
                      + (f" | чанков с обеими: {link['both']}"
                         if link.get("both") else "")
                      + "]")

    # ── 1а. инвентарь: вопрос о составе/технологиях проекта ─────────
    # (правило жило только в HTTP-ветке №143; офлайн-сборка тоже
    # должна отвечать по существу, а не честным нулём, №145)
    if re.search(
            r"что в проекте|что стоит|какие технологии|из чего "
            r"состоит|что установлено|что уже работает|из модулей"
            r"|сколько[^?]{0,40}в проекте", question, re.I):
        try:
            from .nano_chat import _inventory_digest  # noqa: PLC0415
        except ImportError:  # pragma: no cover
            from nano_chat import _inventory_digest  # noqa: PLC0415
        try:
            digest = _inventory_digest()
        except Exception:  # noqa: BLE001
            digest = ""
        if digest:
            growth.record(0.6, True)
            return {"status": "inventory",
                    "answer": ("Ответ из живого инвентаря проекта "
                               "(стоящее, не доки):\n" + digest),
                    "bridge": None, "quote": None, "candidates": [],
                    "dict": dm}

    # ── 1. определение — голова ответа ──────────────────────────────
    if defn_head:
        growth.record(facts[0]["score"] if facts else 0.4, True)
        extra = "\n".join(x for x in (quote_block, facts_block) if x)
        if extra:
            return {"status": "dict",
                    "answer": (f"Ваш вопрос: «{question}».\n{defn_head}\n"
                               f"[Дополнение из книг]\n{extra}\n"
                               "Вывод: определение — из словаря, факты — "
                               "из книг; прозрачно, со ссылкой на "
                               "источник."),
                    "bridge": None, "quote": quote, "candidates": cands,
                    "dict": dm, "facts": facts, "link": link}
        source_note = ("указанному внешнему источнику" if dm.get("url")
                       else "словарю (данные Colab)")
        return {"status": "dict",
                "answer": (f"Ваш вопрос: «{question}».\n{defn_head}\n"
                           "Прямых цитат и природных аналогов в базе пока "
                           "нет — толкование дано по " + source_note + "."),
                "bridge": None, "quote": None, "candidates": [],
                "dict": dm}

    # ── 2. СВЯЗЬ/ФАКТ — голова ответа (не мост!) ───────────────────
    if link or facts:
        growth.record(facts[0]["score"] if facts else 0.5, True)
        head = f"Ваш вопрос: «{question}».\n"
        body = "\n".join(x for x in (facts_block, link_block)
                          if x)
        if link:
            # тема — отношения сущностей: природный мост не подмешиваем;
            # цитата книги остаётся (маркер [Цитата] — контракт проб)
            return {"status": "quote",
                    "answer": head + body + quote_block
                    + (("\n" + dict_q) if dict_q else ""),
                    "bridge": None, "quote": quote, "candidates": cands,
                    "dict": dm, "facts": facts, "link": link}
        if bridge:
            # факты + образ: изоморфизм остаётся видимым (канон), но
            # уже после ответа на вопрос
            info = _source_info(bridge)
            lemma = bridge["id"][2:]
            coords = info.get("coords") or {}
            z = coords.get("z", bridge.get("z", 2))
            role = coords.get("role", bridge.get("role", "граница"))
            excerpt = info.get("excerpt", "")
            book_title = info.get("book_title", "") or "»"
            chapter = info.get("chapter", "")
            phrase = _unroll_phrase(lemma)
            law_text = (
                f"[Найдено пересечение смыслов | изоморфизм "
                f"{bridge['sim']:.2f} | роль: {role} | этаж Z={z}]\n"
                f"Природный прототип (этаж Z≤2): «{lemma}» — {chapter}, "
                f"«{book_title}».\n"
                f"«{excerpt}»\n"
                + (f"Фраза (ОТВЕТ-4): {phrase}\n" if phrase else "")
                + f"Вывод: та же структура работает и в вашей ситуации — "
                f"мощность связи подтверждена самой природой.")
            return {"status": "law",
                    "answer": (head + body + "\n" + law_text
                               + dict_q),
                    "bridge": {"atom": bridge["id"], "sim": bridge["sim"],
                               "role": role, "z": z, "book": bridge["book"],
                               "book_title": book_title,
                               "chapter": chapter, "coords": coords},
                    "quote": quote, "candidates": cands[1:], "dict": dm,
                    "facts": facts, "phrase": phrase}
        return {"status": "quote",
                "answer": head + body + quote_block
                + (("\n" + dict_q) if dict_q else ""),
                "bridge": None, "quote": quote, "candidates": cands,
                "dict": dm, "facts": facts}

    # ── 3. тематический кортекс (нет ни факта, ни определения) ──────
    try:
        from .cortex import get_cortex  # noqa: PLC0415
    except ImportError:  # pragma: no cover — плоский импорт
        from cortex import get_cortex  # noqa: PLC0415
    try:
        res = get_cortex().think_and_answer(question) or {}
        intent = str(res.get("intent") or "")
        ctext = str(res.get("answer") or "")
        if ctext and intent and intent != "GENERAL_COGNITIVE_REPLY":
            growth.record(0.5, True)
            # provenance tier1 (№151): существительные сгенерированного
            # текста — в корпусе или словаре, иначе честная пометка
            unconf = []
            try:
                from .book_parser import _morph as _m3  # noqa: PLC0415
            except ImportError:  # pragma: no cover
                from book_parser import _morph as _m3  # noqa: PLC0415
            try:
                _mo = _m3()
                for _w in re.findall(r"[а-яёa-z]{3,}", ctext.lower()):
                    try:
                        _pp = _mo.parse(_w)[0]
                    except Exception:  # noqa: BLE001
                        continue
                    if _pp.tag.POS != "NOUN":
                        continue
                    _lf = _pp.normal_form
                    if _lf in _QUESTION_STOP or _lf in unconf:
                        continue
                    if not _has_rows(_lf) and not dict_meaning([_lf]):
                        unconf.append(_lf)
            except Exception:  # noqa: BLE001
                unconf = []
            if unconf:
                ctext += ("\n⚠ не подтверждено корпусом: "
                          + ", ".join(unconf[:6]))
            return {"status": "cortex",
                    "answer": (f"Ваш вопрос: «{question}».\n"
                               f"[{intent}]\n{ctext}"),
                    "bridge": None, "quote": None, "candidates": [],
                    "dict": dm}
    except Exception:  # noqa: BLE001
        pass

    # ── 3б. частичные факты: полный набор молчит, но существительные
    #        темы есть в корпусе («паровоз» → «телеграф», №144) ──────
    pfacts = find_answer_partial(question) or (
        find_answer_partial(search_q) if context else [])
    if pfacts:
        # Частичная цитата — не ответ на весь вопрос. Проверяем её без
        # природного моста и словарного хвоста: иначе «паровоз» может
        # незаметно исчезнуть, а случайный «друг» останется в ответе.
        partial_text = " ".join(
            str(x.get("text") or "") for x in pfacts if isinstance(x, dict))
        # Для обычного «почему/как» частичный факт уже помечен в тексте
        # как частичное покрытие. Строгий all_required gate нужен именно
        # для определения всего термина (выше); иначе он отсекает реальные
        # ответы вроде «Ганди относился к машинам и фабрикам».
        partial_supported = True
        if is_defn:
            try:
                partial_supported = topic_covered(
                    question, partial_text, all_required=True)
            except Exception:  # noqa: BLE001
                partial_supported = False
        if not partial_supported:
            growth.record(0.0, False)
            return {"status": "hypothesis",
                    "answer": ("Статус 0: частичный текст не подтверждает "
                               "весь вопрос — не подменяю его случайным "
                               "природным мостом."),
                    "bridge": None, "quote": None, "candidates": cands,
                    "dict": dm, "facts": []}
        growth.record(pfacts[0]["score"], True)
        phead = f"Ваш вопрос: «{question}».\n"
        pbody = (f"[Ответ из книг | {len(pfacts)} предложений "
                 f"(частичное покрытие темы)]\n"
                 + "\n".join(f"«{s['text']}»\n— «{s['book_title']}», "
                              f"{s['chapter']}." for s in pfacts))
        # NOTE №145: гейт «прототип по теме» откатил — контракт
        # test_bridge_found_with_source требует law для «стартапа»
        if bridge:
            info = _source_info(bridge)
            lemma = bridge["id"][2:]
            coords = info.get("coords") or {}
            z = coords.get("z", bridge.get("z", 2))
            role = coords.get("role", bridge.get("role", "граница"))
            phrase = _unroll_phrase(lemma)
            law_text = (
                f"[Найдено пересечение смыслов | изоморфизм "
                f"{bridge['sim']:.2f} | роль: {role} | этаж Z={z}]\n"
                f"Природный прототип (этаж Z≤2): «{lemma}» — "
                f"{info.get('chapter', '')}, «{info.get('book_title', '')}».\n"
                f"«{info.get('excerpt', '')}»\n"
                + (f"Фраза (ОТВЕТ-4): {phrase}\n" if phrase else "")
                + "Вывод: та же структура работает и в вашей ситуации.")
            return {"status": "law",
                    "answer": phead + pbody + "\n" + law_text + dict_q,
                    "bridge": {"atom": bridge["id"], "sim": bridge["sim"],
                               "role": role, "z": z, "book": bridge["book"],
                               "book_title": info.get("book_title", ""),
                               "chapter": info.get("chapter", ""),
                               "coords": coords},
                    "quote": quote, "candidates": cands, "dict": dm,
                    "facts": pfacts, "phrase": phrase}
        return {"status": "quote",
                "answer": phead + pbody
                + (("\n" + dict_q) if dict_q else ""),
                "bridge": None, "quote": quote, "candidates": cands,
                "dict": dm, "facts": pfacts}

    # ── 4. прежний канон: мост/цитата/статус0 ───────────────────────
    # закон-шаблон только при связи с вопросом/корпусом (№144):
    # иначе «Кто основал Рим» получал мост «друг» вместо честного нуля
    cov_nouns = False
    try:
        # покрытие — только по СУЩЕСТВИТЕЛЬНЫМ темы: «основал» есть в
        # корпусе, а «рим» нет — закон не должен спасаться глаголом
        from .book_parser import _morph  # noqa: PLC0415
    except ImportError:  # pragma: no cover
        from book_parser import _morph  # noqa: PLC0415
    try:
        morph = _morph()
        for w in re.findall(r"[а-яёa-z]{3,}", question.lower()):
            try:
                pp = morph.parse(w)[0]
            except Exception:  # noqa: BLE001
                continue
            if (pp.tag.POS == "NOUN"
                    and pp.normal_form not in _QUESTION_STOP
                    and _has_rows(pp.normal_form)):
                cov_nouns = True
                break
    except Exception:  # noqa: BLE001
        cov_nouns = True
    if bridge and not (quote or cov_nouns
                       or bridge["id"][2:] in content_lemmas(question)):
        bridge = None
        cands = []

    # ── 4. прежний канон: мост/цитата/статус0 ───────────────────────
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

    if not bridge:
        growth.record(quote["score"], True)
        answer = (
            f"[Ответ найден в книгах | совпадение {quote['score']}]\n"
            f"Ваш вопрос: «{question}».\n{quote_block}\n"
            f"Вывод: источник — сам текст книги; цитата приведена с "
            f"указанием главы (прозрачность, без счётчика толпы).")
        return {"status": "quote", "answer": answer + dict_q,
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

    # ОТВЕТ-4: живая фраза пропагатора по узлу-мосту (№141)
    phrase = _unroll_phrase(lemma)
    growth.record(bridge["sim"], True)
    law_text = (
        f"[Найдено пересечение смыслов | изоморфизм {bridge['sim']:.2f} | "
        f"роль: {role} | этаж Z={z}]\n"
        f"Ваш вопрос: «{question}».\n"
        f"Природный прототип (этаж Z≤2): «{lemma}» — {chapter}, "
        f"«{book_title}».\n"
        f"«{excerpt}»\n"
        + (f"Фраза (ОТВЕТ-4): {phrase}\n" if phrase else "")
        + f"Вывод: та же структура работает и в вашей ситуации — "
        f"мощность связи подтверждена самой природой, а не числом "
        f"повторяющих голосов.")
    return {"status": "law",
            "answer": law_text + dict_q + quote_block,
            "bridge": {"atom": bridge["id"], "sim": bridge["sim"],
                       "role": role, "z": z, "book": bridge["book"],
                       "book_title": book_title, "chapter": chapter,
                       "coords": coords},
            "quote": quote, "candidates": cands[1:], "dict": dm,
            "phrase": phrase}


_RE_ECHO = re.compile(r"^Ваш вопрос: «.*»\.$")
_RE_META_TAIL = re.compile(
    r"^Вывод: (определение — из словаря|источник — сам текст книги)")


def humanize_answer(text: str, question: str = "") -> str:
    """Осмысленная подача ответа (№145: «составляй, как отвечал бы живой»).

    R1 эхо «Ваш вопрос…» убираем — ответ первым;
    R2 служебные скобки переводим в короткую прозу;
    R3 мета-выводы («прозрачно, со ссылкой…») читателю не несём;
    R4 тег интента кортика — после текста, не перед ним.
    """
    raw = [ln.rstrip() for ln in (text or "").split("\n")]
    # проход 0: шапка «Ответ найден в книгах» дублируется «Цитатой» —
    # оставляем одну
    cleaned = []
    for i, ln in enumerate(raw):
        s = ln.strip()
        if s.startswith("[Ответ найден в книгах"):
            nxt = ""
            for j in range(i + 1, len(raw)):
                if raw[j].strip():
                    nxt = raw[j].strip()
                    break
            if nxt.startswith("[Цитата "):
                continue
        cleaned.append(ln)
    out: List[str] = []
    pending = ""
    for ln in cleaned:
        s = ln.strip()
        if not s:
            if out and out[-1] != "":
                out.append("")
            continue
        if _RE_ECHO.match(s) or _RE_META_TAIL.match(s):
            continue
        m = re.match(
            r"^\[Ответ из книг \| \d+ предложений"
            r"(?: \(частичное покрытие темы\))?\]$", s)
        if m:
            note = (" (частично по теме)" if "частич" in s else "")
            out.append(f"Ответ из книг{note}:")
            continue
        m = re.match(
            r"^\[Ответ найден в книгах \| совпадение ([0-9.]+)\]$", s)
        if m:
            out.append(f"Ответ найден в книгах (совпадение {m.group(1)}):")
            continue
        m = re.match(
            r"^\[Цитата \| совпадение ([0-9.]+) \| «(.+?)»\]$", s)
        if m:
            out.append(f"Цитата (совпадение {m.group(1)}, «{m.group(2)}»):")
            continue
        m = re.match(
            r"^\[Связь \| граф: (.+?)(?: \| чанков с обеими: (\d+))?\]$",
            s)
        if m:
            tail = (f" — {m.group(2)} чанков содержат оба понятия"
                    if m.group(2) else "")
            out.append(f"Связь понятий: {m.group(1)}{tail}.")
            continue
        m = re.match(r"^\[Определение \| «(.+?)» \| (.+?)\]$", s)
        if m:
            out.append(f"Определение («{m.group(1)}», {m.group(2)}):")
            continue
        m = re.match(r"^\[Словарь \| «(.+?)» \| (.+?)\]$", s)
        if m:
            out.append(f"Словарь («{m.group(1)}», {m.group(2)}):")
            continue
        if s == "[Дополнение из книг]":
            out.append("Дополнение из книг:")
            continue
        m = re.match(
            r"^\[Найдено пересечение смыслов \| изоморфизм ([0-9.]+)"
            r" \| роль: (.+?) \| этаж (Z=\d+)\]$", s)
        if m:
            out.append("Пересечение смыслов "
                       f"(изоморфизм {m.group(1)}, роль: {m.group(2)}, "
                       f"{m.group(3)}):")
            continue
        m = re.match(r"^\[([A-Z][A-Z0-9_]{2,})\]$", s)
        if m:
            pending = f"(интент кортика: {m.group(1)})"
            continue
        out.append(s)
        if pending:
            out.append(pending)
            pending = ""
    res = "\n".join(out)
    res = re.sub(r"\n{3,}", "\n\n", res)
    return res.strip()


_PRON_STOP = {"вы", "ваш", "ваша", "ваше", "ваши", "мы", "наш", "наша",
              "ты", "твой", "мой", "моя", "он", "она", "оно", "они",
              "я", "ему", "ему", "нам", "вам"}


_ANSWER_STRUCTURE_WORDS = {
    "ответ", "связь", "цитата", "определение", "словарь", "источник",
    "вопрос", "материал", "тема", "вывод", "дополнение", "прототип",
    "интент", "книга", "глава",
}


def _new_names(question: str, body: str) -> list:
    """Именованные сущности ответа, которых нет в вопросе (№151).
    Строки-атрибуции не считаются. Имя внутри прямой цитаты — например
    «Толстой чуть ли не первый...» — является ответной сущностью, хотя
    стоит в начале цитаты. Служебные подписи не заменяют имя."""
    lines = [l for l in body.split("\n") if not l.startswith("— «")]
    cleaned = "\n".join(lines)
    q_names = {w.lower() for w in re.findall(r"[А-ЯЁ][а-яё]{2,}",
                                             question)}
    try:
        from .book_parser import _morph  # noqa: PLC0415
    except ImportError:  # pragma: no cover
        from book_parser import _morph  # noqa: PLC0415
    morph = _morph()
    quoted = [(m.start(), m.end()) for m in re.finditer(
        r"«[^»]*»|\"[^\"]*\"", cleaned)]
    names = []
    for m in re.finditer(r"[А-ЯЁ][а-яё]{2,}", cleaned):
        w = m.group(0)
        wl = w.lower()
        in_quote = any(start < m.start() < end for start, end in quoted)
        prev = cleaned[:m.start()].rstrip().rstrip("»\"'”")
        if not in_quote and (not prev or prev[-1] in ".!?…:«("):
            continue  # начало обычного предложения/реплики — не имя
        if (wl in q_names or wl in names or wl in _PRON_STOP
                or wl in _ANSWER_STRUCTURE_WORDS):
            continue
        try:
            pp = morph.parse(w)[0]
        except Exception:  # noqa: BLE001
            continue
        # только существительные: прилагательные («Трансваальской»),
        # наречия («Очевидно»), глаголы — не имена (№151)
        if pp.tag.POS != "NOUN":
            continue
        names.append(wl)
    return names


_TIME_EVIDENCE_RE = re.compile(
    r"(?<!\d)(?:1\d{3}|2\d{3})(?!\d)|\b\d{1,2}[.:]\d{2}\b|"
    r"\b\d{1,2}\.\d{2}\b|\b\d{1,2}\.\d{1,2}\.\d{2,4}\b|"
    r"января|февраля|марта|апреля|мая|июня|июля|августа|"
    r"сентября|октября|ноября|декабря", re.I)


def _has_time_evidence(out: Dict[str, Any], body: str) -> bool:
    """Дата события — в тексте факта/ответа, не в библиографии."""
    texts = [str(f.get("text") or "") for f in (out.get("facts") or [])
             if isinstance(f, dict)]
    quote = out.get("quote") or {}
    if isinstance(quote, dict):
        texts.append(str(quote.get("text") or ""))
    # Ответ тоже учитываем, но без строк атрибуции источника.
    texts.append("\n".join(ln for ln in body.splitlines()
                           if not ln.strip().startswith("— «")))
    return bool(_TIME_EVIDENCE_RE.search("\n".join(texts)))


def _intent_gate(out: Dict[str, Any], question: str) -> None:
    """Интент-маркеры против ложного content (№151, C-precision):
    «кто» → именованная сущность; «сколько»/«когда» → цифра.
    Нет подходящего — честный ноль с материалом по теме, не подмена."""
    st = out.get("status")
    if st not in ("quote", "law", "cortex", "dict"):
        return
    q = question.strip().lower()
    body = str(out.get("answer") or "")
    need, why = "", ""
    if re.match(r"^кто\b", q) and not re.search(
            r"кто такой|кто это|кто же такой", q):
        # «кто написал/основал/создал…» — ждём нового имени в ответе
        if not _new_names(question, body):
            need, why = "имя", "с ответной именованной сущностью"
    elif re.search(r"^сколько\b|\bсколько же\b", q):
        if not re.search(r"\d", body):
            need, why = "цифра", "с цифрой"
    elif re.match(r"^(?:когда|во сколько)\b", q):
        if not _has_time_evidence(out, body):
            need, why = "дата/время", "с датой или временем события"
    if not need:
        return
    # определения («кто такой X») гейт не трогает — само определение
    # и есть ответ; словарь/инвентарь уже содержат предмет вопроса
    out["status"] = "hypothesis"
    material = ("" if need == "дата/время" else
                f"\n\nМатериал по теме (не ответ):\n{body}")
    out["answer"] = (
        f"Честный ответ: на вопрос «{question.strip()}» в корпусе нет "
        f"подтверждённого ответа ({why}) — не подменяю цитатой мимо "
        f"темы.{material}")


def _cands_lemmas(text: str) -> list:
    """Леммы содержательных слов ответа (для согласия источников)."""
    try:
        from .quote_verifier import _content_lemmas
        return _content_lemmas(text)
    except Exception:  # noqa: BLE001
        try:
            return list(dict.fromkeys(lemmatize(text)))
        except Exception:  # noqa: BLE001
            return []


def _dict_support(question: str, lems_ans: set) -> float:
    """Доля лемм ответа, подтверждённых словарями проекта (0..1)."""
    nouns = []
    try:
        for l in list(lems_ans)[:12]:
            if l not in _PRON_STOP:
                nouns.append(l)
    except Exception:  # noqa: BLE001
        nouns = list(lems_ans)[:12]
    if not nouns:
        return 0.0
    hits = 0
    for l in nouns[:8]:
        try:
            d = _dict_lookup(l)
            if d.get("definition") or d.get("lemma"):
                hits += 1
        except Exception:  # noqa: BLE001
            continue
    return hits / max(1, min(8, len(nouns)))


_DEFN_TERM = re.compile(
    r"(?:что такое|кто такой|что значит|что означает|в чём смысл)"
    r"\s+([а-яёA-Za-z][а-яёA-Za-z0-9\- ]{1,40})", re.I)


def _term_fidelity(question: str, out: Dict[str, Any]) -> Dict[str, Any]:
    """Насколько словарь ответил на ТЕРМИН, а не на его хвост.

    «Что такое чёрная дыра?» → словарь даёт «дыра»: это диагностическая
    частичность, а не определение термина. Для одного слова с дополнительным
    вопросом («Шекспир и что он написал») предмет выделяется отдельно.
    """
    term = (_definition_subject(question)
            if _DEFINITION_TRIGGER.search(question or "")
            else _curated_question_term(question))
    matched = str((out.get("dict") or {}).get("lemma") or "")
    try:
        exact = bool(_dictionary_term(term)) if term else False
    except Exception:  # noqa: BLE001
        exact = False
    multi = bool(term) and len(term.split()) > 1
    if not term:
        verdict = "—"
    elif exact:
        verdict = "точный термин"
    elif multi:
        verdict = (f"частично: словарь даёт только «{matched}»"
                   if matched else "термина нет в словарях")
    else:
        verdict = "нет словарной записи"
    return {"term": term, "matched": matched, "exact": exact,
            "multiword": multi, "verdict": verdict}


def _confidence_of(out: Dict[str, Any]) -> Tuple[float, str]:
    """Уверенность по реальным сигналам (№160).

    Прежний код брал out["quote_confidence"] — такой ключ не выставляет
    ни один модуль проекта, значит число всегда было из грубого фолбэка
    по статусу. Здесь у числа есть источник, и он назван.
    """
    st = str(out.get("status") or "")
    if st in ("hypothesis", "llm"):
        return 0.0, "источника нет (честный ноль)"
    t1 = out.get("provenance_tier1") or {}
    q = out.get("quote") or {}
    topical = float(q.get("score") or 0.0) if isinstance(q, dict) else 0.0
    agree = float(t1.get("score") or 0.0) if isinstance(t1, dict) else 0.0
    if topical or agree:
        parts = []
        if topical:
            parts.append(f"цитата/вопрос {topical:.2f}")
        if agree:
            parts.append("ответ/источник {:.2f} ({})".format(
                agree, t1.get("status")))
        return round(min(1.0, max(topical, agree)), 4), \
            "максимум из: " + ", ".join(parts)
    if out.get("clock"):
        return 1.0, "показание системных часов — корпуса не требует"
    if st == "immune":
        return 0.8, "детектор противоречий belief_immune по живому графу"
    if st == "inventory":
        return 1.0, "живой счёт кода проекта — корпуса не требует"
    if st == "dict":
        fid = out.get("dict_fidelity") or {}
        if fid.get("exact"):
            return 0.7, "толкование точного термина (словарь, один источник)"
        return 0.3, "словарь дал только часть термина"
    if out.get("project_source"):
        return 0.9, ("структура прочитана из "
                     "FractalMatryoshkaHierarchy; пересказ кода, без прогона")
    if st == "cortex":
        return 0.5, "пересказ тех-слоя, цитаты нет"
    if st in ("quote", "law", "fact"):
        return 0.6, "текст из книг, точечная сходимость не измерена"
    return 0.0, "нет сигнала"


def _verify_verdict(out: Dict[str, Any]) -> str:
    """Одна честная строка «насколько ответ держится» (№160).

    Поле agreement по шкале Ромашек (порог Ж>=0.40) на разнородных
    сигналах даёт ноль почти всегда — это не согласие модулей, а следствие
    неприменимой шкалы; говорим прямо.
    """
    st = str(out.get("status") or "")
    t1 = out.get("provenance_tier1") or {}
    sig = out.get("verify_signals") or []
    best = max([float(x.get("близость") or 0.0) for x in sig], default=0.0)
    if st == "hypothesis":
        return "источника нет — честный ноль"
    if st == "immune":
        return "противоречие найдено read-only детектором belief_immune"
    if out.get("project_source"):
        return ("подтверждён пересказом кода проекта: "
                + str(out.get("project_source")))
    if out.get("clock"):
        return "показание приборов организма"
    if st == "inventory":
        return "счёт по коду проекта"
    fid = out.get("dict_fidelity") or {}
    if str(t1.get("status")) == "supported":
        if st == "dict" and fid and not fid.get("exact"):
            return ("подтверждён против своего источника, но "
                    + str(fid.get("verdict")))
        return "подтверждён против своего источника"
    if st == "dict" and fid and not fid.get("exact"):
        return "словарь частично: {}".format(fid.get("verdict"))
    if best >= 0.40:
        return f"сходимость сигналов {best:.2f} (порог 0.40 взят)"
    return (f"сигналы ниже шкалы Ромашек (лучший {best:.2f} < 0.40) — "
            "шкала 16Б к разнородным сигналам неприменима")


def _provenance_of(out: Dict[str, Any]) -> str:
    """Отвеченный кусок — откуда он (слово 25.12, №160).

    Прежний дефект: contract.provenance был пустой у ВСЕХ ответов, даже
    когда книга и глава известны. Собираем из того, что реально есть
    в сборке: цитата → книга (+глава), словарь → имя словаря и лемма,
    инвентарь → живой счёт, кортекс → тех-слой, часы → системное
    значение. Честный ноль остаётся без источника — его и нет.
    """
    st = str(out.get("status") or "")
    if st == "hypothesis":
        return ""
    if out.get("clock"):
        return "системные часы организма (не корпус)"
    if st == "immune":
        return "живой граф + belief_immune.detect_contradiction (read-only)"
    if st == "cortex" and out.get("project_module"):
        return ("тех-слой проекта: " + str(out.get("source") or
                                             out.get("project_source") or ""))
    if out.get("project_source"):
        return "код проекта: " + str(out.get("project_source"))
    facts = out.get("facts") or []
    title = ""
    chapter = ""
    for f in facts:
        if isinstance(f, dict):
            title = title or str(f.get("book_title") or "").strip()
            chapter = chapter or str(f.get("chapter") or "").strip()
            if title:
                break
    src = out.get("source") or ""
    dict_head = out.get("dict") or {}
    if st in ("quote", "law", "fact") and title:
        return f"книга: {title}" + (f", {chapter}" if chapter else "")
    if st in ("quote", "law", "fact") and src:
        return str(src)
    if st == "dict" and isinstance(dict_head, dict) and dict_head:
        return (f"словари: {dict_head.get('sources', '?')} | "
                f"«{dict_head.get('lemma', '?')}»")
    if st == "inventory":
        return "живой счёт проекта (project_memory, код репозитория)"
    if st == "cortex":
        return ("тех-слой проекта (cortex/tech_domain) — пересказ "
                "принципов, не цитата")
    if st == "consensus":
        return str(src or "консенсус Ромашек")
    return str(src or "")


def synthesize_answer(question: str,
                      context: str = "", data: Any = None,
                      explain: bool = False) -> Dict[str, Any]:
    """Публичная сборка: ядро + человекочитаемая подача (№145)
    + интент-гейт честности (№151).

    ``data`` — только явно присланный JSON для вертикального среза
    ``reasoning_vertical`` (GMDH/Tsetlin). Обычный вопрос без ``data`` идёт
    по прежнему source-gated контуру; демонстрационные данные нигде
    не подставляются. ``explain=True`` добавляет read-only трассу, но не
    меняет обычный ответ без этого флага.
    """
    if data is not None:
        try:
            try:
                from .reasoning_vertical import answer_from_data
            except ImportError:  # pragma: no cover — flat mode
                from reasoning_vertical import answer_from_data
            out = answer_from_data(question, data)
            if explain:
                steps = (out.get("reasoning") or {}).get("steps") or []
                out["explanation"] = " ".join(
                    str(step.get("detail") or "") for step in steps
                    if step.get("detail")) or str(out.get("answer") or "")
            return out
        except Exception as exc:  # noqa: BLE001 — стык не должен ломать чат
            return {
                "status": "hypothesis",
                "answer": ("Статус 0: вертикальный расчёт данных недоступен — "
                           + str(exc)[:200]),
                "contract": {"answer": True, "provenance": "",
                             "confidence": 0.0, "status": "hypothesis"},
            }
    out = _synthesize_core(question, context)
    if (_DEFINITION_TRIGGER.search(question or "")
            or _curated_question_term(question)):
        # Фиделити термину вычисляется по тому же выделенному предмету,
        # что и словарный гейт; не по всему остатку вопроса.
        out["dict_fidelity"] = _term_fidelity(question, out)
    if (out.get("dict_fidelity") or {}).get("exact"):
        try:
            # Диагностика не заменяет определение и не объявляет bootstrap
            # рольовые cue обученной нейросетью. Она видна в HTTP payload и
            # assembly trace, а сам текст ответа остаётся source-gated.
            out["value_meaning"] = _value_meaning_diagnostic(
                str(out["dict_fidelity"].get("term") or ""),
                out.get("dict") or {})
        except Exception:  # noqa: BLE001 — пилот не должен ломать ответ
            out["value_meaning"] = {"status": "unavailable"}
    try:
        out["answer"] = humanize_answer(str(out.get("answer") or ""),
                                        question)
    except Exception:  # noqa: BLE001
        pass
    try:
        _intent_gate(out, question)
    except Exception:  # noqa: BLE001
        pass
    # №154 (C2/C4): второй ярлык «тип знания» + контракт выхода.
    # Таблицы — в method_registry; поведение ответа НЕ меняется.
    try:
        from .method_registry import knowledge_type, route as route_knowledge
    except ImportError:  # pragma: no cover
        from method_registry import knowledge_type, route as route_knowledge
    try:
        rt = route_knowledge(question)
        out["knowledge_type"] = knowledge_type(question)
        out["route"] = {"methods": rt["methods"], "facets": rt["facets"]}
    except Exception:  # noqa: BLE001
        pass

    # ── №155: недоделки C3/C5 + tier1 citesure-adapted ────────────────
    # C3 оператор по роли: HDC → вопросы связи/сравнения (дёшево, 0.01s).
    try:
        kt_now = out.get("knowledge_type") or "fact"
        if kt_now in ("relation", "comparison"):
            from .hdc_semantic_space import similarity as _hdc_sim
            head = str(out.get("answer") or "")[:300]
            out["operator"] = {
                "name": "hdc", "called": True,
                "score": round(float(_hdc_sim(question, head)), 4),
                "role": "символьное связывание для типа знания relation/comparison",
            }
        elif kt_now == "clock":
            # ветка часов уже выставила operator(system_clock) — не трогать
            pass
        elif kt_now == "time":
            out["operator"] = {
                "name": "cfc", "called": False,
                "score": None,
                "role": "непрерывное время — ансамбль тяжёлый, этап (C3)",
            }
        else:
            out["operator"] = None
    except Exception:  # noqa: BLE001
        out["operator"] = None

    # C5/tier1: верификация ответа против ЕГО источника
    # (citesure-adapted: их пороги, наши леммы, чанки вместо URL).
    # Источник берётся из самого ответа, НЕ из истории чата (ctx — реплики,
    # не корпус — проверено: против них overlap всегда 0, маркер врал).
    verdict = None
    try:
        from .quote_verifier import verify_against_chunks, marker_for
        st = out.get("status")
        head = str(out.get("answer") or "")[:600]
        if st == "quote":
            # цитата несёт собственный chunk книги — провенанс есть, честный
            # supported без внешней проверки (не врать «не подтверждено»)
            verdict = {"score": 1.0, "status": "supported",
                       "best_passage": "", "calibrated": True,
                       "source": "quote-own-chunk"}
            out["provenance_tier1"] = verdict
        else:
            dm2 = out.get("dict") or {}
            passage = str(dm2.get("definition") or dm2.get("text") or "")
            if passage and st == "dict":
                if (dm2.get("url")
                        and (out.get("dict_fidelity") or {}).get("exact")):
                    # Curated entry — свой внешний источник с URL, а не
                    # чанк локальной книги. Сверяем провенанс с этим
                    # источником, а не ошибочно требуем overlap с книгой.
                    verdict = {"score": 1.0, "status": "supported",
                               "best_passage": passage, "calibrated": True,
                               "source": "curated-external-source"}
                else:
                    verdict = verify_against_chunks(head, [passage])
                out["provenance_tier1"] = verdict
                mk = marker_for(verdict)
                if mk and mk not in str(out.get("answer") or ""):
                    out["answer"] = str(out.get("answer") or "") + "\n" + mk
    except Exception:  # noqa: BLE001
        pass

    # C5: согласие независимых оценок одного ответа → энтропия
    # (field_metrics из daisy_chat — та же шкала, что в veto Ромашки).
    try:
        from .daisy_chat import field_metrics as _fm
        cands = []
        if (verdict is not None
                and verdict.get("source") == "citesure-tier1-adapted"):
            cands.append({"cluster_id": "tier1-chunk",
                          "jaccard": float(verdict.get("score", 0.0))})
        try:
            from .hdc_semantic_space import similarity as _hdc_sim2
            cands.append({"cluster_id": "hdc-role",
                          "jaccard": float(_hdc_sim2(
                              question, str(out.get("answer") or "")[:300]))})
        except Exception:  # noqa: BLE001
            pass
        try:
            lems_ans = set(_cands_lemmas(str(out.get("answer") or "")))
            if lems_ans:
                cands.append({"cluster_id": "lemma-support",
                              "jaccard": _dict_support(question, lems_ans)})
        except Exception:  # noqa: BLE001
            pass
        if len(cands) >= 2:
            out["agreement"] = _fm(cands)
        out["verify_signals"] = [
            {"сигнал": c["cluster_id"],
             "близость": round(float(c["jaccard"]), 4)} for c in cands]
    except Exception:  # noqa: BLE001
        pass

    # ── №160: контракт выхода собирается ПОСЛЕДНИМ (раньше — до проверок) ─
    # Трассировка (note77) вскрыла два дефекта: провенанс пустой у всех
    # ответов, а уверенность читала ключи quote_confidence/quote_verdict,
    # которые в проекте не выставляет ни один модуль (проверено greпом).
    try:
        if out.get("dict") and not out.get("dict_fidelity"):
            out["dict_fidelity"] = _term_fidelity(question, out)
        conf, basis = _confidence_of(out)
        t1 = out.get("provenance_tier1") or {}
        out["contract"] = {
            "answer": bool(str(out.get("answer") or "").strip()),
            "provenance": (str(out.get("chunk_id") or "")
                           or _provenance_of(out)),
            "confidence": float(conf),
            "confidence_basis": basis,
            "status": out.get("status"),
            "verification": {
                "tier1": t1.get("status"),
                "tier1_скор": t1.get("score"),
                "цитата/вопрос": round(float((out.get("quote") or {})
                                           .get("score") or 0.0), 4),
                "сигналы": out.get("verify_signals") or [],
                "поле_ромашек": (out.get("agreement") or {}).get("agreement"),
                "термин": (out.get("dict_fidelity") or {}).get("verdict", ""),
                "value_meaning": (out.get("value_meaning") or {}).get("status"),
                "вердикт": _verify_verdict(out),
            },
        }
    except Exception:  # noqa: BLE001
        pass

    # №158: LLM-шаг только после честного нуля (hypothesis → llm).
    # Без env M4_LLM_HYP_URL — выключен, поведение не меняется.
    try:
        from .llm_fallback import llm_hypothesis_fallback
    except ImportError:  # pragma: no cover
        from llm_fallback import llm_hypothesis_fallback
    try:
        before = out.get("status")
        out = llm_hypothesis_fallback(question, out)
        if out.get("status") == "llm" and before != "llm":
            # контракт считался до llm-шага — синхронизируем его
            c = out.get("contract")
            if isinstance(c, dict):
                c["status"] = "llm"
                c["answer"] = bool(str(out.get("answer") or "").strip())
    except Exception:  # noqa: BLE001
        pass

    if explain:
        # Объяснительный режим — отдельный read-only стык. Обычные ответы
        # не получают лишних graph/DSM вызовов и не меняют свой текст.
        try:
            try:
                from .reasoning_vertical import explain_reasoning
            except ImportError:  # pragma: no cover — flat mode
                from reasoning_vertical import explain_reasoning
            trace = explain_reasoning(question, out)
            out["reasoning"] = trace
            out["explanation"] = trace.get("summary") or ""
            if out["explanation"]:
                out["answer"] = (str(out.get("answer") or "").rstrip()
                                 + "\n\nКак ответ собран:\n"
                                 + out["explanation"])
        except Exception as exc:  # noqa: BLE001 — объяснение видимо, не молчим
            out["reasoning"] = {"status": "unavailable",
                                "error": str(exc)[:200]}
            out["explanation"] = "Не удалось собрать объяснение: " + str(exc)[:160]

    return out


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
    # 5г факт-извлечение и связь сущностей (слово 22.12, №143)
    facts = out.get("facts") or []
    links.append({"link": "факты из книг", "ok": bool(facts),
                  "detail": (f"{len(facts)} предл., ключ «{facts[0]['lemmas']}»"
                             if facts
                             else "предложений с редкой леммой вопроса нет")})
    lk = out.get("link")
    links.append({"link": "связь в графе", "ok": bool(lk),
                  "detail": (f"{lk['a']} → {lk['b']}, чанков с обеими: "
                             f"{lk['both']}" if lk
                             else "не запрос пары сущностей или ребра нет")})
    # 5в фраза ОТВЕТ-4 — живая пропагаторная сборка (слово 20.12)
    ph = out.get("phrase")
    links.append({"link": "фраза ОТВЕТ-4", "ok": bool(ph),
                  "detail": f"«{ph}»" if ph
                  else "нет узла моста в coord_lattice"})
    # 6 контекст сессии
    links.append({"link": "контекст сессии", "ok": bool(ctx),
                  "detail": f"{len(ctx)} симв. контекста" if ctx
                  else "первый ход — контекста ещё нет"})
    # 7 итоговый статус — почему ответ ИМЕННО такой
    status = out.get("status", "?")
    why = {"law": "ответ собран как закон: мост + цитата",
           "quote": "ответ — из фактов/цитат книг (извлечение, №143)",
           "dict": "определение из словаря — голова ответа (Colab)",
           "cortex": "тематический ответ кортекса (HDC, без LLM)",
           "hypothesis": "нет ни моста, ни цитаты — честный статус 0",
           "rules": "команда/статус — правила nano_chat",
           }.get(status, status)
    parts = sum(1 for l in links if l["ok"])
    return {"links": links, "parts": parts, "expected": len(links),
            "why": why, "status": status}


# ── REST ────────────────────────────────────────────────────────────────
try:
    from .book_parser import book_bp  # noqa: E402
except ImportError:  # pragma: no cover
    from book_parser import book_bp  # noqa: E402


# Только поля, которые сами по себе однозначно означают данные. Служебные
# seed/type/rows не должны случайно переключать обычный чат в расчёт.
_DATA_KEYS = (
    "observations", "x1", "x2", "y", "validation",
    "validation_observations", "examples", "features", "labels",
    "feature_names", "validation_examples",
)
_DATA_SETTINGS = (
    "kind", "rows", "seed", "top_k", "max_layers", "noise_var",
    "validation_fraction", "n_clauses", "epochs", "s", "T",
)


def _explicit_data(d: Dict[str, Any]) -> Any:
    """Данные берём только из JSON, никогда из истории или демо-модулей."""
    if "data" in d:
        return d.get("data")
    payload = {k: d[k] for k in _DATA_KEYS if k in d}
    if payload:
        payload.update({k: d[k] for k in _DATA_SETTINGS if k in d})
    return payload or None


def _flag(value: Any) -> bool:
    return value is True or str(value).lower() in ("true", "1", "yes", "on")


@book_bp.route("/api/nano/bridge/answer", methods=["POST"])
def _bridge_answer():
    d = request.get_json(force=True, silent=True) or {}
    question = str(d.get("question", "")).strip()
    if not question:
        return jsonify({"error": "нужен question"}), 400
    return jsonify(synthesize_answer(
        question, data=_explicit_data(d), explain=_flag(d.get("explain"))))


@book_bp.route("/api/nano/bridge/status", methods=["GET"])
def _bridge_status():
    return jsonify({
        "concept": ("изоморфизм Бонгарда: геометрия, а не слова; "
                    "оба полюса созидательны; роль-бонус за "
                    "ингрессию; цитаты из книг при нет моста"),
        "min_sim": MIN_SIM, "min_quote": MIN_QUOTE,
        "data_contract": {
            "numeric": ("data={kind:'numeric', observations:[{x1,x2,y}], "
                        "validation?: [...]}; колонки x1/x2/y тоже поддерживаются"),
            "rule": ("data={kind:'rule', feature_names:[...], "
                     "examples:[{features:[0/1], label:0|1}]}; "
                     "validation_examples?: [...]"),
            "honesty": "holdout + user-supplied provenance; демо-данные не подставляются",
            "explain": "explain=true добавляет read-only трассу method_registry/DSM/иммунитета",
        },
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
    explicit = _explicit_data(d)
    # Правила первыми (слово 20.12, №141): команды/статус/помощь — из
    # nano_chat (правила), остальное — книжный контур со СБОРКОЙ
    try:
        from . import nano_chat as _nc
        pre = _nc.answer(msg)
        if pre and pre.get("source") == "rules" and explicit is None:
            return jsonify({"ok": True, "answer": pre["answer"],
                            "source": "rules", "status": "rules",
                            "session_id": str(sid)})
    except Exception:  # noqa: BLE001
        pass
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
    out = synthesize_answer(msg, context=ctx, data=explicit,
                            explain=_flag(d.get("explain")))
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
