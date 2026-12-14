#!/usr/bin/env python3
"""Единая координатная база образов (Г1, план C1 — блок 1: схема).

Решения по вопросам A1–C3 (docs/notes/ОТВЕТ-НА-ВОПРОСЫ-ПАЧКА-01-14.md):
  A1 — канон осей: hv_int8(prop_name); axis_atlas с КЛЮЧОМ prop_name
       (коллизии исключены на уровне ключа); axis_id — информационный
       хеш от hv_int8, направление u — сфера Фибоначчи от axis_id.
  A2 — coord_lattice (parent_id, scale_factor, box_extent, source_book,
       phase_angle, Validity); записи — батчами (500–2000 строк :put).
  A3 — living_node += archetype_id, polarity (миграция с копией данных).
  A4 — living_edge += level_z (default -1 = этаж не назначен).
  A5 — Validity — только в coord_lattice (живые таблицы не трогаем).
  A6 — этажи Бернштейна Z=0..5 (0 = микромир/ДНК).
  A7 — бэкенд sqlite, как во всём проекте.
  HNSW — индекс macro_idx с фильтром parent_id == 'ROOT' (проверено живьём
       на pycozo 0.7.6): макро-объекты не смешиваются с микро-сдвигами.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pycozo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism.hdc_semantic_space import hv_int8  # noqa: E402

# Пакетная запись (решение специалиста: батчи500–2000 строк одним :put)
BATCH_SIZE = 1000
AXIS_MOD = 10_000
_LEVEL_MIN, _LEVEL_MAX = 0, 5  # A6: Z=0..5
_LEGACY_LEVEL = -1  # level_z не назначен (существующие рёбра)

# Пороги, замороженные ответом специалиста №2 (R1–R3, ОТВЕТ-2-КАЛИБРОВКА)
OMEGA_RECOG_MIN = 0.15    # узнавание Ω₀: cos(Ω, закон) >= 0.15 (R2)
OMEGA_DAMAGED_MIN = 0.05  # живучесть: Ω с30% потерь >= 0.05 = 5σ (R3)

_COORD_LATTICE = """
:create coord_lattice {
    parent_id: String, node_id: String, axis_id: Int =>
    local_vec: <F32; 3>, dx: Float, dy: Float, dz: Float,
    scale_factor: Float, box_extent: Float, level_z: Int, status: Int,
    source_book: String, phase_angle: Float, valid_at: Validity
}"""

_AXIS_ATLAS = """
:create axis_atlas {
    prop_name: String =>
    axis_id: Int, ux: Float, uy: Float, uz: Float,
    level_z: Int, complement_prop: String
}"""

_MACRO_UNION = """
:create macro_union {
    union_id: String, member_body_id: String =>
    union_title: String, contact_axis_id: Int, synergy_power: Float
}"""

# B1 «Кристалл Ядра»: Ω₀ — нестираемая база законов (СООБЩЕНИЕ-02, п.67).
# Гипервектор НЕ хранится: hv = hv_int8(entry_id) — производный канон A1.
_CORE_GENOME_OLD = """
:create core_genome {
    entry_id: String =>
    kind: String, title: String, text: String, author: String,
    polarity: Float, source: String, created_at: String
}"""

# R5: level_z — этаж Бернштейна архетипа (Z=0..5, −1 = не назначен)
_CORE_GENOME = """
:create core_genome {
    entry_id: String =>
    kind: String, title: String, text: String, author: String,
    polarity: Float, source: String, created_at: String, level_z: Int
}"""

_PROBE_CORE = "?[entry_id, level_z] := *core_genome{entry_id, level_z}"

# Первая ручная закладка (B1: «вручную —20–30, остальное парсером»).
# Источники: Ганди — цитаты из «Хинд Сварадж» (living.db, book_chunk);
# природа — проектные формулировки по трудам (СООБЩЕНИЕ-02, п.67);
# основания проекта — наши документы. Архетипы добираются с пробами.
CORE_GENOME_SEED: List[Dict[str, Any]] = [
    # ——— этический компас (Ганди, «Хинд Сварадж», пер. Адаменко) ———
    {"entry_id": "law_ahimsa", "kind": "law", "title": "Ахимса",
     "text": "Неделание зла и непротивление злу насилием.",
     "author": "Ганди", "polarity": 1.0, "source": "manually_created"},
    {"entry_id": "law_nenasilie_sila", "kind": "law",
     "title": "Ненасилие — сила души",
     "text": "Ненасилие — закон жизни: идущий им идёт путём любви и правды; "
             "это сила души, а не слабость.",
     "author": "Ганди", "polarity": 1.0, "source": "manually_created"},
    # ——— законы природы (формулировки проектные, по трудам) ———
    {"entry_id": "law_vernad_biosphere", "kind": "law",
     "title": "Биосфера",
     "text": "Биосфера — живое вещество планеты; мысль входит в "
             "геологические процессы через живое.",
     "author": "Вернадский", "polarity": 1.0, "source": "manually_created"},
    {"entry_id": "law_vernad_noosphere", "kind": "law",
     "title": "Ноосфера",
     "text": "Ноосфера — оболочка разума, вырастающая из биосферы "
             "и преобразующая планету.",
     "author": "Вернадский", "polarity": 1.0, "source": "manually_created"},
    {"entry_id": "law_bogdanov_tectology", "kind": "law",
     "title": "Тектология",
     "text": "Всякая организация есть координация; дезорганизация — "
             "её отрицание.",
     "author": "Богданов", "polarity": 1.0, "source": "manually_created"},
    {"entry_id": "law_kuznetsov_cognizable", "kind": "law",
     "title": "Познаваемость законов",
     "text": "Законы природы познаваемы и едины в своём действии.",
     "author": "Кузнецов", "polarity": 1.0, "source": "manually_created"},
    # ——— основания проекта (наши документы) ———
    {"entry_id": "law_hdc_orthogonality", "kind": "law",
     "title": "Квазиортогональность",
     "text": "Случайные образы в D=10000 не мешают друг другу "
             "(≈50% совпадения бит).",
     "author": "СООБЩЕНИЕ-02", "polarity": 1.0, "source": "manually_created"},
    {"entry_id": "law_links_over_weights", "kind": "law",
     "title": "Связи важнее весов",
     "text": "Смысл живёт в связях, а не в весах.",
     "author": "КОНЦЕПТ-НАНО-НЕЙРОСЕТИ", "polarity": 1.0,
     "source": "manually_created"},
    {"entry_id": "law_honest_unknown", "kind": "law",
     "title": "Честное «не знаю»",
     "text": "Честное «не знаю» вместо вранья.",
     "author": "троичность Брусенцова", "polarity": 1.0,
     "source": "manually_created"},
    {"entry_id": "law_no_skip_modules", "kind": "law",
     "title": "Полнота концепта",
     "text": "Пропуск любого модуля = неполноценный проект.",
     "author": "КОНЦЕПТ-НАНО-НЕЙРОСЕТИ", "polarity": 1.0,
     "source": "manually_created"},
    # ——— архетипы: скелет специалиста №2 (R5) —24 по4 на этаж Z=0..5 ———
    {"entry_id": "arch_apple", "kind": "archetype", "title": "Яблоко",
     "text": "Инвариант класса: плод дерева, наличие семян, съедобная мякоть, "
             "форма с углублением.",
     "author": "СООБЩЕНИЕ-11", "polarity": 1.0, "source": "manually_created",
     "level_z": 2},
    # Z=0 — микромир и материя
    {"entry_id": "arch_atom_element", "kind": "archetype",
     "title": "Атом-элемент", "text": "Вещество/структура.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 0},
    {"entry_id": "arch_dna_code", "kind": "archetype",
     "title": "ДНК-код", "text": "Носитель наследственности/информации.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 0},
    {"entry_id": "arch_wave_field", "kind": "archetype",
     "title": "Волна-поле", "text": "Колебание/энергия.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 0},
    {"entry_id": "arch_crystal_lattice", "kind": "archetype",
     "title": "Кристаллическая решётка", "text": "Устойчивый порядок.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 0},
    # Z=1 — стихии и физика среды
    {"entry_id": "arch_sun_star", "kind": "archetype",
     "title": "Солнце-звезда", "text": "Источник энергии/света.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 1},
    {"entry_id": "arch_water_flow", "kind": "archetype",
     "title": "Вода-поток", "text": "Среда/поток/адаптация.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 1},
    {"entry_id": "arch_soil_earth", "kind": "archetype",
     "title": "Почва-земля", "text": "Опора/питание/накопление.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 1},
    {"entry_id": "arch_wind_atmosphere", "kind": "archetype",
     "title": "Ветер-атмосфера", "text": "Перенос/внешнее давление.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 1},
    # Z=2 — живая природа и растения
    {"entry_id": "arch_tree", "kind": "archetype",
     "title": "Дерево", "text": "Вертикаль/корни-крона/устойчивость.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 2},
    {"entry_id": "arch_mycorrhiza", "kind": "archetype",
     "title": "Микориза", "text": "Скрытая сеть обмена/симбиоз.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 2},
    {"entry_id": "arch_seed", "kind": "archetype",
     "title": "Семя", "text": "Свёрнутый потенциал роста.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 2},
    # Z=3 — живые организмы и поведение
    {"entry_id": "arch_bee_insect", "kind": "archetype",
     "title": "Пчела-насекомое", "text": "Опылитель/коллективный труд.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 3},
    {"entry_id": "arch_bird_flock", "kind": "archetype",
     "title": "Птичья стая", "text": "Согласованное движение/ритм.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 3},
    {"entry_id": "arch_root_system", "kind": "archetype",
     "title": "Корневая система", "text": "Питание и удержание в кризис.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 3},
    {"entry_id": "arch_immune_barrier", "kind": "archetype",
     "title": "Иммунный барьер", "text": "Защита границ/фильтр чужого.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 3},
    # Z=4 — человек, труд и общество
    {"entry_id": "arch_artisan_creator", "kind": "archetype",
     "title": "Мастер-создатель", "text": "Мастер/селекционер/созидатель.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 4},
    {"entry_id": "arch_community_artel", "kind": "archetype",
     "title": "Община-артель", "text": "Община/взаимопомощь.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 4},
    {"entry_id": "arch_tool_craft", "kind": "archetype",
     "title": "Инструмент-ремесло", "text": "Инструмент/усилитель человека.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 4},
    {"entry_id": "arch_book_knowledge", "kind": "archetype",
     "title": "Книга-знание", "text": "Передача опыта во времени.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 4},
    # Z=5 — высшие законы и смыслы
    {"entry_id": "arch_harmony_sarvodaya", "kind": "archetype",
     "title": "Гармония-Сарводая", "text": "Благо для всех/баланс.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 5},
    {"entry_id": "arch_truth_satyagraha", "kind": "archetype",
     "title": "Истина-Сатьяграха", "text": "Истина/непротиворечивость.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 5},
    {"entry_id": "arch_bridge_ingression", "kind": "archetype",
     "title": "Мост-ингрессия", "text": "Связующее звено Богданова.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 5},
    {"entry_id": "arch_cycle_renewal", "kind": "archetype",
     "title": "Цикл-обновление", "text": "Круговорот и эволюция.",
     "author": "специалист (скелет24)", "polarity": 1.0,
     "source": "manually_created", "level_z": 5},
]

_HNSW_MACRO = """
::hnsw create coord_lattice:macro_idx {
    dim: 3, m: 32, dtype: F32, fields: [local_vec], distance: L2,
    ef_construction: 100, filter: parent_id == 'ROOT'
}"""

# Пробы полей: если запрос проходит — расширение уже есть, миграция не нужна
_PROBE_NODE = "?[id, archetype_id] := *living_node{id, archetype_id}"
_PROBE_EDGE = "?[src, level_z] := *living_edge{src, level_z}"

_LIVING_NODE_NEW = """
:create living_node {id: String => image: String, sense: String, hdc: Bytes,
    lex: String, energy: Float, archetype_id: String, polarity: Float}"""
_LIVING_EDGE_NEW = """
:create living_edge {src: String, field: String, dst: String => status: Int,
    t_scale: String, p_scale: String, e_scale: String, w: Float,
    last_used: Float, hits: Int, level_z: Int}"""

_LIVING_NODE_OLD = ["id", "image", "sense", "hdc", "lex", "energy"]
_LIVING_EDGE_OLD = ["src", "field", "dst", "status", "t_scale", "p_scale",
                    "e_scale", "w", "last_used", "hits"]

_GOLDEN_ANGLE = math.pi * (3.0 - math.sqrt(5.0))


def axis_id_of(prop_name: str) -> int:
    """Информационный идентификатор оси из канонического hv_int8 (A1).

    Уникальность направления и семантики гарантируется КЛЮЧОМ prop_name
    в axis_atlas; axis_id — детерминированный хеш от того же hv_int8,
    что и весь HDC-слой (никакого sha256 параллельно). Берём20 старших
    битов образа (±1 → биты): 2^20 комбинаций, затем mod10000.
    """
    hv = hv_int8(prop_name)
    bits = (hv[:20] > 0).astype(np.int64)
    value = int(bits @ (1 << np.arange(20, dtype=np.int64)))
    return value % AXIS_MOD


def fibonacci_direction(axis_id: int) -> Tuple[float, float, float]:
    """Единичный вектор направления оси на сфере Фибоначчи (от axis_id)."""
    z = 1.0 - (2.0 * axis_id + 1.0) / AXIS_MOD
    r_xy = math.sqrt(max(0.0, 1.0 - z * z))
    theta = axis_id * _GOLDEN_ANGLE
    return (r_xy * math.cos(theta), r_xy * math.sin(theta), z)


def _chunks(rows: Sequence[List[Any]], size: int = BATCH_SIZE):
    for i in range(0, len(rows), size):
        yield rows[i:i + size]


class HoloUniverse:
    """Схема единой координатной базы образов поверх living.db."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self.client = pycozo.Client("sqlite", db_path, dataframe=False)

    # ── схема ────────────────────────────────────────────────────────────
    def _try(self, stmt: str) -> bool:
        try:
            self.client.run(stmt)
            return True
        except Exception:
            return False

    def _has_field(self, probe: str) -> bool:
        try:
            self.client.run(probe)
            return True
        except Exception:
            return False

    def _relation_exists(self, rel: str, sample_col: str) -> bool:
        """Есть ли отношение в базе (отличает «нет таблицы» от «нет поля»)."""
        try:
            self.client.run(f"?[{sample_col}] := *{rel}{{{sample_col}}}")
            return True
        except Exception:
            return False

    def ensure_schema(self) -> Dict[str, Any]:
        """Идемпотентное создание схемы Г1 (+ миграция живых таблиц)."""
        info: Dict[str, Any] = {"created": [], "migrated": []}

        for name, stmt in (("coord_lattice", _COORD_LATTICE),
                           ("axis_atlas", _AXIS_ATLAS),
                           ("macro_union", _MACRO_UNION)):
            if self._try(stmt):
                info["created"].append(name)

        # A3: living_node += archetype_id, polarity
        # (свежая база — сразу новая схема; старая без полей — миграция)
        if not self._relation_exists("living_node", "id"):
            if self._try(_LIVING_NODE_NEW):
                info["created"].append("living_node")
        elif not self._has_field(_PROBE_NODE):
            self._migrate_node()
            info["migrated"].append("living_node")
        # A4: living_edge += level_z
        if not self._relation_exists("living_edge", "src"):
            if self._try(_LIVING_EDGE_NEW):
                info["created"].append("living_edge")
        elif not self._has_field(_PROBE_EDGE):
            self._migrate_edge()
            info["migrated"].append("living_edge")

        # B1/R5: core_genome (+level_z — этаж архетипа)
        if not self._relation_exists("core_genome", "entry_id"):
            if self._try(_CORE_GENOME):
                info["created"].append("core_genome")
        elif not self._has_field(_PROBE_CORE):
            self._migrate_core()
            info["migrated"].append("core_genome")

        if self._try(_HNSW_MACRO):
            info["created"].append("coord_lattice:macro_idx")
        return info

    def _migrate_core(self) -> None:
        """Добавляет level_z в core_genome, сохраняя записи (R5)."""
        tmp = "mig_holo_core_genome"
        self._try(f"::remove {tmp}")
        self._try(_CORE_GENOME.replace("core_genome", tmp, 1))
        cols = ["entry_id", "kind", "title", "text", "author", "polarity",
                "source", "created_at"]
        binds = ", ".join(cols)
        data = self.client.run(f"?[{binds}] := *core_genome{{{binds}}}")["rows"]
        full = cols + ["level_z"]
        full_binds = ", ".join(full)
        enriched = [list(r) + [_LEGACY_LEVEL] for r in data]
        for chunk in _chunks(enriched):
            self.client.run(
                f"?[{full_binds}] <- $d :put {tmp}{{{full_binds}}}",
                {"d": chunk})
        self.client.run("::remove core_genome")
        self.client.run(_CORE_GENOME)
        for chunk in _chunks(enriched):
            self.client.run(
                f"?[{full_binds}] <- $d :put core_genome{{{full_binds}}}",
                {"d": chunk})
        self._try(f"::remove {tmp}")

    def _migrate_node(self) -> None:
        """Добавляет archetype_id/polarity в living_node, сохраняя данные."""
        tmp = "mig_holo_living_node"
        self._try(f"::remove {tmp}")
        self._try(_LIVING_NODE_NEW.replace("living_node", tmp, 1))
        cols = list(_LIVING_NODE_OLD)
        binds = ", ".join(cols)
        data = self.client.run(f"?[{binds}] := *living_node{{{binds}}}")["rows"]
        full = cols + ["archetype_id", "polarity"]
        full_binds = ", ".join(full)
        enriched = [list(r) + ["", 0.0] for r in data]
        for chunk in _chunks(enriched):
            self.client.run(
                f"?[{full_binds}] <- $d :put {tmp}{{{full_binds}}}",
                {"d": chunk})
        self.client.run("::remove living_node")
        self.client.run(_LIVING_NODE_NEW)
        for chunk in _chunks(enriched):
            self.client.run(
                f"?[{full_binds}] <- $d :put living_node{{{full_binds}}}",
                {"d": chunk})
        self._try(f"::remove {tmp}")

    def _migrate_edge(self) -> None:
        """Добавляет level_z в living_edge, сохраняя данные."""
        tmp = "mig_holo_living_edge"
        self._try(f"::remove {tmp}")
        self._try(_LIVING_EDGE_NEW.replace("living_edge", tmp, 1))
        cols = list(_LIVING_EDGE_OLD)
        binds = ", ".join(cols)
        data = self.client.run(f"?[{binds}] := *living_edge{{{binds}}}")["rows"]
        full = cols + ["level_z"]
        full_binds = ", ".join(full)
        enriched = [list(r) + [_LEGACY_LEVEL] for r in data]
        for chunk in _chunks(enriched):
            self.client.run(
                f"?[{full_binds}] <- $d :put {tmp}{{{full_binds}}}",
                {"d": chunk})
        self.client.run("::remove living_edge")
        self.client.run(_LIVING_EDGE_NEW)
        for chunk in _chunks(enriched):
            self.client.run(
                f"?[{full_binds}] <- $d :put living_edge{{{full_binds}}}",
                {"d": chunk})
        self._try(f"::remove {tmp}")

    # ── атлас осей (A1) ─────────────────────────────────────────────────
    def register_axis(self, prop_name: str, level_z: int,
                      complement_prop: str = "") -> Dict[str, Any]:
        """Регистрирует ось свойства (канон hv_int8, ключ — prop_name)."""
        if not prop_name:
            raise ValueError("prop_name обязателен")
        if not (_LEVEL_MIN <= level_z <= _LEVEL_MAX):
            raise ValueError(
                f"level_z вне диапазона {_LEVEL_MIN}..{_LEVEL_MAX}")
        axis_id = axis_id_of(prop_name)
        ux, uy, uz = fibonacci_direction(axis_id)
        self.client.run(
            "?[prop_name, axis_id, ux, uy, uz, level_z, complement_prop] "
            "<- $d :put axis_atlas {prop_name => axis_id, ux, uy, uz, "
            "level_z, complement_prop}",
            {"d": [[prop_name, axis_id, ux, uy, uz, level_z,
                    complement_prop]]})
        return {"prop_name": prop_name, "axis_id": axis_id,
                "u": (ux, uy, uz), "level_z": level_z,
                "complement_prop": complement_prop}

    def get_axis(self, prop_name: str) -> Optional[Dict[str, Any]]:
        res = self.client.run(
            "?[axis_id, ux, uy, uz, level_z, complement_prop] := "
            "*axis_atlas{prop_name: $p, axis_id, ux, uy, uz, level_z, "
            "complement_prop}", {"p": prop_name})
        if not res["rows"]:
            return None
        r = res["rows"][0]
        return {"prop_name": prop_name, "axis_id": r[0],
                "u": (r[1], r[2], r[3]), "level_z": r[4],
                "complement_prop": r[5]}

    # ── фрактальная сетка (A2) ──────────────────────────────────────────
    def put_lattice_batch(self, rows: Sequence[Dict[str, Any]]) -> int:
        """Пакетная запись точек coord_lattice (один :put на BATCH_SIZE).

        row: parent_id, node_id, prop_name, dx, dy, dz, scale_factor,
             box_extent, level_z, status, source_book, phase_angle.
        axis_id берётся из атласа (регистрируется при необходимости).
        Для ROOT-строк dx/dy/dz — абсолютные координаты (и local_vec = им),
        для вложенных — относительные (HNSW их не индексирует: фильтр).
        """
        if len(rows) > 2000:
            raise ValueError("батч не больше 2000 строк (рекомендация A2)")
        out: List[List[Any]] = []
        for row in rows:
            axis = self.get_axis(row["prop_name"])
            if axis is None:
                axis = self.register_axis(
                    row["prop_name"], int(row.get("level_z", 0)),
                    row.get("complement_prop", ""))
            dx, dy, dz = float(row["dx"]), float(row["dy"]), float(row["dz"])
            out.append([
                row["parent_id"], row["node_id"], axis["axis_id"],
                [dx, dy, dz], dx, dy, dz,
                float(row.get("scale_factor", 1.0)),
                float(row.get("box_extent", 0.0)),
                int(row["level_z"]), int(row.get("status", 1)),
                str(row.get("source_book", "")),
                float(row.get("phase_angle", 0.0)),
                "ASSERT",
            ])
        cols = ("parent_id, node_id, axis_id, local_vec, dx, dy, dz, "
                "scale_factor, box_extent, level_z, status, source_book, "
                "phase_angle, valid_at")
        total = 0
        for chunk in _chunks(out):
            self.client.run(
                f"?[{cols}] <- $d :put coord_lattice{{{cols}}}", {"d": chunk})
            total += len(chunk)
        return total

    def world_positions(self, status: int = 1) -> List[List[Any]]:
        """Развёртка вложенных сеток в абсолютные координаты (рекурсия).

        Формула проверена живьём (п.14): gx = px + dx * scale_factor.
        """
        return self.client.run(f"""
            world_pos[node_id, gx, gy, gz, level_z] :=
                *coord_lattice{{parent_id: 'ROOT', node_id, dx, dy, dz,
                level_z, status: {int(status)}}},
                gx = dx, gy = dy, gz = dz
            world_pos[child_id, gx, gy, gz, level_z] :=
                world_pos[parent_id, px, py, pz, _],
                *coord_lattice{{parent_id, node_id: child_id, dx, dy, dz,
                scale_factor, level_z, status: {int(status)}}},
                parent_id != 'ROOT',
                gx = px + dx * scale_factor,
                gy = py + dy * scale_factor,
                gz = pz + dz * scale_factor
            ?[node_id, gx, gy, gz, level_z] :=
                world_pos[node_id, gx, gy, gz, level_z]
            :order level_z, node_id""")["rows"]

    def macro_neighbors(self, of_node: str, k: int = 5) -> List[str]:
        """Поиск макро-соседей фильтрованным HNSW-индексом macro_idx."""
        k = max(1, min(int(k), 50))
        return [r[0] for r in self.client.run(
            "?[node_id] := "
            f"*coord_lattice{{parent_id: 'ROOT', node_id: $n, local_vec: q}}, "
            f"~coord_lattice:macro_idx{{node_id | query: q, k: {k}, "
            "ef: 32}", {"n": of_node})["rows"]]

    # ── большие образы (стыковка) ───────────────────────────────────────
    def put_union(self, union_id: str, union_title: str,
                  members: Sequence[Tuple[str, int, float]]) -> None:
        """Стыковка облаков: members = [(body_id, contact_axis_id, power)]."""
        data = [[union_id, body, union_title, int(axis), float(power)]
                for body, axis, power in members]
        self.client.run(
            "?[union_id, member_body_id, union_title, contact_axis_id, "
            "synergy_power] <- $d :put macro_union "
            "{union_id, member_body_id => union_title, contact_axis_id, "
            "synergy_power}", {"d": data})

    def get_union(self, union_id: str) -> List[List[Any]]:
        return self.client.run(
            "?[member_body_id, union_title, contact_axis_id, synergy_power] "
            ":= *macro_union{union_id: $u, member_body_id, union_title, "
            "contact_axis_id, synergy_power}",
            {"u": union_id})["rows"]

    # ── B1: «Кристалл Ядра» / core_genome ─────────────────────────────
    def put_core_entries(self, entries: Sequence[Dict[str, Any]]) -> int:
        """Запись ядра (только явный вызов — ручная инициализация B1)."""
        required = ("entry_id", "kind", "title", "text", "author", "polarity")
        data = []
        for e in entries:
            missing = [k for k in required if k not in e]
            if missing:
                raise ValueError(f"core_genome: нет полей {missing} "
                                 f"в записи {e.get('entry_id', '?')}")
            if e["kind"] not in ("law", "archetype"):
                raise ValueError(f"core_genome: kind={e['kind']!r} "
                                 "должен быть 'law' или 'archetype'")
            level = int(e.get("level_z", _LEGACY_LEVEL))
            if not (_LEGACY_LEVEL <= level <= _LEVEL_MAX):
                raise ValueError(f"core_genome: level_z={level} вне "
                                 f"{_LEGACY_LEVEL}..{_LEVEL_MAX}")
            data.append([e["entry_id"], e["kind"], e["title"], e["text"],
                         e["author"], float(e["polarity"]),
                         e.get("source", "manually_created"),
                         e.get("created_at", "2026-12-14"), level])
        for chunk in _chunks(data):
            self.client.run(
                "?[entry_id, kind, title, text, author, polarity, source, "
                "created_at, level_z] <- $d :put core_genome {entry_id, "
                "kind, title, text, author, polarity, source, created_at, "
                "level_z}", {"d": chunk})
        return len(data)

    def get_core_entry(self, entry_id: str) -> Optional[Dict[str, Any]]:
        rows = self.client.run(
            "?[kind, title, text, author, polarity, source, created_at, "
            "level_z] := *core_genome{entry_id: $e, kind, title, text, "
            "author, polarity, source, created_at, level_z}",
            {"e": entry_id})["rows"]
        if not rows:
            return None
        (kind, title, text, author, polarity, source, created_at,
         level_z) = rows[0]
        return {"entry_id": entry_id, "kind": kind, "title": title,
                "text": text, "author": author, "polarity": polarity,
                "source": source, "created_at": created_at,
                "level_z": level_z}

    def seed_core_genome(self) -> int:
        """Первая закладка: создаёт ТОЛЬКО отсутствующие записи —
        вручную отредактированное ядро не перезаписывается (B1).
        Существующим без этажа (level_z=-1 после миграции) проставляет
        level_z из скелета R5, остальные поля не трогает."""
        have = {r[0]: r[1] for r in self.client.run(
            "?[entry_id, level_z] := *core_genome{entry_id, level_z}"
        )["rows"]}
        missing = [e for e in CORE_GENOME_SEED
                   if e["entry_id"] not in have]
        n = self.put_core_entries(missing)
        for e in CORE_GENOME_SEED:
            if (e["entry_id"] in have and have[e["entry_id"]] == _LEGACY_LEVEL
                    and int(e.get("level_z", _LEGACY_LEVEL)) >= 0):
                cur = self.get_core_entry(e["entry_id"])
                cur["level_z"] = int(e["level_z"])
                n += self.put_core_entries([cur])
        return n

    def core_crystal(self) -> np.ndarray:
        """Ω₀ — кристалл законов: sign(∑ hv_int8(entry_id)) по kind='law'
        (формула СООБЩЕНИЕ-02, п.24: один вектор хранит все законы сразу).
        Производная величина — в базе не хранится."""
        ids = [r[0] for r in self.client.run(
            "?[entry_id] := *core_genome{entry_id, kind: 'law'}")["rows"]]
        if not ids:
            return np.zeros(hv_int8("__empty__").shape[0], dtype=np.int8)
        acc = np.zeros(hv_int8(ids[0]).shape[0], dtype=np.int64)
        for eid in ids:
            acc += hv_int8(eid).astype(np.int64)
        return np.sign(acc).astype(np.int8)
