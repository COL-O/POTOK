#!/usr/bin/env python3
"""matryoshka4/organism/style_synth.py — Этап Н2: «Стилист» (живая речь).

Концепт «Нано-нейросети» (docs/КОНЦЕПТ-НАНО-НЕЙРОСЕТИ.md), этап Н2 —
сборка грамотного русского предложения из сухого смыслового графа.
Модули подсказок, вшитые в этот орган:

  * **Мельчук/Жолковский «Смысл ⇔ Текст»** — словарь лексических функций
    `LF_TABLE` (текст, не код): `Magn` (нагрев→перегрев, дождь→ливень,
    кипение→бурление), `Oper1` (внимание→обратить, помощь→оказать);
    применение Magn открывается при интенсивности ≥ 0.85 (сигнал KAN-кривой);
  * **NCA (нейронные клеточные автоматы)** — мини-автомат из 4 тактов:
    tick1 «посев» опорных слов в цепочку → tick2 «прорастание» глагола-связки
    из поля вепольного ребра соседей (живой граф Н1) → tick3 «согласование»
    падежей через pymorphy3 (подлежащее — nomn, дополнение — accs/dat по
    связке) → tick4 «щит»: пары со статусом −1 блокируются, знак ставится
    по сигналу срочности (LNN);
  * **Маскирование + морфология** — щит Н1 (`−1` не печатается) +
    `pymorphy3` (MIT, OpenCorpora): окончания, согласование рода/числа;
  * **Стиль от LNN** — параметр `urgent`: краткая срочная реплика → «!»,
    неспешная → «.».

Реализация — numpy/чистый Python (нано-правило): pymorphy3 — единственная
новая зависимость, чистый Python + словарь.

REST (blueprint `style_bp`):
  POST /api/nano/style/lexfunc {word, op?, intensity?}
  POST /api/nano/style/synth   {seeds: [...], urgent?, intensity?}
  GET  /api/nano/style/status
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from flask import Blueprint, jsonify, request

style_bp = Blueprint("style", __name__)

# ── лексические функции Мельчука (текстовый словарь, растёт правкой) ─────
LF_TABLE: Dict[str, Dict[str, str]] = {
    "Magn": {
        "дождь": "ливень",
        "нагрев": "перегрев",
        "ветер": "ураган",
        "тишина": "гробовая",
        "ошибка": "грубая",
        "кипение": "бурление",
        "свет": "ослепление",
    },
    "Oper1": {
        "внимание": "обратить",
        "помощь": "оказать",
        "приказ": "отдать",
        "опасность": "представить",
        "влияние": "оказать",
    },
}
MAGN_GATE = 0.85  # интенсивность KAN открывает высшую степень

# ── поле веполя → глагол-связка (правило tick2 NCA) ─────────────────────
FIELD_VERB = {
    "НАГРЕВАЕТ": "греет",
    "ИСПАРЯЕТСЯ_В": "испаряется в",
    "ЗАМОРАЖИВАЕТ": "замораживает",
    "ГАСИТ": "гасит",
    "ВЕДЁТ_К": "ведёт к",
    "СВЯЗАН_С": "связан с",
}
DEFAULT_CONN = "и"  # нет связи / неизвестно (0) → нейтральное «и»

_MORPH = None


def _morph():
    """Ленивый морфолог (один на процесс)."""
    global _MORPH
    if _MORPH is None:
        import pymorphy3
        _MORPH = pymorphy3.MorphAnalyzer()
    return _MORPH


# ── лексические функции ──────────────────────────────────────────────────
def apply_lf(word: str, op: str = "Magn",
             intensity: Optional[float] = None) -> Dict[str, Any]:
    """Подставить точное слово по словарю: Magn открывается при ≥ 0.85."""
    w = (word or "").strip()
    table = LF_TABLE.get(op, {})
    if op == "Magn" and intensity is not None and float(intensity) < MAGN_GATE:
        return {"word": w, "applied": False,
                "reason": f"интенсивность {intensity} < {MAGN_GATE}"}
    sub = table.get(w)
    return {"word": sub or w, "applied": bool(sub), "op": op}


# ── морфология (pymorphy3) ──────────────────────────────────────────────
def inflect(word: str, *tags: str) -> str:
    """Поставить слово в нужную форму; не вышло — вернуть как есть.

    Среди омонимов выбираем разбор, где слово — собственная лемма
    («пар» → существительное «пар», а не gen.pl «пара»)."""
    try:
        ps = _morph().parse(word)
        p = next((x for x in ps if x.normal_form == word), ps[0])
        got = p.inflect(set(tags))
        return got.word if got else word
    except Exception:
        return word


def _case_for(conn: str) -> Optional[str]:
    """Падеж дополнения по связке: «к …» → datv, «в/на …» → accs, иначе accs.

    (В pymorphy3 дательный падеж — граммема `datv`, не `dat`.)"""
    words = conn.split()
    if "к" in words or "ко" in words:
        return "datv"
    if words and words[-1] in ("в", "во", "на"):
        return "accs"
    return "accs"


# ── NCA-конструктор (4 такта) ────────────────────────────────────────────
def _edge_between(g, a: str, b: str) -> List[Dict[str, Any]]:
    """Все рёбра между парой (в обе стороны) из живого графа Н1."""
    return g.edges_between(a, b) if g is not None else []


def grow(seeds: List[str], graph=None, urgent: bool = False,
         intensity: Optional[float] = None,
         display: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """tick1 поев → tick2 прорастание → tick3 согласование → tick4 щит.

    `display` — маппинг «концепт → речевая форма» (Magn из Н2): рёбра
    ищутся по концептам, в фразу идут облечённые слова."""
    seeds = [s for s in seeds if s][:5]
    display = display or {}
    if len(seeds) < 2:
        return {"phrase": None, "steps": ["мало опорных слов"],
                "reason": "нужно ≥2 опорных слова"}
    steps: List[str] = [f"tick1 поев: {seeds}"]
    unknown_pairs: List[List[str]] = []
    blocked: Optional[Dict[str, Any]] = None

    # tick2: между соседями прорастает глагол из поля ребра
    parts: List[str] = []
    for i in range(len(seeds) - 1):
        a, b = seeds[i], seeds[i + 1]
        edges = _edge_between(graph, a, b)
        pos = [e for e in edges if int(e["status"]) == 1]
        zer = [e for e in edges if int(e["status"]) == 0]
        neg = [e for e in edges if int(e["status"]) == -1]
        if pos:
            field = str(pos[0]["field"])
            conn = FIELD_VERB.get(field, DEFAULT_CONN)
            steps.append(f"tick2 {a}|{b}: поле {field} → «{conn}» (+1)")
            parts.append((a, conn, b, "grow"))
        elif zer:
            steps.append(f"tick2 {a}|{b}: статус 0 → ДСМ (Н3), связка «{DEFAULT_CONN}»")
            unknown_pairs.append([a, b])
            parts.append((a, DEFAULT_CONN, b, "unknown"))
        elif neg:
            # щит: единственный путь — запрет −1, печатать нельзя
            steps.append(f"tick4 щит: {a}|{b} — барьер {neg[0]['field']} (−1)")
            blocked = {"pair": [a, b], "field": neg[0]["field"],
                       "reason": "запрет −1: пара не печатается"}
            break
        else:
            steps.append(f"tick2 {a}|{b}: связи нет → «{DEFAULT_CONN}»")
            parts.append((a, DEFAULT_CONN, b, "no-edge"))
    if blocked:
        return {"phrase": None, "steps": steps, "blocked": blocked,
                "unknown_pairs": unknown_pairs}

    # tick3: согласование падежей (pymorphy3); клаузы склеиваем «и»
    clauses: List[str] = []
    for a, conn, b, kind in parts:
        a_w, b_w = display.get(a, a), display.get(b, b)
        subj = inflect(a_w, "nomn")
        if kind == "grow" and conn != DEFAULT_CONN:
            obj = inflect(b_w, _case_for(conn))
        else:
            obj = b_w  # нейтральное «и» — формы не трогаем
        clauses.append(f"{subj} {conn} {obj}")
        steps.append(f"tick3 {clauses[-1]}")
    phrase = " и ".join(clauses)

    # tick4: знак по сигналу срочности (LNN)
    phrase = phrase.rstrip(".!?") + ("!" if urgent else ".")
    steps.append(f"tick4 знак: {'!' if urgent else '.'}")
    return {"phrase": phrase, "steps": steps, "unknown_pairs": unknown_pairs}


def synthesize(seeds: List[str], graph=None, urgent: bool = False,
               intensity: Optional[float] = None) -> Dict[str, Any]:
    """Полный проход Слоя Д: Magn (по интенсивности) → NCA → щит/знак.

    Концепты (seeds) не меняются — меняется только речевая форма (display),
    поэтому рёбра живого графа находятся всегда."""
    originals = [s for s in seeds if s]
    display: Dict[str, str] = {}
    applied: List[Dict[str, Any]] = []
    if intensity is not None:  # без интенсивности Magn не открываем
        for s in originals:
            r = apply_lf(s, "Magn", intensity)
            applied.append({"seed": s, **r})
            if r["applied"]:
                display[s] = r["word"]
    out = grow(originals, graph=graph, urgent=urgent, intensity=intensity,
               display=display)
    out["lf_applied"] = applied
    return out


# ── REST ────────────────────────────────────────────────────────────────
def _lg():
    from matryoshka4.organism.living_graph import get_living_graph
    return get_living_graph()


@style_bp.route("/api/nano/style/lexfunc", methods=["POST"])
def _lexfunc():
    d = request.get_json(force=True, silent=True) or {}
    return jsonify(apply_lf(str(d.get("word", "")), str(d.get("op", "Magn")),
                            d.get("intensity")))


@style_bp.route("/api/nano/style/synth", methods=["POST"])
def _synth():
    d = request.get_json(force=True, silent=True) or {}
    seeds = d.get("seeds") or []
    if isinstance(seeds, str):
        seeds = [s.strip() for s in seeds.split(",")]
    try:
        g = _lg()
    except Exception:
        g = None
    t0 = time.time()
    out = synthesize([str(s) for s in seeds], graph=g,
                     urgent=bool(d.get("urgent", False)),
                     intensity=d.get("intensity"))
    out["ms"] = round((time.time() - t0) * 1000, 2)
    return jsonify(out)


@style_bp.route("/api/nano/style/status", methods=["GET"])
def _status():
    return jsonify({
        "concept": ("Н2 «Стилист»: лекс.функции Мельчука (Magn/Oper1) + "
                    "NCA-4 такта + pymorphy3 + щит −1"),
        "lf_magn": len(LF_TABLE["Magn"]),
        "lf_oper1": len(LF_TABLE["Oper1"]),
        "magn_gate": MAGN_GATE,
        "field_verbs": len(FIELD_VERB),
        "morph": type(_morph()).__name__,
    })


def _main() -> None:  # pragma: no cover
    import json
    from matryoshka4.organism.living_graph import get_living_graph
    g = get_living_graph()
    demo = synthesize(["огонь", "вода"], graph=g)
    print(json.dumps(demo, ensure_ascii=False, indent=2))
    print(json.dumps(synthesize(["нагрев", "кипение"], graph=g, intensity=0.92),
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":  # pragma: no cover
    _main()
