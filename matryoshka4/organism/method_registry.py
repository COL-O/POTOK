# -*- coding: utf-8 -*-
"""Методологический реестр — слой «навигация» (№154, рекомендации полностью).

Три таблицы + реестр характеристик из сводки
`docs/СВОДКА-ЧТО-НЕ-ХВАТАЕТ-И-ЧТО-ДОБАВИТЬ.md` (C1/C2/C6/C7/C8) и
note71 (сообщение №153 про базу Cozo): это ТАБЛИЦЫ, не код — правятся
без пересборки организма. Здесь нет ни одной нейросети — только правила
выбора: какой тип знания у вопроса, какая база умеет, какие методы звать.

- `KNOWLEDGE_TYPES` — второй ярлык после cortex-интента (№152 слой1).
- `BASE_PROFILES` — реестр профилей баз (№152 слой2, C1).
- `ROUTE_TABLE` — тип знания × профиль → методы (№152 слой3, C2).
- `CHARACTERISTICS_REGISTRY` — реестр характеристик (№153 §3.1, C6):
  только реально существующие в данных признаки, не «300 ради 300».
- `FACETS` — фасетная иерархия (№153 §3.3, C7).
- `TIERED_INDEX_RULES` — HNSW только векторам (№153 §2, C8).
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

# ── Слой 1. Тип знания (второй ярлык вопроса) ─────────────────────────
KNOWLEDGE_TYPES: Tuple[str, ...] = (
    "definition", "fact", "relation", "procedure",
    "time", "clock", "comparison", "refusal",
)

# ── Слой 2. Профили баз: база → поддерживаемые методы (C1) ────────────
BASE_PROFILES: Dict[str, List[str]] = {
    "living": ["hnsw", "graph", "idf", "cosine", "provenance"],
    "consciousness": ["datalog", "upk_roles", "schemes"],
    "dictionaries": ["exact", "idf", "dict_meaning"],
    "tech_domain": ["graph", "hdc", "tsetlin"],
    "worldview": ["cosine", "principle"],
}

# ── Слой 3. Таблица маршрутизации: (тип, профиль) → методы (C2) ───────
ROUTE_TABLE: Dict[Tuple[str, str], List[str]] = {
    ("definition", "dictionaries"): ["dict_meaning", "idf"],
    ("definition", "living"): ["hnsw", "provenance"],
    ("fact", "living"): ["hnsw", "provenance"],
    ("fact", "tech_domain"): ["tsetlin", "provenance"],
    ("relation", "living"): ["graph", "hdc", "consensus"],
    ("relation", "tech_domain"): ["graph", "hdc", "tsetlin"],
    ("procedure", "consciousness"): ["datalog", "schemes"],
    ("procedure", "tech_domain"): ["graph", "tsetlin"],
    ("time", "living"): ["cfc", "cosine"],
    ("clock", "living"): ["system_clock", "cfc"],
    ("clock", "consciousness"): ["cfc", "schemes"],
    ("comparison", "living"): ["cosine", "fuzzy_art"],
    ("comparison", "dictionaries"): ["idf", "exact"],
    ("refusal", "living"): ["belief_immune"],
    ("refusal", "consciousness"): ["belief_immune"],
}
_DEFAULT_ROUTE = ["hnsw", "provenance"]

# ── Фасеты: ~20 групп характеристик (№153 §3.3, C7) ──────────────────
FACETS: Tuple[str, ...] = (
    "язык", "жанр", "время", "авторство", "текст-объект",
    "лемма", "частота", "морфология", "определение",
    "тех-слой", "формула", "область", "принцип",
    "координата-4d", "структура-иерархия", "связь-понятий",
    "источник", "согласие", "уверенность", "иммунитет",
)

# ── Тип знания → фасеты (маршрут: тип вопроса → фасеты → признаки) ────
TYPE_TO_FACETS: Dict[str, Tuple[str, ...]] = {
    "definition": ("определение", "лемма"),
    "fact": ("источник", "текст-объект", "авторство"),
    "relation": ("связь-понятий", "согласие"),
    "procedure": ("тех-слой", "формула", "область"),
    "time": ("время", "координата-4d"),
    "clock": ("время", "координата-4d"),
    "comparison": ("частота", "лемма", "область"),
    "refusal": ("иммунитет", "уверенность"),
}

# ── Реестр характеристик (№153 §3.1, C6): только реальные признаки ───
# {имя, тип, размерность, индекс, фасет, вес} — tiered: HNSW векторам.
CHARACTERISTICS_REGISTRY: List[Dict[str, Any]] = [
    # книги living.db (10 книг, чанки)
    {"name": "chunk_text", "type": "vector", "dim": 384, "index": "hnsw",
     "facet": "текст-объект", "weight": 0.90, "source": "living"},
    {"name": "chunk_vec_psi", "type": "vector", "dim": 8, "index": "hnsw",
     "facet": "структура-иерархия", "weight": 0.70, "source": "living"},
    {"name": "book_language", "type": "category", "dim": 1, "index": "inverted",
     "facet": "язык", "weight": 0.70, "source": "living"},
    {"name": "book_author", "type": "category", "dim": 1, "index": "inverted",
     "facet": "авторство", "weight": 0.55, "source": "living"},
    {"name": "book_year", "type": "time", "dim": 1, "index": "btree",
     "facet": "время", "weight": 0.60, "source": "living"},
    {"name": "book_title", "type": "text", "dim": 1, "index": "fulltext",
     "facet": "текст-объект", "weight": 0.60, "source": "living"},
    {"name": "chunk_hash", "type": "scalar", "dim": 1, "index": "btree",
     "facet": "источник", "weight": 0.40, "source": "living"},
    # словари Colab (merged 87 710 / wiktionary 444 148 / russian-dict 58 825)
    {"name": "lemma", "type": "text", "dim": 1, "index": "inverted",
     "facet": "лемма", "weight": 0.90, "source": "dictionaries"},
    {"name": "lemma_freq", "type": "scalar", "dim": 1, "index": "btree",
     "facet": "частота", "weight": 0.80, "source": "dictionaries"},
    {"name": "pos", "type": "category", "dim": 1, "index": "inverted",
     "facet": "морфология", "weight": 0.60, "source": "dictionaries"},
    {"name": "dict_lang", "type": "category", "dim": 1, "index": "inverted",
     "facet": "язык", "weight": 0.60, "source": "dictionaries"},
    {"name": "definition_text", "type": "text", "dim": 1, "index": "fulltext",
     "facet": "определение", "weight": 0.85, "source": "dictionaries"},
    # tech-domain
    {"name": "tech_z", "type": "scalar", "dim": 1, "index": "btree",
     "facet": "тех-слой", "weight": 0.70, "source": "tech_domain"},
    {"name": "formula", "type": "text", "dim": 1, "index": "fulltext",
     "facet": "формула", "weight": 0.60, "source": "tech_domain"},
    {"name": "tech_domain_name", "type": "category", "dim": 1,
     "index": "inverted", "facet": "область", "weight": 0.60,
     "source": "tech_domain"},
    # worldview
    {"name": "principle_text", "type": "text", "dim": 1, "index": "fulltext",
     "facet": "принцип", "weight": 0.75, "source": "worldview"},
    {"name": "wv_score", "type": "scalar", "dim": 1, "index": "btree",
     "facet": "уверенность", "weight": 0.50, "source": "worldview"},
    # CozoDB consciousness (согласие индексов — №154 C9)
    {"name": "concept_link_rel", "type": "graph", "dim": 1,
     "index": "native", "facet": "связь-понятий", "weight": 0.70,
     "source": "consciousness"},
    {"name": "consensus_confidence", "type": "scalar", "dim": 1,
     "index": "btree", "facet": "согласие", "weight": 0.80,
     "source": "consciousness"},
    # 4D Д-РА-КОН (все координатные сетки, №154)
    {"name": "coord_xyz_t", "type": "vector", "dim": 4, "index": "hnsw",
     "facet": "координата-4d", "weight": 0.80, "source": "space4d"},
    # иммунитет знаний
    {"name": "immune_status", "type": "category", "dim": 1,
     "index": "inverted", "facet": "иммунитет", "weight": 0.90,
     "source": "belief_immune"},
    {"name": "provenance_chunk", "type": "category", "dim": 1,
     "index": "inverted", "facet": "источник", "weight": 0.95,
     "source": "provenance"},
]

# ── Tiered indexing: HNSW только векторам (№153 §2, C8) ───────────────
TIERED_INDEX_RULES: List[Dict[str, str]] = [
    {"kind": "vector>=8d", "index": "hnsw",
     "why": "близость = геометрия (цвет, текстура, эмбеддинг, координаты)"},
    {"kind": "scalar", "index": "btree/range",
     "why": "сладость, вес, частота — HNSW на скаляре избыточен"},
    {"kind": "category", "index": "inverted",
     "why": "сорт, язык, домен — точное равенство, не граф близости"},
    {"kind": "time", "index": "btree",
     "why": "дата сбора/год — диапазоны"},
    {"kind": "graph", "index": "native (CozoDB)",
     "why": "связи «яблоко → дерево → сад» — родной граф"},
    {"kind": "text", "index": "fulltext/inverted",
     "why": "леммы и определения — инвертированный индекс"},
]

# ── Дешёвый классификатор типа знания (второй ярлык, №152 слой1) ──────
_TYPE_RULES: List[Tuple[str, "re.Pattern[str]"]] = [
    ("definition", re.compile(
        r"что такое|что означает|определени|кто такой|какая суть|что за "
        r"(?:слово|термин|понятие)", re.I)),
    ("comparison", re.compile(
        r"чем .{0,40}?отлича|отлича|что лучше|разниц|сравни",
        re.I)),
    ("procedure", re.compile(
        r"как сделать|как устроено|как работает|как устроен|пошагов|"
        r"инструкц|процедур|как пользовать", re.I)),
    ("relation", re.compile(
        r"связан|связь|взаимоотнош|зависимост|как связаны", re.I)),
    ("clock", re.compile(
        r"который час|сколько (?:сейчас |уже )?времени|какое сейчас время"
        r"|сейчас которое|(?:какое|какая|какие) (?:сейчас |сегодня )?"
        r"(?:дата|число|время)"
        r"|который (?:сейчас )?час", re.I)),
    ("time", re.compile(
        r"раньше|позже|когда (?:был|родил|произош|начал)|дата|"
        r"хронолог|во сколько|какого года|до .{0,24}или после", re.I)),
    ("refusal", re.compile(r"противореч|не соглас|сомнительн", re.I)),
]


def knowledge_type(question: str) -> str:
    """Второй ярлык вопроса: тип знания (8 классов, №152 слой1).

    №160 добавил clock — «который час/какая дата»: показание приборов
    организма, которое нельзя искать в корпусе.

    Не интент cortex (о книге/слове/факте) — а ЧТО нужно: определение,
    факт, связь, процедура, время, сравнение или отказ.
    """
    q = (question or "").strip()
    for kt, pat in _TYPE_RULES:
        if pat.search(q):
            return kt
    return "fact"


def facets_for(kt: str) -> List[str]:
    """Фасеты, по которым идёт первый шаг поиска (№153 §3.3)."""
    return list(TYPE_TO_FACETS.get(kt, ("источник", "текст-объект")))


def characteristics_for(kt: str, limit: int = 6) -> List[Dict[str, Any]]:
    """Реестр характеристик, отфильтрованных по фасетам типа знания.

    Снижает «все признаки» до топ-N по весу — ровно то, что называл
    сообщение №153: «знать, какие 5 из них спросить».
    """
    facets = set(facets_for(kt))
    hits = [c for c in CHARACTERISTICS_REGISTRY if c["facet"] in facets]
    hits.sort(key=lambda c: float(c.get("weight", 0.0)), reverse=True)
    return hits[:limit]


def route(question: str, profile: str = "living") -> Dict[str, Any]:
    """Полный маршрут запроса: тип знания × профиль → методы/фасеты/признаки.

    Таблица маршрутизации (C2) + реестр (C6) + фасеты (C7) в одном вызове.
    """
    kt = knowledge_type(question)
    methods = list(ROUTE_TABLE.get((kt, profile), _DEFAULT_ROUTE))
    return {
        "knowledge_type": kt,
        "profile": profile,
        "methods": methods,
        "facets": facets_for(kt),
        "characteristics": characteristics_for(kt),
        "profile_methods": list(BASE_PROFILES.get(profile, [])),
    }


def tiered_index_for(characteristic: Dict[str, Any]) -> str:
    """Какой индекс положен на характеристику (tiered, C8)."""
    kind = str(characteristic.get("type", "scalar")).lower()
    dim = int(characteristic.get("dim", 1) or 1)
    if kind == "vector" and dim >= 8:
        return "hnsw"
    if kind == "vector":
        return "hnsw" if dim >= 4 else "btree/range"
    if kind == "category":
        return "inverted"
    if kind == "time":
        return "btree"
    if kind == "graph":
        return "native (CozoDB)"
    if kind == "text":
        return "fulltext/inverted"
    return "btree/range"


# ── Дирижёр сборки: METHOD_STATUS (слово 25.12, №160) ─────────────────
# Что это: ответ на вопрос сборщика «что уже в ответе, что в фоне, а что
# простаивает». Строки соотнесены с docs/ИНВЕНТАРЬ-МЕТОДОВ-ОБРАБОТКИ.md
# (27 методов) и ПРОВЕРЕНЫ greпом по пути ответа, а не по памяти.
#
# статус:  "в-ответе" — вызывается в сборке ответа чата;
#          "фон"      — живёт в рантайме/сети, в текст ответа не входит;
#          "этап"     — место в сборке зарезервировано, вызова ещё нет;
#          "вакуум"   — не импортирован никем, кроме своих тестов.
# владелец: "сборщик" — решать Русло (стыковать/не стыковать);
#           "основатель" — нужен выбор направления;
#           "агент" — готовая работа, ждёт прогона.
METHOD_STATUS: List[Dict[str, str]] = [
    # 1-15 — в сборке ответа чата
    {"n": 1, "метод": "Пморфология pymorphy3", "модуль": "book_parser.py",
     "статус": "в-ответе", "где": "nano:лемматизатор (content_lemmas)",
     "мешает": "—", "владелец": "сборщик"},
    {"n": 2, "метод": "Изоморфизм Бонгарда", "модуль": "nature_bridge.py",
     "статус": "в-ответе", "где": "nano:4D-мост find_bridge",
     "мешает": "—", "владелец": "сборщик"},
    {"n": 3, "метод": "Сборка по Леонтьеву", "модуль": "nature_bridge.py",
     "статус": "в-ответе", "где": "synthesize_answer (образ → программа)",
     "мешает": "—", "владелец": "сборщик"},
    {"n": 4, "метод": "Статусы Брусенцова (статус 0)",
     "модуль": "nature_bridge.py", "статус": "в-ответе",
     "где": "nano:статус (честный ноль)", "мешает": "—",
     "владелец": "сборщик"},
    {"n": 5, "метод": "IDF-взвешивание лемм", "модуль": "nature_bridge.py",
     "статус": "в-ответе", "где": "find_quote", "мешает": "—",
     "владелец": "сборщик"},
    {"n": 6, "метод": "Косинусная близость", "модуль": "nature_bridge.py",
     "статус": "в-ответе", "где": "мост + цитата (_cos)", "мешает": "—",
     "владелец": "сборщик"},
    {"n": 7, "метод": "Эпистемический иммунитет",
     "модуль": "belief_immune.py", "статус": "в-ответе",
     "где": "truth_weight при отборе атомов", "мешает": "—",
     "владелец": "сборщик"},
    {"n": 8, "метод": "Диалоговый контекст сессии",
     "модуль": "nature_bridge._SESSIONS", "статус": "в-ответе",
     "где": "synthesize_answer(context=)", "мешает": "—",
     "владелец": "сборщик"},
    {"n": 9, "метод": "4D-координаты Др-Ракон", "модуль": "space4d/drakon4d",
     "статус": "в-ответе", "где": "атомы моста (z, роль)", "мешает": "—",
     "владелец": "сборщик"},
    {"n": 10, "метод": "HDC-гипервекторы Канервы",
     "модуль": "hdc_semantic_space.py", "статус": "в-ответе",
     "где": "daisy:паспорт + operator(hdc) для relation/comparison",
     "мешает": "порог по cos не separates классы (замер 24.12, note74)",
     "владелец": "сборщик"},
    {"n": 11, "метод": "Фрактальный маршрут ответа", "модуль": "daisy_chat.py",
     "статус": "в-ответе", "где": "daisy:маршрут", "мешает": "—",
     "владелец": "сборщик"},
    {"n": 12, "метод": "Консенсус-вето Ж (протокол 16Б)",
     "модуль": "daisy_chat.py",
     "статус": "в-ответе", "где": "daisy:консенсус, field_metrics",
     "мешает": "agreement=0 на неромашковых ветках — метрика поля, "
               "не модулей", "владелец": "сборщик"},
    {"n": 13, "метод": "Правила (запасная цепочка)", "модуль": "nano_chat.py",
     "статус": "в-ответе", "где": "nano_chat.answer (regex-слой ДО моста)",
     "мешает": "—", "владелец": "сборщик"},
    {"n": 14, "метод": "Активный вывод Фристона (VFE)", "модуль": "cortex.py",
     "статус": "в-ответе", "где": "cortex:VFE", "мешает": "—",
     "владелец": "сборщик"},
    {"n": 15, "метод": "Нейро-союз neural_mesh", "модуль": "neural_mesh.py",
     "статус": "в-ответе", "где": "allies:ответ + HTTP-обвязка чата",
     "мешает": "—", "владелец": "сборщик"},
    # 16-17 — подключёны только к явному data-срезу bridge/chat;
    # 18-27 — стоят мимо пути ответа (по greпу 25.12)
    {"n": 16, "метод": "Машина Тетслина",
     "модуль": "tsetlin_machine.py, reasoning_vertical.py",
     "статус": "в-ответе",
     "где": "reasoning_vertical: TsetlinMachine по явным examples "
            "(bridge/chat data)",
     "мешает": "только бинарные признаки и holdout; cortex по-прежнему "
               "пересказывает словами",
     "владелец": "сборщик"},
    {"n": 17, "метод": "ГМДХ/МГУА Ивахненко",
     "модуль": "gmdh_formula.py, mgua_exam.py, reasoning_vertical.py",
     "статус": "в-ответе",
     "где": "reasoning_vertical: GMDH по явным observations "
            "(bridge/chat data); mgua_exam отдельно",
     "мешает": "нужны данные и holdout; mgua_exam из чата не вызывается",
     "владелец": "сборщик"},
    {"n": 18, "метод": "Бинарные нейросети BNN + popcount",
     "модуль": "bnn_layer.py, popcount_c.py", "статус": "вакуум",
     "где": "—", "мешает": "не импортирован никем", "владелец": "основатель"},
    {"n": 19, "метод": "Ковёр GoKAN/CfC/NCA",
     "модуль": "nano_kan.py, nano_cfc.py, polyphonic_biocenosis.py",
     "статус": "фон", "где": "nano_kan ← neural_mesh; nano_cfc — вакуум",
     "мешает": "ковёр не выходит в текст ответа; CFC «этап» в operator",
     "владелец": "сборщик"},
    {"n": 20, "метод": "Резервуарный компьютеринг",
     "модуль": "reservoir_prc.py", "статус": "вакуум", "где": "—",
     "мешает": "не импортирован никем", "владелец": "основатель"},
    {"n": 21, "метод": "WANN (weight-agnostic)",
     "модуль": "wann_ff_symbiosis.py", "статус": "вакуум", "где": "—",
     "мешает": "нет импортеров", "владелец": "основатель"},
    {"n": 22, "метод": "Тернарный/фрактальный HDC-движок",
     "модуль": "ternary_engine.py, fractal_matryoshka.py", "статус": "фон",
     "где": "ternary_engine ← neural_mesh, e2e_lifetrac_assembly",
     "мешает": "в сборку ответа не выведен", "владелец": "сборщик"},
    {"n": 23, "метод": "Сон-консолидация памяти",
     "модуль": "sleep_consolidator.py", "статус": "вакуум", "где": "—",
     "мешает": "нет расписания/цикла, кто зовёт", "владелец": "основатель"},
    {"n": 24, "метод": "Стиль-синтез и разворачивание речи",
     "модуль": "style_synth.py, speech_unroll.py", "статус": "в-ответе",
     "где": "speech_unroll ← nature_bridge._unroll_phrase (3 места)",
     "мешает": "style_synth не подключён", "владелец": "сборщик"},
    {"n": 25, "метод": "Пчелиная навигация и внимание",
     "модуль": "bee_nav.py, bee_attention.py", "статус": "вакуум",
     "где": "bee_attention ← только импортирует bee_nav",
     "мешает": "пара замкнута сама на себя", "владелец": "сборщик"},
    {"n": 26, "метод": "Рой/стая (swarm, flock)",
     "модуль": "swarm_colony.py, flock_sim.py", "статус": "фон",
     "где": "swarm_colony ← drakon4d_runtime, autonomous_lifelong_pulse",
     "мешает": "в текст ответа не выведен (cortex пересказывает словами)",
     "владелец": "сборщик"},
    {"n": 27, "метод": "Лексикон Шведовой–Жинкина",
     "модуль": "cozo_shvedova_lexicon.py", "статус": "фон",
     "где": "← drakon4d_runtime, obsidian_vault_exporter, upk_neural_trainer",
     "мешает": "в словаре ответа не участвует (dict_meaning — другие базы)",
     "владелец": "сборщик"},
]

_STATUS_KEYS = ("n", "метод", "модуль", "статус", "где", "мешает", "владелец")


def method_status(name: str) -> Optional[Dict[str, str]]:
    """Строка дирижёра по имени метода или модуля (подстрока)."""
    key = (name or "").strip().lower()
    if not key:
        return None
    for row in METHOD_STATUS:
        if key in row["метод"].lower() or key in row["модуль"].lower():
            return dict(row)
    return None


def methods_by_status(status: str) -> List[Dict[str, str]]:
    """Все строки с данным статусом (в-ответе / фон / этап / вакуум)."""
    want = (status or "").strip().lower()
    return [dict(r) for r in METHOD_STATUS
            if r["статус"].strip().lower() == want]


def assembly_gaps() -> List[Dict[str, str]]:
    """Простаивающая мощность: вакуум + этап — то, что сборку не видно."""
    return [dict(r) for r in METHOD_STATUS
            if r["статус"].strip().lower() in ("вакуум", "этап")]


def status_counts() -> Dict[str, int]:
    """Сводка: сколько методов в каком состоянии."""
    out: Dict[str, int] = {}
    for r in METHOD_STATUS:
        k = r["статус"].strip().lower()
        out[k] = out.get(k, 0) + 1
    return out


def conductor_report() -> str:
    """Таблица дирижёра в markdown (для docs и писем сборщику)."""
    head = ("| # | Метод | Статус | Где подключён | Что мешает | Владелец |\n"
            "|---:|---|---|---|---|---|\n")
    rows = "".join(
        f"| {r['n']} | {r['метод']} | **{r['статус']}** | {r['где']} | "
        f"{r['мешает']} | {r['владелец']} |\n" for r in METHOD_STATUS)
    cnt = status_counts()
    tally = ("\n**Сводка:** " + ", ".join(
        f"{k} — {v}" for k, v in sorted(cnt.items())) + ".")
    return head + rows + tally
