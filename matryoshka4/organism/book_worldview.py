#!/usr/bin/env python3
"""matryoshka4/organism/book_worldview.py — «Книжная память»: инжест книги
в живую память (living.db) + пространственные сцены.

Концепт (серия «подготовка книг»): книга → атомы смысла (Знак Осипова,
уже в `living_node`) → веполи (Поле + шкалы Поспелова + троичность, уже в
`living_edge`) → этажи Бернштейна (Z) → роли Богданова → смысловая
гравитация (сцена X, Y).

Что добавляет этот модуль к живому графу (единая память, вторая база
запрещена нано-правилом):

  * `book`         — карточка книги (слой задаёт Z-коридор);
  * `book_chunk`   — микросцены-абзацы (сырьё: иммунная память,
                     повторный инжест, fetch агента);
  * `chunk_word`   — обратный индекс лемма→чанк (поиск природных прототипов);
  * `provenance`   — происхождение узла/ребра (axiom_id = книга-источник);
  * `scene_node`   — координаты сцены: X, Y (гравитация), Z (этаж),
                     role (ядро/граница/ингрессия_мост);
  * `immune_memory`— структурный рисунок провокаций (иммунитет, Н5-концепт).

Фильтры при записи (Ганди × Кузнецов × Брусенцов):
  * destructive-цепочки → status = −1 (табу-барьер, не проводит);
  * constructive       → +1, w = 0.9;
  * нейтральный факт   → +1, w = 0.5;
  * слой «foundation»  → w = 0.95 (стержень мировоззрения, Слой 1).

REST (blueprint `book_bp`):
  POST /api/nano/book/ingest {path?|text?, title?, layer?, format?}
  GET  /api/nano/book/library
  POST /api/nano/book/scene {book_id, iters?}
"""

from __future__ import annotations

import hashlib
import re
import time
from typing import Any, Dict, List, Optional, Tuple

from flask import Blueprint, jsonify, request

try:  # package mode — та же идентичность модулей, что у neural_mesh
    from . import book_parser
    from .living_graph import get_living_graph
except ImportError:  # pragma: no cover  — flat mode
    import book_parser
    from living_graph import get_living_graph

# ── слои книг → Z-коридоры (Ушинский/Сухомлинский: природа → теории) ────
LAYER_Z = {
    "nature": (1, 2),
    "science": (1, 2),
    "fiction": (3, 4),
    "society": (3, 4),
    "philosophy": (4, 5),
    "foundation": (4, 5),
}
DEFAULT_LAYER = "fiction"

_ABSTRACT = {"закон", "смысл", "идея", "истина", "справедливость", "свобода",
             "разум", "душа", "общество", "система", "принцип", "метод",
             "теория", "правило", "порядок", "долг", "честь"}
_NATURE = {"дерево", "лес", "вода", "река", "огонь", "зверь", "птица",
           "земля", "ветер", "солнце", "луна", "море", "гора", "камень",
           "корень", "лист", "цветок", "муравей", "пчела", "рыба", "дождь",
           "снег", "маятник", "волна", "клетка", "роща", "мост", "берег",
           "песок", "источник", "ручей", "ядро", "шуба", "капля"}

# ── этический компас (Ганди × Кузнецов) ────────────────────────────────
DESTRUCTIVE = {"убить", "разрушить", "обмануть", "предать", "украсть",
               "вред", "уничтожить", "сжечь", "гибель", "смерть", "ненависть",
               "обидеть", "лгать", "распад", "распасться", "истощить",
               "отравить", "порвать", "измучить", "предательство", "обман"}
CONSTRUCTIVE = {"помочь", "создать", "защитить", "понять", "исцелить",
                "научить", "спасти", "укрепить", "соединить", "связать",
                "рост", "жизнь", "выжить", "устойчивость", "помощь",
                "сотрудничество", "доверие", "гармония", "вырастить",
                "выстроить", "поддержать", "сплотить", "объединить",
                "сохранить", "беречь", "лечить", "кормить", "приручить"}

# ── структурный вектор [устойчивость, связность, давление, мощность] ───
_VEC_MARKERS = (
    ("stable", {"устойчив", "прочн", "крепк", "стойк", "выдерж", "надёжн",
                "сцепл", "корен", "упор", "стержн"}),
    ("connect", {"связ", "вместе", "общ", "обмен", "сплет", "ротаци",
                 "сотрудничеств", "партнёр", "коллектив", "союз", "взаим",
                 "артел", "горсть", "пара"}),
    ("press", {"давл", "кризис", "мороз", "засух", "враг", "угроз",
               "дефицит", "опасн", "буран", "шторм", "напад", "голод",
               "одиноч", "нужд", "нехватк", "разруш"}),
    ("power", {"рост", "усилен", "прибыл", "успех", "плодород", "процвет",
               "выраст", "прибав", "мощн", "живуч", "множ"}),
)


def _slug(s: str) -> str:
    s = re.sub(r"[^а-яёa-z0-9]+", "-", (s or "book").lower()).strip("-")
    return s[:48] or "book"


def _vec_from_text(text: str) -> List[float]:
    """4D-скелет: счёт маркерных семейств в тексте книги."""
    out: List[float] = []
    for _, markers in _VEC_MARKERS:
        hits = sum(1 for w in text.split() if any(m in w for m in markers))
        out.append(0.0 if hits == 0 else min(1.0, 0.4 + 0.3 * (hits - 1)))
    return out


def _polarity_of(lemmas: List[str]) -> Tuple[str, float]:
    """Строка-маршрут Ганди-Кузнецова: табу / созидатель / нейтральный факт."""
    d = sum(1 for l in lemmas if l in DESTRUCTIVE)
    c = sum(1 for l in lemmas if l in CONSTRUCTIVE)
    if d > c:
        return "taboo", -0.8
    if c > 0:
        return "constructive", 0.9
    return "neutral", 0.2


class BookWorldview:
    """Инжест книги в живую память + сцены (координаты X, Y, Z, роль)."""

    def __init__(self, graph=None):
        self.g = graph or get_living_graph()
        self._ensure_relations()

    def _ensure_relations(self) -> None:
        creates = [
            ":create book {id: String => title: String, format: String, "
            "layer: String, added_at: Float, chunks: Int, atoms: Int, "
            "edges: Int, taboo: Int}",
            ":create book_chunk {book_id: String, idx: Int => "
            "chapter: String, text: String}",
            ":create chunk_word {lemma: String, book_id: String, "
            "idx: Int => n: Int}",
            ":create provenance {subject: String => axiom_id: String, "
            "book_id: String}",
            ":create scene_node {scene_id: String, node_id: String => "
            "x: Float, y: Float, z: Int, role: String}",
            ":create immune_memory {pattern: String => note: String, "
            "at: Float}",
        ]
        for q in creates:
            try:
                self.g.client.run(q)
            except Exception:
                pass

    # ── инжест ─────────────────────────────────────────────────────────
    def ingest(self, source: Dict[str, Any], title: str = "",
               layer: str = DEFAULT_LAYER,
               progress: Optional[Any] = None) -> Dict[str, Any]:
        """Парсенная книга → атомы + веполи + сцена в living.db.

        progress(stage, pct) — колбэк прогресса. Если книга с тем же
        id уже есть — старая версия удаляется и заменяется (не дозапись).
        """
        t0 = time.perf_counter()
        _p = progress or (lambda _stage, _pct: None)
        layer = layer if layer in LAYER_Z else DEFAULT_LAYER
        z_lo, z_hi = LAYER_Z[layer]
        title = title or source.get("title") or "Без имени"
        book_id = "book:" + _slug(title)
        replaced = False
        try:
            ids = {r[0] for r in self.g.client.run(
                "?[id] := *book{id}")["rows"]}
            if book_id in ids:
                self.delete_book(book_id)
                replaced = True
        except Exception:  # noqa: BLE001
            pass
        _p("чанки и лемматизация", 10)
        chs = book_parser.chunks(source)
        if not chs:
            return {"status": "empty", "book_id": book_id}

        g = self.g
        # обратный индекс + полный текст для маркеров
        chunk_rows: List[List[Any]] = []
        word_chunks: Dict[str, set] = {}
        for c in chs:
            chunk_rows.append([book_id, c["idx"], c["chapter"], c["text"]])
            lemmas = book_parser.lemmatize(c["text"])
            for lem in set(lemmas):
                word_chunks.setdefault(lem, set()).add(c["idx"])

        # атомы: содержательные существительные книги
        freq: Dict[str, int] = {}
        noun_lemmas: Dict[str, List[str]] = {}
        for c in chs:
            for lem in book_parser.lemmatize(c["text"]):
                freq[lem] = freq.get(lem, 0) + 1
        nouns = [w for w, n in freq.items()
                 if n >= 2 and w not in ("это", "всё", "того", "который")]
        nouns.sort(key=lambda w: -freq[w])
        nouns = nouns[:300]

        # Z-этаж и полярность атома
        def atom_z(lem: str) -> int:
            if lem in _ABSTRACT:
                return z_hi
            if lem in _NATURE:
                return max(1, z_lo)
            return (z_lo + z_hi + 1) // 2

        taboos = 0
        # веполи: NOUN —(глагол/инфинитив)→ NOUN в окне микросцены
        edge_seen: set = set()
        edge_rows: List[List[Any]] = []
        extra_atoms: set = set()
        now = time.time()
        for c in chs:
            toks: List[Tuple[str, str, str]] = []  # (word, lemma, pos)
            for w in re.findall(r"[а-яёa-z]+", c["text"].lower()):
                try:
                    p = book_parser._morph().parse(w)[0]
                except Exception:
                    continue
                toks.append((w, p.normal_form, str(p.tag.POS or "")))
            for i, (w1, l1, pos1) in enumerate(toks):
                if pos1 != "NOUN" or l1 not in freq:
                    continue
                # глаголы окна: СМЫСЛОВОЙ (Ганди: «обмануть» важнее
                # «решил») приоритетнее первого попавшегося
                verbs: List[Tuple[str, int]] = []
                for j in range(i + 1, min(i + 6, len(toks))):
                    _, lj, pj = toks[j]
                    if pj in ("VERB", "INFN"):
                        verbs.append((lj, j))
                if not verbs:
                    continue
                verb, vj = next(
                    (v for v in verbs
                     if v[0] in DESTRUCTIVE or v[0] in CONSTRUCTIVE),
                    verbs[0])
                # существительное-цель после выбранного глагола
                lj: Optional[str] = None
                for j in range(vj + 1, min(vj + 4, len(toks))):
                    _, cand, pj = toks[j]
                    if pj == "NOUN" and cand != l1 and cand in freq:
                        lj = cand
                        break
                if lj is not None:
                    key = (l1, verb, lj)
                    if key in edge_seen:
                        break
                    edge_seen.add(key)
                    extra_atoms.add(l1)
                    extra_atoms.add(lj)
                    route, pol = _polarity_of([l1, verb, lj])
                    status = -1 if route == "taboo" else 1
                    wgt = 0.95 if layer == "foundation" else (
                        0.9 if route == "constructive" else 0.5)
                    if status == -1:
                        taboos += 1
                    eval_s = f"{pol:+.1f}"
                    edge_rows.append(
                        [l1, verb, lj, status, c["chapter"][:40] or "—",
                         "книга", eval_s, wgt, now, 0])
                    # ребро в живой граф (Поле обязательно)
                    try:
                        g.put_edge(
                            f"n:{l1}", verb, f"n:{lj}",
                            status=status,
                            scales={"time": c["chapter"][:40] or "—",
                                    "place": book_id, "eval": eval_s},
                            w=wgt, now=now)
                    except Exception:
                        pass
                    self.g.client.run(
                        "?[subject, axiom_id, book_id] <- $data "
                        ":put provenance {subject, axiom_id, book_id}",
                        {"data": [[f"n:{l1}|{verb}|n:{lj}", book_id,
                                   book_id]]})

        # атомы = топ-частотные ∪ участники веполей (иначе редкие, но
        # смыслово-важные слова типа «обманщик» выпадают)
        atoms = list(nouns)
        known = set(atoms)
        atoms += [w for w in extra_atoms if w not in known][:200]

        # запись атомов (Знак Осипова: образ/смысл + HDC авто)
        for lem in atoms:
            z = atom_z(lem)
            # vec по чанкам-окрестности атома (иначе все атомы книги
            # делят один вектор и мосты вырождаются)
            own_texts = [chs[i]["text"]
                         for i in sorted(word_chunks.get(lem, ()))
                         if i < len(chs)]
            vec = _vec_from_text(" ".join(own_texts))
            image = {"layer": layer, "book": book_id, "z": z, "vec": vec,
                     "freq": freq.get(lem, 1)}
            sense = {"polarity": 0.0, "source": book_id, "role": "граница"}
            g.put_node(f"n:{lem}", image=image, sense=sense)
            self.g.client.run(
                "?[subject, axiom_id, book_id] <- $data "
                ":put provenance {subject, axiom_id, book_id}",
                {"data": [[f"n:{lem}", book_id, book_id]]})
        _p("атомы готовы", 45)

        # пересчёт смысла атомов по их рёбрам (polarity = среднее)
        for lem in atoms:
            res = self.g.client.run(
                "?[e_scale] := *living_edge{src: $id, e_scale}",
                {"id": f"n:{lem}"})
            if res["rows"]:
                pols = []
                for r in res["rows"]:
                    try:
                        pols.append(float(r[0]))
                    except (TypeError, ValueError):  # нечисловой eval
                        continue
                if pols:
                    node = g.get_node(f"n:{lem}")
                    if node:
                        node["sense"]["polarity"] = round(
                            sum(pols) / len(pols), 3)
                        g.put_node(f"n:{lem}", image=node["image"],
                                   sense=node["sense"], hdc=node["hdc"])

        _p("веполи и полярность", 75)
        # роли Богданова по графу книги
        roles = self._assign_roles(atoms)
        for lem, role in roles.items():
            node = g.get_node(f"n:{lem}")
            if node:
                node["image"]["role"] = role
                node["sense"]["role"] = role
                g.put_node(f"n:{lem}", image=node["image"],
                           sense=node["sense"], hdc=node["hdc"])

        # микросцены и обратный индекс
        try:
            self.g.client.run(
                "?[book_id, idx, chapter, text] <- $data "
                ":put book_chunk {book_id, idx, chapter, text}",
                {"data": chunk_rows})
        except Exception:
            pass
        cw_rows = [[lem, book_id, idx, 1]
                   for lem, idxs in word_chunks.items() for idx in idxs]
        if cw_rows:
            try:
                self.g.client.run(
                    "?[lemma, book_id, idx, n] <- $data "
                    ":put chunk_word {lemma, book_id, idx, n}",
                    {"data": cw_rows})
            except Exception:
                pass

        # карточка книги
        try:
            self.g.client.run(
                "?[id, title, format, layer, added_at, chunks, atoms, "
                "edges, taboo] <- $data :put book {id, title, format, "
                "layer, added_at, chunks, atoms, edges, taboo}",
                {"data": [[book_id, title, source.get("format", "txt"),
                           layer, now, len(chs), len(atoms),
                           len(edge_seen), taboos]]})
        except Exception:
            pass

        scene = self.build_scene(book_id, iters=24)
        return {
            "status": "ok", "book_id": book_id, "title": title,
            "layer": layer, "chunks": len(chs), "atoms": len(nouns),
            "edges": len(edge_seen), "taboo": taboos,
            "scene_nodes": scene.get("nodes", 0),
            "replaced": replaced,
            "ms": round((time.perf_counter() - t0) * 1000, 1),
        }

    # ── роли Богданова ─────────────────────────────────────────────────
    def _assign_roles(self, nouns: List[str]) -> Dict[str, str]:
        """degree + этажные соседи: ядро / граница / ингрессия_мост."""
        deg: Dict[str, int] = {n: 0 for n in nouns}
        z_of: Dict[str, int] = {}
        for n in nouns:
            node = self.g.get_node(f"n:{n}")
            if node:
                z_of[n] = int(node["image"].get("z", 3))
        for n in nouns:
            res = self.g.client.run(
                "?[dst] := *living_edge{src: $id, dst}", {"id": f"n:{n}"})
            res2 = self.g.client.run(
                "?[src] := *living_edge{dst: $id, src}", {"id": f"n:{n}"})
            for r in res["rows"] + res2["rows"]:
                other = r[0][2:] if str(r[0]).startswith("n:") else str(r[0])
                if other in deg:
                    deg[n] += 1
        roles: Dict[str, str] = {}
        for n in nouns:
            # этажные соседи (ингрессия): рёбра к/от узлов другого этажа ≥2
            cross = False
            res = self.g.client.run(
                "?[dst] := *living_edge{src: $id, dst}", {"id": f"n:{n}"})
            for r in res["rows"]:
                other = str(r[0])
                on = self.g.get_node(other)
                if on and abs(int(on["image"].get("z", 3)) - z_of.get(n, 3)) \
                        >= 2:
                    cross = True
                    break
            if cross and deg[n] >= 2:
                roles[n] = "ингрессия_мост"
            elif deg[n] >= 4:
                roles[n] = "ядро"
            elif deg[n] <= 1:
                roles[n] = "граница"
            else:
                roles[n] = "граница"
        return roles

    # ── смысловая гравитация (сцена X, Y; Z — этаж) ────────────────────
    def build_scene(self, book_id: str, iters: int = 24,
                    seed: str = "") -> Dict[str, Any]:
        """r += η Σ w·status·(r_j − r_i): +1 притягивает, −1 отталкивает."""
        rnd_state = int(hashlib.sha256(
            (seed or book_id).encode()).hexdigest()[:8], 16)

        def frand() -> float:
            # детерминированный LCG (воспроизводимо в тестах)
            nonlocal rnd_state
            rnd_state = (rnd_state * 1664525 + 1013904223) & 0xFFFFFFFF
            return rnd_state / 0xFFFFFFFF

        res = self.g.client.run(
            "?[subject] := *provenance{book_id: $b, subject}",
            {"b": book_id})
        atoms = sorted({r[0] for r in res["rows"]
                        if str(r[0]).startswith("n:")})
        if not atoms:
            return {"nodes": 0}
        pos = {a: [frand() * 2 - 1, frand() * 2 - 1] for a in atoms}

        # рёбра книги с их статусами
        edges: List[Tuple[str, str, float, int]] = []
        for a in atoms:
            rr = self.g.client.run(
                "?[dst, w, status] := *living_edge{src: $id, dst, w, status}",
                {"id": a})
            for dst, w, st in rr["rows"]:
                if dst in pos:
                    edges.append((a, dst, float(w), int(st)))

        eta = 0.12
        for _ in range(max(1, iters)):
            for a, b, w, st in edges:
                dx = pos[b][0] - pos[a][0]
                dy = pos[b][1] - pos[a][1]
                f = eta * w * st
                pos[a][0] += f * dx
                pos[a][1] += f * dy
                pos[b][0] -= f * dx
                pos[b][1] -= f * dy

        # роли и этажи из живого графа → scene_node
        rows: List[List[Any]] = []
        for a in atoms:
            node = self.g.get_node(a)
            if not node:
                continue
            z = int(node["image"].get("z", 3))
            role = str(node["image"].get("role", "граница"))
            rows.append([book_id, a, float(pos[a][0]), float(pos[a][1]),
                         z, role])
        if rows:
            try:
                self.g.client.run(
                    "?[scene_id, node_id, x, y, z, role] <- $data "
                    ":put scene_node {scene_id, node_id, x, y, z, role}",
                    {"data": rows})
            except Exception:
                pass
        return {"nodes": len(rows),
                "points": [{"node_id": r[1], "x": r[2], "y": r[3],
                            "z": r[4], "role": r[5]} for r in rows],
                "edges": [{"src": a, "dst": d, "status": st}
                          for a, d, _w, st in edges]}

    # ── жизненный цикл ─────────────────────────────────────────────────
    def delete_book(self, book_id: str) -> Dict[str, Any]:
        """Полное удаление книги из памяти (чанки, индекс, происхождение,
        сцена, карточка). Атомы-узлы общие — НЕ удаляются (могут
        принадлежать другим книгам)."""
        cl = self.g.client
        counts: Dict[str, Any] = {"book_id": book_id}
        idxs = [r[0] for r in cl.run(
            "?[idx] := *book_chunk{book_id: $b, idx}",
            {"b": book_id})["rows"]]
        if idxs:
            cl.run("?[book_id, idx] <- $data :rm book_chunk {book_id, idx}",
                   {"data": [[book_id, i] for i in idxs]})
        counts["chunks"] = len(idxs)
        cw = cl.run("?[lemma, idx] := *chunk_word{book_id: $b, lemma, idx}",
                    {"b": book_id})["rows"]
        if cw:
            cl.run("?[lemma, book_id, idx] <- $data "
                   ":rm chunk_word { lemma, book_id, idx }",
                   {"data": [[l, book_id, i] for l, i in cw]})
        counts["words"] = len(cw)
        subs = [r[0] for r in cl.run(
            "?[subject] := *provenance{book_id: $b, subject}",
            {"b": book_id})["rows"]]
        if subs:
            cl.run("?[subject, book_id] <- $data "
                   ":rm provenance { subject, book_id }",
                   {"data": [[x, book_id] for x in subs]})
        counts["provenance"] = len(subs)
        nodes = [r[0] for r in cl.run(
            "?[node_id] := *scene_node{scene_id: $b, node_id}",
            {"b": book_id})["rows"]]
        if nodes:
            cl.run("?[scene_id, node_id] <- $data "
                   ":rm scene_node { scene_id, node_id }",
                   {"data": [[book_id, n] for n in nodes]})
        counts["scene"] = len(nodes)
        # рёбра книги (p_scale = book_id) — иначе «призраки» отвечают
        # вместо живых книг (урок 16.12: прототип из удалённой тест-книги)
        edges = cl.run(
            "?[src, field, dst] := *living_edge{src, field, dst, "
            "p_scale: $p}", {"p": book_id})["rows"]
        if edges:
            cl.run("?[src, field, dst] <- $data :rm living_edge "
                   "{src, field, dst}",
                   {"data": [[a, b, c] for a, b, c in edges]})
        counts["living_edges"] = len(edges)
        # осиротевшие атомы этой книги (никто не цитирует) — удаляем
        import json as _json
        cands = cl.run("?[id, image] := *living_node{id, image}")["rows"]
        orphans = []
        for nid, img_raw in cands:
            try:
                img = _json.loads(img_raw or "{}")
            except Exception:  # noqa: BLE001
                continue
            if not isinstance(img, dict) or img.get("book") != book_id:
                continue
            others = cl.run(
                "?[subject] := *provenance{subject}, subject == $s",
                {"s": nid})["rows"]
            if not others:
                orphans.append(nid)
        if orphans:
            cl.run("?[id] <- $data :rm living_node {id}",
                   {"data": [[o] for o in orphans]})
        counts["orphan_atoms"] = len(orphans)
        cl.run("?[id] <- $data :rm book { id }", {"data": [[book_id]]})
        counts["book"] = 1
        counts["status"] = "deleted"
        return counts

    # ── библиотека ─────────────────────────────────────────────────────
    def library(self) -> List[Dict[str, Any]]:
        res = self.g.client.run(
            "?[id, title, layer, chunks, atoms, edges, taboo] := "
            "*book{id, title, layer, chunks, atoms, edges, taboo}")
        out = []
        for r in res["rows"]:
            out.append({"id": r[0], "title": r[1], "layer": r[2],
                        "chunks": r[3], "atoms": r[4], "edges": r[5],
                        "taboo": r[6]})
        return out


_DEFAULT: Optional[BookWorldview] = None


def get_book_worldview() -> BookWorldview:
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = BookWorldview()
    return _DEFAULT


# ── REST (blueprint объявлен в book_parser) ─────────────────────────────
try:
    from .book_parser import book_bp  # noqa: E402
except ImportError:  # pragma: no cover
    from book_parser import book_bp  # noqa: E402


@book_bp.route("/api/nano/book/ingest", methods=["POST"])
def _ingest():
    d = request.get_json(force=True, silent=True) or {}
    try:
        if "text" in d and d["text"]:
            src = book_parser.parse_bytes(str(d["text"]).encode("utf-8"),
                                          str(d.get("format", "txt")))
        elif d.get("path"):
            src = book_parser.parse_file(str(d["path"]),
                                         str(d.get("format", "")))
        else:
            return jsonify({"error": "нужен text или path"}), 400
        out = get_book_worldview().ingest(
            src, title=str(d.get("title") or src.get("title") or ""),
            layer=str(d.get("layer", DEFAULT_LAYER)))
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": str(e)}), 400
    return jsonify(out)


@book_bp.route("/api/nano/book/library", methods=["GET"])
def _library():
    return jsonify({"books": get_book_worldview().library()})


@book_bp.route("/api/nano/book/scene", methods=["POST"])
def _scene():
    d = request.get_json(force=True, silent=True) or {}
    book_id = str(d.get("book_id", ""))
    if not book_id:
        return jsonify({"error": "нужен book_id"}), 400
    out = get_book_worldview().build_scene(
        book_id, iters=int(d.get("iters", 24)))
    return jsonify(out)
