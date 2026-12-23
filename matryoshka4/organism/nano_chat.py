#!/usr/bin/env python3
"""
nano_chat.py — чат-контур организма без больших нейросетей (МАТРЁШКА-4.0).

Ответы собираются из того, что уже есть в системе:
  1. правила/словари детерминированных намерений (приветствие, статус,
     голос, настройки, помощь) — мгновенно и честно;
  2. когнитивный кортекс `cortex.think_and_answer` — HDC-гипервекторы,
     рой колонок, пучок Лапласиана (без LLM);
  3. нано-словари `nano_lingua.answer_human_question` — трансляция
     запроса на «родные языки» нано-сотрудников;
  4. честный фолбэк — «готового ответа не нашёл» с подсказкой.

Озвучка ответа — отдельный существующий узел:
  `GET /api/voice/synthesize?text=...` → WAV (Толмач-Go → Silero TTS :8700).
Контур чата возвращает `speak_url`, фронтенд Хаба его проигрывает.

API (Blueprint `chat_bp`, регистрируется в neural_mesh.py):
  POST /api/nano/chat   {"message": str, "brain": true|false}
    → {"question", "answer", "source", "ms", "speak_url"}
"""

from __future__ import annotations

import re
import socket
import time
import urllib.parse
from typing import Any, Dict, Optional

from flask import Blueprint, jsonify, request

chat_bp = Blueprint("nano_chat", __name__)

# Живые узлы комплекса для правила «статус» (хост, порт, название)
_STATUS_PORTS = [
    ("127.0.0.1", 8003, "Организм"),
    ("127.0.0.1", 8200, "Хаб"),
    ("127.0.0.1", 8002, "Робо-Завод CozoDB"),
    ("127.0.0.1", 8001, "InvenTree"),
    ("127.0.0.1", 5080, "OpenObserve"),
    ("127.0.0.1", 3300, "tb-core"),
    ("127.0.0.1", 8700, "Голос TTS"),
    ("127.0.0.1", 8702, "Слух STT"),
]

_IDENTITY = (
    "Я — чат организма МАТРЁШКА-4.0. Отвечаю без больших нейросетей: "
    "правила и словари, когнитивный кортекс (HDC, /api/organism/cortex/ask) и нано-транслятор NanoLingua. "
    "Скажите «помощь» — перечислю, что умею."
)

_HELP = (
    "Умею отвечать без LLM. Команды и вопросы:\n"
    "• «статус» / «порты» — живая проверка узлов комплекса;\n"
    "• «кто ты» — кто я и из чего отвечаю;\n"
    "• «голос» / «озвучка» — как устроены TTS :8700 и STT :8702 (это не дубли);\n"
    "• «настройки» — отдел настроек: 25 ключей, 5 групп;\n"
    "• «модули» / «нано» — какие нано-модули отвечают на :8003;\n"
    "• остальное уходят в кортекс и нано-словари (cortex/ask, NanoLingua)."
)

_RULES = [
    (
        r"\b(привет|здравствуй|добрый (день|вечер|утро)|хай|ку)\b",
        "Привет! Я — чат организма МАТРЁШКА-4.0, отвечаю без больших нейросетей. "
        "Наберите «помощь» — покажу команды, или спросите прямо: «статус портов», "
        "«как работает голос», «что такое МГУА».",
    ),
    (
        r"(кто ты|что ты|как тебя зовут|ты кто|твоя роль)",
        _IDENTITY,
    ),
    (
        r"(помощь|что ты умеешь|умеешь|команд|что можешь|help)",
        _HELP,
    ),
    (
        r"(голос|озвуч|озвучк|tts|речь|говор|по голосу)",
        "Голос живёт двумя узлами — это не дубли: речь наружу даёт Silero TTS "
        "на :8700 (POST /v1/tts), слух внутрь — Vosk STT на :8702. "
        "Гармонизатор :8704 — сонификация поля (432 Гц), к речевому выходу не подключается. "
        "Этот чат озвучивает ответы через /api/voice/synthesize → :8700.",
    ),
    (
        r"(настройк|settings|список ключей)",
        "Отдел настроек: 25 ключей в 5 группах — Общие, Нейросети Организма, Голос, "
        "Система, Наблюдаемость. Чтение и запись только белым списком: "
        "GET/POST /api/organism/settings, схема — /api/organism/settings/schema. "
        "Порты и канон — только просмотр (меняются через env.sh и перезапуск).",
    ),
    (
        r"(модул|нано|nano|что нового|эндпоинт)",
        "На :8003 отвечают нано-модули: /api/nano/kan, hdc-binary, tsetlin, reservoir, "
        "rns, wave-kan, kan-ode, cfc, predictor, cheatsheet, gmdh, "
        "/api/nano/pipeline (холодный конвейер), "
        "плюс /api/route/* (картография), /api/nav/bee* (навигация), "
        "/api/hierarchy/status. Полный список дня — документ ОБНОВЛЕНИЕ-12-12-2026.",
    ),
    (
        r"(мгуа|gmdh|формул)",
        "МГУА (GMDH) растит формулу из шумных замеров: обучение ~14 мс, "
        "формла-таблица 508 символов, деплой-схема 208 байт, ошибка против "
        "истинного закона 0.00126 (×21.7 к линейной модели). "
        "Эндпоинт: GET/POST /api/nano/gmdh.",
    ),
]


def _port_status(timeout: float = 0.25) -> str:
    """Живая проверка узлов: честный статус по факту соединения."""
    lines = []
    up = 0
    for host, port, name in _STATUS_PORTS:
        ok = False
        try:
            with socket.create_connection((host, port), timeout=timeout):
                ok = True
        except OSError:
            ok = False
        up += 1 if ok else 0
        lines.append(f"{'🟢' if ok else '🔴'} {name} :{port}")
    return (
        f"Живой статус (проверка только что): {up}/{len(_STATUS_PORTS)} узлов отвечают.\n"
        + "\n".join(lines)
    )


def _inventory_digest() -> str:
    """Живой инвентарь стоящего (слово 22.12, №143): считает из ORGANS
    и шпаргалки, а не из объяснительных доков."""
    try:
        from organism.project_memory import ORGANS
    except ImportError:  # pragma: no cover
        from matryoshka4.organism.project_memory import ORGANS
    fams: Dict[str, int] = {}
    for o in ORGANS:
        f = str(o.get("family", "?"))
        fams[f] = fams.get(f, 0) + 1
    top = sorted(fams.items(), key=lambda kv: -kv[1])[:6]
    fam_txt = ", ".join(f"{k} {v}" for k, v in top)
    extra = ""
    try:
        try:
            from organism.cheatsheet import run_all
        except ImportError:  # pragma: no cover
            from matryoshka4.cheatsheet import run_all
        res = run_all()
        sc = res.get("status_counts", {})
        arch = res.get("architectures") or []
        d = res.get("dictionaries") or {}
        d_txt = ", ".join(f"{k} {v}" for k, v in list(d.items())[:3])
        extra = (f" | Архитектуры: {len(arch)} (готово {sc.get('готово', 0)}, "
                 f"внедряется {sc.get('внедряется', 0)}, "
                 f"лаборатория {sc.get('лаборатория', 0)})")
        if d_txt:
            extra += f" | Словари: {d_txt}"
    except Exception:  # noqa: BLE001
        pass
    return (
        f"Инвентарь проекта (живой счёт): {len(ORGANS)} органов в "
        f"{len(fams)} семействах — {fam_txt}.{extra} "
        "Полная шпаргалка — GET /api/nano/cheatsheet; "
        "методы — docs/ИНВЕНТАРЬ-МЕТОДОВ-ОБРАБОТКИ.md, "
        "данные — docs/ИНВЕНТАРЬ-ДАННЫХ-ПРОЕКТА.md."
    )


def _rule_answer(message: str) -> Optional[str]:
    low = message.lower()
    if re.search(r"(статус|порты|здоровь|пульс|жив|отвечают)", low):
        return _port_status()
    if re.search(r"(что в проекте|какие модули|какие технологии|что за проект"
                 r"|обзор проекта|инвентарь|что стоит в проекте)", low):
        return _inventory_digest()
    for pattern, reply in _RULES:
        if re.search(pattern, low):
            return reply
    return None


def _wrap(question: str, answer_text: str, source: str, t0: float) -> Dict[str, Any]:
    ms = round((time.perf_counter() - t0) * 1000, 2)
    # Озвучка: тот же текст отдаём в существующий синтез (Толмач → Silero :8700)
    speak = "/api/voice/synthesize?text=" + urllib.parse.quote(answer_text[:400])
    return {
        "question": question,
        "answer": answer_text,
        "source": source,
        "ms": ms,
        "speak_url": speak,
    }


def answer(message: str, use_brain: bool = True) -> Dict[str, Any]:
    """Сборка ответа: правила → кортекс → нано-словари → честный фолбэк."""
    t0 = time.perf_counter()
    msg = (message or "").strip()
    if not msg:
        return _wrap(
            msg,
            "Пустой вопрос. Напишите что-нибудь — например «помощь» или «статус».",
            "rules",
            t0,
        )

    # 1. Детерминированные правила/словаря
    rule = _rule_answer(msg)
    if rule:
        return _wrap(msg, rule, "rules", t0)

    if use_brain:
        # 2. Когнитивный кортекс (HDC + пучок Лапласиана, без LLM)
        try:
            from organism.cortex import get_cortex

            res = get_cortex().think_and_answer(msg) or {}
            text = res.get("answer")
            if text:
                intent = res.get("intent", "")
                return _wrap(msg, text, f"cortex:{intent}" if intent else "cortex", t0)
        except Exception:
            pass

        # 3. Нано-словари NanoLingua
        try:
            from organism.nano_lingua import nano_interpreter

            res = nano_interpreter.answer_human_question(msg) or {}
            text = res.get("allies_verbal_response")
            if text:
                return _wrap(msg, text, "nano_lingua", t0)
        except Exception:
            pass

    # 4. Честный фолбэк
    fallback = (
        "Готового ответа в словарях не нашёл — без больших нейросетей я не додумываю. "
        "Спросите иначе («помощь», «статус», «голос», «настройки», «модули») "
        "или живой вопрос — кортекс разберёт его по образам HDC."
    )
    return _wrap(msg, fallback, "fallback", t0)


@chat_bp.route("/api/nano/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    message = data.get("message") or data.get("text") or ""
    use_brain = str(data.get("brain", "true")).lower() in ("true", "1", "yes")
    return jsonify(answer(message, use_brain=use_brain))
