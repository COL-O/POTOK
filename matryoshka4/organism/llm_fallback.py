# -*- coding: utf-8 -*-
"""LLM-фолбэк чата ТОЛЬКО на честный ноль (№158: Colab CPU + GGUF).

Канон: правила → словари → книги → честный статус0. LLM — шаг ПОСЛЕ
честного нуля, на условиях из письма сборщику (№156):

1. вызывается ТОЛЬКО при `status == "hypothesis"` — никогда не подменяет
   quote/inventory/cortex/dict/law (иначе возврат выдумки);
2. статус становится `"llm"` — пользователь видит, что это НЕ корпус;
3. провенанса «из книг» ответ не получает (tier1 честно его не найдёт).

Эндпоинт — llama.cpp-совместимый OpenAI REST (Colab CPU: GGUF через
`llama-cpp-python[server]`, см. notebooks/colab-llm-gguf.ipynb; модели
MiniCPM5-15B-A2.5B / Nemotron 3.5 Decision 8B по тексту №158, запас —
карусель model_carousel.go). По умолчанию ВЫКЛЮЧЕН: нет env — нет
изменений (батарея и тесты не зависят от наличия модели).

Env:
  M4_LLM_HYP_URL   — базовый URL сервера (напр. http://X.ngrok.io или
                     http://127.0.0.1:8004); пусто/нет — фолбэк выключен;
  M4_LLM_HYP_MODEL — имя модели для payload (default: gguf-cpu);
  M4_LLM_HYP_TIMEOUT — секунды (default 8; Colab CPU медленный).
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, Optional

DEFAULT_TIMEOUT = 8.0
PROMPT_SYSTEM = (
    "Ты отвечаешь на вопрос, на который в корпусе знаний проекта нет "
    "подтверждённого ответа. Отвечай коротко и честно; если не знаешь — "
    "скажи прямо, что не знаешь. Не выдумывай источники."
)


def _endpoint() -> str:
    return (os.getenv("M4_LLM_HYP_URL", "") or "").strip().rstrip("/")


def fallback_enabled() -> bool:
    """Фолбэк включён только когда задан живой эндпоинт (env)."""
    return bool(_endpoint())


def llm_hypothesis_fallback(question: str, out: Dict[str, Any],
                            ) -> Dict[str, Any]:
    """Шаг после честного нуля: при hypothesis — вопрос к GGUF-модели Colab.

    Никогда не трогает содержательные статусы. Любая ошибка сети/формата →
    исходный ответ без изменений (честный hypothesis остаётся).
    """
    try:
        if out.get("status") != "hypothesis":
            return out
        base = _endpoint()
        if not base:
            return out
        model = os.getenv("M4_LLM_HYP_MODEL", "gguf-cpu")
        timeout = float(os.getenv("M4_LLM_HYP_TIMEOUT", DEFAULT_TIMEOUT))
        payload = json.dumps({
            "model": model,
            "messages": [
                {"role": "system", "content": PROMPT_SYSTEM},
                {"role": "user", "content": str(question or "")},
            ],
            "max_tokens": 320,
            "temperature": 0.2,
        }).encode("utf-8")
        req = urllib.request.Request(
            f"{base}/v1/chat/completions", data=payload,
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        text = (data.get("choices") or [{}])[0] \
            .get("message", {}).get("content", "").strip()
        if not text:
            return out
        # Условие2: статус llm; условие3: БЕЗ провенанса «из книг».
        out["status"] = "llm"
        out["answer"] = (f"[LLM {model}, не корпус] {text}")
        out["llm_fallback"] = {"model": model, "endpoint": base,
                               "reason": "hypothesis → честный ноль"}
        return out
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError,
            ValueError, KeyError, json.JSONDecodeError, OSError):
        return out  # сеть/формат недоступны — честный hypothesis остаётся
    except Exception:  # noqa: BLE001 — фолбэк не должен ломать чат
        return out
