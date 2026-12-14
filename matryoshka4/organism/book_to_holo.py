#!/usr/bin/env python3
"""book_to_holo (Г2): книга → тензорные кристаллы tensor_hv в CozoDB.

Конвейер ОТВЕТ-3 (4 шага) в тензорной редакции ОТВЕТ-4 (R10–R13):
  1. морфология (pymorphy3): Субъект = центр R₀, свойства = отпочкования;
  2. аудит Ω₀: status=-1 при cos(Ω₀, hv) < -0.15 (dot ТОЛЬКО int64);
  3. тензорный шаг (формула специалиста, проверена live):
       Ψ_узел = bind(Ψ_род, roll(bind(hv(ось), hv(значение)),
                                 depth*17 + level_z))
     unbind(Ψ_узел, Ψ_род) == roll(...) точно (биполярность (±1)²=1);
     сдвиги depth*17+Z уникальны (366 без коллизий при depth0..60);
  4. созревание ≥15 уникальных осей → archetype_id в living_node;
     стыковка по ЧИСТЫМ ОПЕРАТОРОМ (R12): пары облаков с общим
     (axis_id, level_z, depth) → одинаковый Δ → cos=1.0 > 0.85 →
     macro_union. Порядок: операторы извлекаются ДО compose родителя
     (родитель в момент рождения детей не меняется → Δ точен);
     затем compose_balanced_surprise (gain=2/√N, R13) уплотняет Ψ родителя.

dx/dy/dz — только 3D-проекция для HNSW (R10); tensor_hv — носитель смысла.
Каноны A1: axis_id_of + fibonacci_direction (его32-битный хеш не используем).
"""
from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pymorphy3

try:  # пакетный или плоский импорт (как в probe_harness)
    from .hdc_semantic_space import (bind, compose_with_surprise, hv_int8,
                                     shift, unbind)
    from .holo_universe import (BASIS_AXES, HoloUniverse, axis_id_of,
                                fibonacci_direction)
except ImportError:  # pragma: no cover
    from hdc_semantic_space import (bind, compose_with_surprise, hv_int8,
                                    shift, unbind)
    from holo_universe import (BASIS_AXES, HoloUniverse, axis_id_of,
                               fibonacci_direction)

# Эвристический словарь этажей Бернштейна (B4) — дословно из конвейера
Z_MARKERS = {
    0: {'атом', 'ген', 'клетка', 'молекула', 'днк', 'элемент', 'частица'},
    1: {'свет', 'тепло', 'вода', 'земля', 'ветер', 'сила', 'энергия',
        'движение'},
    2: {'дерево', 'корень', 'плод', 'яблоко', 'лес', 'семя', 'рост',
        'почва', 'природа'},
    3: {'пчела', 'птица', 'животное', 'инстинкт', 'страх', 'боль',
        'привычка'},
    4: {'человек', 'труд', 'община', 'народ', 'машина', 'ремесло',
        'власть', 'закон'},
    5: {'истина', 'долг', 'ненасилие', 'свобода', 'совесть', 'сварадж',
        'гармония', 'благо'},
}

FORK_SCALE = 1e-3        # «1 милли/нано» — визуальный масштаб проекции
ROOT_SPREAD = 10.0       # масштаб 3D-проекции R₀
ANTI_OMEGA = -0.15       # cos(Ω₀, hv) ниже → анти-закон, status = -1
MATURATION_MIN = 15      # ≥15 уникальных осей → архетип (плотность, МГУА)
BRIDGE_MIN_SHARED = 3    # ≥3 общих чистых оператора → macro_union
OPERATOR_COS_MIN = 0.85  # порог тензорного резонанса (ОТВЕТ-4)

_morph = pymorphy3.MorphAnalyzer()
_TOKEN = re.compile(r"[а-яё]+")
_SENTENCE = re.compile(r"[^.!?…]+[.!?…]+")


# ── ШАГ 1: морфологическая сборка ───────────────────────────────────────
def detect_level_z(lemmas: Sequence[str]) -> int:
    """Этаж Z (0..5) по маркерам (B4; при ничьей — меньший индекс,
    как в коде специалиста: «человек»+«долг» → Z4)."""
    scores = {z: 0 for z in range(6)}
    for lem in lemmas:
        for z, words in Z_MARKERS.items():
            if lem in words:
                scores[z] += 1
    best_z = max(scores, key=scores.get)
    return best_z if scores[best_z] > 0 else 4


def split_sentences(text: str) -> List[str]:
    return [s.strip() for s in _SENTENCE.findall(text)
            if len(s.split()) >= 2]


def analyze_sentence(sentence: str
                     ) -> Tuple[Optional[str], List[Tuple[str, str]],
                                List[str]]:
    """→ (субъект в им. падеже | None, [(свойство, РОД)], леммы)."""
    tokens = _TOKEN.findall(sentence.lower())
    if not tokens:
        return None, [], []
    parsed = [_morph.parse(t)[0] for t in tokens]
    lemmas = [p.normal_form for p in parsed]
    subjects = [p.normal_form for p in parsed
                if p.tag.POS == 'NOUN' and p.tag.case == 'nomn']
    props = [(p.normal_form, str(p.tag.POS)) for p in parsed
             if p.tag.POS in ('ADJF', 'VERB', 'INFN')]
    subj = subjects[0] if subjects else None
    return subj, props, lemmas


def basis_axis_for(lemma: str, pos: str) -> str:
    """Эвристика v1: свойство → одна из6 осей базиса (R7)."""
    if lemma in Z_MARKERS[5]:
        return "ось_смысла_и_пользы"
    if lemma in Z_MARKERS[0]:
        return "ось_внутреннего_состава"
    if lemma in Z_MARKERS[2] or lemma in Z_MARKERS[3]:
        return "ось_среды_и_связей"
    if lemma in Z_MARKERS[1]:
        return "ось_времени_и_цикла"
    if pos in ("VERB", "INFN"):
        return "ось_энергии_и_действия"
    return "ось_формы_и_границ"          # ADJF и прочее


# ── ШАГ 2: этический аудит Ω₀ (dot ТОЛЬКО int64) ───────────────────────
def omega_status(prop: str, omega: np.ndarray) -> Tuple[int, float]:
    hv = hv_int8(prop).astype(np.int64)
    cos = float(np.dot(omega.astype(np.int64), hv)) / len(omega)
    return (-1 if cos < ANTI_OMEGA else 1), cos


# ── ШАГ 3: тензорный путь (ОТВЕТ-4, формула специалиста) ────────────────
def tensor_step(parent_psi: np.ndarray, axis: str, value: str,
                depth: int, level_z: int) -> np.ndarray:
    """Ψ_узел = bind(Ψ_род, roll(bind(hv(axis), hv(value)), depth*17+Z))."""
    v = bind(hv_int8(axis), hv_int8(value))
    return bind(parent_psi, shift(v, depth * 17 + level_z))


def pure_operator(child_psi: np.ndarray,
                  parent_psi: np.ndarray) -> np.ndarray:
    """Чистый оператор Δ = unbind(Ψ_узел, Ψ_род) (точно, пока родитель
    не менялся после рождения узла)."""
    return unbind(child_psi, parent_psi)


def _psi_from_bytes(raw: bytes) -> np.ndarray:
    return np.frombuffer(raw, dtype=np.int8).copy()


def sentence_rows(sentence: str, book_id: str, omega: np.ndarray,
                  parent_psi: np.ndarray, parent_depth: int,
                  ) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]],
                             List[Tuple[str, np.ndarray]]]:
    """Фраза → (ROOT-строка, тензорные микросетки, [(оси-контент, R)])."""
    subj, props, lemmas = analyze_sentence(sentence)
    if not subj or not props:
        return None, [], []
    level_z = detect_level_z(lemmas)
    sx, sy, sz = fibonacci_direction(axis_id_of(subj))
    root = {
        "parent_id": "ROOT", "node_id": f"node_{subj}", "prop_name": subj,
        "dx": sx * ROOT_SPREAD, "dy": sy * ROOT_SPREAD,
        "dz": sz * ROOT_SPREAD + level_z * 2.0,
        "scale_factor": 1.0, "box_extent": 0.5, "level_z": level_z,
        "status": 1, "source_book": book_id, "phase_angle": 0.0,
        "tensor_hv": hv_int8(subj), "depth": 0,
    }
    forks: List[Dict[str, Any]] = []
    rolled: List[Tuple[str, np.ndarray]] = []
    child_depth = parent_depth + 1
    for prop, pos in dict.fromkeys(props):      # порядок без дублей
        if prop == subj:
            continue
        status, _cos = omega_status(prop, omega)
        basis = basis_axis_for(prop, pos)
        r = shift(bind(hv_int8(basis), hv_int8(prop)),
                  child_depth * 17 + level_z)
        psi_child = bind(parent_psi, r)
        ux, uy, uz = fibonacci_direction(axis_id_of(prop))
        forks.append({
            "parent_id": f"node_{subj}",
            "node_id": f"prop_{subj}_{prop}", "prop_name": prop,
            "dx": ux, "dy": uy, "dz": uz,
            "scale_factor": FORK_SCALE, "box_extent": 0.05,
            "level_z": level_z, "status": status,
            "source_book": book_id, "phase_angle": 0.0,
            "tensor_hv": psi_child, "depth": child_depth,
        })
        rolled.append((basis, r))
    return root, forks, rolled


# ── ШАГ 4а: созревание архетипов (правило А) ────────────────────────────
def dense_clouds(u: HoloUniverse,
                 min_props: int = MATURATION_MIN) -> List[Tuple[str, int]]:
    return [tuple(r) for r in u.client.run(f"""
        dense_clouds[parent_id, count(axis_id)] :=
            *coord_lattice{{parent_id, axis_id, status: 1}},
            parent_id != 'ROOT'
        ?[parent_id, prop_count] :=
            dense_clouds[parent_id, prop_count],
            prop_count >= {int(min_props)}
        :order -prop_count""")["rows"]]


def _set_archetype_id(u: HoloUniverse, node_id: str) -> None:
    rows = u.client.run(
        "?[image, sense, hdc, lex, energy, archetype_id, polarity] := "
        "*living_node{id: $i, image, sense, hdc, lex, energy, archetype_id, "
        "polarity}", {"i": node_id})["rows"]
    if rows:
        image, sense, hdc, lex, energy, _old, polarity = rows[0]
        vals = [node_id, image, sense, hdc, lex, energy, node_id, polarity]
    else:
        vals = [node_id, "{}", "{}", b"", "{}", 0.5, node_id, 0.0]
    u.client.run(
        "?[id, image, sense, hdc, lex, energy, archetype_id, polarity] "
        "<- $d :put living_node {id => image, sense, hdc, lex, energy, "
        "archetype_id, polarity}", {"d": [vals]})


def mature_archetypes(u: HoloUniverse,
                      min_props: int = MATURATION_MIN) -> List[str]:
    matured = []
    for parent_id, _cnt in dense_clouds(u, min_props):
        _set_archetype_id(u, parent_id)
        matured.append(parent_id)
    return matured


# ── ШАГ 4б: тензорный резонанс — стыковка по чистым операторам ──────────
def bridge_unions(u: HoloUniverse,
                  min_shared: int = BRIDGE_MIN_SHARED
                  ) -> List[Tuple[str, str, int]]:
    """Пары облаков с общими (axis_id, level_z, depth): одинаковый Δ →
    cos(Δ_a, Δ_b) = 1.0 > 0.85 (проверено live) → macro_union."""
    pairs = [tuple(r) for r in u.client.run(f"""
        bridge_candidates[body_a, body_b, shared_axis, z_a, d_a] :=
            *coord_lattice{{parent_id: body_a, axis_id: shared_axis,
            level_z: z_a, depth: d_a, status: 1}},
            *coord_lattice{{parent_id: body_b, axis_id: shared_axis,
            level_z: z_a, depth: d_a, status: 1}},
            body_a != 'ROOT',
            body_b != 'ROOT',
            body_a < body_b
        union_strength[body_a, body_b, count(shared_axis)] :=
            bridge_candidates[body_a, body_b, shared_axis, _, _]
        ?[body_a, body_b, shared_axes_count] :=
            union_strength[body_a, body_b, shared_axes_count],
            shared_axes_count >= {int(min_shared)}
        :order -shared_axes_count""")["rows"]]
    out = []
    for a, b, cnt in pairs:
        axes = [r[0] for r in u.client.run(
            "?[axis_id] := "
            f"*coord_lattice{{parent_id: '{a}', axis_id, status: 1}}, "
            f"*coord_lattice{{parent_id: '{b}', axis_id, status: 1}}")["rows"]]
        members = ([(a, ax, 1.0) for ax in axes]
                   + [(b, ax, 1.0) for ax in axes])
        u.put_union(f"bridge::{a}::{b}", f"Мост {a} ↔ {b}", members)
        out.append((a, b, cnt))
    return out


# ── конвейер целиком ────────────────────────────────────────────────────
def grow_book(db_path: str, chunks: Sequence[str], book_id: str,
              ) -> Dict[str, Any]:
    """4 шага конвейера: разбор → тензорные отпочкования → резонанс →
    созревание → уплотнение родителей (√N)."""
    u = HoloUniverse(db_path)
    u.ensure_schema()                 # схема (+tensor_hv) +6 осей базиса
    u.seed_core_genome()
    omega = u.core_crystal()

    # состояние родителей: node_id → (Ψ, depth); из существующих строк
    roots = {r[0]: (_psi_from_bytes(r[1]), int(r[2])) for r in u.client.run(
        "?[node_id, tensor_hv, depth] := *coord_lattice{parent_id: 'ROOT', "
        "node_id, tensor_hv, depth}")["rows"]}
    existing = {r[0] for r in u.client.run(
        "?[node_id] := *coord_lattice{node_id}")["rows"]}

    new_rows: List[Dict[str, Any]] = []
    reinforce: Dict[str, List[Tuple[str, np.ndarray]]] = {}
    sentences = reinforced = 0
    for text in chunks:
        for sent in split_sentences(text):
            sentences += 1
            subj, props, _lem = analyze_sentence(sent)
            if not subj or not props:
                continue
            node = f"node_{subj}"
            if node in roots:
                psi, depth = roots[node]
            else:
                psi, depth = hv_int8(subj), 0
                roots[node] = (psi, depth)
            root_row, forks, rolled = sentence_rows(
                sent, book_id, omega, psi, depth)
            if root_row and node not in existing:
                existing.add(node)
                new_rows.append(root_row)
            for row in forks:
                if row["node_id"] in existing:
                    reinforced += 1       # гейт: дубль без новой записи
                    continue
                existing.add(row["node_id"])
                new_rows.append(row)
                reinforce.setdefault(node, []).append(
                    (row["prop_name"], _psi_from_bytes(
                        bytes(row["tensor_hv"]))))
    written = u.put_lattice_batch(new_rows) if new_rows else 0

    # операторы извлекаются ДО compose (родитель в момент рождения стабилен)
    unions = bridge_unions(u)
    matured = mature_archetypes(u)

    # R13: уплотнение макро-кристаллов родителей (gain=2/√N)
    for node, _kids in reinforce.items():
        # novelty = свёрнутый вклад детей: пересчитываем через чистые R
        rows = u.client.run(
            "?[tensor_hv] := *coord_lattice{parent_id: 'ROOT', "
            "node_id: $n, tensor_hv}", {"n": node})["rows"]
        if not rows:
            continue
        psi = _psi_from_bytes(rows[0][0])
        # детерминированное уплотнение: novelty = бандл детских Ψ
        kids_psi = [k for _b, k in _kids]
        novelty = np.sign(np.sum([k.astype(np.int64) for k in kids_psi],
                                 axis=0)).astype(np.int8)
        novelty[novelty == 0] = 1
        psi, _s = compose_with_surprise(
            psi, novelty.astype(np.float64),
            gain=2.0 / math.sqrt(len(kids_psi)))
        _write_root_psi(u, node, psi)

    clouds = u.client.run("""
        c[parent_id, count(node_id)] :=
            *coord_lattice{parent_id, node_id, status: 1},
            parent_id != 'ROOT'
        ?[parent_id, cnt] := c[parent_id, cnt] :order -cnt""")["rows"]
    top5 = [(p, int(n)) for p, n in clouds[:5]]
    return {
        "book_id": book_id, "sentences": sentences,
        "rows_written": written, "reinforced": reinforced,
        "clouds": len(clouds), "top5": top5,
        "matured": matured, "unions": unions,
    }


def _write_root_psi(u: HoloUniverse, node_id: str, psi: np.ndarray) -> None:
    row = u.client.run(
        "?[axis_id, local_vec, dx, dy, dz, scale_factor, box_extent, "
        "level_z, status, source_book, phase_angle, depth] := "
        "*coord_lattice{parent_id: 'ROOT', node_id: $n, axis_id, local_vec, "
        "dx, dy, dz, scale_factor, box_extent, level_z, status, source_book, "
        "phase_angle, depth}", {"n": node_id})["rows"]
    if not row:
        return
    (axis_id, local_vec, dx, dy, dz, sf, be, lz, st, sb, pa,
     depth) = row[0]
    psi_i8 = np.sign(psi).astype(np.int8)
    psi_i8[psi_i8 == 0] = 1
    u.client.run(
        "?[parent_id, node_id, axis_id, local_vec, dx, dy, dz, "
        "scale_factor, box_extent, level_z, status, source_book, "
        "phase_angle, tensor_hv, depth, valid_at] <- $d :put coord_lattice "
        "{parent_id, node_id => axis_id, local_vec, dx, dy, dz, "
        "scale_factor, box_extent, level_z, status, source_book, "
        "phase_angle, tensor_hv, depth, valid_at}",
        {"d": [["ROOT", node_id, axis_id, local_vec, dx, dy, dz, sf, be,
                lz, st, sb, pa, psi_i8.tobytes(), int(depth), "ASSERT"]]})


def book_chunks(db_path: str, title_like: str) -> Tuple[str, List[str]]:
    """→ (book_id, чанки текста) по названию книги из живой базы."""
    u = HoloUniverse(db_path)
    books = u.client.run("?[id, title] := *book{id, title}")["rows"]
    hit = [bid for bid, title in books
           if title_like.lower() in (title or "").lower()]
    if not hit:
        raise KeyError(f"книга «{title_like}» не найдена "
                       f"(есть: {[t for _, t in books]})")
    book_id = hit[0]
    chunks = [r[0] for r in u.client.run(
        "?[text] := *book_chunk{book_id: $b, text}",
        {"b": book_id})["rows"]]
    return book_id, chunks


def run_on_book(db_path: str, title_like: str) -> Dict[str, Any]:
    """Точка входа: книга из базы → тензорный конвейер → статистика."""
    book_id, chunks = book_chunks(db_path, title_like)
    return grow_book(db_path, chunks, book_id)


if __name__ == "__main__":  # pragma: no cover
    import argparse
    import json
    ap = argparse.ArgumentParser(description="book_to_holo: книга → тензоры")
    ap.add_argument("--db", required=True, help="путь к living.db")
    ap.add_argument("--book", required=True, help="подстрока названия книги")
    args = ap.parse_args()
    print(json.dumps(run_on_book(args.db, args.book),
                     ensure_ascii=False, indent=2))
