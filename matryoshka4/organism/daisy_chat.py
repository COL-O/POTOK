#!/usr/bin/env python3
"""
matryoshka4/organism/daisy_chat.py — Этап Г: чат через Ромашки.

Концепт («консенсус-вето, вопрос при энтропии»): вопрос пользователя
превращается в HDC-образ (своя грубая стеммизация — без внешних словарей),
сворачивается в 512-битный паспорт и проходит фрактальным маршрутом
(`chamomile.route`). Дальше — решение по поддержке поля Ромашек:

  * **консенсус**   — лучший Ж ≥ 0.40 и отрыв ≥ 0.04: поле знает тему →
                      отвечает существующая цепочка (правила → кортекс →
                      NanoLingua → фолбэк), в ответе — метаданные Ромашек;
                      использованные Ромашки получают usage+1 и resonance
                      (реальный сигнал для «садовника»);
  * **консенсус-вето (вопрос при энтропии)** — 0.34 ≤ Ж < 0.40 или два
                      близких лидера (отрыв < 0.04): вместо догадки —
                      уточняющий вопрос с темами-кандидатами;
  * **абстиненция**  — Ж < 0.34 (или Ромашек нет): поле молчит честно →
                      цепочка отвечает по общим словарям с пометкой.

Пороги откалиброваны на живых текстах (см. сессию этапа Г): истинное
совпадение темы 0.41–0.53, межтематическое 0.30–0.37, мусор ≤ 0.32.

REST: POST /api/nano/chat/daisy {"message": ..., "brain": true|false}.
"""

from __future__ import annotations

import hashlib
import re
import sys
import time
import urllib.parse
from typing import Any, Dict, List, Optional

import numpy as np

from organism.hdc_semantic_space import hv_int8

# ── текст → образ → паспорт 512 бит ─────────────────────────────────────
D = 10_000
_TOK = re.compile(r"[а-яёa-z0-9]+")
# грубая стеммизация: снимаем частые русские окончания (без словарей)
_END = re.compile(
    r"(ов|ев|ей|ам|ям|ах|ях|ых|ого|ему|ому|ыми|ими|ый|ий|ая|яя|ое|ее|ые|"
    r"ие|ой|ую|юю|ем|ом|ь|а|я|у|ю|ы|и|е|о)$")


def stem(token: str) -> str:
    """Грубая стеммизация: снимаем окончания до устойчивости («ночью» →
    «ночь» → «ноч») и хвостовой «н» («ночная» → «ночн» → «ноч»), чтобы
    словоформы одной темы совпадали. Короткие слова не трогаем."""
    s = token
    for _ in range(3):
        ns = _END.sub("", s)
        if ns == s:
            break
        s = ns
    if len(s) >= 4 and s.endswith("н"):
        s = s[:-1]
    return s if len(s) >= 3 else token


def encode_text(text: str) -> np.ndarray:
    """Образ фразы: сумма образов стеммов токенов (та же кодовая книга,
    что hdc_semantic_space.hv_int8 — образы совместимы)."""
    v = np.zeros(D, np.float32)
    for tok in set(_TOK.findall((text or "").lower().replace("ё", "е"))):
        v += hv_int8("w:" + stem(tok))
    n = float(np.linalg.norm(v))
    return v / n if n else v


def fold512(vec: np.ndarray) -> bytes:
    """Свёртка ±1-образа в 512 бит: чанки по 19 измерений → знак суммы."""
    v = np.asarray(vec, dtype=np.float64)[:512 * 19].reshape(512, 19)
    return np.packbits((v.sum(axis=1) > 0).astype(np.uint8)).tobytes()


def query_passport(text: str) -> bytes:
    return fold512(encode_text(text))


# ── метрики поля ────────────────────────────────────────────────────────
def field_metrics(cands: List[Dict[str, Any]]) -> Dict[str, Any]:
    """support — лучший Ж; agreement — доля кандидатов с Ж≥0.40;
    entropy — нормированная энтропия распределения Ж (0 — один лидер,
    1 — равные доли, «разногласие»)."""
    js = [c["jaccard"] for c in cands]
    if not js:
        return {"support": 0.0, "agreement": 0.0, "entropy": 1.0,
                "margin": 0.0}
    support = js[0]
    margin = support - (js[1] if len(js) > 1 else 0.0)
    agreement = sum(1 for j in js if j >= 0.40) / len(js)
    total = sum(js)
    if len(js) > 1 and total > 0:
        p = np.array(js) / total
        p = p[p > 0]
        entropy = float(-(p * np.log2(p)).sum() / np.log2(len(js)))
    else:
        entropy = 0.0
    return {"support": round(support, 4), "agreement": round(agreement, 4),
            "entropy": round(entropy, 4), "margin": round(margin, 4)}


def _slug(cluster_id: str) -> Optional[str]:
    return cluster_id[5:] if cluster_id.startswith("CH-Q-") else None


# ── ветка «Ромашки знают тему» ──────────────────────────────────────────
def _bump(store, cids: List[str], support: float) -> None:
    """Реальный трафик: usage+1 лепесткам + resonance у участников."""
    for cid in cids:
        rec = store.get(cid)
        if rec is None:
            continue
        from organism.chamomile import Chamomile
        ch = Chamomile.unpack(cid, rec["core_blob"], rec["petals_blob"])
        ch.resonance = float(rec.get("resonance") or 0.0) + 0.05
        store.put(ch, core_hdc=rec["core_hdc"])
        stats = store.get_daisy_stats(cid)
        if not stats or not isinstance(stats, list) or len(stats) != 6:
            stats = [{"usage": 0, "confidence": 0.6} for _ in range(6)]
        for s in stats:
            s["usage"] = int(s.get("usage", 0)) + 1
        store.put_daisy_stats(cid, stats)


def _wrap(question: str, answer_text: str, source: str, t0: float,
          daisy: Dict[str, Any]) -> Dict[str, Any]:
    ms = round((time.perf_counter() - t0) * 1000, 2)
    return {
        "question": question,
        "answer": answer_text,
        "source": source,
        "ms": ms,
        "speak_url": "/api/voice/synthesize?text="
                     + urllib.parse.quote(answer_text[:400]),
        "daisy": daisy,
    }


def _ground_result(question: str, result: Dict[str, Any],
                   use_brain: bool) -> Dict[str, Any]:
    """Один стык «Ромашки → сборка» для всех трёх веток ответа.

    В режиме ``brain=false`` сборка не запускается.
    """
    if not use_brain:
        return result
    try:
        from organism.answer_grounding import grounded as _ground
        g = _ground("daisy", question, str(result.get("answer") or ""))
        result["answer"] = g["answer"]
        meta = result.setdefault("daisy", {})
        meta["grounding"] = g.get("grounding")
        if g.get("contract"):
            meta["contract"] = g["contract"]
    except Exception as _e:  # noqa: BLE001
        result.setdefault("daisy", {})["grounding"] = {
            "voice": "daisy", "стык": False, "error": str(_e)[:80]}
    return result


def daisy_answer(message: str, use_brain: bool = True,
                 store=None) -> Dict[str, Any]:
    """Чат через Ромашки: маршрут → консенсус / вето / абстиненция."""
    t0 = time.perf_counter()
    msg = (message or "").strip()
    if not msg:
        from organism.nano_chat import answer as chain
        return chain(msg, use_brain=False)

    from organism.chamomile import get_chamomile_store, route
    from organism.nano_chat import answer as chain

    # Н4 «Чувства»: каждая реплика кормит якорь доминанты и LNN-пульс
    # (доминанта подпитывает тему, пульс меряет темп диалога)
    pulse: Dict[str, Any] = {}
    try:
        from organism.sense_layer import feed_dialog
        pulse = feed_dialog(msg)
    except Exception:
        pulse = {}

    st = store if store is not None else get_chamomile_store()
    q = query_passport(msg)
    routed = route(q, k=5, store=st)
    cands = routed["candidates"]
    met = field_metrics(cands)
    meta = {**met, "decision": "", "lateral": routed.get("lateral"),
            "matched": [c["cluster_id"] for c in cands
                        if c["jaccard"] >= 0.40][:3],
            "pulse": pulse}
    # Н13 «оперативка»: новые слова реплики пишутся за 1 такт (WiSARD).
    # Берём sibling-модуль того же пакета, что и daisy (иначе в тестах
    # разъезжаются два синглтона organism.* / matryoshka4.organism.*).
    try:
        _wise = sys.modules[__name__.rsplit(".", 1)[0] + ".wisard_registry"]
        meta["wisard"] = _wise.admit_dialog(msg)
    except Exception:
        try:
            from organism.wisard_registry import admit_dialog
            meta["wisard"] = admit_dialog(msg)
        except Exception:
            meta["wisard"] = {}

    j1, margin = met["support"], met["margin"]
    if cands and j1 >= 0.40 and margin >= 0.04:
        # консенсус: поле знает тему → цепочка отвечает, Ромашки получают
        # реальный сигнал (usage/resonance) для ночного «садовника»
        inner = chain(msg, use_brain=use_brain)
        winners = [c["cluster_id"] for c in cands if c["jaccard"] >= 0.40][:3]
        _bump(st, winners, j1)
        meta["decision"] = "consensus"
        return _ground_result(msg, _wrap(
            msg, inner["answer"], f"daisy:{inner['source']}", t0, meta),
            use_brain)

    if cands and j1 >= 0.34:
        # консенсус-вето: вопрос при энтропии — вместо догадки уточнение
        slugs = [s for s in (_slug(c["cluster_id"]) for c in cands[:2]) if s]
        if len(slugs) >= 2:
            hint = f"Уточните вопрос — ближе «{slugs[0]}» или «{slugs[1]}»?"
        else:
            hint = "Уточните вопрос — без уточнения отвечу по общим словарям."
        # Н4: осциллятор-судья — совет по якорю темы, только в метаданных
        # (текст вопроса и контракт вето не меняем)
        try:
            from organism.sense_layer import resonance_from_daisy
            res = resonance_from_daisy(st, cands, msg)
            if res:
                meta["resonance"] = res
        except Exception:
            pass
        text = (f"Консенсус-вето: Ромашки не уверены — лучший Ж={j1:.2f} "
                f"(порог 0.40), энтропия {met['entropy']:.2f}. {hint}")
        meta["decision"] = "veto"
        # №161: общий стык применяется и к вето, и к остальным веткам.
        return _ground_result(msg, _wrap(msg, text, "daisy_veto", t0, meta),
                              use_brain)

    # абстиненция: поле молчит честно — отвечает общая цепочка;
    # Н3 «Гипотезник»: если в живом графе есть аналоги — ДСМ добавляет
    # честное «Предположение по аналогии… (нет данных)», иначе молчит
    inner = chain(msg, use_brain=use_brain)
    meta["decision"] = "abstain"
    hyp = ""
    try:
        from organism.hypothesis_dsm import offer as _hyp_offer
        hyp = _hyp_offer(msg)
        if hyp:
            meta["hypothesis"] = hyp
    except Exception:
        hyp = ""
    text = (f"Ромашки молчат (лучший Ж={j1:.2f} < 0.34) — темы нет в поле. "
            f"{inner['answer']}" + (f" {hyp}" if hyp else ""))
    return _ground_result(msg, _wrap(
        msg, text, f"daisy_abstain:{inner['source']}", t0, meta), use_brain)


# ── HTTP ────────────────────────────────────────────────────────────────
from flask import Blueprint, jsonify, request  # noqa: E402

daisy_bp = Blueprint("nano_daisy_chat", __name__)


@daisy_bp.route("/api/nano/chat/daisy", methods=["POST"])
def daisy_chat_endpoint():
    data = request.get_json(silent=True) or {}
    message = data.get("message") or data.get("text") or ""
    use_brain = str(data.get("brain", "true")).lower() in ("true", "1", "yes")
    return jsonify(daisy_answer(message, use_brain=use_brain))
