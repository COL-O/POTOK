#!/usr/bin/env python3
"""matryoshka4/organism/living_graph.py — Этап Н1: «Живой узел» (живой граф).

Концепт «Нано-нейросети» (docs/КОНЦЕПТ-НАНО-НЕЙРОСЕТИ.md), этап Н1 —
плотность знания. Модули подсказок, вшитые в этот орган:

  * **Знак Осипова** — узел хранит тройной лист: Образ (`image`, JSON-признаки),
    Значение (рёбра в `living_edge`), Смысл (`sense`, JSON-цели/оценки);
  * **Веполь Альтшуллера** — ребро обязано иметь Поле: `В1 —[Поле]→ В2`,
    без поля (голая связь) не записывается;
  * **Шкалы Поспелова** — на ребре три мини-шкалы: время (`t_scale`),
    место (`p_scale`), оценка (`e_scale`): «до/после», «близко/далеко»,
    «полезно/опасно»;
  * **Троичность Брусенцова** — статус ребра: `+1` факт, `0` неизвестно
    (не проводит — уходит в `unknown` для ДСМ-гипотезы, этап Н3), `−1`
    запрет-барьер (не проводит, попадает в `barriers`);
  * **Пластичность нанопроволок** — проводимость `w ∈ [0.01, 1.0]`:
    `activate()` `+0.05` за успех (как bump Ромашек), `decay()` `-0.001`
    в сутки неиспользуемым (пол — `0.01`): активное «на поверхности»;
  * **HDC-голограмма** — узлу автоматически считается паспорт 64 Б
    (daisy `fold512(encode_text(...))` — та же кодовая книга, что в поле
    Ромашек: образы совместимы);
  * **ДНК-капсула** — документируется: `packbits`-упаковка 512 → 64 Б и
    есть «молекулярный» носитель; реальная химия — только ссылка (нано-правило).

`spread()` — резонатор Слоя А→Б: по seed-узлам ставится заряд `E = 1.0`,
он течёт только по ребрам `+1` с затуханием `E · w · 0.7` (глубина по
умолчанию 4) и возвращает «подсвеченное облако» топ-K узлов (по умолчанию
10–30). Ребра `0` не проводят, но копятся в `unknown`; `−1` — барьер.

REST (blueprint `living_bp`, зарегистрирован в neural_mesh):
  POST /api/nano/living/node    {id, image?, sense?, lex?}
  POST /api/nano/living/edge    {src, field, dst, status?, scales?, w?}
  POST /api/nano/living/activate {src, field, dst, gain?}
  POST /api/nano/living/decay   {}
  POST /api/nano/living/spread  {seeds: [...], top_k?, steps?}
  POST /api/nano/living/demo    {}
  GET  /api/nano/living/status
"""

from __future__ import annotations

import json
import time
from typing import Any, Dict, List, Optional

import pycozo
from flask import Blueprint, jsonify, request

try:  # три стиля импорта: пакет установки, корень репо, плоский каталог
    from .daisy_chat import encode_text, fold512
except ImportError:  # pragma: no cover
    try:
        from matryoshka4.organism.daisy_chat import encode_text, fold512
    except ImportError:
        from daisy_chat import encode_text, fold512

living_bp = Blueprint("living", __name__)

DAY = 86_400.0
W_FLOOR = 0.01
W_CAP = 1.0
W_BUMP = 0.05        # «нанопроволоки»: +0.05 за успешный ответ
W_DECAY = 0.001      # −0.001 в сутки неиспользуемой связи
SPREAD_DAMP = 0.7    # затухание заряда E · w · 0.7
STATUS_VALID = (-1, 0, 1)

_DEFAULT: Optional["LivingGraph"] = None


def _j(v: Any) -> str:
    return json.dumps(v if v is not None else {}, ensure_ascii=False)


def _loads(s: str) -> Any:
    try:
        return json.loads(s or "{}")
    except (TypeError, ValueError):
        return {}


class LivingGraph:
    """Живой граф: карточки знаков + вепольные мостики с проводимостью."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self.client = pycozo.Client("sqlite", db_path, dataframe=False)
        try:
            self.client.run(
                ":create living_node {id: String => image: String, "
                "sense: String, hdc: Bytes, lex: String, energy: Float, "
                "archetype_id: String, polarity: Float}"
            )
        except Exception:
            pass
        try:
            self.client.run(
                ":create living_edge {src: String, field: String, dst: String => "
                "status: Int, t_scale: String, p_scale: String, e_scale: String, "
                "w: Float, last_used: Float, hits: Int, level_z: Int}"
            )
        except Exception:
            pass
        self._migrate_node_schema()
        self._migrate_edge_schema()

    def _migrate_edge_schema(self) -> None:
        """Идемпотентная миграция living_edge под актуальный код.

        Код пишет/читает поле level_z (11 колонок), а база прежней версии
        имеет 10 — запись рёбер падает «required column level_z not found»
        (ошибка глотается вызывающим try/except). Здесь недостающее поле
        добавляется переносом существующих строк (данные не теряются).
        """
        try:
            cols = self.client.run("::columns living_edge")["rows"]
        except Exception:
            return
        names = {r[0] for r in cols}
        if "level_z" in names:
            return
        base = ["src", "field", "dst", "status", "t_scale", "p_scale",
                "e_scale", "w", "last_used", "hits"]
        have = [c for c in base if c in names]
        try:
            rows = self.client.run(
                "?[%s] := *living_edge{%s}" % (", ".join(have), ", ".join(have))
            )["rows"]
            self.client.run("::remove living_edge")
            self.client.run(
                ":create living_edge {src: String, field: String, dst: String => "
                "status: Int, t_scale: String, p_scale: String, e_scale: String, "
                "w: Float, last_used: Float, hits: Int, level_z: Int}"
            )
            data = []
            for r in rows:
                d = dict(zip(have, r))
                data.append([
                    d.get("src"), d.get("field"), d.get("dst"),
                    int(d.get("status", 0) or 0),
                    str(d.get("t_scale", "—")), str(d.get("p_scale", "—")),
                    str(d.get("e_scale", "—")),
                    float(d.get("w", 0.5) or 0.5),
                    float(d.get("last_used", 0.0) or 0.0),
                    int(d.get("hits", 0) or 0), -1,
                ])
            if data:
                self.client.run(
                    "?[src, field, dst, status, t_scale, p_scale, e_scale, "
                    "w, last_used, hits, level_z] <- $data :put living_edge "
                    "{src, field, dst, status, t_scale, p_scale, e_scale, "
                    "w, last_used, hits, level_z}",
                    {"data": data},
                )
        except Exception:
            pass

    def _migrate_node_schema(self) -> None:
        """Идемпотентная миграция living_node под актуальный код.

        После обновления код ждёт поля archetype_id/polarity (A3), а база,
        созданная прежней версией, их не имеет — чтение падает
        «stored relation does not have field». Здесь недостающие поля
        добавляются переносом существующих строк (данные не теряются).
        """
        try:
            cols = self.client.run("::columns living_node")["rows"]
        except Exception:
            return
        names = {r[0] for r in cols}
        if {"archetype_id", "polarity"} <= names:
            return
        base = ["id", "image", "sense", "hdc", "lex", "energy"]
        have = [c for c in base if c in names]
        try:
            rows = self.client.run(
                "?[%s] := *living_node{%s}" % (", ".join(have), ", ".join(have))
            )["rows"]
            self.client.run("::remove living_node")
            self.client.run(
                ":create living_node {id: String => image: String, "
                "sense: String, hdc: Bytes, lex: String, energy: Float, "
                "archetype_id: String, polarity: Float}"
            )
            data = []
            for r in rows:
                d = dict(zip(have, r))
                data.append([
                    d.get("id"), d.get("image", "{}"), d.get("sense", "{}"),
                    d.get("hdc", b""), d.get("lex", "{}"),
                    float(d.get("energy", 0.0) or 0.0), "", 0.0,
                ])
            if data:
                self.client.run(
                    "?[id, image, sense, hdc, lex, energy, archetype_id, polarity] "
                    "<- $data :put living_node {id, image, sense, hdc, lex, energy, "
                    "archetype_id, polarity}",
                    {"data": data},
                )
        except Exception:
            pass

    # ── узел: тройной лист знака + голограмма ────────────────────────────
    def put_node(self, node_id: str, image: Optional[Dict[str, Any]] = None,
                 sense: Optional[Dict[str, Any]] = None,
                 lex: Optional[Dict[str, Any]] = None,
                 hdc: Optional[bytes] = None) -> Dict[str, Any]:
        """Образ (признаки) + Смысл (цели) + Лексика; голограмма — из текста."""
        if not node_id:
            raise ValueError("узел обязан иметь id")
        if hdc is None:
            parts = [str(node_id)]
            parts += [f"{k} {v}" for k, v in (image or {}).items()]
            parts += [str(v) for v in (sense or {}).values()]
            hdc = fold512(encode_text(" ".join(parts)))
        # A3: ячейка помнит архетип — перезапись не обнуляет его
        arch, pol = "", 0.0
        try:
            old = self.client.run(
                "?[archetype_id, polarity] := *living_node{id: $id, "
                "archetype_id, polarity}", {"id": node_id})["rows"]
            if old:
                arch = old[0][0] or ""
                pol = float(old[0][1] or 0.0)
        except Exception:  # noqa: BLE001 — старая схема без полей
            pass
        self.client.run(
            "?[id, image, sense, hdc, lex, energy, archetype_id, polarity] <- $data "
            ":put living_node {id, image, sense, hdc, lex, energy, "
            "archetype_id, polarity}",
            {"data": [[node_id, _j(image), _j(sense), hdc, _j(lex), 0.0,
                       arch, pol]]},
        )
        return {"id": node_id, "hdc": hdc, "hdc_bits": len(hdc) * 8}

    def get_node(self, node_id: str) -> Optional[Dict[str, Any]]:
        res = self.client.run(
            "?[id, image, sense, hdc, lex, energy, archetype_id, polarity] := "
            "*living_node{id: $id, id, image, sense, hdc, lex, energy, "
            "archetype_id, polarity}, id == $id",
            {"id": node_id},
        )
        if not res["rows"]:
            return None
        r = res["rows"][0]
        return {"id": r[0], "image": _loads(r[1]), "sense": _loads(r[2]),
                "hdc": r[3], "lex": _loads(r[4]), "energy": float(r[5]),
                "archetype_id": r[6] or "",
                "polarity": float(r[7] or 0.0)}

    # ── ребро: веполь + шкалы + троичность + проводимость ────────────────
    def put_edge(self, src: str, field: str, dst: str, status: int = 1,
                 scales: Optional[Dict[str, str]] = None, w: float = 0.5,
                 now: Optional[float] = None) -> Dict[str, Any]:
        """Вепольный мостик: В1 —[Поле]→ В2. Поле обязательно (нет «голых» связей)."""
        if not src or not dst:
            raise ValueError("ребро обязано иметь src и dst")
        if not field or not str(field).strip():
            raise ValueError("веполь: у ребра обязано быть Поле (field)")
        if int(status) not in STATUS_VALID:
            raise ValueError("троичность: status ∈ {-1, 0, +1}")
        w = min(W_CAP, max(W_FLOOR, float(w)))
        sc = scales or {}
        self.client.run(
            "?[src, field, dst, status, t_scale, p_scale, e_scale, w, "
            "last_used, hits, level_z] <- $data :put living_edge {src, "
            "field, dst, status, t_scale, p_scale, e_scale, w, last_used, "
            "hits, level_z}",
            {"data": [[src, str(field), dst, int(status),
                       str(sc.get("time", "—")), str(sc.get("place", "—")),
                       str(sc.get("eval", "—")), w,
                       float(now if now is not None else time.time()), 0,
                       -1]]},
        )
        return {"src": src, "field": field, "dst": dst, "status": int(status),
                "w": w}

    def get_edge(self, src: str, field: str, dst: str) -> Optional[Dict[str, Any]]:
        res = self.client.run(
            "?[src, field, dst, status, t_scale, p_scale, e_scale, w, "
            "last_used, hits, level_z] := *living_edge{src: $src, src, "
            "field, dst, status, t_scale, p_scale, e_scale, w, last_used, "
            "hits, level_z}, "
            "src == $src, field == $field, dst == $dst",
            {"src": src, "field": field, "dst": dst},
        )
        if not res["rows"]:
            return None
        r = res["rows"][0]
        return {"src": r[0], "field": r[1], "dst": r[2], "status": int(r[3]),
                "scales": {"time": r[4], "place": r[5], "eval": r[6]},
                "w": float(r[7]), "last_used": float(r[8]), "hits": int(r[9]),
                "level_z": int(r[10])}

    def edges_between(self, a: str, b: str) -> List[Dict[str, Any]]:
        """Все рёбра между парой узлов (в обе стороны) — для щита/связок Н2."""
        res = self.client.run(
            "?[src, field, dst, status, t_scale, p_scale, e_scale, w, "
            "last_used, hits] := *living_edge{src, src, field, dst, status, "
            "t_scale, p_scale, e_scale, w, last_used, hits}, "
            "(src == $a && dst == $b) || (src == $b && dst == $a)",
            {"a": a, "b": b},
        )
        out: List[Dict[str, Any]] = []
        for r in res["rows"]:
            out.append({"src": r[0], "field": r[1], "dst": r[2],
                        "status": int(r[3]),
                        "scales": {"time": r[4], "place": r[5], "eval": r[6]},
                        "w": float(r[7]), "last_used": float(r[8]),
                        "hits": int(r[9])})
        return out

    def out_edges(self, src: str,
                  status: Optional[int] = None) -> List[Dict[str, Any]]:
        """Исходящие рёбра узла (опционально — только с данным статусом)."""
        q = ("?[field, dst, status, w] := *living_edge{src: $s, src, field, "
             "dst, status, w}, src == $s")
        params: Dict[str, Any] = {"s": src}
        if status is not None:
            q += ", status == $st"
            params["st"] = int(status)
        res = self.client.run(q, params)
        return [{"src": src, "field": r[0], "dst": r[1],
                 "status": int(r[2]), "w": float(r[3])} for r in res["rows"]]

    def _all_edges(self) -> List[List[Any]]:
        res = self.client.run(
            "?[src, field, dst, status, t_scale, p_scale, e_scale, w, "
            "last_used, hits, level_z] := *living_edge{src, field, dst, "
            "status, t_scale, p_scale, e_scale, w, last_used, hits, "
            "level_z}"
        )
        return res["rows"]

    # ── нанопроволоки: активация и затухание ─────────────────────────────
    def activate(self, src: str, field: str, dst: str,
                 gain: float = W_BUMP, now: Optional[float] = None) -> float:
        """Связь помогла ответу → проводимость растёт (как bump usage/resonance)."""
        e = self.get_edge(src, field, dst)
        if e is None:
            raise KeyError(f"нет ребра {src} —[{field}]→ {dst}")
        w = min(W_CAP, e["w"] + float(gain))
        self.client.run(
            "?[src, field, dst, status, t_scale, p_scale, e_scale, w, "
            "last_used, hits, level_z] <- $data :put living_edge {src, "
            "field, dst, status, t_scale, p_scale, e_scale, w, last_used, "
            "hits, level_z}",
            {"data": [[src, field, dst, e["status"], e["scales"]["time"],
                       e["scales"]["place"], e["scales"]["eval"], w,
                       float(now if now is not None else time.time()),
                       e["hits"] + 1, e.get("level_z", -1)]]},
        )
        return w

    def decay(self, now: Optional[float] = None, rate: float = W_DECAY) -> Dict[str, Any]:
        """−rate·сутки неиспользуемым связям (пол W_FLOOR): активное на поверхности."""
        now = float(now if now is not None else time.time())
        checked = decayed = 0
        rows: List[List[Any]] = []
        for r in self._all_edges():
            checked += 1
            src, field, dst, status = r[0], r[1], r[2], int(r[3])
            w, last_used, hits = float(r[7]), float(r[8]), int(r[9])
            days = (now - last_used) / DAY
            if days < 1.0:
                continue
            new_w = max(W_FLOOR, w - rate * days)
            if new_w < w - 1e-9:
                decayed += 1
                rows.append([src, field, dst, status, r[4], r[5], r[6], new_w,
                             last_used, hits, r[10]])
        if rows:
            self.client.run(
                "?[src, field, dst, status, t_scale, p_scale, e_scale, w, "
                "last_used, hits, level_z] <- $data :put living_edge {src, "
                "field, dst, status, t_scale, p_scale, e_scale, w, "
                "last_used, hits, level_z}",
                {"data": rows},
            )
        return {"checked": checked, "decayed": decayed}

    # ── резонатор: подсвеченное облако Слоя А → Слой Б ───────────────────
    def spread(self, seeds: List[str], top_k: int = 24, steps: int = 4,
               floor: float = 0.01) -> Dict[str, Any]:
        """Заряд E=1.0 по семенам течёт только по +1 с затуханием E·w·0.7.

        Возвращает топ-K подсвеченных узлов + «unknown» (статус 0 → ДСМ, Н3)
        + «barriers» (статус −1: проверенные запреты, не проводят).
        """
        top_k = max(1, min(int(top_k), 64))
        seeds = [s for s in (seeds or []) if s]
        if not seeds:
            return {"lit": [], "unknown": [], "barriers": [], "note": "нет семян"}
        energy: Dict[str, float] = {s: 1.0 for s in seeds}
        frontier: List[tuple] = [(s, 1.0, 0) for s in seeds]
        unknown: Dict[tuple, None] = {}
        barriers: Dict[tuple, None] = {}
        while frontier:
            node, e, depth = frontier.pop(0)
            if depth >= steps:
                continue
            res = self.client.run(
                "?[field, dst, status, w] := *living_edge{src: $s, src, field, "
                "dst, status, w}, src == $s",
                {"s": node},
            )
            for field, dst, status, w in res["rows"]:
                key = (node, field, dst, int(status))
                if int(status) == 0:
                    unknown[key] = None
                    continue
                if int(status) == -1:
                    barriers[key] = None
                    continue
                child = e * float(w) * SPREAD_DAMP
                if child < floor:
                    continue
                if energy.get(dst, 0.0) < child:
                    energy[dst] = child
                    frontier.append((dst, child, depth + 1))
        lit = sorted(({"id": k, "energy": round(v, 4)}
                      for k, v in energy.items()),
                     key=lambda d: -d["energy"])[:top_k]
        return {
            "lit": lit,
            "unknown": [list(k) for k in unknown],
            "barriers": [list(k) for k in barriers],
            "seed_count": len(seeds),
        }

    # ── статус ───────────────────────────────────────────────────────────
    def stats(self) -> Dict[str, Any]:
        nodes = self.client.run("?[id] := *living_node{id}")["rows"]
        edges = self._all_edges()
        hist = {"+1": 0, "0": 0, "-1": 0}
        ws: List[float] = []
        hits = 0
        for r in edges:
            hist[{1: "+1", 0: "0", -1: "-1"}[int(r[3])]] += 1
            ws.append(float(r[7]))
            hits += int(r[9])
        return {
            "nodes": len(nodes),
            "edges": len(edges),
            "status_hist": hist,
            "w_avg": round(sum(ws) / len(ws), 4) if ws else 0.0,
            "w_min": min(ws) if ws else 0.0,
            "w_max": max(ws) if ws else 0.0,
            "hits_total": hits,
            "db": self.db_path,
        }


def get_living_graph() -> LivingGraph:
    global _DEFAULT
    if _DEFAULT is None:
        from pathlib import Path
        base = Path(__file__).resolve().parent.parent / "data" / "cozo"
        base.mkdir(parents=True, exist_ok=True)
        _DEFAULT = LivingGraph(str(base / "living.db"))
    return _DEFAULT


# ── REST ────────────────────────────────────────────────────────────────
def _safe(rec):
    """JSON-безопасная копия записи узла: байты (hdc и пр.) → base64."""
    import base64 as _b64
    out = {}
    for k, v in rec.items():
        if isinstance(v, bytes):
            out[k] = (v.decode("utf-8", "replace") if k in ("lex", "sense")
                      else _b64.b64encode(v).decode("ascii"))
        else:
            out[k] = v
    return out


@living_bp.route("/api/nano/living/node", methods=["POST"])
def _node():
    d = request.get_json(force=True, silent=True) or {}
    try:
        return jsonify(_safe(get_living_graph().put_node(
            str(d.get("id", "")).strip(), d.get("image"), d.get("sense"),
            d.get("lex"))))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@living_bp.route("/api/nano/living/edge", methods=["POST"])
def _edge():
    d = request.get_json(force=True, silent=True) or {}
    try:
        return jsonify(get_living_graph().put_edge(
            d.get("src", ""), d.get("field", ""), d.get("dst", ""),
            int(d.get("status", 1)), d.get("scales"),
            float(d.get("w", 0.5)), d.get("now")))
    except (ValueError, TypeError) as e:
        return jsonify({"error": str(e)}), 400


@living_bp.route("/api/nano/living/activate", methods=["POST"])
def _activate():
    d = request.get_json(force=True, silent=True) or {}
    try:
        w = get_living_graph().activate(d.get("src", ""), d.get("field", ""),
                                        d.get("dst", ""),
                                        float(d.get("gain", W_BUMP)), d.get("now"))
        return jsonify({"w": round(w, 4)})
    except (KeyError, ValueError, TypeError) as e:
        return jsonify({"error": str(e)}), 400


@living_bp.route("/api/nano/living/decay", methods=["POST"])
def _decay():
    d = request.get_json(force=True, silent=True) or {}
    return jsonify(get_living_graph().decay(now=d.get("now"),
                                            rate=float(d.get("rate", W_DECAY))))


@living_bp.route("/api/nano/living/spread", methods=["POST"])
def _spread():
    d = request.get_json(force=True, silent=True) or {}
    seeds = d.get("seeds") or []
    if isinstance(seeds, str):
        seeds = [seeds]
    return jsonify(get_living_graph().spread(
        [str(s) for s in seeds], top_k=int(d.get("top_k", 24)),
        steps=int(d.get("steps", 4))))


@living_bp.route("/api/nano/living/demo", methods=["POST"])
def _demo():
    """Огонь/Вода/Пар: живой пример мостиков (включая барьер и неизвестное)."""
    g = get_living_graph()
    now = time.time()
    g.put_node("огонь", {"температура": "высокая", "свет": "яркий"},
               {"польза": "+1 тепло", "опасность": "+1 ожог"},
               {"слово": "огонь", "род": "муж"})
    g.put_node("вода", {"агрегат": "жидкость"}, {"польза": "+1 жизнь"},
               {"слово": "вода", "род": "жен"})
    g.put_node("пар", {"агрегат": "газ"}, {"опасность": "+1 обжиг"},
               {"слово": "пар", "род": "муж"})
    g.put_node("криптонит", {"метафора": "выдумка"}, {}, {"слово": "криптонит"})
    g.put_edge("огонь", "НАГРЕВАЕТ", "вода", 1,
               {"time": "до", "place": "контакт", "eval": "полезно"}, 0.8, now)
    g.put_edge("вода", "ИСПАРЯЕТСЯ_В", "пар", 1,
               {"time": "после", "place": "контакт", "eval": "нейтрально"}, 0.7, now)
    g.put_edge("огонь", "ЗАМОРАЖИВАЕТ", "вода", -1,
               {"time": "никогда", "place": "—", "eval": "ложь"}, 0.5, now)
    g.put_edge("огонь", "СВЯЗАН_С", "криптонит", 0,
               {"time": "—", "place": "—", "eval": "неизвестно"}, 0.5, now)
    g.put_edge("пар", "ГАСИТ", "огонь", 1,
               {"time": "после", "place": "контакт", "eval": "полезно"}, 0.3, now)
    out = g.spread(["огонь"], top_k=10)
    out["stats"] = g.stats()
    return jsonify(out)


@living_bp.route("/api/nano/living/status", methods=["GET"])
def _status():
    st = get_living_graph().stats()
    st["concept"] = ("Н1 «Живой узел»: веполь + шкалы + троичность + "
                     "проводимость w (нанопроволоки) + голограмма HDC")
    return jsonify(st)


def _main() -> None:  # pragma: no cover
    g = get_living_graph()
    print(json.dumps(g.stats(), ensure_ascii=False, indent=2))


if __name__ == "__main__":  # pragma: no cover
    _main()
