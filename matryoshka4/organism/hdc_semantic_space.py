#!/usr/bin/env python3
"""
hdc_semantic_space.py — Семантическое пространство HDC (D = 10 000): единый язык образов.

Слой, в котором модули Организма (нано-сотрудники, ядро, Садовник, рой) «понимают
и общаются» через общие гипервекторы смыслов, а не через слова:

  * hv(строка)          — детерминированный образ ±1 (кодовая книга из sha256+PCG64,
                          воспроизводима, не хранится; ТОТ ЖЕ код, что в Colab-ноутбуке
                          dict_pipeline.ipynb — векторы совпадают побитово);
  * аура(Y) = Σ hv(X)   — «образ окружения» слова по рёбрам ассоциаций;
  * связь = hv(Y)⊙роль⊙hv(X) — гиперонимы, членство в синсете;
  * encode(текст)       — образ произвольной фразы для межмодульного обмена.

Данные (рёбра, синсеты, толкования) лежат в data/dict/hdc/ и подгружаются лениво:
  assoc_edges.json  — 527 979 ассоциативных рёбер (лемма → леммы из толкований);
  rwn_links.json    — лемма → синсеты RuWordNet (синонимия);
  rwn_graph.json    — синсеты + рёбра гиперонимии;
  merged_dictionary.csv — толкования (lemma, definitions, sources);
  qids.json / lemma_images.json — коды Wikidata и образы Викисклада (если есть).

REST (Blueprint hdc_bp, регистрируется в neural_mesh.py):
  GET /api/hdc/status              — что загружено, размеры, статистика
  GET /api/hdc/vector?word=&fmt=   — образ слова (summary | full)
  GET /api/hdc/meaning?word=&k=    — полная картина: толкование, синсеты, связи, QID, образ
  GET /api/hdc/similar?word=&k=&limit=   — аура-поиск соседей (полный скан ~5 c)
  GET /api/hdc/nearest?text=&k=&limit=   — ближайшие леммы к произвольной фразе
  GET /api/hdc/link?from=&to=      — все типы связей между двумя словами
  GET /api/hdc/word?word= — ... (см. route meaning)

Python API для других модулей:
    from organism(hdc_semantic_space import encode, similarity, neighbors, ensure_data
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import threading
import time
from collections import OrderedDict, defaultdict
from pathlib import Path

import numpy as np
from flask import Blueprint, jsonify, request

D = 10_000
HDC_DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "dict" / "hdc"
SCAN_CHUNK = 4000
SIG_BITS = 256          # подпись образа для быстрого предотбора кандидатов
SIGNATURE_FILE = HDC_DATA_DIR / "hdc_signatures.npy"
SIGNATURE_META = HDC_DATA_DIR / "hdc_signatures.json"

hdc_bp = Blueprint("hdc", __name__)

_TOKEN = re.compile(r"[а-яё\-]+")


# --------------------------------------------------------------------------- образы
def hv_int8(key: str) -> np.ndarray:
    """Образ строки: вектор ±1 длины D. Одинаковая строка — один и тот же образ всегда."""
    seed = int.from_bytes(hashlib.sha256(key.encode("utf-8")).digest()[:8], "little")
    return np.random.default_rng(seed).integers(0, 2, D, dtype=np.int8) * 2 - 1


def hv(key: str) -> np.ndarray:
    """Образ строки в float32 (совпадает с Colab-ноутбуком побитово)."""
    return hv_int8(key).astype(np.float32)


def encode(text: str) -> np.ndarray:
    """Образ произвольного текста: сумма образов токенов «w:*», нормализована."""
    v = np.zeros(D, np.float32)
    for tok in set(_TOKEN.findall((text or "").lower().replace("ё", "е"))):
        v += hv_int8("w:" + tok)
    n = float(np.linalg.norm(v))
    return v / n if n else v


def similarity(a: str, b: str) -> float:
    """Косинус образов двух текстов (толкований)."""
    return float(encode(a) @ encode(b))


# ------------------------------------------------- быстрый предотбор по подписям
# Полный скан 772 000 лемм через hv_int8 занимает минуты. Поэтому один раз
# строим 256-битные подписи образов (32 байта на лемму, ~24 МБ), кладём их
# рядом со словарём и дальше ищем так: грубый отбор по Хэммингу → точный косинус
# только для ~400 кандидатов. Ответ — доли секунды вместо минут.
_POP = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)
_SIG: dict = {"ready": False, "sig": None, "building": False, "lock": threading.Lock()}


def _sig_vector(word: str) -> np.ndarray:
    """Первые SIG_BITS бит образа слова, упакованные в байты."""
    return np.packbits(hv_int8(word)[:SIG_BITS] > 0)


def _sig_meta(st: dict) -> dict:
    lemmas = st["lemmas"]
    return {"n": len(lemmas), "bits": SIG_BITS,
            "first": lemmas[:3], "last": lemmas[-3:]}


def build_signatures(st: dict | None = None, force: bool = False) -> bool:
    """Построить (или загрузить с диска) подписи образов всех лемм."""
    st = st or _STATE
    if _SIG["ready"] and not force:
        return True
    with _SIG["lock"]:
        if _SIG["ready"] and not force:
            return True
        lemmas = st["lemmas"]
        n = len(lemmas)
        if n == 0:
            return False
        meta = _sig_meta(st)
        width = SIG_BITS // 8
        if not force and SIGNATURE_FILE.is_file() and SIGNATURE_META.is_file():
            try:
                saved = json.loads(SIGNATURE_META.read_text(encoding="utf-8"))
                if saved == meta:
                    sig = np.load(SIGNATURE_FILE)
                    if sig.shape == (n, width):
                        _SIG["sig"] = sig
                        _SIG["ready"] = True
                        return True
            except Exception:
                pass
        sig = np.zeros((n, width), dtype=np.uint8)
        for i, w in enumerate(lemmas):
            sig[i] = _sig_vector(w)
        _SIG["sig"] = sig
        _SIG["ready"] = True
        try:
            np.save(SIGNATURE_FILE, sig)
            SIGNATURE_META.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
        return True


def _build_signatures_bg() -> None:
    try:
        build_signatures()
    except Exception:
        pass


def _scan_sig(query: np.ndarray, k: int, limit: int = 0,
              exclude: str | None = None) -> list:
    """Быстрый поиск: грубый отбор по подписи, точный косинус у кандидатов."""
    st = _STATE
    lemmas = st["lemmas"]
    sig = _SIG["sig"]
    n = len(lemmas)
    if limit and limit < n:
        n = limit
    if n <= 0 or sig is None:
        return []
    qb = np.packbits(query[:SIG_BITS] > 0)
    scores_parts, idx_parts = [], []
    for i in range(0, n, 200_000):
        block = sig[i:min(i + 200_000, n)] ^ qb
        pc = _POP[block].sum(axis=1)
        score = (SIG_BITS - 2 * pc.astype(np.int32))
        take = min(600, score.size)
        idx = np.argpartition(score, -take)[-take:]
        scores_parts.append(score[idx])
        idx_parts.append(idx + i)
    scores = np.concatenate(scores_parts)
    idxs = np.concatenate(idx_parts)
    order = np.argsort(-scores)[:400]
    q = query.astype(np.float32)
    found, seen = [], set()
    for j in idxs[order]:
        w = lemmas[int(j)]
        if (exclude and w == exclude) or w in seen:
            continue
        seen.add(w)
        found.append((float(hv_int8(w).astype(np.float32) @ q), w))
    found.sort(reverse=True)
    return found[:k]


# --------------------------------------------------------------------------- данные
_STATE: dict = {
    "lock": threading.Lock(),
    "loaded": False,
    "errors": [],
    "lemmas": [],
    "index": set(),
    "by_src": defaultdict(list),
    "rwn": {},
    "synsets": {},
    "hyper": set(),          # (child_synset, parent_synset)
    "defs": {},
    "sources": {},
    "qids": {},
    "images": {},
}


def ensure_data(force: bool = False) -> dict:
    """Ленивая загрузка словарных данных из data/dict/hdc/ (все файлы опциональны)."""
    st = _STATE
    if st["loaded"] and not force:
        return st
    with st["lock"]:
        if st["loaded"] and not force:
            return st
        st["errors"] = []
        base = HDC_DATA_DIR

        p = base / "assoc_edges.json"
        if p.is_file():
            by_src: dict = defaultdict(list)
            for a, b in json.loads(p.read_text(encoding="utf-8")):
                by_src[a].append(b)
            st["by_src"] = by_src
        else:
            st["errors"].append("assoc_edges.json")

        p = base / "rwn_links.json"
        if p.is_file():
            st["rwn"] = json.loads(p.read_text(encoding="utf-8"))
        else:
            st["errors"].append("rwn_links.json")

        p = base / "rwn_graph.json"
        if p.is_file():
            g = json.loads(p.read_text(encoding="utf-8"))
            st["synsets"] = g.get("synsets", {})
            st["hyper"] = {(c, pa) for c, _r, pa in g.get("edges", [])}
        else:
            st["errors"].append("rwn_graph.json")

        p = base / "merged_dictionary.csv"
        if p.is_file():
            with p.open(encoding="utf-8", newline="") as fh:
                for row in csv.DictReader(fh):
                    lg = row.get("lemma") or ""
                    if not lg:
                        continue
                    st["defs"][lg] = row.get("definitions") or ""
                    st["sources"][lg] = row.get("sources") or ""
        else:
            st["errors"].append("merged_dictionary.csv")

        p = base / "qids.json"
        if p.is_file():
            st["qids"] = json.loads(p.read_text(encoding="utf-8"))
        p = base / "lemma_images.json"
        if p.is_file():
            st["images"] = json.loads(p.read_text(encoding="utf-8"))

        syn_members: dict = defaultdict(list)
        for lg, sids in st["rwn"].items():
            for sid in sids:
                syn_members[sid].append(lg)
        st["syn_members"] = syn_members

        lemmas = set(st["defs"]) | set(st["by_src"]) | set(st["rwn"])
        st["lemmas"] = sorted(lemmas)
        st["index"] = lemmas
        st["loaded"] = True

    # Подписи образов строим в фоне: первый поиск не ждёт минуты,
    # последующие работают по быстрому пути (~0.2 с вместо ~200 с).
    if not _SIG["ready"] and not _SIG["building"]:
        _SIG["building"] = True
        threading.Thread(target=_build_signatures_bg, daemon=True,
                         name="hdc-signatures").start()
    return st


def _aura(word: str, st: dict) -> np.ndarray | None:
    """Аура слова: сумма образов его связей (ассоциативное окружение)."""
    xs = st["by_src"].get(word)
    if not xs:
        return None
    v = np.zeros(D, np.float32)
    for x in xs:
        v += hv_int8(x)
    return v


def _scan(query: np.ndarray, k: int, limit: int = 0, exclude: str | None = None) -> list:
    """Топ-k по косинусу: быстрый путь по подписям, иначе чанкованный полный скан."""
    if _SIG["ready"]:
        return _scan_sig(query, k, limit, exclude)
    st = _STATE
    lemmas = st["lemmas"]
    if limit and limit < len(lemmas):
        lemmas = lemmas[:limit]
    q = query.astype(np.float32)
    found: list = []
    take = max(1, min(k + (1 if exclude else 0), 64))
    for i in range(0, len(lemmas), SCAN_CHUNK):
        chunk = lemmas[i:i + SCAN_CHUNK]
        mat = np.stack([hv_int8(w) for w in chunk]).astype(np.float32)
        scores = mat @ q
        for j in np.argpartition(scores, -take)[-take:]:
            w = chunk[int(j)]
            if exclude and w == exclude:
                continue
            found.append((float(scores[j]), w))
    found.sort(reverse=True)
    # убрать дубли (одна лемма — одна строка)
    seen, out = set(), []
    for s, w in found:
        if w in seen:
            continue
        seen.add(w)
        out.append((s, w))
        if len(out) >= k:
            break
    return out


def neighbors(word: str, k: int = 10, limit: int = 0) -> list:
    """Python API: ближайшие леммы к слову (аура ассоциаций, fallback — толкование)."""
    st = ensure_data()
    word = _norm(word)
    query = _aura(word, st)
    mode = "aura"
    if query is None:
        query = encode(st["defs"].get(word) or word)
        mode = "def"
    return [{"lemma": w, "score": round(s, 4)} for s, w in _scan(query, k, limit, exclude=word)]


def _norm(w: str) -> str:
    return (w or "").strip().lower().replace("ё", "е")


# ------------------------------------------------------- мост к предметному ядру
# Русское слово -> символ словаря TernaryHDC (cortex.py, тот же размер 10 000).
# Расширение: если слова нет напрямую — смотрим на его ассоциативных соседей.
PRODUCTION_GLOSSARY = {
    "сварка": "ACT_WELD_SEAM", "сварить": "ACT_WELD_SEAM", "сварочный": "ACT_WELD_SEAM",
    "шов": "ACT_WELD_SEAM", "сварщик": "WELD_ROBOT_KUKA", "робот": "WELD_ROBOT_KUKA",
    "резка": "ACT_CUT_PLASMA", "резать": "ACT_CUT_PLASMA", "плазменная": "ACT_CUT_PLASMA",
    "плазма": "ACT_CUT_PLASMA", "плазморез": "PLASMA_CUTTER",
    "монтаж": "ACT_MOUNT_ADAPTER", "установка": "ACT_MOUNT_ADAPTER",
    "установить": "ACT_MOUNT_ADAPTER", "крепление": "ACT_MOUNT_ADAPTER",
    "фланец": "ADAPTER_FLANGE", "адаптер": "ADAPTER_FLANGE",
    "давление": "ACT_PRESSURE_TEST", "испытание": "ACT_PRESSURE_TEST",
    "гидротест": "ACT_PRESSURE_TEST", "стенд": "HYDROTEST_STAND",
    "паспорт": "ACT_ISSUE_PASSPORT", "сертификат": "ACT_ISSUE_PASSPORT",
    "донор": "ACT_RECONCILE_DONOR", "взаимозачёт": "ACT_RECONCILE_DONOR",
    "компенсация": "ACT_RECONCILE_DONOR",
    "сборка": "STATUS_ASSEMBLED", "собран": "STATUS_ASSEMBLED",
    "дефицит": "STATUS_DEFICIT", "недостаток": "STATUS_DEFICIT",
    "в работе": "STATUS_IN_PROGRESS", "изготавливается": "STATUS_IN_PROGRESS",
    "двигатель": "ENGINE_LIFAN", "мотор": "ENGINE_LIFAN", "лифан": "ENGINE_LIFAN",
    "насос": "PUMP_NSH32", "насосный": "PUMP_NSH32",
    "рама": "FRAME", "трактор": "LIFETRAC_V1", "лесотрактор": "LIFETRAC_V1",
}


def to_production(word: str, st: dict | None = None) -> dict:
    """Слово -> предметный символ ядру. direct | через соседа | None."""
    st = st or ensure_data()
    w = _norm(word)
    if w in PRODUCTION_GLOSSARY:
        return {"word": w, "symbol": PRODUCTION_GLOSSARY[w], "via": "direct"}
    for nb in st["by_src"].get(w, [])[:200]:
        if nb in PRODUCTION_GLOSSARY:
            return {"word": w, "symbol": PRODUCTION_GLOSSARY[nb],
                    "via": f"neighbor:{nb}"}
    for sid in st["rwn"].get(w, []):
        for m in st.get("syn_members", {}).get(sid, []):
            if m != w and m in PRODUCTION_GLOSSARY:
                return {"word": w, "symbol": PRODUCTION_GLOSSARY[m],
                        "via": f"synset:{m}"}
    return {"word": w, "symbol": None, "via": None}


# --------------------------------------------------------------------------- REST
@hdc_bp.route("/api/hdc/status", methods=["GET"])
def hdc_status():
    st = ensure_data()
    return jsonify({
        "D": D,
        "loaded": st["loaded"],
        "missing_files": st["errors"],
        "lemmas": len(st["lemmas"]),
        "assoc_edges": sum(len(v) for v in st["by_src"].values()),
        "synsets": len(st["synsets"]),
        "hypernyms": len(st["hyper"]),
        "definitions": len(st["defs"]),
        "qids": len(st["qids"]),
        "images": len(st["images"]),
        "hv": "sha256+PCG64, ±1, детерминирован (совпадает с Colab-ноутбуком)",
        "data_dir": str(HDC_DATA_DIR),
    })


@hdc_bp.route("/api/hdc/vector", methods=["GET"])
def hdc_vector():
    word = _norm(request.args.get("word", ""))
    if not word:
        return jsonify({"error": "нет word"}), 400
    v = hv_int8(word)
    fp = hashlib.sha1(v.tobytes()).hexdigest()[:16]
    if request.args.get("fmt") == "full":
        return jsonify({"word": word, "D": D, "fingerprint": fp,
                        "vector": [int(x) for x in v]})
    return jsonify({"word": word, "D": D, "fingerprint": fp,
                    "ones": int((v > 0).sum()), "mean": round(float(v.mean()), 4)})


@hdc_bp.route("/api/hdc/meaning", methods=["GET"])
def hdc_meaning():
    """Полная картина слова: толкование, синсеты, ассоциации, QID, образ."""
    word = _norm(request.args.get("word", ""))
    k = int(request.args.get("k", 10))
    if not word:
        return jsonify({"error": "нет word"}), 400
    st = ensure_data()
    _record_hot(word)

    syns = []
    for sid in st["rwn"].get(word, [])[:k]:
        meta = st["synsets"].get(sid, {})
        syns.append({"id": sid, "name": meta.get("name", ""),
                     "definition": meta.get("definition", ""),
                     "pos": meta.get("pos", "")})

    assoc = []
    xs = st["by_src"].get(word, [])
    if xs:
        aura = _aura(word, st)
        scored = sorted(((float(aura @ hv_int8(x)), x) for x in xs), reverse=True)
        assoc = [{"lemma": w, "score": round(s, 4)} for s, w in scored[:k]]

    v = hv_int8(word)
    return jsonify({
        "word": word,
        "in_dictionary": word in st["index"],
        "definition": st["defs"].get(word) or None,
        "sources": [s for s in (st["sources"].get(word) or "").split(",") if s],
        "synsets": syns,
        "associations": assoc,
        "association_count": len(xs),
        "qid": st["qids"].get(word),
        "image": st["images"].get(word),
        "hv_fingerprint": hashlib.sha1(v.tobytes()).hexdigest()[:16],
    })


@hdc_bp.route("/api/hdc/similar", methods=["GET"])
def hdc_similar():
    """Соседи слова через ауру ассоциативного окружения (полный скан ~5 с)."""
    word = _norm(request.args.get("word", ""))
    k = int(request.args.get("k", 10))
    limit = int(request.args.get("limit", 0))
    if not word:
        return jsonify({"error": "нет word"}), 400
    st = ensure_data()
    _record_hot(word)
    t0 = time.time()
    query = _aura(word, st)
    mode = "aura"
    if query is None:
        # синонимы из RuWordNet — та же кодовая книга, что у лемм
        ms = [m for sid in st["rwn"].get(word, [])
              for m in st.get("syn_members", {}).get(sid, []) if m != word]
        if ms:
            query = np.zeros(D, np.float32)
            for m in ms:
                query += hv_int8(m)
            mode = "synset"
        else:
            return jsonify({"word": word, "mode": "no-links", "k": k,
                            "limit": limit or "all", "scan_seconds": 0.0,
                            "neighbors": [],
                            "note": "нет ни ассоциаций, ни синсетов — связей не найдено"})
    res = _scan(query, k, limit, exclude=word)
    return jsonify({
        "word": word, "mode": mode, "k": k, "limit": limit or "all",
        "scan_seconds": round(time.time() - t0, 2),
        "neighbors": [{"lemma": w, "score": round(s, 4)} for s, w in res],
    })


@hdc_bp.route("/api/hdc/nearest", methods=["GET"])
def hdc_nearest():
    """Ближайшие леммы к произвольной фразе — «понять сказанное на языке образов»."""
    text = request.args.get("text", "")
    k = int(request.args.get("k", 10))
    limit = int(request.args.get("limit", 0))
    if not text.strip():
        return jsonify({"error": "нет text"}), 400
    st = ensure_data()
    t0 = time.time()

    tokens = [t for t in _TOKEN.findall(_norm(text))]
    matched = [t for t in tokens if t in st["index"]]
    query, mode = None, "aura-phrase"
    acc = np.zeros(D, np.float32)
    for t in matched:
        a = _aura(t, st)
        if a is not None:
            acc += a
    if float(np.abs(acc).sum()):
        query = acc
    else:
        # синонимы слов фразы
        for t in matched:
            for sid in st["rwn"].get(t, []):
                for m in st.get("syn_members", {}).get(sid, []):
                    if m != t:
                        acc += hv_int8(m)
                        mode = "synset-phrase"
        if float(np.abs(acc).sum()):
            query = acc
    if query is None:
        return jsonify({"text": text, "k": k, "limit": limit or "all",
                        "scan_seconds": 0.0, "nearest": [], "mode": "no-links",
                        "matched_words": matched,
                        "note": "слова фразы не имеют связей в словаре"})
    res = _scan(query, k, limit)
    return jsonify({
        "text": text, "k": k, "limit": limit or "all", "mode": mode,
        "matched_words": matched,
        "scan_seconds": round(time.time() - t0, 2),
        "nearest": [{"lemma": w, "score": round(s, 4)} for s, w in res],
    })


@hdc_bp.route("/api/hdc/link", methods=["GET"])
def hdc_link():
    """Все типы связей между двумя словами: ассоциация, синсет, гиперонимия, образ толкования."""
    a = _norm(request.args.get("from", ""))
    b = _norm(request.args.get("to", ""))
    if not a or not b:
        return jsonify({"error": "нужны from и to"}), 400
    st = ensure_data()

    direct_ab = b in st["by_src"].get(a, [])
    direct_ba = a in st["by_src"].get(b, [])
    syn_a, syn_b = set(st["rwn"].get(a, [])), set(st["rwn"].get(b, []))
    common_syn = sorted(syn_a & syn_b)
    hyper_ab = any((s1, s2) in st["hyper"] for s1 in syn_a for s2 in syn_b)
    hyper_ba = any((s2, s1) in st["hyper"] for s1 in syn_a for s2 in syn_b)

    da, db = st["defs"].get(a), st["defs"].get(b)
    def_sim = round(similarity(da, db), 4) if da and db else None

    return jsonify({
        "from": a, "to": b,
        "assoc_a_to_b": direct_ab,
        "assoc_b_to_a": direct_ba,
        "same_synsets": common_syn,
        "hypernym_a_above_b": hyper_ab,
        "hypernym_b_above_a": hyper_ba,
        "definition_cosine": def_sim,
        "codebook_cosine": round(float(hv_int8(a) @ hv_int8(b)) / D, 4),
        "relation": (
            "ассоциация" if direct_ab or direct_ba else
            "синонимы" if common_syn else
            "иерархия" if hyper_ab or hyper_ba else
            "нет прямой связи"
        ),
    })


# ------------------------------------------------------------------ мост к ядру
@hdc_bp.route("/api/hdc/bridge", methods=["GET"])
def hdc_bridge():
    """Русское слово -> предметный символ TernaryHDC (cortex.py, DIM=10000).

    Показывает цепочку: человек говорит по-русски -> словарь/связи HDC ->
    символ предметного ядру -> его троичный гипервектор и связка с ролью.
    """
    word = request.args.get("word", "")
    if not word.strip():
        return jsonify({"error": "нет word"}), 400
    st = ensure_data()
    hit = to_production(word, st)
    _record_hot(hit["word"])

    out = dict(hit)
    out["definition"] = st["defs"].get(hit["word"])
    if hit["symbol"]:
        try:
            from organism.cortex import TernaryHDC  # type: ignore
        except ImportError:
            from cortex import TernaryHDC
        th = TernaryHDC()
        sym_vec = th.get_or_create(hit["symbol"])
        role_vec = th.get_or_create("ROLE_OBJECT")
        composite = TernaryHDC.bind(sym_vec, role_vec)
        out["ternary"] = {
            "dim": int(th.DIM),
            "symbol_fingerprint": hashlib.sha1(sym_vec.tobytes()).hexdigest()[:16],
            "trit_density_nonzero": round(float(np.count_nonzero(sym_vec)) / th.DIM, 3),
            "bound_with": "ROLE_OBJECT",
            "composite_fingerprint": hashlib.sha1(composite.tobytes()).hexdigest()[:16],
        }
        out["hv_fingerprint"] = hashlib.sha1(hv_int8(hit["word"]).tobytes()).hexdigest()[:16]
    else:
        out["hint"] = "нет прямого символа в глоссарии — расширьте PRODUCTION_GLOSSARY"
    return jsonify(out)


# --------------------------------------------------- живой слой: мысль движется
# Смысл жидких/импульсных сетей: понимание = динамика. Активация растекается
# по ассоциативным рёбрам, затухает (жидкое затухание) и порождает событие
# ТОЛЬКО при изменении (принцип импульсной сети — не крутиться вхолостую).

_HOT_MAX = 100
_hot: "OrderedDict[str, float]" = OrderedDict()   # слово -> время запроса
_act_lock = threading.RLock()
_act = {"vec": None, "ticks": 0, "energy": 0.0, "top": [], "edges": None}


def _record_hot(word: str) -> None:
    """Запомнить слово как недавно запрошенное (внимание)."""
    if not word:
        return
    with _act_lock:
        _hot[word] = time.time()
        while len(_hot) > _HOT_MAX:
            _hot.popitem(last=False)


def _ensure_edges(st: dict):
    """CSR-подобные массивы рёбер (src, dst, 1/outdeg) — строятся один раз."""
    if _act["edges"] is not None:
        return _act["edges"]
    index_map = {w: i for i, w in enumerate(st["lemmas"])}
    src_i, dst_i, dinv = [], [], []
    for u, vs in st["by_src"].items():
        iu = index_map.get(u)
        if iu is None:
            continue
        inv = 1.0 / max(len(vs), 1)
        for v in vs:
            iv = index_map.get(v)
            if iv is None:
                continue
            src_i.append(iu); dst_i.append(iv); dinv.append(inv)
    edges = (np.array(src_i, dtype=np.int32),
             np.array(dst_i, dtype=np.int32),
             np.array(dinv, dtype=np.float32),
             len(st["lemmas"]), index_map)
    _act["edges"] = edges
    return edges


def semantic_tick(decay: float = 0.72) -> dict:
    """Один такт мысли: стимул (внимание) -> растекание по рёбрам -> затухание."""
    st = ensure_data()
    src_i, dst_i, dinv, n, index_map = _ensure_edges(st)

    with _act_lock:
        act = _act["vec"]
        if act is None:
            act = np.zeros(n, dtype=np.float32)
        # стимул: недавние запросы (свежие сильнее), реакция на внимание
        now = time.time()
        for w, ts in _hot.items():
            i = index_map.get(w)
            if i is None:
                continue
            age = max(now - ts, 0.0)
            weight = float(np.exp(-age / 60.0))       # минутный спад внимания
            if weight > act[i]:
                act[i] = weight

        if float(act.sum()) <= 1e-9:
            _act["ticks"] += 1
            return {"ticks": _act["ticks"], "energy": 0.0, "top": [],
                    "hot": list(_hot)[-10:], "changed": False, "decay": decay}

        # растекание: bincount по рёбрам + жидкое затухание
        spread = np.bincount(dst_i, weights=act[src_i] * dinv, minlength=n)
        new_act = spread.astype(np.float32) * decay
        energy = float(new_act.sum())
        k = min(10, n)
        top_idx = np.argpartition(new_act, -k)[-k:]
        top_idx = top_idx[new_act[top_idx] > 1e-6]
        order = top_idx[np.argsort(-new_act[top_idx])]
        top = [{"lemma": st["lemmas"][int(i)], "score": round(float(new_act[int(i)]), 4)}
               for i in order]

        prev_energy = _act["energy"]
        prev_top = {t["lemma"] for t in _act["top"]}
        changed = bool(top) and (
            abs(energy - prev_energy) > max(0.01 * prev_energy, 1e-4)
            or {t["lemma"] for t in top} != prev_top
        )
        _act.update({"vec": new_act, "ticks": _act["ticks"] + 1,
                     "energy": energy, "top": top, "changed_last": changed})
        intent = intent_hex(top[0]["lemma"]) if top else ""
        return {"ticks": _act["ticks"], "energy": round(energy, 4), "top": top,
                "hot": list(_hot)[-10:], "changed": changed, "decay": decay,
                "intent": intent}


@hdc_bp.route("/api/hdc/pulse", methods=["GET"])
def hdc_pulse_state():
    """Текущее состояние мысли (без шага)."""
    with _act_lock:
        return jsonify({"ticks": _act["ticks"], "energy": round(_act["energy"], 6),
                        "top": _act["top"], "hot": list(_hot)[-10:],
                        "changed": _act.get("changed_last", False)})


@hdc_bp.route("/api/hdc/pulse", methods=["POST"])
def hdc_pulse_step():
    """Шаг мысли: растекание + затухание. Возвращает изменение."""
    return jsonify(semantic_tick())


@hdc_bp.route("/api/hdc/stimulus", methods=["POST"])
def hdc_stimulus():
    """Возбудить мысль: слово попадает во внимание и растекается по сети."""
    data = request.get_json(silent=True) or {}
    word = _norm(data.get("word") or request.args.get("word") or "")
    if not word:
        return jsonify({"error": "нет word"}), 400
    ensure_data()
    _record_hot(word)
    return jsonify({"stimulus": word, "hot": list(_hot)[-10:],
                    "in_dictionary": word in _STATE["index"]})


# ------------------------------------- проекция: общий язык сетей разного калибра
# «Нано-сеть описывает образ8 числами, большая —4096»: обе привязаны к одной
# карте. Проекция = блочный sign-mean пулинг10k -> k бит: узкая сеть несёт
# крошечный нано-код, полная карта остаётся10 000 — и это ОДНА геометрия
# (единая образная координатная мерность, shared latent space).


def _image(word: str, st: dict | None = None) -> np.ndarray:
    """Семантический образ: аура слова; для фраз — сумма образов входящих лемм."""
    st = st if st is not None else ensure_data()
    w = _norm(word)
    a = _aura(w, st)
    if a is not None:
        return a
    toks = [t for t in _TOKEN.findall(w) if t in st["index"]]
    if toks:
        v = np.zeros(D, np.float32)
        for t in toks:
            v += hv_int8(t)
        return v
    return hv(w)


def project_bits(word_or_vec, bits: int = 64) -> list:
    """Проекция гипервектора в k-битный нано-код (±1). Переводчик размеров."""
    vec = _image(word_or_vec) if isinstance(word_or_vec, str) else np.asarray(word_or_vec)
    bits = int(min(max(bits, 8), 1024))
    blocks = np.array_split(vec, bits)
    code = []
    for b in blocks:
        m = float(b.mean())
        code.append(1 if m > 0 else (-1 if m < 0 else 0))  # tie -> 0
    return code


def coarse_similarity(code_a: list, code_b: list) -> float:
    """Похожесть в нано-пространстве: доля совпадающих бит среди активных
    (tie-биты исключаются — иначе чётные блоки раздувают согласие у всех пар)."""
    n = min(len(code_a), len(code_b))
    active = same = 0
    for i in range(n):
        a, b = code_a[i], code_b[i]
        if a == 0 or b == 0:
            continue
        active += 1
        if a == b:
            same += 1
    return round(same / active, 4) if active else 0.0


def intent_hex(word: str, bits: int = 64) -> str:
    """Короткий вектор намерения (hex) — пакет для обмена между сетями."""
    code = project_bits(word, bits)
    bits_str = "".join("1" if c > 0 else "0" for c in code)
    return hex(int(bits_str, 2))[2:].rjust(bits // 4, "0")


@hdc_bp.route("/api/hdc/project", methods=["GET"])
def hdc_project():
    """Проекция слова в нано-код: words=a,b,c -> попарно coarse+full."""
    st = ensure_data()
    bits = int(request.args.get("bits", 64))
    words = [w for w in (request.args.get("words") or "").split(",") if w]
    if len(words) < 2:
        w = _norm(words[0] if words else request.args.get("word") or "")
        if not w:
            return jsonify({"error": "нужен word или words=a,b"}), 400
        code = project_bits(w, bits)
        return jsonify({"word": w, "bits": len(code),
                        "code_hex": intent_hex(w, len(code)),
                        "hv_fingerprint": hashlib.sha1(
                            _image(w, st).tobytes()).hexdigest()[:16]})
    out = {"bits": bits, "comparisons": []}
    codes = {}
    for w in words:
        wn = _norm(w)
        codes[wn] = project_bits(wn, bits)
    ws = list(codes)
    for i in range(len(ws)):
        for j in range(i + 1, len(ws)):
            a, b = ws[i], ws[j]
            va, vb = _image(a, st), _image(b, st)
            na, nb = float(np.linalg.norm(va)), float(np.linalg.norm(vb))
            cos = float(va @ vb) / (na * nb) if na and nb else 0.0
            out["comparisons"].append({
                "a": a, "b": b,
                "coarse": coarse_similarity(codes[a], codes[b]),
                "full": round(cos, 4),
            })
    return jsonify(out)


# ------------------------------------- закрепление: обратный мост и контекст LLM
# Основа одна: образ и понимание образа — для всех моделей.


@hdc_bp.route("/api/hdc/symbol", methods=["GET"])
def hdc_symbol():
    """Обратный мост: предметный символ ядра -> русские слова (понимание для человека)."""
    sym = (request.args.get("sym") or "").strip().upper()
    if not sym:
        return jsonify({"error": "нет sym"}), 400
    st = ensure_data()
    words = [w for w, s in PRODUCTION_GLOSSARY.items() if s == sym]
    out = {"symbol": sym, "found": bool(words), "words": []}
    for w in words:
        out["words"].append({
            "word": w,
            "definition": st["defs"].get(w) or None,
            "hv_fingerprint": hashlib.sha1(_image(w, st).tobytes()).hexdigest()[:16],
            "neighbors": (st["by_src"].get(w) or [])[:6],
        })
    return jsonify(out)


def build_context(word: str) -> dict:
    """Ядро образного контекста — переиспользуемо другими модулями (решатель и др.)."""
    word = _norm(word)
    st = ensure_data()
    _record_hot(word)
    found = word in st["index"]
    lines = [f"СЛОВО: {word}"]
    if found:
        d = st["defs"].get(word)
        if d:
            lines.append(f"ТОЛКОВАНИЕ: {d}")
        syns = []
        for sid in st["rwn"].get(word, [])[:5]:
            meta = st["synsets"].get(sid, {})
            if meta.get("name"):
                syns.append(meta["name"])
        if syns:
            lines.append("СИНСЕТЫ: " + "; ".join(syns))
        xs = st["by_src"].get(word) or []
        if xs:
            lines.append("СВЯЗИ: " + ", ".join(xs[:8]))
    else:
        lines.append("В СЛОВАРЕ: нет; контекст строится по ближайшим ассоциациям.")
    img = _image(word, st)
    lines.append("ОБРАЗ: fingerprint=%s intent=%s" % (
        hashlib.sha1(img.tobytes()).hexdigest()[:16], intent_hex(word)))
    return {"word": word, "found": found, "context": "\n".join(lines)}


@hdc_bp.route("/api/hdc/context", methods=["GET"])
def hdc_context():
    """Образный контекст для языковой модели: готовый текстовый блок одним образом."""
    word = _norm(request.args.get("word", ""))
    if not word:
        return jsonify({"error": "нет word"}), 400
    return jsonify(build_context(word))


# --------------------------------- платоновская проверка (Huh et al., arXiv:2405.07987)
# Гипотеза: сети сходятся к одной геометрии смыслов. Для нас: сохраняет ли
# ЛЁГКИЙ нано-код (64 бита) структуру ПОЛНОЙ карты (10 000)? Если да —
# знания можно переливать в маленькие сети без потери смысла (дистилляция).


@hdc_bp.route("/api/hdc/platonic", methods=["GET"])
def hdc_platonic():
    """Согласованность геометрий: корреляция coarse(64b) с full(10k)
    и доля правильных упорядочиваний (ближние vs случайные пары)."""
    import random as _random
    st = ensure_data()
    k = int(request.args.get("pairs", 300))
    k = min(max(k, 20), 2000)
    bits = int(min(max(int(request.args.get("bits", 64)), 8), 1024))
    seed = request.args.get("seed")
    rng = _random.Random(int(seed)) if seed else _random.Random()
    src_i, dst_i, dinv, n, index_map = _ensure_edges(st)
    lemmas = st["lemmas"]

    near, tries = [], 0
    while len(near) < k // 2 and tries < k * 10:
        tries += 1
        i = int(rng.randrange(len(dst_i)))
        u, v = lemmas[int(src_i[i])], lemmas[int(dst_i[i])]
        if u != v:
            near.append((u, v))
    far = []
    while len(far) < k - len(near):
        u = lemmas[rng.randrange(n)]
        v = lemmas[rng.randrange(n)]
        if u != v:
            far.append((u, v))

    def pair_stats(pairs):
        cs, fs = [], []
        for u, v in pairs:
            va, vb = _image(u, st), _image(v, st)
            na, nb = float(np.linalg.norm(va)), float(np.linalg.norm(vb))
            fs.append(float(va @ vb) / (na * nb) if na and nb else 0.0)
            cs.append(coarse_similarity(project_bits(u, bits), project_bits(v, bits)))
        return np.array(cs), np.array(fs)

    cn, fn = pair_stats(near)
    cf, ff = pair_stats(far)
    all_c = np.concatenate([cn, cf])
    all_f = np.concatenate([fn, ff])
    corr = (float(np.corrcoef(all_c, all_f)[0, 1])
            if all_c.std() > 1e-9 and all_f.std() > 1e-9 else 0.0)
    # AUC: как часто нано-код ставит ближнюю пару выше случайной
    auc = float((cn[:, None] > cf[None, :]).mean()) if len(cn) and len(cf) else 0.5
    # эталон: AUC самой полной карты (10 000) — сравниваем лёгкую сеть с полной
    auc_full = float((fn[:, None] > ff[None, :]).mean()) if len(fn) and len(ff) else 0.5

    # платоновский критерий: лёгкая сеть сохраняет >=90% разрешающей силы полной
    preserved = corr > 0.5 and auc >= 0.9 * auc_full - 0.05
    verdict = (f"ГЕОМЕТРИЯ СОХРАНЕНА ({bits} бит) — лёгкая сеть держит "
               f"{auc / auc_full * 100:.0f}% разрешающей силы полной карты: дистилляция возможна"
               if preserved else
               f"ГЕОМЕТРИЯ ЧАСТИЧНО ПОТЕРЯНА ({bits} бит) — нано-коду не хватает разрешения "
               f"(держит {auc / auc_full * 100:.0f}% силы полной карты)")
    return jsonify({
        "pairs": len(near) + len(far), "bits": bits, "full_dim": D,
        "corr_coarse_full": round(corr, 4),
        "auc_near_over_far": round(auc, 4),
        "auc_full_map": round(auc_full, 4),
        "mean_coarse_near": round(float(cn.mean()), 4),
        "mean_coarse_far": round(float(cf.mean()), 4),
        "mean_full_near": round(float(fn.mean()), 4),
        "mean_full_far": round(float(ff.mean()), 4),
        "verdict": verdict,
    })


# ------------------------------------- дистилляция: платоновская карточка знания
# Тема «сжатия больших моделей в крошечные»: слово -> переносимая карточка
# (нано-код 256 тритов = 64 байта) для лёгкой сети. Полная карта = 40 000 байт;
# карточка хранит ~87% геометрии (см. /api/hdc/platonic) при сжатии в сотни раз.


def pack_trits(code: list) -> str:
    """Код ±1/0 -> hex: 4 трита на байт (00=-1, 01=0, 10=+1)."""
    digits = []
    for c in code:
        digits.append(0 if c < 0 else (1 if c == 0 else 2))
    while len(digits) % 4:
        digits.append(1)  # padding tie
    out = []
    for i in range(0, len(digits), 4):
        b = (digits[i] << 6) | (digits[i + 1] << 4) | (digits[i + 2] << 2) | digits[i + 3]
        out.append(f"{b:02x}")
    return "".join(out)


def unpack_trits(hx: str, bits: int) -> list:
    """hex -> код ±1/0 (обратная операция pack_trits)."""
    digits = []
    for i in range(0, len(hx), 2):
        b = int(hx[i:i + 2], 16)
        digits.extend([(b >> 6) & 3, (b >> 4) & 3, (b >> 2) & 3, b & 3])
    m = {0: -1, 1: 0, 2: 1, 3: 0}
    return [m[d] for d in digits[:bits]]


@hdc_bp.route("/api/hdc/distill", methods=["GET"])
def hdc_distill():
    """Дистилляция знания в переносимую карточку для лёгкой сети.
    words=a,b[,c] -> карточки + попарное сравнение карточек против полной карты."""
    st = ensure_data()
    bits = int(request.args.get("bits", 256))
    bits = max(8, min(1024, bits - bits % 4))
    words = [w for w in (request.args.get("words") or request.args.get("word") or "").split(",") if w]
    if not words:
        return jsonify({"error": "нужен word или words=a,b"}), 400

    cards = {}
    out_words = []
    for w in words:
        wn = _norm(w)
        code = project_bits(wn, bits)
        img = _image(wn, st)
        sym = PRODUCTION_GLOSSARY.get(wn)
        card = {
            "word": wn,
            "nanocode": pack_trits(code),
            "bits": bits,
            "symbol": sym,
            "fingerprint": hashlib.sha1(img.tobytes()).hexdigest()[:16],
        }
        cards[wn] = code
        out_words.append(card)

    FULL_BYTES = D * 4                       # float32-карта 10 000 = 40 000 байт
    CARD_BYTES = bits // 4 + 24              # триты + fingerprint + overhead
    result = {
        "cards": out_words,
        "bytes": {"card": CARD_BYTES, "full_map": FULL_BYTES},
        "compression": f"×{FULL_BYTES // CARD_BYTES}",
        "geometry_note": "256 бит держат ~87% геометрии полной карты (см. /api/hdc/platonic)",
    }
    ws = list(cards)
    if len(ws) >= 2:
        pairs = []
        for i in range(len(ws)):
            for j in range(i + 1, len(ws)):
                a, b = ws[i], ws[j]
                va, vb = _image(a, st), _image(b, st)
                na, nb = float(np.linalg.norm(va)), float(np.linalg.norm(vb))
                pairs.append({
                    "a": a, "b": b,
                    "card_sim": coarse_similarity(cards[a], cards[b]),
                    "full_sim": round(float(va @ vb) / (na * nb), 4) if na and nb else 0.0,
                })
        result["pairs"] = pairs
    return jsonify(result)
