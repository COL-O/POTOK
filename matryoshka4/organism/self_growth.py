#!/usr/bin/env python3
"""matryoshka4/organism/self_growth.py — «Саморост» (концепт: система
сама замечает падение качества и сама пристраивает новые связи).

Механика (без градиентов, честные статусы):
  * каждый ответ моста — наблюдение: success (law/цитата) с sim либо
    ошибка (Статус 0 / провал моста);
  * скользящее окно: error_rate = ошибок / наблюдений;
    Error > 0.25 (ERROR_MAX) при n ≥ MIN_N → РОСТ;
  * ΔQ = Q(последние 10) − Q(предыдущие 10) > EPS_DQ → РОСТ
    (моментум: система растёт, когда качество только что подросло);
  * РОСТ: кандидат-связи — пара атомов, живущих в одном чанке книги,
    между которыми рёбра ещё нет → новое ребро status=0 (честно:
    не подтверждено), w=W_SEED, place=«саморост»;
  * ЗАТУХАНИЕ λ (поверх sleep_consolidator/mgua_exam): w·e^(−λ·Δt),
    λ = LAMBDA_DAY в день; w < W_MIN → связь убирается.
    Пороги концепта: Error 0.25, ΔQ>ε, w<0.05.

REST (blueprint `book_bp`):
  GET  /api/nano/growth/status  → окно, error_rate, ΔQ, счётчики
  POST /api/nano/growth/record  → {sim, ok} (ручное наблюдение)
  POST /api/nano/growth/decay   → применить затухание λ
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from typing import Any, Deque, Dict, List, Optional, Tuple

try:  # package mode
    from .book_worldview import get_book_worldview
except ImportError:  # pragma: no cover — flat mode
    from book_worldview import get_book_worldview

# ── пороги концепта ─────────────────────────────────────────────────────
ERROR_MAX = 0.25     # Error > 0.25 → рост
EPS_DQ = 0.05        # ΔQ > ε → рост (моментум)
WINDOW = 40          # окно наблюдений
MIN_N = 16           # минимум наблюдений до первого решения
LAMBDA_DAY = 0.08    # λ затухания связей самороста (в день)
W_SEED = 0.30        # стартовый вес новой связи
W_MIN = 0.05         # ниже — связь убирается (w < 0.05 по концепту)
GROW_CAP = 8         # сколько связей за один рост
QUOTA_CHUNKS = 400   # сколько чанков просматривать при поиске кандидатов


class SelfGrowth:
    """Окно качества + рост связей + затухание λ."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._obs: Deque[Tuple[float, bool]] = deque(maxlen=WINDOW)
        self.grown = 0
        self.decayed = 0
        self.removed = 0
        self.triggers: List[str] = []
        self._n_at_grow = 0

    # ── наблюдения ──────────────────────────────────────────────────────
    def record(self, sim: float, ok: bool) -> Dict[str, Any]:
        """Один ответ системы. ok=False — ошибка (нет ответа/провал)."""
        if not ok:
            # №151: ошибка ответа = неожиданность → очередь сна
            try:
                from .sleep_consolidator import push_surprise  # noqa: PLC0415
                push_surprise({"kind": "answer_error",
                               "sim": float(sim)})
            except Exception:  # noqa: BLE001
                pass
        with self._lock:
            self._obs.append((float(sim if ok else 0.0), bool(ok)))
            stats = self._stats_locked()
            trigger = None
            if stats["n"] >= MIN_N:
                if stats["error_rate"] > ERROR_MAX:
                    trigger = "error"
                elif stats["dq"] is not None and stats["dq"] > EPS_DQ:
                    trigger = "dq"
            # кулдаун: один рост не чаще MIN_N новых наблюдений
            if trigger and len(self._obs) >= self._n_at_grow + MIN_N:
                self._grow(trigger)
                # кулдаун ставится и при 0 — не сканируем базу на каждый ответ
                self._n_at_grow = len(self._obs)
        out = dict(stats)
        out["trigger"] = trigger
        return out

    def _stats_locked(self) -> Dict[str, Any]:
        n = len(self._obs)
        if not n:
            return {"n": 0, "error_rate": 0.0, "q": 0.0, "dq": None}
        errs = sum(1 for _, ok in self._obs if not ok)
        q = sum(s for s, _ in self._obs) / n
        dq = None
        if n >= 20:
            recent = list(self._obs)[-10:]
            prev = list(self._obs)[-20:-10]
            q_new = sum(s for s, _ in recent) / len(recent)
            q_old = sum(s for s, _ in prev) / len(prev)
            dq = round(q_new - q_old, 4)
        return {"n": n, "error_rate": round(errs / n, 4),
                "q": round(q, 4), "dq": dq}

    def status(self) -> Dict[str, Any]:
        with self._lock:
            out = self._stats_locked()
        bw = get_book_worldview()
        try:
            seeds = bw.g.client.run(
                "?[src, field, dst] := "
                "*living_edge{src, field, dst, p_scale: $p}",
                {"p": "саморост"})
            n_seed = len(seeds["rows"])
        except Exception:  # noqa: BLE001
            n_seed = -1
        try:
            logs = bw.g.client.run(
                "?[at, kind, detail, w] := *growth_log{at, kind, detail, w}")
            n_logs = len(logs["rows"])
        except Exception:  # noqa: BLE001
            n_logs = -1
        out.update({
            "constants": {"ERROR_MAX": ERROR_MAX, "EPS_DQ": EPS_DQ,
                          "WINDOW": WINDOW, "MIN_N": MIN_N,
                          "LAMBDA_DAY": LAMBDA_DAY, "W_SEED": W_SEED,
                          "W_MIN": W_MIN, "GROW_CAP": GROW_CAP},
            "grown": self.grown, "decay_calls": self.decayed,
            "removed": self.removed, "seed_edges": n_seed,
            "log_rows": n_logs, "triggers": self.triggers[-10:],
        })
        return out

    def reset(self) -> None:
        with self._lock:
            self._obs.clear()
            self.triggers.clear()
            self._n_at_grow = 0

    # ── рост ────────────────────────────────────────────────────────────
    def _grow(self, kind: str) -> int:
        """Кандидат-связи из совместных чанков (status=0 до подтверждения)."""
        bw = get_book_worldview()
        cl = bw.g.client
        try:
            self._ensure_schema(cl)
            #1) атомы
            nodes = {r[0] for r in cl.run(
                "?[id] := *living_node{id}")["rows"]
                if str(r[0]).startswith("n:") and "|" not in str(r[0])}
            #2) чанки → леммы (последние книги; лимит QUOTA_CHUNKS)
            chunks = cl.run(
                "?[book_id, idx] := *book_chunk{book_id, idx}")["rows"]
            pairs: Dict[Tuple[str, str], int] = {}
            for b, i in chunks[:QUOTA_CHUNKS]:
                lemmas = [r[0] for r in cl.run(
                    "?[lemma] := *chunk_word{book_id: $b, idx: i, lemma}",
                    {"b": b})["rows"]]
                atoms = [l for l in lemmas if f"n:{l}" in nodes]
                for a in range(len(atoms)):
                    for c in range(a + 1, len(atoms)):
                        key = tuple(sorted((atoms[a], atoms[c])))
                        if key[0] != key[1]:
                            pairs[key] = pairs.get(key, 0) + 1
            if not pairs:
                return 0
            #3) уже существующие рёбра — не дублируем
            exist = {(str(r[0]), str(r[1])) for r in cl.run(
                "?[src, dst] := *living_edge{src, dst}")["rows"]}
            cand = [p for p, _ in sorted(pairs.items(),
                                         key=lambda kv: -kv[1])
                    if p not in exist and (p[1], p[0]) not in exist]
            now = time.time()
            grown = 0
            for a, b2 in cand[:GROW_CAP]:
                try:
                    # eval — ЧИСЛО (пересчёт полярности делает float):
                    # kind уходит в time-шкалу
                    bw.g.put_edge(
                        f"n:{a}", "саморост", f"n:{b2}",
                        status=0, w=W_SEED,
                        scales={"time": f"саморост:{kind}",
                                "place": "саморост", "eval": "+0.0"},
                        now=now)
                    grown += 1
                except Exception:  # noqa: BLE001
                    continue
            if grown:
                cl.run(
                    "?[at, kind, detail, w] <- $data "
                    ":put growth_log {at, kind, detail, w}",
                    {"data": [[now, kind,
                               f"пар: {grown} (окно n={len(self._obs)})",
                               W_SEED]]})
            self.grown += grown
            self.triggers.append(kind)
        except Exception:  # noqa: BLE001 — саморост не должен ломать ответ
            return 0
        return grown

    @staticmethod
    def _ensure_schema(cl) -> None:
        try:
            cl.run(":create growth_log {at, kind, detail => w}", {})
        except Exception:  # noqa: BLE001 — уже создана
            pass

    # ── затухание λ ─────────────────────────────────────────────────────
    def decay(self, now: Optional[float] = None) -> Dict[str, Any]:
        """w·e^(−λ·Δt) для связей «саморост»; w < W_MIN → убрать."""
        now = now if now is not None else time.time()
        bw = get_book_worldview()
        cl = bw.g.client
        try:
            # все поля bare (правило Cozo: head = поля паттерна),
            # фильтр по place — на Python-стороне
            all_rows = cl.run(
                "?[src, field, dst, status, t_scale, p_scale, e_scale, "
                "w, last_used, hits, level_z] := *living_edge{src, "
                "field, dst, status, t_scale, p_scale, e_scale, w, "
                "last_used, hits, level_z}"
            )["rows"]
            rows = [r for r in all_rows if str(r[5]) == "саморост"]
        except Exception as e:  # noqa: BLE001
            return {"error": str(e), "decayed": 0, "removed": 0}
        decayed = removed = 0
        for (src, field, dst, status, t_sc, p_sc, e_sc, w, t0, hits,
                 lvl) in rows:
            dt_days = max(0.0, (now - float(t0)) / 86400.0)
            w_new = float(w) * math.exp(-LAMBDA_DAY * dt_days)
            if w_new < W_MIN:
                try:
                    cl.run(
                        "?[src, field, dst] <- $data "
                        ":rm living_edge {src, field, dst}",
                        {"data": [[src, field, dst]]})
                    removed += 1
                except Exception:  # noqa: BLE001
                    continue
            else:
                try:
                    # перепись с СОХРАНЕНИЕМ исходного t0 (иначе затухание
                    # сбрасывается при каждом вызове)
                    cl.run(
                        "?[src, field, dst, status, t_scale, p_scale, "
                        "e_scale, w, last_used, hits, level_z] <- $data "
                        ":put living_edge {src, field, dst, status, "
                        "t_scale, p_scale, e_scale, w, last_used, hits, "
                        "level_z}",
                        {"data": [[src, field, dst, int(status), t_sc,
                                   p_sc, e_sc, round(w_new, 5), t0, hits,
                                   lvl]]})
                    decayed += 1
                except Exception:  # noqa: BLE001
                    continue
        with self._lock:
            self.decayed += decayed
            self.removed += removed
        return {"decayed": decayed, "removed": removed,
                "lambda_day": LAMBDA_DAY, "w_min": W_MIN}


_DEFAULT: Optional[SelfGrowth] = None


def get_self_growth() -> SelfGrowth:
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = SelfGrowth()
    return _DEFAULT


# ── REST (blueprint `book_bp`) ──────────────────────────────────────────
try:
    from .book_parser import book_bp  # noqa: E402
    from flask import jsonify, request  # noqa: E402
except ImportError:  # pragma: no cover — flat mode
    from book_parser import book_bp  # noqa: E402
    from flask import jsonify, request  # noqa: E402


@book_bp.route("/api/nano/growth/status", methods=["GET"])
def _growth_status():
    return jsonify(get_self_growth().status())


@book_bp.route("/api/nano/growth/record", methods=["POST"])
def _growth_record():
    d = request.get_json(force=True, silent=True) or {}
    try:
        sim = float(d.get("sim", 0.0))
        ok = bool(d.get("ok", False))
    except (TypeError, ValueError):
        return jsonify({"error": "sim — число, ok — bool"}), 400
    return jsonify(get_self_growth().record(sim, ok))


@book_bp.route("/api/nano/growth/decay", methods=["POST"])
def _growth_decay():
    return jsonify(get_self_growth().decay())
