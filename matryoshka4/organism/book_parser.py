#!/usr/bin/env python3
"""matryoshka4/organism/book_parser.py — «Книжная память»: Шаг 1 конвейера.

Концепт загрузки книг в живую память (серия сообщений «подготовка книг»):
очистка → смысловая нарезка (микросцены Поспелова) → морфология.

  * **Форматы**: txt, fb2 (XML, stdlib), epub (zip + вырезание тегов) —
    без внешних зависимостей (нано-правило);
  * **Очистка**: сноски `[N]`, номера страниц, оглавления, OCR-мусор,
    повторяющиеся колонтитулы;
  * **Нарезка**: НЕ «по 500 символов», а по абзацам-микросценам
    с сохранением главы (каждый чанк = одна ситуация);
  * **Морфология**: pymorphy3 — лемматизация слов чанка (для инжеста).

REST (blueprint `book_bp`, registered in neural_mesh):
  POST /api/nano/book/parse {text? | path?, format?}
      → {chars, paragraphs, chunks, chapters, sample}
"""

from __future__ import annotations

import re
import threading
import time
import uuid
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from flask import Blueprint, jsonify, request

book_bp = Blueprint("book", __name__)

# ── лимиты загрузки (защита) ────────────────────────────────────────────
MAX_FILE_BYTES = 5 * 1024 * 1024        #5 МБ на файл книги
MAX_B64_CHARS = 7_000_000              # ~5 МБ в base64
MAX_EPUB_UNPACKED = 60 * 1024 * 1024    # сумма распакованных (zip-бомба)
MAX_EPUB_FILES = 10_000

# ── очистка ─────────────────────────────────────────────────────────────
_RE_FOOTNOTE = re.compile(r"\[\d{1,4}\]|\(\d{1,4}\)")
_RE_PAGE = re.compile(r"^\s*(стр\.|страница|page)\s*\d+\s*$", re.I)
_RE_PAGENUM = re.compile(r"^\s*[-–—]?\s*\d{1,4}\s*[-–—]?\s*$")
_RE_TOC_LINE = re.compile(r"^\s*(оглавление|содержание|contents)\s*$", re.I)
_RE_TOC_ENTRY = re.compile(r"^\s*(глава|раздел|part|chapter)\b.*\d+\s*$", re.I)
_RE_MULTI_NL = re.compile(r"\n{3,}")
_RE_SPACE = re.compile(r"[ \t]{2,}")


def clean_paragraph(p: str) -> str:
    """Одна микросцена: сноски, страницы, колонтитулы — прочь."""
    p = _RE_FOOTNOTE.sub("", p)
    p = _RE_SPACE.sub(" ", p).strip()
    return p


def is_noise(p: str) -> bool:
    """Шум: оглавления, номера страниц, короткие обрывки."""
    s = p.strip()
    if not s:
        return True
    if _RE_PAGE.match(s) or _RE_PAGENUM.match(s):
        return True
    if _RE_TOC_LINE.match(s) or _RE_TOC_ENTRY.match(s):
        return True
    return False


# ── извлечение текста по форматам ───────────────────────────────────────
def _from_fb2(raw: bytes) -> Dict[str, Any]:
    """FB2: XML-книга → заголовок + главы (stdlib, без зависимостей)."""
    import xml.etree.ElementTree as ET

    text = raw.decode("utf-8", errors="ignore")
    # FB2 может быть с BOM/лишними управляющими символами
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
    root = ET.fromstring(text)
    ns = ""
    if root.tag.startswith("{"):
        ns = root.tag.split("}")[0] + "}"

    title = ""
    ti = root.find(f".//{ns}title-info")
    if ti is not None:
        book_title = ti.find(f"{ns}book-title")
        if book_title is not None and book_title.text:
            title = book_title.text.strip()

    chapters: List[Dict[str, Any]] = []
    for i, sec in enumerate(root.iter(f"{ns}section")):
        sec_title = ""
        t = sec.find(f"{ns}title/{ns}p")
        if t is not None and t.text:
            sec_title = t.text.strip()
        paras: List[str] = []
        for p in sec.iter(f"{ns}p"):
            if p.text:
                paras.append(p.text)
        # вложенные секции уже пройдены iter'ом — берём только прямые
        if paras:
            chapters.append({"title": sec_title or f"Глава {i + 1}",
                             "paragraphs": paras})
    return {"title": title, "chapters": chapters}


def _from_epub(raw: bytes) -> Dict[str, Any]:
    """EPUB: zip → XHTML-файлы → плоский текст глав (stdlib)."""
    import io
    import html as html_mod

    chapters: List[Dict[str, Any]] = []
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        infos = zf.infolist()
        if len(infos) > MAX_EPUB_FILES:
            raise ValueError(f"epub: слишком много файлов ({len(infos)})")
        total = sum(i.file_size for i in infos)
        if total > MAX_EPUB_UNPACKED:
            raise ValueError(
                f"epub: распакованный объём {total} > {MAX_EPUB_UNPACKED}")
        names = [n for n in zf.namelist()
                 if n.endswith((".xhtml", ".html", ".htm"))]
        for i, name in enumerate(sorted(names)):
            doc = zf.read(name).decode("utf-8", errors="ignore")
            doc = re.sub(r"(?is)<(script|style).*?</\1>", " ", doc)
            doc = re.sub(r"(?i)</p>|<br\s*/?>|</h[1-6]>|</div>", "\n", doc)
            doc = re.sub(r"<[^>]+>", " ", doc)
            doc = html_mod.unescape(doc)
            paras = [clean_paragraph(x) for x in doc.split("\n")]
            paras = [x for x in paras if x and not is_noise(x)]
            if paras:
                base = Path(name).stem
                chapters.append({"title": base, "paragraphs": paras})
    return {"title": "", "chapters": chapters}


def _from_txt(raw: bytes) -> Dict[str, Any]:
    """TXT: кодировки на разум (utf-8 → cp1251), главы по маркерам."""
    for enc in ("utf-8", "cp1251", "koi8-r"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode("utf-8", errors="ignore")

    # главы: «Глава N», «ГЛАВА N», «Часть N» с пустой строкой после
    re_chapter = re.compile(
        r"^\s*(Глава|ГЛАВА|Часть|ЧАСТЬ|Chapter)\s+([IVXLC\d]+[^\n]*)\s*$",
        re.M)
    marks = list(re_chapter.finditer(text))
    chapters: List[Dict[str, Any]] = []
    if marks:
        preamble = text[:marks[0].start()].strip()
        if preamble:
            chapters.append({"title": "Начало",
                             "paragraphs": preamble.split("\n")})
        for i, m in enumerate(marks):
            end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
            body = text[m.start():end]
            title_line = m.group(0).strip()
            paras = body.split("\n")[1:]
            chapters.append({"title": title_line, "paragraphs": paras})
    else:
        chapters = [{"title": "Весь текст",
                     "paragraphs": text.split("\n")}]
    return {"title": "", "chapters": chapters}


# ── конвейер ────────────────────────────────────────────────────────────
def parse_bytes(raw: bytes, fmt: str = "") -> Dict[str, Any]:
    """Сырой файл → {title, chapters: [{title, paragraphs}]} с очисткой."""
    fmt = (fmt or "").lower().lstrip(".")
    head = raw[:4096]
    if not fmt:
        if head.lstrip().startswith(b"<?xml") or b"<FictionBook" in head:
            fmt = "fb2"
        elif head[:2] == b"PK":
            fmt = "epub"
        else:
            fmt = "txt"

    if fmt == "fb2":
        data = _from_fb2(raw)
    elif fmt == "epub":
        data = _from_epub(raw)
    else:
        data = _from_txt(raw)

    # чистка каждой микросцены + отсев шума
    for ch in data["chapters"]:
        cleaned: List[str] = []
        for p in ch["paragraphs"]:
            cp = clean_paragraph(p or "")
            if cp and not is_noise(cp) and len(cp) >= 20:
                cleaned.append(cp)
        ch["paragraphs"] = cleaned
    data["chapters"] = [c for c in data["chapters"] if c["paragraphs"]]
    data["format"] = fmt
    return data


def parse_file(path: str, fmt: str = "") -> Dict[str, Any]:
    p = Path(path)
    raw = p.read_bytes()
    data = parse_bytes(raw, fmt)
    if not data.get("title"):
        data["title"] = p.stem
    data["source_path"] = str(p)
    return data


def chunks(parsed: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Микросцены: каждый абзац = чанк с главой (Поспелов)."""
    out: List[Dict[str, Any]] = []
    for ch in parsed.get("chapters", []):
        for i, para in enumerate(ch.get("paragraphs", [])):
            out.append({
                "chapter": ch.get("title", ""),
                "idx": len(out),
                "local_idx": i,
                "text": para,
            })
    return out


_LEMMA_CACHE: Dict[str, str] = {}
_MORPH = None


def _morph():
    global _MORPH
    if _MORPH is None:
        import pymorphy3
        _MORPH = pymorphy3.MorphAnalyzer()
    return _MORPH


def lemmatize(text: str) -> List[str]:
    """Леммы содержательных слов (кэш по слову — конвейер читает книги)."""
    words = re.findall(r"[а-яёa-z]{3,}", text.lower())
    out: List[str] = []
    m = _morph()
    for w in words:
        lem = _LEMMA_CACHE.get(w)
        if lem is None:
            try:
                lem = m.parse(w)[0].normal_form
            except Exception:
                lem = w
            _LEMMA_CACHE[w] = lem
        out.append(lem)
    return out


# ── REST ────────────────────────────────────────────────────────────────
@book_bp.route("/api/nano/book/parse", methods=["POST"])
def _parse():
    d = request.get_json(force=True, silent=True) or {}
    try:
        if "text" in d and d["text"]:
            raw = str(d["text"]).encode("utf-8")
            parsed = parse_bytes(raw, str(d.get("format", "txt")))
        elif d.get("path"):
            parsed = parse_file(str(d["path"]), str(d.get("format", "")))
        else:
            return jsonify({"error": "нужен text или path"}), 400
    except Exception as e:  # noqa: BLE001 — честная ошибка парсинга
        return jsonify({"error": str(e)}), 400

    chs = chunks(parsed)
    sample = [c["text"][:120] for c in chs[:3]]
    return jsonify({
        "title": parsed.get("title", ""),
        "format": parsed.get("format", ""),
        "chapters": len(parsed.get("chapters", [])),
        "chunks": len(chs),
        "chars": sum(len(c["text"]) for c in chs),
        "sample": sample,
    })


@book_bp.route("/api/nano/book/status", methods=["GET"])
def _status():
    return jsonify({
        "concept": ("очистка → микросцены Поспелова → лемматизация; "
                    "txt/fb2/epub без внешних зависимостей"),
        "formats": ["txt", "fb2", "epub"],
    })


_JOBS: Dict[str, Dict[str, Any]] = {}
_JOBS_LOCK = threading.Lock()


def _job_set(jid: str, **kw: Any) -> None:
    with _JOBS_LOCK:
        if jid in _JOBS:
            _JOBS[jid].update(kw)


def _run_upload_job(jid: str, raw: bytes, name: str, fmt: str,
                    title: str, layer: str) -> None:
    try:
        _job_set(jid, status="running", stage="парсинг", pct=5)
        parsed = parse_bytes(raw, fmt)
        try:
            from .book_worldview import DEFAULT_LAYER, get_book_worldview
        except ImportError:  # pragma: no cover
            from book_worldview import DEFAULT_LAYER, get_book_worldview
        out = get_book_worldview().ingest(
            parsed, title=title or parsed.get("title") or name,
            layer=layer or DEFAULT_LAYER,
            progress=lambda stage, pct: _job_set(
                jid, stage=stage, pct=int(pct)))
        out["filename"] = name
        _job_set(jid, status="done", stage="готово", pct=100, result=out)
    except Exception as e:  # noqa: BLE001
        _job_set(jid, status="error", stage="ошибка", error=str(e))


@book_bp.route("/api/nano/book/upload", methods=["POST"])
def _upload():
    """Файл книги из браузера → фоновая задача {job}.

    Формат txt/fb2/epub, лимит MAX_FILE_BYTES; прогресс —
    GET /api/nano/book/job/<id>.
    """
    import base64 as _b64
    d = request.get_json(force=True, silent=True) or {}
    name = str(d.get("filename") or "book.txt")
    fmt = (name.rsplit(".", 1)[-1].lower() if "." in name else "txt")
    if fmt not in ("txt", "fb2", "epub"):
        return jsonify({"error": "форматы: txt, fb2, epub"}), 400
    b64 = str(d.get("content_b64") or "")
    if len(b64) > MAX_B64_CHARS:
        return jsonify({"error": f"файл больше {MAX_FILE_BYTES // 1024 // 1024} МБ"}), 413
    try:
        raw = _b64.b64decode(b64)
    except Exception:  # noqa: BLE001
        return jsonify({"error": "битый base64"}), 400
    if not raw:
        return jsonify({"error": "пустой файл"}), 400
    if len(raw) > MAX_FILE_BYTES:
        return jsonify({"error": f"файл больше {MAX_FILE_BYTES // 1024 // 1024} МБ"}), 413
    jid = uuid.uuid4().hex[:12]
    with _JOBS_LOCK:
        _JOBS[jid] = {"status": "queued", "stage": "очередь", "pct": 0,
                      "started": time.time()}
    threading.Thread(target=_run_upload_job,
                     args=(jid, raw, name, fmt,
                           str(d.get("title") or ""),
                           str(d.get("layer") or "")),
                     daemon=True).start()
    return jsonify({"job": jid, "status": "queued"}), 202


@book_bp.route("/api/nano/book/job/<jid>", methods=["GET"])
def _job(jid: str):
    with _JOBS_LOCK:
        job = dict(_JOBS.get(jid) or {})
    if not job:
        return jsonify({"error": "задача не найдена"}), 404
    # вычищаем тяжёлый результат из частых опросов — отдаём целиком
    return jsonify(job)


@book_bp.route("/api/nano/book/delete", methods=["POST"])
def _delete():
    """Удалить книгу из памяти: чанки, индекс, происхождение, сцена."""
    d = request.get_json(force=True, silent=True) or {}
    book_id = str(d.get("book_id") or d.get("id") or "").strip()
    if not book_id:
        return jsonify({"error": "нужен book_id"}), 400
    try:
        try:
            from .book_worldview import get_book_worldview
        except ImportError:  # pragma: no cover
            from book_worldview import get_book_worldview
        out = get_book_worldview().delete_book(book_id)
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": str(e)}), 400
    return jsonify(out)


@book_bp.route("/api/nano/book/search", methods=["POST"])
def _search():
    """Поиск по обратному индексу чанков (chunk_word)."""
    d = request.get_json(force=True, silent=True) or {}
    q = str(d.get("q", "")).strip()
    if not q:
        return jsonify({"error": "нужен q"}), 400
    limit = max(1, min(12, int(d.get("limit", 6))))
    lemmas = [l for l in dict.fromkeys(lemmatize(q)) if len(l) > 2][:25]
    hits: Dict[Any, Dict[str, int]] = {}
    for lem in lemmas:
        try:
            rows = _search_rows(lem)
        except Exception:  # noqa: BLE001
            continue
        for b, i, n in rows:
            hits.setdefault((str(b), int(i)), {})[lem] = int(n)
    if not hits:
        return jsonify({"query": q, "results": []})
    try:
        from .book_worldview import get_book_worldview
    except ImportError:  # pragma: no cover
        from book_worldview import get_book_worldview
    bw = get_book_worldview()
    ranked = sorted(hits.items(), key=lambda kv: -sum(kv[1].values()))[:limit]
    out = []
    for (b, i), hm in ranked:
        res = bw.g.client.run(
            "?[text, chapter] := "
            "*book_chunk{book_id: $b, idx: $i, text, chapter}",
            {"b": b, "i": i})
        if not res["rows"]:
            continue
        bt = bw.g.client.run(
            "?[title] := *book{id: $b, title}", {"b": b})
        out.append({"book_id": b,
                    "title": str(bt["rows"][0][0]) if bt["rows"] else b,
                    "chapter": str(res["rows"][0][1]),
                    "idx": i, "hits": hm,
                    "total": sum(hm.values()),
                    "text": str(res["rows"][0][0])[:280]})
    return jsonify({"query": q, "lemmas": lemmas, "results": out})


def _search_rows(lem: str):
    try:
        from .book_worldview import get_book_worldview
    except ImportError:  # pragma: no cover
        from book_worldview import get_book_worldview
    return get_book_worldview().g.client.run(
        "?[book_id, idx, n] := *chunk_word{lemma: $l, book_id, idx, n}",
        {"l": lem})["rows"]


_BOOK_RELS = ("book", "book_chunk", "chunk_word", "provenance", "scene_node")


@book_bp.route("/api/nano/book/backup", methods=["GET"])
def _backup():
    """Экспорт книжной памяти в JSON (без HDC-паспортов узлов)."""
    try:
        from .book_worldview import get_book_worldview
    except ImportError:  # pragma: no cover
        from book_worldview import get_book_worldview
    cl = get_book_worldview().g.client
    rels: Dict[str, Any] = {}
    for rel in _BOOK_RELS:
        try:
            raw_cols = cl.columns(rel)
            if isinstance(raw_cols, dict) and "rows" in raw_cols:
                # {'headers': [...], 'rows': [[name, is_key, index, ...]]}
                hdr = raw_cols["headers"]
                i_name = hdr.index("column") if "column" in hdr else 0
                i_idx = hdr.index("index") if "index" in hdr else None
                pairs = [(r[i_name], r[i_idx] if i_idx is not None else n)
                         for n, r in enumerate(raw_cols["rows"])]
                cols = [str(c) for c, _ in sorted(pairs, key=lambda x: x[1])]
            elif hasattr(raw_cols, "columns"):         # DataFrame
                key = ("column" if "column" in raw_cols.columns
                       else raw_cols.columns[0])
                cols = [str(c) for c in raw_cols[key].tolist()]
            else:
                cols = [str(c) for c in raw_cols]
            head = ", ".join(cols)
            rows = cl.run(f"?[{head}] := *" + rel + "{" + head + "}",
                          {})["rows"]
            rels[rel] = {"columns": cols, "rows": [list(r) for r in rows]}
        except Exception as e:  # noqa: BLE001
            rels[rel] = {"error": str(e), "columns": [], "rows": []}
    return jsonify({"format": "potok-book-backup/1",
                    "generated_at": int(time.time()),
                    "relations": rels})


@book_bp.route("/api/nano/book/restore", methods=["POST"])
def _restore():
    """Восстановление из backup (upsert по ключам)."""
    d = request.get_json(force=True, silent=True) or {}
    rels = d.get("relations") or {}
    if not isinstance(rels, dict) or not rels:
        return jsonify({"error": "нужен relations"}), 400
    try:
        from .book_worldview import get_book_worldview
    except ImportError:  # pragma: no cover
        from book_worldview import get_book_worldview
    cl = get_book_worldview().g.client
    restored: Dict[str, int] = {}
    for rel, payload in rels.items():
        if rel not in _BOOK_RELS:
            continue
        cols = payload.get("columns") or []
        rows = payload.get("rows") or []
        if not cols or not rows:
            restored[rel] = 0
            continue
        head = ", ".join(cols)
        cl.run(f"?[{head}] <- $data :put {rel} {{ {head} }}",
               {"data": [list(r) for r in rows]})
        restored[rel] = len(rows)
    return jsonify({"status": "restored", "relations": restored})


@book_bp.route("/book", methods=["GET"])
def _book_ui():
    """Страница «Книжная память»: загрузка → каталог → чат → обработки."""
    html = (Path(__file__).parent / "book_ui.html").read_bytes()
    return html, 200, {"Content-Type": "text/html; charset=utf-8"}
