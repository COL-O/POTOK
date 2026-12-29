#!/usr/bin/env python3
"""tech_domain — ВТОРОЕ ПОЛУШАРИЕ: технический пласт отдельным файлом CozoDB.

ОТВЕТ-5 (часть 5): память разделяется на два файла, связанных единым
10 000-мерным пространством hv_int8 («два полушария, соединённые
мозолистым телом»):

  * worldview — смыслы, этика, словарь, речь   → живёт в living.db
    (не переименовываем: десятки путей по репозиторию; по факту это и есть
    смысловое ядро worldview_core);
  * tech      — техника, механика, ТРИЗ        → data/cozo/tech_domain.db
    (отдельный файл: растёт и перестраивается без риска «замусорить»
    сознание; другая строгость фильтров — без Ω₀-Ахимсы).

Связь без костылей: hv_int8 — чистая функция от строки (SHA256-сид), поэтому
вектор «резонанс» побитово одинаков в обоих файлах; hdc_semantic_space.
encode() — токен-композит «мозолистого тела»: оператор инженерной проблемы
(encode текста) ищет в worldview природный принцип (косинус по маркерам
Z1..Z2), ответ собирается только через языковой контур worldview.

Ленивая активация (ответ на вопрос специалиста): tech-полушарие спит, пока
в задаче нет технических маркеров — tech_universe() открывает файл один раз
при первом обращении и держит синглтон.

Первый технический пласт (второй вопрос специалиста): ФИЗИКА/МЕХАНИКА
(близость к природным мостам: тепло↔пчёлы, ветер↔корни, резонанс↔кольца
Курамото); ТРИЗ-задачи — вторым слоем, программирование/электроника — позже.

Запуск:
  python3 -m organism.tech_domain --tech "как отводить тепло от двигателя"
  python3 -m organism.tech_domain --bridge "устойчивость детали при ветре"
  python3 -m organism.tech_domain --ingest "Двигатель отводит тепло через радиатор."
"""
from __future__ import annotations

import argparse
import json
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

try:  # пакетный или плоский импорт
    from .book_to_holo import (analyze_sentence, basis_axis_for,
                               split_sentences)
    from .hdc_semantic_space import bind, encode, hv_int8, shift, similarity
    from .holo_universe import HoloUniverse, axis_id_of, fibonacci_direction
except ImportError:  # pragma: no cover
    from book_to_holo import (analyze_sentence, basis_axis_for,
                              split_sentences)
    from hdc_semantic_space import bind, encode, hv_int8, shift, similarity
    from holo_universe import HoloUniverse, axis_id_of, fibonacci_direction

_TOKEN = re.compile(r"[а-яёa-z0-9]+")
BRIDGE_COS_MIN = 0.10   # ниже — шум: «принцип не найден» (честный None)

# Вопросные и служебные слова не должны превращать «что, как, в проекте»
# в совпадение с произвольным модулем. Технические термины и сокращения
# остаются: GoKAN, WiSARD, NG-RC, M10, Катунь-70.
_MODULE_STOP = {
    "что", "такое", "такой", "такая", "такие", "кто", "как", "зачем",
    "почему", "где", "когда", "чем", "чего", "какой", "какая", "какие",
    "сколько", "нужен", "нужна", "нужно", "нужны", "нужный", "нужный",
    "работает", "работать", "устроен", "устроена", "устроено", "устроить",
    "считается", "считать", "использует", "использовать", "означает",
    "означать", "проект", "проекта", "проекте", "проекту", "организм",
    "организма", "организму", "модуль", "модуля", "модули", "модулей",
    "технология", "технологии", "технический", "технические", "система",
    "системы", "компьютер", "стоить", "стоять", "модель", "модели",
    "микромодель", "микромодели", "принцип", "смысл", "суть", "ответ",
    "вопрос", "это",
    "быть", "есть", "можно", "ли", "в", "во", "про", "за", "из", "у",
    "к", "о", "об", "от", "до", "на", "по", "с", "и", "а", "или", "не",
    "ни", "же", "бы", "все", "весь",
    "the", "a", "an", "is", "of", "and", "or", "to", "in", "for",
    "our", "your", "my", "he", "she", "it", "they", "we", "you", "i",
}
_MODULE_ALIASES = {
    "тройичная": "троичный", "тройичный": "троичный",
    "тройная": "троичный", "тройной": "троичный",
    # Общие латинские/русские имена должны совпадать в запросе и docstring.
    "drakon": "дракон", "tsetlin": "цетлин", "vernadsky": "вернадский",
    "katun": "катунь", "setun": "сетунь", "matryoshka": "матрешка",
    "ternary": "троичный", "lingua": "язык", "blockchain": "блокчейн",
}
_MODULE_MORPH = None


def _module_morph():
    global _MODULE_MORPH
    if _MODULE_MORPH is None:
        import pymorphy3
        _MODULE_MORPH = pymorphy3.MorphAnalyzer()
    return _MODULE_MORPH


@lru_cache(maxsize=8192)
def _module_forms(word: str) -> set:
    """Нормальные формы термина без потери латинских акронимов."""
    low = str(word or "").strip().lower().replace("ё", "е")
    if not low:
        return set()
    if low in _MODULE_ALIASES:
        return {_MODULE_ALIASES[low]}
    # Латиница и цифры не проходят через pymorphy: NG, RC, GoKAN, M10.
    if re.fullmatch(r"[a-z0-9]+", low) and len(low) >= 2:
        return {low}
    try:
        parses = _module_morph().parse(low)
    except Exception:  # noqa: BLE001
        parses = []
    if not parses:
        return {low} if len(low) >= 2 else set()
    preferred = [p for p in parses
                 if p.tag.POS in {"NOUN", "ADJF", "ADJS", "PROPN"}]
    chosen = preferred[:1] or [p for p in parses
                               if p.tag.POS in {"VERB", "INFN", "ADV", "GRND"}][:1]
    if not chosen:
        # Служебное местоимение/предлог не превращаем в неизвестный термин.
        return set()
    # Берём самое вероятное прочтение, а не все редкие разборы: иначе
    # «поле» порождает пол/пола/поль, а «кода» — отдельный чужой термин.
    form = chosen[0].normal_form.lower().replace("ё", "е")
    form = _MODULE_ALIASES.get(form, form)
    return {form} if form and form not in _MODULE_STOP else set()


def _module_terms(text: Any, for_query: bool = False) -> set:
    """Термины запроса/документа с stop-word и hyphen-акронимами.

    ``for_query=True`` не требует от пользовательского запроса одновременно
    совпадения по дефису и по его частям. Для NG-RC это одна сущность, а не
    три случайные короткие леммы; для «Tsetlin-машина» части остаются
    самостоятельными терминами.
    """
    if isinstance(text, (list, tuple, set)):
        text = " ".join(str(x) for x in text)
    raw_text = _norm_digits(str(text or "")).lower().replace("_", " ")
    terms: set = set()
    pattern = r"[а-яёa-z0-9]+(?:-[а-яёa-z0-9]+)*"
    for raw in re.findall(pattern, raw_text):
        low = raw.replace("ё", "е")
        if "-" not in raw:
            pieces = [raw]
        else:
            parts = raw.split("-")
            latin_acronym = all(re.fullmatch(r"[a-z0-9]+", p)
                                for p in parts)
            compact = raw.replace("-", "")
            if for_query and latin_acronym:
                # NG-RC / Micro-JEPA: whole form + compact alias only.
                pieces = [raw, compact]
            elif any(len(p) < 2 for p in parts) and len(compact) >= 3:
                # Д-РА-КОН → дракон, без шумовых «ра», «кон».
                pieces = [compact]
            elif for_query:
                # Tsetlin-машина, нано-соратников → самостоятельные части.
                pieces = parts
            else:
                # Документ индексируем по всем реально встречающимся формам.
                pieces = [raw, compact] + parts
        for piece in pieces:
            if not piece or piece in _MODULE_STOP:
                continue
            if "-" in piece:
                # Дефисная форма — отдельный акроним/термин, а не случайный
                # pymorphy-разбор целой строки.
                forms = {piece.replace("ё", "е")}
            else:
                forms = _module_forms(piece)
            for form in forms:
                if len(form) >= 2 and form not in _MODULE_STOP:
                    terms.add(form)
    return terms


def _module_text(row: Dict[str, Any], fields: Sequence[str]) -> str:
    parts: List[str] = []
    for field in fields:
        value = row.get(field)
        if isinstance(value, (list, tuple, set)):
            value = " ".join(str(x) for x in value)
        if value:
            parts.append(str(value))
    return " ".join(parts)


def _module_match(query_terms: set, candidate_terms: set) -> set:
    """Точные леммы плюс безопасный корневой match для словоформ."""
    matched = set(query_terms & candidate_terms)
    for q in query_terms - matched:
        if len(q) < 5 or not re.fullmatch(r"[а-я]+", q):
            continue
        for c in candidate_terms:
            if (len(c) >= 5 and re.fullmatch(r"[а-я]+", c)
                    and q[:5] == c[:5]):
                matched.add(q)
                break
    return matched


def rank_modules(query: str, rows: Sequence[Dict[str, Any]],
                 top: int = 5) -> List[Dict[str, Any]]:
    """Ранжирование органов по терминам, а не по случайному токену.

    В core (module_id + назначение + триггер) вес больше, чем в полном
    docstring. IDF уменьшает вес общих слов вроде «организм» и «проект».
    """
    rows = [r for r in (rows or []) if not r.get("missing")]
    query_terms = _module_terms(query, for_query=True)
    if not query_terms or not rows:
        return []
    prepared = []
    for row in rows:
        mid = str(row.get("module_id") or "")
        core = _module_terms(_module_text(
            row, ("module_id", "purpose_desc", "purpose",
                  "trigger_condition")), for_query=False)
        docs = _module_terms(_module_text(
            row, ("api", "classes", "doc")), for_query=False)
        prepared.append((row, mid, core, docs))
    idf: Dict[str, float] = {}
    for q in query_terms:
        df = sum(1 for _, _, core, docs in prepared
                 if _module_match({q}, core | docs))
        idf[q] = math.log(1.0 + len(rows) / (1.0 + df))
    out: List[Dict[str, Any]] = []
    for row, mid, core, docs in prepared:
        core_hits = _module_match(query_terms, core)
        doc_hits = _module_match(query_terms, docs)
        hits = core_hits | doc_hits
        if not hits:
            continue
        coverage = len(hits) / max(1, len(query_terms))
        score = sum(idf[q] * (4.0 if q in core_hits else 0.8)
                    for q in hits)
        # Название модуля — отдельный сильный сигнал, чтобы «Tsetlin»
        # не маршрутизировался в модуль, который просто его упоминает.
        id_hits = _module_match(query_terms, _module_terms(mid))
        score += 2.0 * sum(idf[q] for q in id_hits)
        score += 0.1 * int(row.get("priority") or 0)
        out.append({
            "module_id": mid, "family": row.get("family", ""),
            "score": round(score, 3), "matched": sorted(hits)[:12],
            "core_matched": sorted(core_hits), "doc_matched": sorted(doc_hits),
            "coverage": round(coverage, 3),
            "purpose": row.get("purpose_desc") or row.get("purpose") or "",
            "trigger_condition": row.get("trigger_condition") or "",
        })
    out.sort(key=lambda r: (-r["score"], -r["coverage"], r["module_id"]))
    return out[:top]


_GENERIC_MODULE_ANCHORS = {
    "поле", "код", "система", "модель", "модели", "энергия", "свободный",
    "результат", "действие", "общий", "машина", "компьютер", "принцип",
    "смысл", "ответ", "вопрос", "технология", "технологии",
}


def _module_evidence(row: Dict[str, Any], required: set) -> List[str]:
    """Фрагменты docstring, в которых реально виден хотя бы якорь."""
    text = _module_text(row, ("doc", "purpose_desc", "purpose",
                              "trigger_condition"))
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text)
                 if len(s.strip()) >= 20]
    ranked = []
    for sentence in sentences:
        terms = _module_terms(sentence, for_query=False)
        hits = _module_match(required, terms)
        if hits:
            ranked.append((len(hits), sentence))
    ranked.sort(key=lambda x: -x[0])
    if ranked:
        return [s for _, s in ranked[:2]]
    # Core purpose/trigger — тоже источник, но только если он содержит якорь.
    core_text = _module_text(row, ("purpose_desc", "purpose", "trigger_condition"))
    return [core_text] if _module_match(required, _module_terms(core_text)) else []


_MODULE_QUERY_CONTEXT = {
    # Слова описывают форму вопроса, а не технический якорь модуля.
    "голосовой", "двойник", "регистр", "речевой", "голос", "речь",
    "озвучка", "озвучить", "синтез", "tts",
}


def _module_function_evidence(row: Dict[str, Any], required: set) -> List[Dict[str, Any]]:
    """Докстринги публичных функций, содержащие весь проектный якорь.

    Модульный docstring может лишь упоминать технологию. Функция — другое
    доказательство: у неё есть исполняемое имя и собственный контракт.
    Строковые литералы и комментарии в это доказательство не входят.
    """
    mid = str(row.get("module_id") or "")
    if not mid or not re.fullmatch(r"[a-z0-9_]+", mid):
        return []
    path = Path(__file__).resolve().parent / f"{mid}.py"
    try:
        import ast as _ast
        tree = _ast.parse(path.read_text(encoding="utf-8", errors="ignore"))
    except (OSError, SyntaxError, ValueError):
        return []
    found: List[Dict[str, Any]] = []
    for node in tree.body:
        if not isinstance(node, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
            continue
        if node.name.startswith("_"):
            continue
        doc = _ast.get_docstring(node) or ""
        terms = _module_terms(node.name + "\n" + doc, for_query=False)
        hits = _module_match(required, terms)
        if hits:
            found.append({"function": node.name, "text": doc,
                          "matched": sorted(hits)})
    return found


def _executable_project_answer(query: str,
                               rows: Sequence[Dict[str, Any]]
                               ) -> Optional[Dict[str, Any]]:
    """Точный fallback: один публичный API покрывает все конкретные якоря.

    Он нужен для вопросов вроде «голосовой двойник Silero» или «регистр
    когерентности Курамото», где обычный модульный docstring даёт только
    частичное совпадение. Одно слово без латинского акронима не открывает
    именно этот executable fallback: «ДНК» и «интернет» не должны получить
    случайный орган через него.
    """
    if re.match(r"\s*кто\s+(?:такой|был|написал|основал)\b",
                query or "", re.I):
        return None
    if re.search(r"\bсколько\b|\bпосчита\w*\b|\bколичеств\w*\b",
                 query or "", re.I):
        return None
    qterms = _module_terms(query, for_query=True)
    rows = [r for r in (rows or []) if not r.get("missing")]
    if not qterms or not rows:
        return None
    prepared = []
    for row in rows:
        core = _module_terms(_module_text(
            row, ("module_id", "purpose_desc", "purpose", "trigger_condition")))
        docs = _module_terms(_module_text(row, ("api", "classes", "doc")))
        prepared.append((core, docs))
    df_limit = max(4, int(len(rows) * 0.35))
    df = {q: sum(1 for core, docs in prepared
                 if _module_match({q}, core | docs)) for q in qterms}
    required = {
        q for q in qterms
        if q not in _GENERIC_MODULE_ANCHORS
        and q not in _MODULE_QUERY_CONTEXT and df[q] <= df_limit
    }
    if not required:
        return None
    # Одна общая русская лемма — слишком слабый сигнал для fallback.
    # Два конкретных якоря либо латинское имя — уже достаточный контекст,
    # но всё равно нужен один публичный API, покрывающий их все.
    latin_anchor = any(re.fullmatch(r"[a-z0-9]+", q) and len(q) >= 3
                       for q in required)
    if not latin_anchor and len(required) < 2:
        return None
    candidates: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []
    for row in rows:
        mid = str(row.get("module_id") or "")
        # Ответ-сборщик и сам tech_domain описывают любые термины в своих
        # docstring; это не доказательство предметной реализации. Для
        # остальных модулей нужен core-якорь либо отдельный сервисный API.
        if mid in {"nature_bridge", "tech_domain"}:
            continue
        core = _module_terms(_module_text(
            row, ("module_id", "purpose_desc", "purpose", "trigger_condition")))
        if (not _module_match(required, core)
                and row.get("family") != "службы"):
            continue
        for function in _module_function_evidence(row, required):
            if required <= set(function["matched"]):
                candidates.append((row, function))
                break
    # Не выбираем случайный модуль из нескольких равных по доказательству.
    if len(candidates) != 1:
        return None
    row, function = candidates[0]
    mid = str(row["module_id"])
    source = f"matryoshka4/organism/{mid}.py:{function['function']}"
    purpose = str(row.get("purpose_desc") or row.get("purpose") or "")
    trigger = str(row.get("trigger_condition") or "")
    api = ", ".join(str(x) for x in (row.get("api") or [])[:8])
    fragment = str(function.get("text") or function["function"])[:700]
    parts = [
        f"По исполняемому API проекта вопрос относится к модулю `{mid}`.",
        f"Модуль `{mid}`.",
    ]
    context_words = sorted(_MODULE_QUERY_CONTEXT & qterms)
    if context_words:
        parts.append("Слова " + ", ".join(context_words) +
                     " описывают форму вопроса; ниже ближайший реальный API, "
                     "а не выдуманный отдельный модуль с таким названием.")
    if purpose:
        parts.append(f"Назначение: {purpose}.")
    if trigger:
        parts.append(f"Триггер: {trigger}.")
    if api:
        parts.append(f"Публичный API: {api}.")
    parts.append(f"Функция `{function['function']}`: «{fragment}»")
    parts.append(f"Источник: {source} (docstring исполняемого кода; "
                 "это пересказ контракта, не независимая проверка метрик).")
    return {
        "status": "cortex", "module_id": mid, "project_module": mid,
        "project_modules": [mid], "score": 1.0,
        "matched": sorted(required), "coverage": 1.0,
        "required_terms": sorted(required),
        "evidence": [{"module_id": mid, "source": source,
                      "function": function["function"], "text": fragment}],
        "source": source, "project_source": source,
        "answer": "\n\n".join(parts), "bridge": None, "quote": None,
        "candidates": [], "dict": None, "facts": [], "link": None,
    }


def _project_module_answer_indexed(query: str, db_path: Optional[str] = None
                                   ) -> Optional[Dict[str, Any]]:
    """Source-gated ответ по документации реальных модулей проекта.

    Не всякая общая лемма открывает ответ. Сначала выделяются специфические
    якоря (редкие в survey termini и не generic domain words); кандидат должен
    покрывать их ВСЕ. Если несколько модулей подходят, ответ перечисляет их и
    не выдаёт один случайный выбор за единственное определение.
    """
    if re.match(r"\s*кто\s+(?:такой|был|написал|основал)\b",
                query or "", re.I):
        return None
    if re.search(r"\bсколько\b|\bпосчита\w*\b|\bколичеств\w*\b",
                 query or "", re.I):
        # Число из docstring — заявление, а не измерение. Счёт требует
        # отдельного executable/inventory path, поэтому здесь честный None.
        return None
    rows = [r for r in survey_modules() if not r.get("missing")]
    if not rows:
        return None
    if db_path:
        ingest_module_docs(db_path=db_path, survey=rows)
        hits = learn_modules(query, top=max(20, len(rows)), db_path=db_path)
        by_id = {r["module_id"]: r for r in rows}
        hits = [{**h, "purpose": by_id.get(h["module_id"], {}).get(
                    "purpose_desc", h.get("purpose", "")),
                "trigger_condition": by_id.get(h["module_id"], {}).get(
                    "trigger_condition", h.get("trigger_condition", ""))}
                for h in hits]
    else:
        hits = rank_modules(query, rows, top=max(20, len(rows)))
    qterms = _module_terms(query, for_query=True)
    if not hits or not qterms:
        return None

    # DF по survey: слово, встречающееся почти во всех органах, не является
    # специфическим якорем. Латинские акронимы и редкие русские термины stay.
    prepared = []
    for row in rows:
        core = _module_terms(_module_text(
            row, ("module_id", "purpose_desc", "purpose", "trigger_condition")))
        docs = _module_terms(_module_text(row, ("api", "classes", "doc")))
        prepared.append((core, docs))
    df = {q: sum(1 for core, docs in prepared
                 if _module_match({q}, core | docs)) for q in qterms}
    df_limit = max(4, int(len(rows) * 0.35))
    required = {
        q for q in qterms
        if q not in _GENERIC_MODULE_ANCHORS and df[q] <= df_limit
    }
    if not required:
        return None

    candidates = []
    for hit in hits:
        matched = (set(hit.get("core_matched") or [])
                   | set(hit.get("doc_matched") or []))
        if required <= matched:
            candidates.append(hit)
    if not candidates:
        return None
    # Для одной русской леммы docstring-only совпадение недостаточно:
    # «ДНК» и «интернет» иначе получают случайный орган, который лишь
    # упоминает термин. Латинский акроним и подтверждённый core остаются
    # независимыми якорями; executable fallback имеет отдельный строгий gate.
    if (len(required) == 1
            and not any(re.fullmatch(r"[a-z0-9]+", q) for q in required)):
        grounded = [h for h in candidates
                    if required <= set(h.get("core_matched") or [])]
        if not grounded:
            return None
        candidates = grounded
    # Core покрытие предпочтительнее случайного упоминания в длинном docstring.
    core_candidates = [h for h in candidates
                       if required <= set(h.get("core_matched") or [])]
    if core_candidates:
        candidates = core_candidates
    candidates.sort(key=lambda h: (-float(h.get("score") or 0.0),
                                   h.get("module_id", "")))
    selected = candidates[:3]
    best = selected[0]
    by_id = {r["module_id"]: r for r in rows}
    evidence: List[Dict[str, Any]] = []
    body_parts: List[str] = []
    if len(selected) == 1:
        body_parts.append(
            f"По документации проекта вопрос относится к модулю `{best['module_id']}`.")
    else:
        body_parts.append(
            "Термин встречается в документации нескольких проектных модулей; "
            "ниже перечислены источники, а не выдуманное единое определение.")
    for hit in selected:
        mid = str(hit["module_id"])
        row = by_id.get(mid, {})
        source = f"matryoshka4/organism/{mid}.py"
        fragments = _module_evidence(row, required)
        purpose = str(hit.get("purpose") or row.get("purpose_desc") or "")
        trigger = str(hit.get("trigger_condition") or row.get("trigger_condition") or "")
        api = ", ".join(str(x) for x in (row.get("api") or [])[:8])
        part = [f"Модуль `{mid}`."]
        if purpose:
            part.append(f"Назначение: {purpose}.")
        if trigger:
            part.append(f"Триггер: {trigger}.")
        if api:
            part.append(f"Публичный API: {api}.")
        for fragment in fragments:
            part.append(f"Фрагмент документации: «{fragment[:500]}».")
            evidence.append({"module_id": mid, "source": source,
                             "text": fragment[:500]})
        part.append(f"Источник: {source} (документация модуля, не цитата книги; "
                    "метрики из docstring не считаются независимо проверенными).")
        body_parts.append("\n".join(part))
    if not evidence:
        return None
    return {
        "status": "cortex", "module_id": best["module_id"],
        "project_module": best["module_id"],
        "project_modules": [h["module_id"] for h in selected],
        "score": best.get("score"), "matched": best.get("matched") or [],
        "coverage": best.get("coverage"),
        "required_terms": sorted(required), "evidence": evidence,
        "source": f"matryoshka4/organism/{best['module_id']}.py",
        "project_source": f"matryoshka4/organism/{best['module_id']}.py",
        "answer": "\n\n".join(body_parts),
        "bridge": None, "quote": None, "candidates": [], "dict": None,
        "facts": [], "link": None,
    }


def project_module_answer(query: str, db_path: Optional[str] = None
                          ) -> Optional[Dict[str, Any]]:
    """Публичный маршрут: индекс + строго подтверждённый исполнимый API."""
    indexed = _project_module_answer_indexed(query, db_path=db_path)
    if indexed is not None:
        return indexed
    return _executable_project_answer(query, survey_modules())


# ── ленивое подключение полушарий (синглтоны на файл) ──────────────────
_TECH_UNIVERSE: Dict[str, HoloUniverse] = {}
_WORLDVIEW_UNIVERSE: Dict[str, HoloUniverse] = {}


def default_tech_db() -> str:
    """Путь data/cozo/tech_domain — папка rocksdb (ОТВЕТ-5 ч.6: tech на
    rocksdb; при недоступности движка — файл sqlite по тому же пути)."""
    base = Path(__file__).resolve().parent.parent
    return str(base / "data" / "cozo" / "tech_domain")


def default_worldview_db() -> str:
    """Путь data/cozo/living.db — смысловое полушарие по факту."""
    base = Path(__file__).resolve().parent.parent
    return str(base / "data" / "cozo" / "living.db")


def tech_universe(db_path: Optional[str] = None,
                  backend: str = "rocksdb") -> HoloUniverse:
    """Ленивое открытие tech-полушария (один путь — один синглтон).

    Бэкенд по умолчанию rocksdb (совет ОТВЕТ-5 ч.6: большие технические
    массивы, HNSW без фрагментации); при недоступности движка HoloUniverse
    сам откатывается на sqlite (проверено в тесте)."""
    path = db_path or default_tech_db()
    u = _TECH_UNIVERSE.get(path)
    if u is None:
        u = HoloUniverse(path, backend=backend)
        u.ensure_schema()          # схема координат; Ω₀-законы НЕ сеем:
        _TECH_UNIVERSE[path] = u   # ч.5 — другая строгость фильтров
    return u


def worldview_universe(db_path: Optional[str] = None) -> HoloUniverse:
    """Смысловое полушарие — лениво, create-if-missing (B1 не затирает)."""
    path = db_path or default_worldview_db()
    u = _WORLDVIEW_UNIVERSE.get(path)
    if u is None:
        u = HoloUniverse(path)
        u.ensure_schema()
        u.seed_core_genome()
        _WORLDVIEW_UNIVERSE[path] = u
    return u


# ── маркеры технического пласта (первый слой: физика/механика) ────────
TECHNICAL_MARKERS: Set[str] = {
    # физика/механика
    "сопротивление", "трение", "нагрузка", "прочность", "деформация",
    "момент", "рычаг", "маятник", "резонанс", "амплитуда", "частота",
    "вибрация", "тепло", "температура", "давление", "плотность",
    "вязкость", "мощность", "кпд", "двигатель", "механизм",
    "шестерня", "подшипник", "вал", "деталь", "чертёж", "материал",
    "сплав", "сварка", "сечение", "зазор", "допуск", "износ",
    # электроника
    "ток", "цепь", "диод", "транзистор", "микросхема", "плата",
    "конденсатор", "резистор", "паяльник",
    # программирование
    "алгоритм", "массив", "компилятор", "сервер", "отладка",
    # ТРИЗ
    "веполь", "противоречие", "икр", "идеальный",
}


def is_technical(text: str) -> bool:
    """Ленивый триггер: есть технические маркеры → открыть tech-полушарие."""
    toks = set(_TOKEN.findall((text or "").lower()))
    return bool(toks & TECHNICAL_MARKERS)


# ── этажи Z0..5 для технического пласта ───────────────────────────────
TECH_Z_MARKERS: Dict[int, Set[str]] = {
    0: {"деталь", "материал", "сплав", "сечение", "зазор", "допуск",
        "чертёж", "кристалл", "структура"},
    1: {"энергия", "движение", "тепло", "температура", "вибрация",
        "частота", "момент", "скорость", "давление", "мощность"},
    2: {"среда", "ресурс", "ветер", "вода", "климат", "природа",
        "корень", "почва"},
    3: {"отказ", "поломка", "опасность", "защита", "износ", "запас",
        "авария"},
    4: {"производство", "механизм", "двигатель", "сборка", "труд",
        "работа", "ремонт"},
    5: {"идеал", "икр", "идеальный", "результат", "польза", "кпд",
        "эффективность", "принцип"},
}


def detect_tech_z(lemmas: Sequence[str]) -> int:
    """Этаж Z техпласта: большинство маркеров; ничья → меньший индекс."""
    scores = {z: 0 for z in range(6)}
    for lem in lemmas:
        for z, words in TECH_Z_MARKERS.items():
            if lem in words:
                scores[z] += 1
    best_z = max(scores, key=scores.get)
    return best_z if scores[best_z] > 0 else 4


# ── запись технического текста в tech-полушарие ────────────────────────
def _tech_rows(sentence: str, book_id: str, parent_psi: np.ndarray,
               lemmas: Sequence[str]
               ) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
    """Строки техпласта: этажи по TECH_Z_MARKERS, статус всегда 1
    (Ω₀-Ахимса в tech-полушарии не работает — ч.5, разная строгость)."""
    subj, props, _lem = analyze_sentence(sentence)
    if not subj or not props:
        return None, []
    level_z = detect_tech_z(lemmas)
    sx, sy, sz = fibonacci_direction(axis_id_of(subj))
    root = {
        "parent_id": "ROOT", "node_id": f"node_{subj}", "prop_name": subj,
        "dx": sx * 10.0, "dy": sy * 10.0, "dz": sz * 10.0 + level_z * 2.0,
        "scale_factor": 1.0, "box_extent": 0.5, "level_z": level_z,
        "status": 1, "source_book": book_id, "phase_angle": 0.0,
        "tensor_hv": hv_int8(subj), "depth": 0,
    }
    forks: List[Dict[str, Any]] = []
    child_depth = 1
    for prop, pos in dict.fromkeys(props):
        if prop == subj:
            continue
        basis = basis_axis_for(prop, pos)
        v = bind(hv_int8(basis), hv_int8(prop))
        psi_child = bind(parent_psi, shift(v, child_depth * 17 + level_z))
        ux, uy, uz = fibonacci_direction(axis_id_of(prop))
        forks.append({
            "parent_id": f"node_{subj}", "node_id": f"prop_{subj}_{prop}",
            "prop_name": prop, "dx": ux, "dy": uy, "dz": uz,
            "scale_factor": 1e-3, "box_extent": 0.05,
            "level_z": level_z, "status": 1, "source_book": book_id,
            "phase_angle": 0.0, "tensor_hv": psi_child, "depth": child_depth,
        })
    return root, forks


def ingest_tech(chunks: Sequence[str], book_id: str = "tech",
                db_path: Optional[str] = None) -> Dict[str, Any]:
    """Технический текст → coord_lattice ВТОРОГО полушария (отдельный файл)."""
    u = tech_universe(db_path)
    roots = {r[0] for r in u.client.run(
        "?[node_id] := *coord_lattice{parent_id: 'ROOT', node_id}")}
    existing = {r[0] for r in u.client.run(
        "?[node_id] := *coord_lattice{node_id}")}
    new_rows: List[Dict[str, Any]] = []
    sentences = 0
    for text in chunks:
        for sent in split_sentences(text):
            subj, props, lemmas = analyze_sentence(sent)
            if not subj or not props:
                continue
            sentences += 1
            node = f"node_{subj}"
            root_row, forks = _tech_rows(sent, book_id, hv_int8(subj), lemmas)
            if root_row and node not in roots and node not in existing:
                existing.add(node)
                new_rows.append(root_row)
            for row in forks:
                if row["node_id"] not in existing:
                    existing.add(row["node_id"])
                    new_rows.append(row)
    written = u.put_lattice_batch(new_rows) if new_rows else 0
    return {"sentences": sentences, "rows_written": written,
            "db": u.db_path}


# ── «мозолистое тело»: инженерный тупик → природный принцип worldview ──
def worldview_principle(problem: str,
                        u: Optional[HoloUniverse] = None) -> Dict[str, Any]:
    """Оператор проблемы (encode → токен-композит) → лучший природный
    принцип в смысловом полушарии (косинус по маркерам Z1..Z2 + этаж Z3).

    Ответ всегда собирается через worldview — tech даёт только проблему.
    """
    world = u or worldview_universe()
    # природные кандидаты живут в маркерах книжного конвейера (B4)
    try:
        from .book_to_holo import Z_MARKERS
    except ImportError:
        from book_to_holo import Z_MARKERS
    nature = sorted(Z_MARKERS[1] | Z_MARKERS[2] | Z_MARKERS[3])
    best_term, best_cos = "", -1.0
    for term in nature:
        c = similarity(problem, term)
        if c > best_cos:
            best_term, best_cos = term, c
    # законы Ω₀ (русские title/text, если ядро посеяно в worldview-файле)
    laws: List[Any] = []
    try:
        laws = world.client.run(
            "?[entry_id, title, text] := *core_genome{entry_id, kind: 'law', "
            "title, text}")["rows"]
    except Exception:  # noqa: BLE001 — ядра может ещё не быть
        laws = []
    law_hit = None
    for lid, title, text in laws:
        c = similarity(problem, f"{title or ''} {text or ''}")
        if c > 0.1 and (law_hit is None or c > law_hit[1]):
            law_hit = (lid, c)
    # честный None: шумовой косинус (< BRIDGE_COS_MIN) — принципа нет
    found = best_cos >= BRIDGE_COS_MIN
    return {
        "problem": problem,
        "principle": best_term if found else None,
        "cos": round(float(best_cos), 4),
        "floor": "Z1..Z3 (природа)" if found else None,
        "law": law_hit[0] if law_hit else None,
        "law_cos": round(float(law_hit[1]), 4) if law_hit else None,
        "laws_in_worldview": len(laws),
        "via": "encode(проблема) → косинус к природным маркерам worldview",
    }


def tech_answer_via_worldview(problem: str,
                              u: Optional[HoloUniverse] = None
                              ) -> Dict[str, Any]:
    """Полный цикл полушарий: tech-маркер → открыть полушарие →
    проблема → природный принцип из worldview → (речь — через worldview)."""
    opened = is_technical(problem)
    princ = worldview_principle(problem, u)
    out = {"technical_marker": opened, **princ}
    if opened:
        out["tech_db"] = tech_universe().db_path
    return out


# ── CLI ────────────────────────────────────────────────────────────────
if __name__ == "__main__":  # pragma: no cover
    ap = argparse.ArgumentParser(description="tech_domain: второе полушарие")
    ap.add_argument("--tech", default=None,
                    help="проверить маркер / открыть tech-полушарие")
    ap.add_argument("--bridge", default=None,
                    help="инженерный тупик → природный принцип worldview")
    ap.add_argument("--ingest", default=None,
                    help="записать техническое предложение в tech.db")
    args = ap.parse_args()
    if args.tech is not None:
        print(json.dumps({
            "text": args.tech,
            "is_technical": is_technical(args.tech),
            "tech_db": tech_universe().db_path,
        }, ensure_ascii=False, indent=1))
    if args.bridge is not None:
        print(json.dumps(tech_answer_via_worldview(args.bridge),
                         ensure_ascii=False, indent=1))
    if args.ingest is not None:
        print(json.dumps(ingest_tech([args.ingest]),
                         ensure_ascii=False, indent=1))


# ── ОПРОС МОДУЛЕЙ: что могут + документация → tech-база (слово основателя)
# ────────────────────────────────────────────────────────────────────────
_ORG_DOCS = """
:create organ_docs {
    module_id: String =>
    family: String, priority: Int, purpose: String,
    trigger_condition: String, api: String, classes: String, doc: String,
    refs_in: Int, refs_out: Int, has_test: Bool, has_probe: Bool,
    lines: Int, updated_at: Float
}"""

_DIGITS = __import__("re").compile(r"(?<=\d) (?=\d)")


def _norm_digits(text: str) -> str:
    """«4 800 000» → «4800000»: числа в запросе и в целях должны встречаться."""
    prev = None
    while prev != text:
        prev, text = text, _DIGITS.sub("", text)
    return text

# место семейства в НОВОЙ структуре (worldview/tech/ядро/мосты)
FAMILY_PLACE = {
    "ядро": "worldview: гипервекторное ядро и координаты (HDC, coord_lattice)",
    "конвейер-книга": "worldview: конвейер книги → тензоры → речь",
    "нано-цикл": "worldview: нано-цикл Н1–Н5 (гипотезы, форма, пульс)",
    "кортика": "worldview: смысловая кортика (шаг координатора)",
    "холобионт": "фоновая жизнь24/7 (4.8M соратников) — стык с новой "
                 "сеткой через память-реестр, не через coord_lattice",
    "дракон-4D": "схемы/значки агентов (D-РА-КОН, space4d)",
    "нано-вычисления": "вычислительные примитивы без GPU — кандидаты "
                       "tech-полушария при переносе данных",
    "службы": "службы/выгрузки/региолимы; tech_domain — tech-полушарие",
    "прочее": "вспомогательные инструменты",
    "бенчмарк": "замеры производительности",
}


@lru_cache(maxsize=1)
def survey_modules() -> List[Dict[str, Any]]:
    """Опрос всех органов реестра: API (публичные функции/классы), докстринг,
    стыки (кто зовёт/кого зовёт), тесты/пробы, строки — что могут и где
    стоят в новой структуре."""
    import ast as _ast
    import re as _re
    from .project_memory import ORGANS
    base = Path(__file__).resolve().parent
    srcs: Dict[str, str] = {}
    for p in base.glob("*.py"):
        if not p.name.startswith("test_"):
            srcs[p.stem] = p.read_text(encoding="utf-8", errors="ignore")
    test_names = {p.stem[len("test_"):] for p in base.glob("test_*.py")}
    probe_src = srcs.get("probe_harness", "")
    out: List[Dict[str, Any]] = []
    for org in ORGANS:
        mid = org["module_id"]
        src = srcs.get(mid, "")
        if not src:
            out.append({**org, "api": [], "classes": [], "doc": "",
                        "refs_in": 0, "refs_out": 0, "has_test": False,
                        "has_probe": False, "lines": 0, "missing": True})
            continue
        try:
            tree = _ast.parse(src)
        except SyntaxError:
            tree = None
        api, classes, doc = [], [], ""
        if tree is not None:
            doc = _ast.get_docstring(tree) or ""
            api = [n.name for n in tree.body
                   if isinstance(n, (_ast.FunctionDef, _ast.AsyncFunctionDef))
                   and not n.name.startswith("_")]
            classes = [n.name for n in tree.body
                       if isinstance(n, _ast.ClassDef)
                       and not n.name.startswith("_")]
        refs_out = sorted(m for m in srcs
                          if m != mid and _re.search(r"\b" + _re.escape(m) + r"\b",
                                                     src))
        refs_in = sum(1 for m in srcs if m != mid and
                      _re.search(r"\b" + _re.escape(mid) + r"\b", srcs[m]))
        has_probe = bool(_re.search(r"\b" + _re.escape(mid) + r"\b", probe_src))
        out.append({
            **org,
            "api": api, "classes": classes, "doc": doc,
            "refs_in": refs_in, "refs_out": len(refs_out),
            "refs_out_names": refs_out,
            "has_test": mid in test_names, "has_probe": has_probe,
            "lines": src.count("\n"),
            "place": FAMILY_PLACE.get(org["family"], org["family"]),
            "missing": False,
        })
    return out


def ingest_module_docs(db_path: Optional[str] = None,
                       survey: Optional[List[Dict[str, Any]]] = None
                       ) -> Dict[str, Any]:
    """Документация модулей → tech-база (organ_docs): чтобы проект мог
    «пользоваться» своими органами — API, докстринги, стыки, тесты."""
    u = tech_universe(db_path)
    u._try(_ORG_DOCS)
    rows = survey if survey is not None else survey_modules()
    now = __import__("time").time()
    data = [[r["module_id"], r["family"], int(r["priority"]),
             r.get("purpose_desc") or r.get("purpose", ""),
             r.get("trigger_condition", ""),
             ", ".join(r.get("api", [])),
             ", ".join(r.get("classes", [])), (r.get("doc") or "")[:4000],
             int(r.get("refs_in", 0)), int(r.get("refs_out", 0)),
             bool(r.get("has_test", False)), bool(r.get("has_probe", False)),
             int(r.get("lines", 0)), now] for r in rows if not r.get("missing")]
    u.client.run(
        "?[module_id, family, priority, purpose, trigger_condition, api, "
        "classes, doc, refs_in, refs_out, has_test, has_probe, lines, "
        "updated_at] <- $d :put organ_docs {module_id, family, priority, "
        "purpose, trigger_condition, api, classes, doc, refs_in, refs_out, "
        "has_test, has_probe, lines, updated_at}",
        {"d": data})
    return {"ingested": len(data), "db": u.db_path, "backend": u.backend}


def learn_modules(query: str, top: int = 5,
                  db_path: Optional[str] = None,
                  rows: Optional[Sequence[Dict[str, Any]]] = None
                  ) -> List[Dict[str, Any]]:
    """Поиск органа по stop-word/term gates и IDF-взвешенным совпадениям.

    ``rows`` позволяет использовать свежий survey без записи в общую БД;
    иначе читаем ``organ_docs`` из tech-базы. При пустой базе fallback —
    survey, чтобы поиск не молчал только потому, что ingest ещё не выполнен.
    """
    if rows is None:
        u = tech_universe(db_path)
        try:
            u._try(_ORG_DOCS)
            raw = u.client.run(
                "?[module_id, family, priority, purpose, trigger_condition, "
                "api, classes, doc, refs_in] := *organ_docs{"
                "module_id, family, priority, purpose, trigger_condition, "
                "api, classes, doc, refs_in} :order -priority")["rows"]
            rows = [{
                "module_id": r[0], "family": r[1], "priority": r[2],
                "purpose_desc": r[3], "trigger_condition": r[4],
                "api": r[5], "classes": r[6], "doc": r[7],
                "refs_in": r[8],
            } for r in raw]
        except Exception:  # noqa: BLE001
            rows = []
        if not rows:
            rows = survey_modules()
    return rank_modules(query, rows, top=top)
