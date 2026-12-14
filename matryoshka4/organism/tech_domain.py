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
import re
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

_TOKEN = re.compile(r"[а-яё0-9]+")
BRIDGE_COS_MIN = 0.10   # ниже — шум: «принцип не найден» (честный None)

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
                  db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """«Что усвоилось»: поиск органа по запросу в документации tech-базы
    (токен-пересечение purpose/api/doc + приоритет)."""
    u = tech_universe(db_path)
    try:
        u._try(_ORG_DOCS)
        rows = u.client.run(
            "?[module_id, family, priority, purpose, trigger_condition, api, "
            "doc, refs_in] := *organ_docs{module_id, family, priority, "
            "purpose, trigger_condition, api, doc, refs_in} "
            ":order -priority")["rows"]
    except Exception:  # noqa: BLE001
        return []
    toks = set(_TOKEN.findall(_norm_digits((query or "").lower())))
    if not toks:
        return []
    out = []
    for mid, fam, prio, purpose, trigger, api, doc, refs in rows:
        # веса: «чем болит»+триггер (×2) главнее документации (×0.5)
        core = set(_TOKEN.findall(_norm_digits(
            f"{mid} {purpose} {trigger}".replace("_", " ").lower())))
        docs = set(_TOKEN.findall(_norm_digits(
            f"{api} {doc[:1500]}".replace("_", " ").lower())))
        m_core, m_docs = toks & core, toks & docs
        if not (m_core or m_docs):
            continue
        score = 2.0 * len(m_core) + 0.5 * len(m_docs) + 0.1 * int(prio)
        out.append({"module_id": mid, "family": fam,
                    "score": round(score, 3),
                    "matched": sorted(m_core | m_docs)[:8]})
    out.sort(key=lambda r: -r["score"])
    return out[:top]
