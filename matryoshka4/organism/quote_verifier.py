# -*- coding: utf-8 -*-
"""Верификация ответа против источника — tier1, адаптация citesure (№155).

citesure 0.2.3 (PyPI, MIT) установлен в среду: его tier1/2 — weighted
content-term coverage + пороги banding (`HIGH_OVERLAP_THRESHOLD=0.6`,
`LOW_OVERLAP_THRESHOLD=0.3`, веса CONTENT=1.0 / ENTITY=2.0). Но его
токенизатор — латиница-only (`_WORD_RE = [A-Za-z]...`), а корпус проекта
русский. Здесь — ТА ЖЕ методология на наших леммах (pymorphy3) и ЧАНКАХ
вместо URL (правка №150: chunk_id вместо веб-ссылки):

    score = weighted_coverage(леммы_ответа, леммы_источника)
    status = их пороги: ≥0.6 supported, ≥0.3 ambiguous, иначе unsupported.

tier3 (NLI, cross-encoder) в citesure требует torch + transformers +
скачивания модели с HuggingFace — в песочнице не ставится (torch ~ГБ,
HF вне сетевых хостов); пороговая логика tier1 здесь от него не зависит.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

try:
    from .book_parser import lemmatize
except ImportError:  # pragma: no cover
    from book_parser import lemmatize

# Их калибровка (citesure.overlap) — перенесена буквально.
try:
    from citesure.overlap import (HIGH_OVERLAP_THRESHOLD,
                                  LOW_OVERLAP_THRESHOLD)
    CITESURE_CALIBRATED = True
except Exception:  # citesure не установлен — фолбэк-пороги те же
    HIGH_OVERLAP_THRESHOLD = 0.6
    LOW_OVERLAP_THRESHOLD = 0.3
    CITESURE_CALIBRATED = False

CONTENT_WEIGHT = 1.0
ENTITY_WEIGHT = 2.0  # их вес сущностей (сущности важнее — по их калибровке)

# Стоп-слова проекта (минимальный русский набор; их _STOPWORDS — английский)
_STOP_RU = frozenset(
    "и в во не что он на я с со как а то все она так его но да ты к у же "
    "вы за бы по только ее мне было вот от меня еще нет о из ему теперь "
    "когда даже ну вдруг ли если уже или ни быть был него до вас нибудь "
    "опять уж вам ведь там потом себя ничего ей может они тут где есть "
    "над по мне всей чтобы нее сейчас был потом как бы".split())


def _content_lemmas(text: str) -> List[str]:
    """Леммы-содержательные токены: без стоп-слов, длина ≥2 (их правило)."""
    out: List[str] = []
    for lem in lemmatize(str(text or "")):
        low = str(lem).lower()
        if low in _STOP_RU or len(low) < 2:
            continue
        out.append(low)
    return out


def _weights(lems: Iterable[str]) -> Dict[str, float]:
    """Веса терминов: равные CONTENT, но повторы/имена-сущности не гасятся.

    Сущности (леммы, встречающиеся ≥2 раза в источнике-кандидате) — их
    ENTITY_WEIGHT=2.0 даётся на уровне coverage (см. verify_against_chunks).
    """
    return {t: CONTENT_WEIGHT for t in dict.fromkeys(lems)}


def weighted_coverage(claim_lems: List[str],
                      passage_lems: List[str],
                      entity_lems: Optional[set] = None) -> float:
    """Их `_coverage`: доля веса лемм claim, найденных в passage."""
    entity_lems = entity_lems or set()
    weights: Dict[str, float] = {}
    for t in claim_lems:
        weights[t] = ENTITY_WEIGHT if t in entity_lems else CONTENT_WEIGHT
    total = sum(weights.values())
    if total <= 0:
        return 0.0
    pset = set(passage_lems)
    hit = sum(w for t, w in weights.items() if t in pset)
    return hit / total


def status_for(score: float) -> str:
    """Их banding (status_for_score) — пороги перенесены из citesure."""
    if score >= HIGH_OVERLAP_THRESHOLD:
        return "supported"
    if score >= LOW_OVERLAP_THRESHOLD:
        return "ambiguous"
    return "unsupported"


def verify_against_chunks(claim: str, passages: Iterable[str]
                          ) -> Dict[str, Any]:
    """Tier1-верификация: подтверждён ли ответ источником-чанком.

    Возвращает {score, status, best_passage, calibrated, source}.
    Пустые входы → score 0.0 / unsupported (честно, без тихих нулей).
    """
    claim_lems = _content_lemmas(claim)
    if not claim_lems:
        return {"score": 0.0, "status": "unsupported", "best_passage": "",
                "calibrated": CITESURE_CALIBRATED,
                "source": "citesure-tier1-adapted"}
    best_score, best_p = 0.0, ""
    for p in passages:
        p_lems = _content_lemmas(p)
        if not p_lems:
            continue
        # сущности проходимого источника (≥2 вхождений) — их ENTITY_WEIGHT
        seen: Dict[str, int] = {}
        for t in p_lems:
            seen[t] = seen.get(t, 0) + 1
        ents = {t for t, n in seen.items() if n >= 2}
        sc = weighted_coverage(claim_lems, p_lems, ents)
        if sc > best_score:
            best_score, best_p = sc, str(p)[:200]
    return {"score": round(best_score, 4), "status": status_for(best_score),
            "best_passage": best_p, "calibrated": CITESURE_CALIBRATED,
            "source": "citesure-tier1-adapted"}


def marker_for(verdict: Dict[str, Any]) -> str:
    """Маркер в ответе: подтверждено — молчим; нет — честно помечаем."""
    if verdict.get("status") == "supported":
        return ""
    sc = verdict.get("score", 0.0)
    return (f"⚠ не подтверждено источником "
            f"(tier1 overlap={sc:.2f}, порог 0.60)")
