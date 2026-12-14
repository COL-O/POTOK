#!/usr/bin/env python3
"""speech_unroll (ОТВЕТ-4, шаг 5): генерация речи как развёртка кристалла.

Дословно из письма специалиста:
  «Ответ рождается как послойная проекция найденного тензорного образа
    на линию языка (по уровням Бернштейна и модели "Смысл ⇔ Текст"
    Мельчука):
     1. Сначала из объёма считывается высший инвариант (Z=5, суть закона).
     2. Затем — природный мост (Z=1..2, наглядный образ из природы,
        который делает мысль осязаемой).
     3. И только на выходе словарь лексических функций Мельчука
        (Magn, Oper1) и морфология превращают этот срез объёма в точную,
        живую русскую фразу.»

Приоритет этажей (B4, Z_MARKERS): инвариант — Z5 → маркер Z5 → высший
доступный этаж; мост — Z1..2 → Z3 (живая природа) → маркеры природы →
любое существительное. Шаблоны фраз проверены живьём на pymorphy3:
  NOUN  «Англичанин — победа через рощу.»
  ADJF  «Мир — могущественный через борьбу.»
  INFN  «Ганди думает через борьбу.»
  Oper1 «Ганди окажет помощь общине.»
  Magn  «… через гробовую тишину.» (открывается при intensity ≥ 0.85)

Запуск:
  python3 -m organism.speech_unroll --db <living.db> --subject ганди
"""
from __future__ import annotations

import argparse
import json
import re
from typing import Any, Dict, List, Optional, Tuple

import pymorphy3

try:  # пакетный или плоский импорт (как в book_to_holo)
    from .holo_universe import HoloUniverse
    from .book_to_holo import MATURATION_MIN, Z_MARKERS
    from .style_synth import LF_TABLE, MAGN_GATE, apply_lf
except ImportError:  # pragma: no cover
    from holo_universe import HoloUniverse
    from book_to_holo import MATURATION_MIN, Z_MARKERS
    from style_synth import LF_TABLE, MAGN_GATE, apply_lf

_morph = pymorphy3.MorphAnalyzer()

# кадры Oper1 (словарь Мельчука): предложный падеж моста по глаголу
# «внимание обратить НА что» / «опасность представить ДЛЯ кого» /
# «помощь оказать КОМУ»
_OPER1_CASE = {
    "внимание": ("на", "accs"),
    "помощь": (None, "datv"),
    "приказ": (None, "datv"),
    "опасность": ("для", "gent"),
    "влияние": ("на", "accs"),
}
_POS_RANK = {"NOUN": 0, "ADJF": 1, "INFN": 2, "VERB": 3}
_NATURE = Z_MARKERS[1] | Z_MARKERS[2]


def _parse(word: str):
    return _morph.parse(word)[0]


def _pos(word: str) -> str:
    return str(_parse(word).tag.POS or "")


def _inflect(word: str, *tags: str) -> str:
    p = _parse(word)
    got = p.inflect(set(tags))
    return got.word if got else word


def _agree_adj(adj: str, ref: str, case: str) -> str:
    """Согласовать прилагательное с опорным словом в падеже."""
    p, r = _parse(adj), _parse(ref)
    tags = set(p.tag.grammemes) | {case}
    tags |= set(r.tag.grammemes) & {"masc", "femn", "neut", "sing", "plur"}
    got = p.inflect(tags)
    return got.word if got else adj


def _verb3(word: str) -> str:
    """Глагол в 3-м лице ед. ч. (для INFN-инварианта и Oper1)."""
    p = _parse(word)
    got = p.inflect({"3per", "sing"})
    return got.word if got else word


# ── чтение объёма: этажи образа ────────────────────────────────────────
def image_levels(u: HoloUniverse, node_id: str) -> Dict[int, List[Tuple[str, int]]]:
    """Дети узла по этажам: {level_z: [(lemma, счёт), ...]}.

    Текст оси берётся из axis_atlas (ключ — lemma свойства).
    """
    rows = u.client.run(
        "pz[level_z, axis_id, count(node_id)] := "
        "*coord_lattice{parent_id: $p, node_id, level_z, axis_id, "
        "status: 1} "
        "?[level_z, axis_id, n] := pz[level_z, axis_id, n]",
        {"p": node_id})["rows"]
    out: Dict[int, List[Tuple[str, int]]] = {}
    for level_z, axis_id, n in rows:
        got = u.client.run(
            "?[prop_name] := *axis_atlas{axis_id: $a, prop_name}",
            {"a": int(axis_id)})["rows"]
        name = str(got[0][0]) if got else f"axis_{axis_id}"
        out.setdefault(int(level_z), []).append((name, int(n)))
    for z in out:
        out[z].sort(key=lambda t: (-t[1], t[0]))
    return out


def _ranked(cands: List[Tuple[str, int]]) -> List[Tuple[str, int]]:
    """NOUN → ADJF → INFN → прочее; по убыванию счётчика, затем по алфавиту."""
    return sorted(cands, key=lambda t: (_POS_RANK.get(_pos(t[0]), 9),
                                        -t[1], t[0]))


def pick_invariant(levels: Dict[int, List[Tuple[str, int]]]
                   ) -> Tuple[Optional[str], Optional[int], str]:
    """Высший инвариант: Z5 → маркер Z5 → высший доступный этаж."""
    c5 = levels.get(5) or []
    if c5:
        return (*_ranked(c5)[0][:1], 5, "Z5")
    marked = [(w, n) for z, lst in levels.items() for w, n in lst
              if w in Z_MARKERS[5]]
    if marked:
        return (*_ranked(marked)[0][:1], 5, "маркер Z5")
    for z in sorted(levels, reverse=True):
        if levels[z]:
            return (*_ranked(levels[z])[0][:1], z, f"Z{z} (Z5 слоя нет)")
    return None, None, "нет данных"


def pick_bridge(levels: Dict[int, List[Tuple[str, int]]],
                exclude: Optional[str] = None
                ) -> Tuple[Optional[str], Optional[int], str]:
    """Природный мост: Z1..2 → Z3 → маркеры природы → любое существительное."""
    def nouns(cands: List[Tuple[str, int]]) -> List[Tuple[str, int]]:
        out = [(w, n) for w, n in cands if _pos(w) == "NOUN" and w != exclude]
        return _ranked(out)

    low = nouns(levels.get(1, []) + levels.get(2, []))
    if low:
        return low[0][0], 1, "Z1..2"
    mid = nouns(levels.get(3, []))
    if mid:
        return mid[0][0], 3, "Z3 (природа)"
    marked = nouns([(w, n) for z, lst in levels.items() for w, n in lst
                    if w in _NATURE])
    if marked:
        return marked[0][0], 2, "маркер природы"
    any_noun = nouns([t for lst in levels.values() for t in lst])
    if any_noun:
        return any_noun[0][0], None, "любое существительное"
    return None, None, "нет существительных"


# ── сборка фразы: LF Мельчука + морфология ─────────────────────────────
def _bridge_acc(bridge: str, intensity: Optional[float]) -> str:
    """Мост в вин. падеже; Magn (≥ MAGN_GATE) усиливает образ."""
    acc = _inflect(bridge, "accs")
    magn = apply_lf(bridge, "Magn", intensity)
    if not magn.get("applied"):
        return acc
    word = str(magn["word"])
    p = _parse(word)
    if p.tag.POS == "NOUN":
        return _inflect(word, "accs")
    if p.tag.POS == "ADJF":
        return f"{_agree_adj(word, bridge, 'accs')} {acc}"
    return acc


def _assemble(subject: str, invariant: Optional[str], inv_pos: str,
              bridge: Optional[str], intensity: Optional[float],
              ) -> Tuple[str, str]:
    """→ (фраза, как собрана). Шаблоны проверены живьём (см. докстринг)."""
    if invariant and invariant in LF_TABLE.get("Oper1", {}) and inv_pos == "NOUN":
        verb = _verb3(LF_TABLE["Oper1"][invariant])
        inv_acc = _inflect(invariant, "accs")
        prep, case = _OPER1_CASE.get(invariant, (None, "datv"))
        if bridge:
            b = _inflect(bridge, case)
            obj = f"{prep} {b}" if prep else b
        else:
            obj = ""
        core = f"{subject} {verb} {inv_acc}".rstrip()
        if obj:
            core = f"{core} {obj}"
        return _finish(core), f"Oper1 {invariant}→{verb}"
    if invariant and inv_pos == "ADJF":
        core = f"{subject} — {_agree_adj(invariant, subject, 'nomn')}"
    elif invariant and inv_pos == "INFN":
        v = _verb3(invariant)
        core = (f"{subject} {v}" if v != invariant
                else f"{subject} — {invariant}")
    elif invariant:
        core = f"{subject} — {_inflect(invariant, 'nomn')}"
    else:
        core = subject
    if bridge:
        core = f"{core} через {_bridge_acc(bridge, intensity)}"
    return _finish(core), f"шаблон {inv_pos or 'нет инварианта'}"


def _finish(core: str) -> str:
    core = core.strip()
    return core[0].upper() + core[1:] + "."


# ── шаг 5 целиком ──────────────────────────────────────────────────────
def unroll_speech(u: HoloUniverse, subject: str,
                  intensity: Optional[float] = None) -> Dict[str, Any]:
    """Послойная развёртка образа → живая русская фраза (ОТВЕТ-4).

    subject — lemma («ганди») или node_id («node_ганди»).
    """
    node_id = subject if subject.startswith("node_") else f"node_{subject}"
    lemma = node_id[len("node_"):]
    root = u.client.run(
        "?[level_z] := *coord_lattice{parent_id: 'ROOT', node_id: $n, "
        "level_z}", {"n": node_id})["rows"]
    if not root:
        raise KeyError(f"узел {node_id} не найден в coord_lattice")
    levels = image_levels(u, node_id)
    n_children = sum(n for lst in levels.values() for _w, n in lst)
    if intensity is None:
        intensity = min(1.0, n_children / float(MATURATION_MIN))
    steps: List[str] = []

    # 1. высший инвариант (Z=5)
    inv, inv_floor, inv_how = pick_invariant(levels)
    steps.append(f"инвариант: {inv_how} → {inv}")

    # 2. природный мост (Z=1..2)
    bridge, br_floor, br_how = pick_bridge(levels, exclude=inv)
    steps.append(f"природный мост: {br_how} → {bridge}")

    # 3. LF (Magn/Oper1) + морфология → фраза
    inv_pos = _pos(inv) if inv else ""
    phrase, how = _assemble(lemma, inv, inv_pos, bridge, intensity)
    steps.append(f"LF+морф: {how}; intensity={intensity:.2f} "
                 f"(Magn-гейт {MAGN_GATE})")
    return {
        "subject": lemma,
        "node_id": node_id,
        "invariant": inv,
        "invariant_floor": inv_floor,
        "bridge": bridge,
        "bridge_floor": br_floor,
        "intensity": round(float(intensity), 3),
        "children": n_children,
        "phrase": phrase,
        "steps": steps,
    }


def unroll_many(u: HoloUniverse, subjects: List[str]) -> List[Dict[str, Any]]:
    out = []
    for s in subjects:
        try:
            out.append(unroll_speech(u, s))
        except KeyError:
            continue
    return out


# ── CLI ────────────────────────────────────────────────────────────────
if __name__ == "__main__":  # pragma: no cover
    ap = argparse.ArgumentParser(description="speech_unroll: шаг 5 (ОТВЕТ-4)")
    ap.add_argument("--db", required=True, help="путь к living.db")
    ap.add_argument("--subject", required=True, help="lemma или node_id")
    ap.add_argument("--intensity", type=float, default=None)
    args = ap.parse_args()
    u = HoloUniverse(args.db)
    u.ensure_schema()
    print(json.dumps(unroll_speech(u, args.subject, args.intensity),
                     ensure_ascii=False, indent=1))
