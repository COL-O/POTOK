"""Единый4-уровневый конвейер локального ИИ без GPU (текст 23).

«Холодный» конвейер из четырёх ниш — каждый уровень наш нано-модуль:

  Уровень1 «Сенсоры и звук»   — МГУА (gmdh_formula) + фоновый прогноз
                                 телеметрии (предиктивный контроль железа);
  Уровень2 «Память и поиск»   — HDC-индекс документов (hdc_binary:
                                 XOR + POPCOUNT, отпечаток 1250 Б);
  Уровень3 «Логика и роутинг» — Машина Цетлина (tsetlin_machine):
                                 прозрачные правила маршрутизации запроса
                                 (быстрый путь vs нужен развёрнутый ответ);
  Уровень4 «Речь»             — контекст-пакет для троичного BitNet.
                                 ЧЕСТНО: bitnet.cpp (1,2–1,8 ГБ) не
                                 ставим (nano-правило) — конвейер
                                 готовит3–4 точных абзаца и логическое
                                 условие, а сам LLM остаётся внешним.

Внешние библиотеки из текста (план полной сборки): bitnet.cpp, tmu,
bauman-team/GMDH — ссылки; torchhd (torch) — ОТКЛОНЁН nano-фильтром.
Здесь — рабочий прототип на собственных модулях проекта.
"""

import time
import zlib

import numpy as np
from flask import Blueprint, jsonify, request

from hdc_binary import D, bundle as hv_bundle, hamming
from gmdh_formula import GMDH
from tsetlin_machine import TsetlinMachine

# -- уровень2: HDC-индекс документов ----------------------------------------
def _token_hv(token: str) -> np.ndarray:
    """Детерминированный гипервектор слова (crc32 → seed)."""
    rng = np.random.default_rng(zlib.crc32(token.encode("utf-8")))
    return rng.integers(0, 2, D).astype(np.uint8)


def encode_text(text: str) -> np.ndarray:
    """Текст → гипервектор (бандл токенов, регистр-инвариантно)."""
    toks = [t for t in "".join(
        ch.lower() if ch.isalnum() else " " for ch in text).split() if t]
    if not toks:
        toks = ["пусто"]
    return hv_bundle([_token_hv(t) for t in toks])


def make_docs():
    """Небольшая база: целевые документы + фоновые «файлы»."""
    targets = [
        {"id": "doc-contract-mar", "title": "Договор подряда №47",
         "text": "договор подряда за март месяц заключен поставщиком"},
        {"id": "doc-contract-feb", "title": "Договор аренды №12",
         "text": "договор аренды февраля продлен на следующий год"},
        {"id": "doc-battery-dec", "title": "Отчёт по батарее",
         "text": "расход батареи вырос в декабре из-за холодов и троттлинга"},
        {"id": "doc-focus-mode", "title": "Режим фокусировки",
         "text": "включить режим фокусировки отключает уведомления"},
        {"id": "doc-power-plan", "title": "Энергобюджет",
         "text": "перераспределение бюджета энергии экономит ядра процессора"},
    ]
    rng = np.random.default_rng(2301)
    filler_words = ["файл", "черновик", "заметка", "проект", "список",
                    "письмо", "сводка", "архив", "набросок", "протокол"]
    docs = list(targets)
    for i in range(195):
        toks = rng.choice(filler_words, size=6)
        docs.append({"id": f"filler-{i}", "title": f"Файл {i}",
                     "text": " ".join(toks) + f" вариант {i}"})
    return docs


class HdcIndex:
    """Индекс: каждый документ → один гипервектор; поиск — POPCOUNT."""

    def __init__(self, docs):
        self.docs = docs
        self.hvs = np.stack([encode_text(d["title"] + " " + d["text"])
                             for d in docs])

    def search(self, query: str, k: int = 3):
        q = encode_text(query)
        t0 = time.perf_counter()
        dists = np.array([hamming(q, h) for h in self.hvs])
        ms = (time.perf_counter() - t0) * 1e3
        order = np.argsort(dists)[:k]
        return [{"id": self.docs[i]["id"],
                 "title": self.docs[i]["title"],
                 "sim": round(1.0 - dists[i] / D, 4)} for i in order], ms


# -- уровень1: МГУА — предиктивный контроль телеметрии ----------------------
def level1_telemetry(seed=0):
    """GMDH следит за температурой: прогноз роста → «экономный режим»."""
    rng = np.random.default_rng(seed + 2302)
    n = 140
    t = np.arange(n)
    temp = (35 + 0.05 * t + 4 * np.sin(t / 12)
            + rng.normal(0, 0.4, n))
    # конец: открыли тяжёлую задачу — температура ползёт вверх
    heavy = np.maximum(0.0, t - (n - 25)) * 0.45
    temp = temp + heavy
    model = GMDH(top_k=6, max_layers=3, noise_var=0.4 ** 2,
                 seed=seed)
    # признаки: время t и «нагрузка» (доля занятых ядер)
    load = np.clip(0.3 + 0.004 * t + rng.normal(0, 0.05, n)
                   + np.maximum(0.0, t - (n - 25)) * 0.03, 0, 1)
    x1 = (t - t.mean()) / t.std()
    x2 = (load - load.mean()) / load.std()
    model.fit(x1, x2, temp)

    # прогноз на5 шагов вперёд
    future = np.arange(n, n + 5)
    xf1 = (future - t.mean()) / t.std()
    xf2 = np.full(5, (load[-1] - load.mean()) / load.std())
    pred = model.predict(xf1, xf2)
    rise = float(pred[-1] - temp[-1])
    return {
        "predict_ms": None,          # заполняется ниже
        "temp_now": round(float(temp[-1]), 2),
        "temp_pred_next5": round(float(pred[-1]), 2),
        "rise_c": round(rise, 2),
        "economy_mode": bool(rise > 2.0),
        "formula_chars": len(model.formula()),
        "deploy_bytes": model.deploy_bytes(),
    }


# -- уровень3: Tsetlin-роутер ----------------------------------------------
def _route_bits(query: str, top_sim: float):
    """Контекстные биты запроса для роутера."""
    q = query.lower()
    return np.array([
        int(any(w in q for w in ("найди", "покажи", "где", "когда"))),
        int(any(w in q for w in ("договор", "файл", "отчёт", "март",
                                 "феврал", "батаре"))),
        int(len(q) < 60),
        int(top_sim > 0.60),
        int(any(w in q for w in ("объясни", "почему", "сравни",
                                 "расскажи", "что делать"))),
        int(sum(ch.isdigit() for ch in q) > 0),
    ], dtype=np.uint8)


class Router:
    """Tsetlin-маршрутизатор: быстрый путь vs развёрнутый ответ."""

    def __init__(self, seed=0):
        self.tm = TsetlinMachine(n_bits=6, n_clauses=10, s=2.0, T=5.0,
                                 seed=seed)
        self._train(seed)

    def _gen(self, n, seed, llm_rate=0.5):
        rng = np.random.default_rng(seed)
        X, y = [], []
        for _ in range(n):
            if rng.random() < llm_rate:
                # сложный запрос: объяснение/сравнение
                q = rng.choice(["объясни почему расход батареи вырос",
                                "сравни договоры за март и февраль",
                                "расскажи что делать с троттлингом"])
                y.append(1)
            else:
                q = rng.choice(["найди договор за март",
                                "покажи отчёт по батарее",
                                "где файл режима фокусировки",
                                "когда договор аренды"])
                y.append(0)
            # оба класса обычно находят хоть что-то в HDC (x3 ≈ const):
            # роутер опирается на слова запроса, а не на шум счёта
            top_sim = rng.uniform(0.65, 0.95)
            X.append(_route_bits(str(q), top_sim))
        return np.stack(X), np.array(y, dtype=np.uint8)

    def _train(self, seed):
        X, y = self._gen(160, seed + 2303)
        self.tm.partial_fit(X, y, epochs=20)

    def accuracy(self, seed=0):
        X, y = self._gen(100, seed + 777)
        return float((self.tm.predict(X) == y).mean())

    def route(self, query: str, top_sim: float):
        bits = _route_bits(query, top_sim)
        need_llm = int(self.tm.predict(bits[None])[0])
        return need_llm, bits


# -- уровень4: контекст-пакет для BitNet ------------------------------------
def level4_context_pack(query, hits, need_llm):
    """ЧЕСТНО: bitnet.cpp не ставим — готовим3–4 абзаца + условие."""
    paras = [f"{h['title']} (совпадение {h['sim']:.2%})" for h in hits[:3]]
    return {
        "installed": False,
        "external": "bitnet.cpp (b1.58, 1.2–1.8 ГБ) — не ставим",
        "paragraphs": paras,
        "condition": "отвечать, только если need_llm=1 и абзацы найдены",
        "context_chars": sum(len(p) for p in paras),
        "would_send_to_llm": bool(need_llm and paras),
    }


# -- сценарии конвейера -----------------------------------------------------
def run_scenario(query, index, router, seed=0):
    """Полный проход4 уровней одного запроса."""
    t_total = time.perf_counter()

    t0 = time.perf_counter()                    # уровень1 (фоновый, тут —
    tel = level1_telemetry(seed)                # один такт для отчёта)
    tel["tick_ms"] = round((time.perf_counter() - t0) * 1e3, 2)

    t0 = time.perf_counter()                    # уровень2
    hits, search_ms = index.search(query)
    t_search = (time.perf_counter() - t0) * 1e3

    t0 = time.perf_counter()                    # уровень3
    need_llm, bits = router.route(query, hits[0]["sim"])
    t_route = (time.perf_counter() - t0) * 1e3

    t0 = time.perf_counter()                    # уровень4
    pack = level4_context_pack(query, hits, need_llm)
    t_pack = (time.perf_counter() - t0) * 1e3

    total_ms = (time.perf_counter() - t_total) * 1e3
    if need_llm:
        answer = {"mode": "llm_external",
                  "note": "контекст собран → внешний BitNet (не ставим)",
                  "pack": pack}
    else:
        answer = {"mode": "fast_path",
                  "top": hits[0] if hits else None,
                  "note": "Tsetlin-правило: действие без языковой модели"}
    return {
        "query": query,
        "route_bits": [int(b) for b in bits],
        "need_llm": bool(need_llm),
        "levels_ms": {"l1_telemetry": tel["tick_ms"],
                      "l2_hdc_search": round(t_search, 2),
                      "l3_tsetlin_route": round(t_route, 3),
                      "l4_context_pack": round(t_pack, 3)},
        "total_ms": round(total_ms, 2),
        "answer": answer,
        "telemetry": tel,
        "router_rules": router.tm.clause_strings(team=1)[:4],
    }


def run_all(seed=0):
    docs = make_docs()
    index = HdcIndex(docs)
    router = Router(seed=seed)

    scenarios = [
        run_scenario("найди договор за март", index, router, seed),
        run_scenario("объясни почему расход батареи вырос и что делать",
                     index, router, seed),
    ]

    sizes = {
        "index_docs": len(docs),
        "index_packed_bytes": len(docs) * (D // 8),
        "index_unpacked_ram_bytes": int(index.hvs.nbytes),
        "router_bytes": router.tm.st.nbytes,
        "gmdh_deploy_bytes": scenarios[0]["telemetry"]["deploy_bytes"],
        "level4_external_gb": "1.2–1.8 (не ставим)",
    }
    fast = sum(1 for s in scenarios if not s["need_llm"])
    return {
        "scenarios": scenarios,
        "router_accuracy": round(router.accuracy(seed), 4),
        "sizes": sizes,
        "fast_path_share": round(fast / len(scenarios), 3),
        "llm_calls_saved": fast,
        "stack": ("уровень1 МГУА → уровень2 HDC → уровень3 Tsetlin → "
                  "уровень4 BitNet(внешний)"),
        "external_plan": [
            "bitnet.cpp — троичные LLM (полная сборка,1.2–1.8 ГБ)",
            "tmu — компиляция Tsetlin-правил в C (наши правила эквивалентны)",
            "bauman-team/GMDH — C++ ядро МГУА (наша реализация закрывает)",
            "torchhd — ОТКЛОНЁН: torch-стек, nano-правило проекта",
        ],
    }


# -- маршруты ---------------------------------------------------------------
pipeline_bp = Blueprint("pipeline", __name__)


@pipeline_bp.route("/api/nano/pipeline", methods=["GET", "POST"])
def pipeline_route():
    """4-уровневый конвейер: МГУА → HDC → Tsetlin → BitNet(внешний)."""
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        seed = int(data.get("seed", 0))
    else:
        seed = int(request.args.get("seed", 0))
    res = run_all(seed=seed)
    return jsonify({"ok": True,
                    "architecture": "4-уровневый холодный конвейер",
                    "framework": "numpy only", **res})


if __name__ == "__main__":
    import json
    print(json.dumps(run_all(seed=0), ensure_ascii=False, indent=1))
