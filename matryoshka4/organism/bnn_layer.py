#!/usr/bin/env python3
"""matryoshka4/organism/bnn_layer.py — очередь: BNN (XNOR + popcount).

Бинарная нейросеть (концепт-очередь: «BNN (XNOR + popcount)»):

  * **Форвард — честный BNN**: веса ±1, активации {0,1}, слой считает
    ``popcount(bits XNOR w) > m/2`` (классика BNN: XNOR + порог половины
    бит); bias — дополнительный вход-«1» со своим битом веса;
  * **Скрытый слой** — случайные бинарные веса (seed, «случайный лес
    порогов»), голова учится;
  * **Голова — точный ±1-перебор** (2^k, k = hidden+1 ≤ 19): без
    градиентов, детерминированно, solution = макс. маржа среди корректных;
    если для случайного скрытого решения нет — рестарт скрытого (seed+1);
  * **Деплой эквактивен по построению**: при |W|=1 верность
    ``sign(Σ W_i·φ_i)`` равна ``2·popcount − k > 0`` — XNOR-popcount
    форварда даёт бит-в-бит тот же результат (проверяется в тестах).

Демо-задачи: xor, and, or, parity3 (нелинейные — через скрытый слой).

REST (blueprint `bnn_bp`, зарегистрирован в neural_mesh):
  POST /api/nano/bnn {task?, hidden?, seed?, tries?}
      → {task, acc, solutions, restarts, weights_bits, deploy_match, ms}
  GET  /api/nano/bnn/status
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from flask import Blueprint, jsonify, request

bnn_bp = Blueprint("bnn", __name__)

MAX_K = 19                 # 2^19 = 524 288 × n — предел перебора головы
DEFAULT_HIDDEN = 16

# задачи: входы {0,1}, метки {0,1}
TASKS: Dict[str, Tuple[np.ndarray, np.ndarray]] = {}


def _task_xor():
    x = np.array([[0, 0], [0, 1], [1, 0], [1, 1]], np.uint8)
    return x, np.array([0, 1, 1, 0], np.uint8)


def _task_and():
    x = np.array([[0, 0], [0, 1], [1, 0], [1, 1]], np.uint8)
    return x, np.array([0, 0, 0, 1], np.uint8)


def _task_or():
    x = np.array([[0, 0], [0, 1], [1, 0], [1, 1]], np.uint8)
    return x, np.array([0, 1, 1, 1], np.uint8)


def _task_parity3():
    x = np.array([[b & 1, (b >> 1) & 1, (b >> 2) & 1]
                  for b in range(8)], np.uint8)
    return x, (x.sum(axis=1) % 2).astype(np.uint8)


TASKS["xor"] = _task_xor()
TASKS["and"] = _task_and()
TASKS["or"] = _task_or()
TASKS["parity3"] = _task_parity3()


# ── честный BNN-форвард ─────────────────────────────────────────────────
def xnor_popcount(bits: np.ndarray, w: np.ndarray) -> int:
    """+1 если popcount(bits XNOR w) > m/2, иначе −1 (один слой BNN)."""
    bits = np.asarray(bits).astype(np.uint8)
    w = np.asarray(w).astype(np.uint8)
    pop = int(np.sum(bits == w))
    return 1 if 2 * pop > len(w) else -1


def _hidden_bits(x: np.ndarray, wh: np.ndarray) -> np.ndarray:
    """Скрытый слой XNOR-popcount: wh (k, m+1) биты (+bias-столбец)."""
    xb = np.hstack([x, np.ones((len(x), 1))]).astype(np.uint8)
    out = np.zeros((len(x), wh.shape[0]), np.uint8)
    for j in range(wh.shape[0]):
        pop = np.sum(xb == wh[j], axis=1)
        out[:, j] = (2 * pop > xb.shape[1]).astype(np.uint8)
    return out


def _exact_head(phi: np.ndarray, y: np.ndarray
                ) -> Tuple[Optional[np.ndarray], int]:
    """Перебор всех ±1 голов (2^k): первый корректный с макс. маржой."""
    k = phi.shape[1]
    if k > MAX_K:
        return None, 0
    masks = np.arange(1 << k, dtype=np.uint32)
    bits = (masks[None, :] >> np.arange(k, dtype=np.uint32)[:, None]) & 1
    w = (1 - 2 * bits).astype(np.int16)               # (k, 2^k) ±1
    scores = phi.astype(np.int16) @ w                 # (n, 2^k)
    ok = ((scores > 0) == y[:, None]).all(axis=0)
    if not ok.any():
        return None, 0
    idx = np.where(ok)[0]
    best = idx[int(np.argmax(scores[:, idx].min(axis=0)))]
    w_best = (1 - 2 * ((best >> np.arange(k)) & 1)).astype(np.int8)
    return w_best, int(ok.sum())


def train_bnn(task: str = "xor", hidden: int = DEFAULT_HIDDEN,
              seed: int = 0, tries: int = 8) -> Dict[str, Any]:
    """Обучение BNN: случайный скрытый + точная ±1-голова (без градиентов)."""
    t0 = time.perf_counter()
    if task not in TASKS:
        return {"status": "unknown_task", "tasks": sorted(TASKS)}
    x, y = TASKS[task]
    hidden = int(max(2, min(hidden, MAX_K - 1)))
    last_solutions = 0
    for restart in range(max(1, int(tries))):
        rng = np.random.default_rng(seed + restart)
        wh = rng.integers(0, 2, size=(hidden, x.shape[1] + 1),
                          dtype=np.uint8)
        h = _hidden_bits(x, wh)
        phi = np.hstack([(2 * h - 1).astype(np.int8),
                         np.ones((len(x), 1), np.int8)])
        w_head, solutions = _exact_head(phi, y)
        last_solutions = solutions
        if w_head is None:
            continue
        pred = ((phi @ w_head.astype(np.int16)) > 0).astype(np.uint8)
        # деплой: XNOR-popcount головы обязан совпасть бит-в-бит
        dep = np.array([xnor_popcount((phi[i] + 1) // 2,
                                      (w_head + 1) // 2)
                        for i in range(len(y))], dtype=np.int8)
        dep_pred = (dep > 0).astype(np.uint8)
        return {
            "status": "ok", "task": task, "acc": float((pred == y).mean()),
            "hidden": hidden, "seed": seed + restart, "restarts": restart,
            "solutions": solutions, "epochs": restart + 1,
            "weights_bits": int(wh.size + w_head.size),
            "deploy_match": bool(np.array_equal(dep_pred, pred)),
            "pred": pred.tolist(), "y": y.tolist(),
            "ms": round((time.perf_counter() - t0) * 1000, 2),
        }
    return {"status": "no_solution", "task": task, "hidden": hidden,
            "seed": seed, "solutions": last_solutions,
            "ms": round((time.perf_counter() - t0) * 1000, 2)}


# ── REST ────────────────────────────────────────────────────────────────
@bnn_bp.route("/api/nano/bnn", methods=["POST"])
def _bnn():
    d = request.get_json(force=True, silent=True) or {}
    out = train_bnn(task=str(d.get("task", "xor")),
                    hidden=int(d.get("hidden", DEFAULT_HIDDEN)),
                    seed=int(d.get("seed", 0)),
                    tries=int(d.get("tries", 8)))
    return jsonify(out)


@bnn_bp.route("/api/nano/bnn/status", methods=["GET"])
def _bnn_status():
    return jsonify({
        "concept": ("BNN: XNOR+popcount-форвард, ±1-веса, голова — "
                    "точный перебор без градиентов"),
        "tasks": sorted(TASKS),
        "max_k": MAX_K,
        "forward": "popcount(bits XNOR w) > m/2",
    })
