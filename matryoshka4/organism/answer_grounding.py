# -*- coding: utf-8 -*-
"""Склейка «любой вход → думающий организм» (слово 27.12, №161).

Замер `matryoshka4/runtime/napravleniya.py` (5 чатов × 8 типов знания) на
живом :8003 дал 27/80 осмысленных ответов, и они лежали в ОДНОМ входе:
nano — 11/16, daisy — 7/16 (вето там, где корпус знает), cortex — 4/16,
allies — 2/16, self-help — 0/16. Остальные входы несут СВОЙ статус
(«организм в биогармонии, VFE = 2.310», «мы, 4 800 000 соратников…») —
много букв, ни одной леммы вопроса.

Голоса разные — это правильно и это сторожит Полёт.3. Но голос не имеет
права заглушать мысль: если слой про вопрос молчит, он обязан уступить
место сборке организма и сказать об этом прямо.

    from organism.answer_grounding import grounded
    g = grounded("cortex", question, res["answer"])
    res["answer"] = g["answer"]          # свой текст + мысль организма
    res["grounding"] = g["grounding"]    # чем и почему приклеено

Правила честности:
  * свой ответ по теме НЕ перебиваем — только добавляем контракт выхода;
  * сборка считается один раз на вопрос (memo), иначе пять входов гонят
    пять тяжёлых прогонов;
  * если сборка сама не знает — так и пишет («честный ноль»), воду не
    заменяем другой водой;
  * сбой сборки не молчим: в `grounding.error` видно, что стык не сработал.
"""
from __future__ import annotations

import re
import threading
from collections import OrderedDict
from typing import Any, Dict, Optional

__all__ = ["grounded", "is_substantive", "classify_text",
           "assembly_for", "stats", "reset_memo"]

_LOCK = threading.Lock()
_MEMO: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
_MEMO_MAX = 64
_STAT = {"вызов": 0, "свой_по_теме": 0, "приклеена_сборка": 0,
         "сборка_не_знает": 0, "отклонена_сборка": 0, "сбоев": 0}

# шапка голоса: чем этот вход является и почему уступает
_VOICE = {
    "cortex": "Когнитивный кортекс (HDC + пучок) про это молчит — "
              "отвечает сборка организма:",
    "allies": "Нано-соратники про это не знают — отвечает сборка организма:",
    "self-help": "Отделение отвечает за инфраструктуру; по существу "
                 "вопроса — сборка организма:",
    "daisy": "Ромашки не сошлись во мнениях — по существу отвечает "
             "сборка организма:",
}

# слова, которые не несут темы (служебные вопросы + связки)
_STOP_Q = {"что", "как", "почему", "кто", "где", "когда", "чем", "ли", "это",
           "такой", "такая", "такие", "такое", "много", "во", "на", "в", "и",
           "или", "же", "мой", "мне", "есть", "ли", "the", "a", "is", "of",
           "отличается", "отличие", "связаны", "связь"}


def _lemmas(text: str) -> set:
    try:
        from .nature_bridge import topic_lemmas
        return topic_lemmas(text)
    except Exception:  # noqa: BLE001
        import re
        return {w.replace("ё", "е") for w in
                re.findall(r"[а-яёa-z]{3,}", (text or "").lower())}


def _question_lemmas(question: str) -> set:
    try:
        from .nature_bridge import question_topic_lemmas
        return question_topic_lemmas(question)
    except Exception:  # noqa: BLE001
        return {l for l in _lemmas(question) if l not in _STOP_Q}


def _zero_text(text: str) -> bool:
    low = (text or "").lower()
    return any(mark in low for mark in (
        "статус 0", "честный ответ", "честный ноль",
        "нет подтверждённого ответа", "не подтверждённого ответа",
        "в корпусе нет", "материала нет", "нет данных",
        "не нашёл подтверждённого", "не найдено подтверждённого",
        "консенсус-вето", "ромашки не уверены", "ромашки молчат",
        "уточните вопрос",
    ))


def _reading_text(text: str, out: Optional[Dict[str, Any]] = None) -> bool:
    if out and out.get("clock"):
        return True
    low = (text or "").lower()
    if "показание системных часов" in low:
        return True
    import re
    return bool(re.search(r"(?:сейчас|показание).{0,100}?\d{1,2}:\d{2}",
                          low, re.S))


def is_substantive(question: str, text: str) -> bool:
    """Ответ про ЭТО или вокруг ЭТО прошёлся?

    Длина не аргумент: «организм в биогармонии… VFE = 2.310» — 283 знака
    и ноль содержательных лемм вопроса. Считаем весь текст, а не первые
    25 лемм; общие слова не заменяют конкретную тему вопроса.
    """
    import re
    body = (text or "").strip()
    # Эхо «Запрос 'Который час?'» само по себе не делает ответ
    # содержательным: иначе общий статус кортекса побеждает часы.
    body = re.sub(r"\bзапрос\s*'[^']*'", "", body, flags=re.I)
    body = re.sub(r"^\s*ваш вопрос\s*[:«'\"].*?[»'\"]\.?\s*", "",
                  body, flags=re.I)
    if len(body) < 40:
        return False
    ql = _question_lemmas(question)
    if not ql:
        return not bool((question or "").strip(" ?!.,…"))
    try:
        from .nature_bridge import (question_topic_lemmas, topic_covered)
        requires_pair = bool(re.search(
            r"связан|связь|взаимоотнош|\bчем\b|отлича|разниц|сравни|что лучше",
            question, re.I))
        min_matches = min(2, len(question_topic_lemmas(question)))
        covered = topic_covered(
            question, body, all_required=requires_pair,
            min_matches=min_matches)
    except Exception:  # noqa: BLE001
        al = _lemmas(body)
        covered = (ql <= al if re.search(r"связан|связь|взаимоотнош",
                                        question, re.I)
                   else len(ql & al) >= min(2, len(ql)))
    return covered


def classify_text(question: str, text: str,
                  out: Optional[Dict[str, Any]] = None) -> str:
    """content / zero / reading / water / empty — общий язык входов и замера."""
    body = (text or "").strip()
    if not body:
        return "empty"
    if _reading_text(body, out):
        return "reading"
    # hypothesis — честный ноль даже с «материалом по теме» в хвосте.
    # У HTTP-входов статус может быть только во вложенном contract.
    out_status = ""
    if out:
        out_status = str((out.get("contract") or {}).get("status") or
                         out.get("status") or "")
    if out_status == "hypothesis":
        return "zero"
    if is_substantive(question, body):
        return "content"
    if _zero_text(body):
        return "zero"
    return "water"


def assembly_for(question: str) -> Optional[Dict[str, Any]]:
    """Один прогон сборки на вопрос (memo), None — если сборка упала."""
    key = (question or "").strip().lower()
    if not key:
        return None
    with _LOCK:
        if key in _MEMO:
            _MEMO.move_to_end(key)
            return _MEMO[key]
    try:
        from .nature_bridge import synthesize_answer
        out = synthesize_answer(question)
    except Exception:  # noqa: BLE001
        with _LOCK:
            _STAT["сбоев"] += 1
        return None
    with _LOCK:
        _MEMO[key] = out
        if len(_MEMO) > _MEMO_MAX:
            _MEMO.popitem(last=False)
    return out


def stats() -> Dict[str, int]:
    with _LOCK:
        return dict(_STAT)


def reset_memo() -> None:
    with _LOCK:
        _MEMO.clear()


def _clean_answer(out: Dict[str, Any]) -> str:
    """Текст сборки — как есть: там уже человеческая подача (№145)."""
    return str(out.get("answer") or "").strip()


def grounded(voice: str, question: str,
             own_text: str = "") -> Dict[str, Any]:
    """Выбрать ответ входа, не подменяя вопрос статусом или чужим текстом.

    Свой содержательный ответ сохраняется. Если вход молчит, берём только
    ту сборку, которая сама отвечает на вопрос, даёт честный ноль или
    показание приборов. Две воды не склеиваются в длинный псевдоответ.
    """
    with _LOCK:
        _STAT["вызов"] += 1
    own = str(own_text or "").strip()
    head = _VOICE.get(voice, "Этот слой про вопрос молчит — отвечает "
                             "сборка организма:")
    out = assembly_for(question)
    own_cls = classify_text(question, own)
    if out is None:
        return {"answer": own or "Сборка организма недоступна — отвечаю "
                                 "тем, что знает мой слой.",
                "grounding": {"voice": voice,
                              "собственный": ("по теме"
                                              if own_cls != "water"
                                              else "вода/статус"),
                              "сборка": "сбой (см. grounding.error)",
                              "error": "synthesize_answer не вернул ответ",
                              "стык": False}}
    asm_status = str(out.get("status") or "")
    asm_text = _clean_answer(out)
    asm_cls = classify_text(question, asm_text, out)
    contract = out.get("contract") or {}
    responsive_own = own_cls in ("content", "zero", "reading")
    meta = {
        "voice": voice,
        "собственный": "по теме" if responsive_own else "вода/статус",
        "сборка": asm_status,
        "тип_знания": out.get("knowledge_type") or "",
        "провенанс": contract.get("provenance", ""),
        "стык": False,
    }

    # Часы — особый случай: показание приборов не нужно заменять цитатой,
    # даже если в корпусе нашлось что-то с цифрой.
    try:
        from .method_registry import knowledge_type as _knowledge_type
        is_clock = _knowledge_type(question) == "clock"
    except Exception:  # noqa: BLE001
        is_clock = False

    use_assembly = False
    keep_own = False
    prefix_own = False
    attach_contract = False
    own_clarification = any(m in own.lower() for m in (
        "консенсус-вето", "ромашки молчат", "ромашки не уверены",
        "уточните вопрос"))
    if (voice == "daisy" and own_clarification and asm_cls == "zero"
            and re.search(r"связан|связь|взаимоотнош|\bчем\b|отлича|"
                          r"разниц|сравни|что лучше", question, re.I)):
        # Случайный hint («ближе status или settings») — не источник
        # Ромашек. Для пары сторон оставляем вето, но убираем посторонний
        # пример и явно фиксируем honest-zero.
        own = re.sub(r"\s*Уточните вопрос\b.*$", "", own,
                     flags=re.I | re.S).rstrip()
        own += (" Статус 0: в корпусе нет подтверждённого ответа по обеим "
                "сторонам вопроса.")
        own_cls = "zero"
    if own_cls == "content":
        keep_own = True
        # Если вход уже вернул ровно ответ сборки (например, проектную
        # «матрёшку» из FractalMatryoshkaHierarchy), его контракт относится
        # и к собственному тексту. Не нужно ни перебивать его другим
        # пересказом, ни терять провенанс и оценку уверенности.
        attach_contract = (asm_cls == "content" and bool(own)
                           and own == asm_text)
    elif own_cls == "reading" and is_clock:
        keep_own = True
        attach_contract = asm_cls == "reading"
    elif asm_cls == "content":
        # У вето/молчания нельзя заменить уточнение случайной цитатой:
        # сборка должна покрыть ВСЮ конкретную тему вопроса. Для обычного
        # голоса вода по-прежнему уступает содержательному ответу.
        assembly_topic_ok = True
        if voice == "daisy" and own_clarification:
            try:
                from .nature_bridge import (question_topic_lemmas,
                                            topic_covered as _covered)
                requires_pair = bool(re.search(
                    r"связан|связь|взаимоотнош|\bчем\b|отлича|разниц|сравни|что лучше",
                    question, re.I))
                assembly_topic_ok = _covered(
                    question, asm_text, all_required=requires_pair,
                    min_matches=min(2, len(question_topic_lemmas(question))))
            except Exception:  # noqa: BLE001
                assembly_topic_ok = False
        if not assembly_topic_ok:
            keep_own = True
        else:
            use_assembly = True
            attach_contract = True
            # Вето — не вода: сохраняем его как честную оговорку, но уже
            # добавляем существо сборки, а не оставляем одно уточнение.
            prefix_own = own_cls == "zero" and own_clarification
    elif own_cls == "zero" and asm_cls in ("zero", "water", "empty"):
        # Вето/уточнение — уже честный ответ входа; не заменяем его
        # другой водой или повторным нулём сборки. Контракт честного нуля
        # всё же переносим: провенанс пуст, уверенность равна нулю, а сам
        # голос вето остаётся видимым.
        keep_own = True
        attach_contract = asm_cls == "zero"
        if own_clarification:
            meta["собственный"] = "вето"
    elif asm_cls in ("zero", "reading"):
        use_assembly = True
        attach_contract = True
    elif own_cls in ("zero", "reading"):
        keep_own = True
    else:
        # Ни вход, ни сборка не ответили по существу. Не приклеиваем
        # инвентарь/самостатус второй раз: явно говорим честный ноль.
        with _LOCK:
            _STAT["отклонена_сборка"] += 1
        meta["сборка"] = asm_status + " (не по теме)"
        meta["reason"] = "сборка также не отвечает на вопрос"
        fallback = (head + "\nЧестный ноль: сборка организма не нашла "
                    "подтверждённого ответа. Уточните вопрос или загрузите "
                    "материал.")
        return {"answer": fallback, "grounding": meta, "contract": {}}

    if use_assembly:
        with _LOCK:
            _STAT["приклеена_сборка"] += 1
            if asm_status == "hypothesis":
                _STAT["сборка_не_знает"] += 1
        meta["стык"] = True
        # Не склеиваем два одинаковых вето/молчания Ромашек. Короткая
        # шапка сохраняет решение слоя, а существо даёт только сборка.
        if voice == "daisy" and own_clarification:
            prefix_own = False
            if "ромашки молчат" in own.lower():
                head = ("Ромашки молчат — по существу отвечает "
                        "сборка организма:")
            else:
                head = ("Консенсус-вето Ромашек: они не сошлись во мнениях "
                        "— по существу отвечает сборка организма:")
            meta["собственный"] = ("вето" if "вето" in own.lower()
                                   or "не уверены" in own.lower()
                                   else "молчание")
        # Свой статус не оставляем перед ответом: он был водой. Голос входа
        # сохраняется в шапке, поэтому Полёт.3 видит разные тексты.
        joined = ((own + "\n\n") if prefix_own else "") + head + "\n" + asm_text
        return {"answer": joined, "grounding": meta,
                "contract": contract if attach_contract else {}}

    # Свой ответ по теме/честный ноль/показание не перебиваем.
    if own_cls == "content":
        with _LOCK:
            _STAT["свой_по_теме"] += 1
    if not attach_contract:
        meta["провенанс"] = ""
        meta["сборка"] = asm_status + " (контракт не прикладывается)"
    return {"answer": own, "grounding": meta,
            "contract": contract if attach_contract else {}}
