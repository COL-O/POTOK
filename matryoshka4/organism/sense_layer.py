#!/usr/bin/env python3
"""matryoshka4/organism/sense_layer.py — Этап Н4 «Чувства».

Концепт «Нано-нейросети» (docs/КОНЦЕПТ-НАНО-НЕЙРОСЕТИ.md), этап Н4 —
якорь, темп, резонанс и эхо намерения. Модули подсказок, вшитые в орган:

  * **Доминанта Ухтомского** — буфер последних 5 реплик: главная тема
    «подпитана» энергией (топ-стемы), омонимы тянутся к доминанте;
  * **LNN «Пульс»** (жидкая сеть) — 1 интегратор с адаптивной постоянной
    времени τ (наивный Эйлер, без ОДЕ-солверов): короткая быстрая реплика
    → состояние растёт → τ сжимается → режим «срочный, кратко»; неспешная
    длинная → «развёрнуто». `urgent` — вход для знака в «Стилисте» (Н2);
  * **Осциллятор Курамота — судья ничьей** — включается ТОЛЬКО при veto
    (margin < 0.04), где джаккард запроса не решил: два виртуальных
    осциллятора-кандидата сцеплены с контекстом доминанты, сила связи
    `K_i = K0 · Ж(кандидат, контекст)`; кто синхроннее с контекстом темы
    (среднее `cos(φ_i − φ_c)`), тот и подсказка. Джаккард запроса НЕ
    дублируется — судья смотрит на якорь диалога;
  * **ESN-резервуар намерения** — 64 случайных нейрона (фиксированный
    seed, спектральный радиус 0.9) + линейный считыватель, обучается
    ОДНИМ прогоном (lstsq) на ~20 шаблонах: status / help / sleep /
    memorize / other — «20 примеров → 0.01 с» из подсказок. Режим NCP
    (концепт Слоя Б) распознаётся здесь.

Интеграция с чатом (контракты daisy не ломаются — только метаданные):
каждая реплика кормит якорь+пульс (`feed_dialog`), veto получает
`meta["resonance"]` — совет судьи, текст вопроса не меняется.

REST (blueprint `senses_bp`):
  POST /api/nano/senses/pulse     {text}
  POST /api/nano/senses/resonance {a, b, context?}
  POST /api/nano/senses/intent    {text}
  GET  /api/nano/senses/status
"""

from __future__ import annotations

import hashlib
import math
import time
from collections import Counter
from typing import Any, Dict, List, Optional

from flask import Blueprint, jsonify, request

try:  # оба стиля импорта
    from organism.daisy_chat import encode_text, fold512, stem, _TOK
except ImportError:  # pragma: no cover
    from matryoshka4.organism.daisy_chat import encode_text, fold512, stem, _TOK

senses_bp = Blueprint("senses", __name__)

ANCHOR_LEN = 5          # доминанта: последние N реплик
PULSE_TAU_MIN = 0.5     # сжатие τ при возбуждении (LNN)
URGENT_HI = 0.6
URGENT_LO = 0.4


# ── Доминанта Ухтомского ────────────────────────────────────────────────
class DominanceAnchor:
    """Якорь темы: буфер реплик → топ-стемы главной темы."""

    def __init__(self, cap: int = ANCHOR_LEN):
        self.cap = cap
        self.messages: List[str] = []

    def push(self, text: str) -> None:
        t = (text or "").strip()
        if t:
            self.messages.append(t)
            self.messages = self.messages[-self.cap:]

    def stems(self) -> List[str]:
        out: List[str] = []
        for m in self.messages:
            out += [stem(tok) for tok in _TOK.findall(m.lower().replace("ё", "е"))]
        return out

    def dominant(self, top_k: int = 3) -> List[str]:
        """Топ-стемы, которыми «подпитана» текущая тема."""
        return [w for w, _ in Counter(self.stems()).most_common(top_k)]

    def context_text(self) -> str:
        return " ".join(self.dominant(top_k=6))

    def context_hdc(self) -> Optional[bytes]:
        ctx = self.context_text()
        return fold512(encode_text(ctx)) if ctx else None

    def clear(self) -> None:
        self.messages = []


# ── LNN «Пульс»: адаптивная постоянная времени (наивный Эйлер) ──────────
class LnnPulse:
    """Темп диалога: 1 интегратор, τ сжимается при возбуждении."""

    def __init__(self):
        self.state = 0.5
        self.last_t: Optional[float] = None

    def feed(self, text: str, now: Optional[float] = None,
             dt: Optional[float] = None) -> Dict[str, Any]:
        now = float(now if now is not None else time.time())
        chars = len(text or "")
        if dt is None:
            dt = (now - self.last_t) if self.last_t is not None else None
        self.last_t = now
        # цель: короткая реплика + малый интервал → высокая срочность
        target = 0.65 * max(0.0, 1.0 - chars / 150.0)
        target += 0.35 * (max(0.0, 1.0 - dt / 45.0) if dt else 0.5)
        target = min(1.0, target)
        # адаптивная τ: чем возбуждённее, тем быстрее перестройка
        tau = 1.0 + 2.0 * (1.0 - self.state)
        tau = max(PULSE_TAU_MIN, tau)
        self.state += (target - self.state) / tau  # наивный Эйлер, один такт
        mode = ("срочный → кратко" if self.state >= URGENT_HI else
                "неспешный → развёрнуто" if self.state <= URGENT_LO else
                "обычный")
        return {"state": round(self.state, 4), "tau": round(tau, 3),
                "mode": mode, "urgent": self.state >= URGENT_HI,
                "interval_s": round(dt, 2) if dt is not None else None}


# ── Осциллятор Курамота — судья ничьей (veto) ───────────────────────────
def _jac(a: bytes, b: bytes) -> float:
    import numpy as np
    A = np.unpackbits(np.frombuffer(a, dtype=np.uint8))
    B = np.unpackbits(np.frombuffer(b, dtype=np.uint8))
    u = float(np.logical_or(A, B).sum())
    return float(np.logical_and(A, B).sum()) / u if u else 0.0


def resonance_judge(hdc_a: bytes, hdc_b: bytes, context_hdc: bytes,
                    steps: int = 400, dt: float = 0.05,
                    k0: float = 3.0, noise: float = 0.15) -> Dict[str, Any]:
    """Два осциллятора-кандидата, сцепленных с контекстом доминанты.

    K_i = K0 · Ж(кандидат, контекст): сильнее тот, кто ближе к теме якоря.
    По контексту идёт дрейф (шум «жизни» диалога): за фазу темы крепче
    держится связь с большим K — поэтому sync различается. Детерминировано
    (seed из hdc+контекста)."""
    import numpy as np
    j_a = _jac(hdc_a, context_hdc)
    j_b = _jac(hdc_b, context_hdc)
    k_a, k_b = k0 * j_a, k0 * j_b
    seed = int.from_bytes(
        hashlib.sha256(hdc_a + hdc_b + context_hdc).digest()[:8], "big")
    rng = np.random.default_rng(seed)
    phi_c = 0.0
    phi_a, phi_b = float(rng.uniform(0, 0.1)), float(rng.uniform(0, 0.1))
    sync_a = sync_b = 0.0
    n_avg = 0
    for i in range(steps):
        d_c = 1.0 + 0.5 * (k_a * math.sin(phi_a - phi_c)
                           + k_b * math.sin(phi_b - phi_c))
        d_a = 1.0 + k_a * math.sin(phi_c - phi_a)
        d_b = 1.0 + k_b * math.sin(phi_c - phi_b)
        phi_c += d_c * dt + float(rng.normal(0.0, noise))  # дрейф контекста
        phi_a += d_a * dt
        phi_b += d_b * dt
        if i > steps // 2:  # среднее по второй половине (установившийся режим)
            sync_a += math.cos(phi_a - phi_c)
            sync_b += math.cos(phi_b - phi_c)
            n_avg += 1
    sync_a /= max(1, n_avg)
    sync_b /= max(1, n_avg)
    return {"winner": "a" if sync_a >= sync_b else "b",
            "sync_a": round(sync_a, 4), "sync_b": round(sync_b, 4),
            "ctx_jaccard": {"a": round(j_a, 4), "b": round(j_b, 4)},
            "steps": steps}


# ── ESN-резервуар намерения ─────────────────────────────────────────────
INTENT_TEMPLATES: Dict[str, List[str]] = {
    "status": ["статус системы", "как дела", "что сейчас происходит",
               "состояние организма", "статус дел"],
    "help": ["помоги разобраться", "как это сделать", "нужна помощь",
             "подскажи пожалуйста", "помоги пожалуйста",
             "помочь разобраться", "можешь помочь", "помоги с ошибкой"],
    "sleep": ["перейди в сон", "пора спать", "отдыхай",
              "выключись на ночь", "можно спать",
              "ты устал, спи", "пора отдохнуть, спи", "закрывай глаза, спи"],
    "memorize": ["запомни это правило", "запомнить новое слово",
                 "выучи и запомни", "новое правило запомни",
                 "запомни номер", "запомни навсегда", "сохрани в уме",
                 "этот факт в память"],
    "other": ["привет", "кто ты такой", "расскажи анекдот",
              "погода сегодня", "привет как поживаешь", "ой"],
}
ESN_SIZE = 64
ESN_BUCKETS = 100
ESN_SEED = 4204


def _esn_features(text: str, w_in, w_r, h0) -> "Any":
    import numpy as np
    v = encode_text(text)
    x = v.reshape(ESN_BUCKETS, -1).mean(axis=1)          # 100 корзин → признаки
    h = h0.copy()
    for _ in range(2):                                     # эхо-шаги
        h = np.tanh(w_r @ h + w_in @ x)
    return h


class EsIntent:
    """Случайный резервуар + линейный считыватель (lstsq, один прогон)."""

    def __init__(self):
        import numpy as np
        rng = np.random.default_rng(ESN_SEED)
        w_in = rng.normal(0, 0.5, (ESN_SIZE, ESN_BUCKETS))
        w_r = rng.normal(0, 1.0, (ESN_SIZE, ESN_SIZE))
        mask = rng.random((ESN_SIZE, ESN_SIZE)) < 0.10     # разреженный
        w_r = w_r * mask
        # спектральный радиус 0.9 (эйген для 64×64 — дёшево)
        radius = float(np.abs(np.linalg.eigvals(w_r)).max() or 1.0)
        w_r = w_r * (0.9 / radius)
        self.w_in, self.w_r = w_in, w_r
        self.h0 = np.zeros(ESN_SIZE)
        self.classes: List[str] = []
        self.w_out = None
        self._train()

    def _train(self) -> None:
        import numpy as np
        rows, labels = [], []
        for cls, phrases in INTENT_TEMPLATES.items():
            for p in phrases:
                rows.append(_esn_features(p, self.w_in, self.w_r, self.h0))
                labels.append(cls)
        self.classes = list(INTENT_TEMPLATES.keys())
        idx = {c: i for i, c in enumerate(self.classes)}
        y = np.zeros((len(rows), len(self.classes)))
        for i, lb in enumerate(labels):
            y[i, idx[lb]] = 1.0
        h = np.hstack([np.array(rows), np.ones((len(rows), 1))])
        # ridge-маленький, чтобы lstsq был устойчив
        a = h.T @ h + 1e-3 * np.eye(h.shape[1])
        self.w_out = np.linalg.solve(a, h.T @ y)           # (65, 5)

    def predict(self, text: str) -> Dict[str, Any]:
        import numpy as np
        h = _esn_features(text, self.w_in, self.w_r, self.h0)
        logits = np.concatenate([h, [1.0]]) @ self.w_out
        e = np.exp(logits - logits.max())
        probs = e / e.sum()
        i = int(probs.argmax())
        return {"intent": self.classes[i],
                "confidence": round(float(probs[i]), 4),
                "probs": {c: round(float(p), 4)
                          for c, p in zip(self.classes, probs)}}


# ── модульные синглтоны (пересбрасываются в тестах) ─────────────────────
ANCHOR = DominanceAnchor()
PULSE = LnnPulse()
INTENT: Optional[EsIntent] = None


def get_intent() -> EsIntent:
    global INTENT
    if INTENT is None:
        INTENT = EsIntent()
    return INTENT


def feed_dialog(text: str) -> Dict[str, Any]:
    """Каждая реплика чата кормит якорь доминанты и LNN-пульс."""
    ANCHOR.push(text)
    return PULSE.feed(text)


def reset_senses() -> None:
    global INTENT
    ANCHOR.clear()
    PULSE.__init__()
    INTENT = None


# ── мост в veto daisy (только метаданные) ───────────────────────────────
def resonance_from_daisy(store, cands: List[Dict[str, Any]],
                         query: str) -> Optional[Dict[str, Any]]:
    """Судья для zone вето: контекст — якорь диалога, лидеры — по core_hdc."""
    ctx = ANCHOR.context_hdc()
    if not ctx or len(cands) < 2:
        return None
    try:
        rec_a = store.get(cands[0]["cluster_id"]) or {}
        rec_b = store.get(cands[1]["cluster_id"]) or {}
        hdc_a, hdc_b = rec_a.get("core_hdc"), rec_b.get("core_hdc")
        if not hdc_a or not hdc_b:
            return None
        out = resonance_judge(bytes(hdc_a), bytes(hdc_b), ctx)
        slug = _slug_local(cands[0 if out["winner"] == "a" else 1]["cluster_id"])
        out["hint_slug"] = slug
        return out
    except Exception:
        return None


def _slug_local(cid: str) -> str:
    return cid.split("-")[-1] if "-" in cid else cid


# ── REST ────────────────────────────────────────────────────────────────
@senses_bp.route("/api/nano/senses/pulse", methods=["POST"])
def _pulse():
    d = request.get_json(force=True, silent=True) or {}
    p = feed_dialog(str(d.get("text", "")))
    return jsonify({"pulse": p, "dominant": ANCHOR.dominant(),
                    "anchor_len": len(ANCHOR.messages)})


@senses_bp.route("/api/nano/senses/resonance", methods=["POST"])
def _resonance():
    import numpy as np  # noqa: F401
    d = request.get_json(force=True, silent=True) or {}
    ctx_text = d.get("context") or ANCHOR.context_text()
    if not ctx_text:
        return jsonify({"error": "нет контекста — якорь пуст"}), 400
    hdc_ctx = fold512(encode_text(str(ctx_text)))
    out = resonance_judge(fold512(encode_text(str(d.get("a", "")))),
                          fold512(encode_text(str(d.get("b", "")))),
                          hdc_ctx, steps=int(d.get("steps", 400)))
    out["context"] = ctx_text
    return jsonify(out)


@senses_bp.route("/api/nano/senses/intent", methods=["POST"])
def _intent():
    d = request.get_json(force=True, silent=True) or {}
    t0 = time.perf_counter()
    out = get_intent().predict(str(d.get("text", "")))
    out["ms"] = round((time.perf_counter() - t0) * 1000, 2)
    return jsonify(out)


@senses_bp.route("/api/nano/senses/status", methods=["GET"])
def _status():
    return jsonify({
        "concept": ("Н4 «Чувства»: доминанта (якорь 5 реплик) + LNN-пульс "
                    "(адаптивная τ) + осциллятор-судья veto + ESN-намерение"),
        "anchor_len": len(ANCHOR.messages),
        "dominant": ANCHOR.dominant(),
        "pulse": {"state": round(PULSE.state, 4),
                  "urgent": PULSE.state >= URGENT_HI},
        "intent_classes": list(INTENT_TEMPLATES.keys()),
        "esn_size": ESN_SIZE,
    })


def _main() -> None:  # pragma: no cover
    import json
    print(json.dumps(get_intent().predict("помоги разобраться"),
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":  # pragma: no cover
    _main()
