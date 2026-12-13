#!/usr/bin/env python3
"""matryoshka4/organism/wisard_registry.py — модуль очереди 13: WiSARD/BTHOWeN.

«Оперативка» Н3: запись новых слов за 1 такт (концепт «Нано-нейросети»,
модуль 13 — docs/КОНЦЕПТ-НАНО-НЕЙРОСЕТИ.md).

WiSARD (Bledsoe, 1961; семейство BTHOWeN) — LUT-память без градиентов:

  * вход — битовый образ слова: ``fold512(encode_text(стем))`` → 512 бит
    (та же кодовая книга, что у daisy/Ромашек — образы совместимы);
  * образ режется на **64 RAM × 8 бит** → адрес 0..255 в каждом RAM;
  * **такт** = один проход: ``counters[ram, адрес] += 1`` по всем RAM
    (numpy-векторизация, без эпох — blitz-обучение WiSARD): новое слово
    пишется ровно за один такт;
  * знакомство = сумма счётчиков по адресам входа: ≥1 — слово уже
    писалось, 0 — новое; повторные реплики укрепляют счётчики.

«Оперативка Н3»: daisy зовёт ``admit_dialog`` на каждой реплике — новые
стемы мгновенно пишутся (1 такт на слово), знакомые лишь укрепляются;
метаданные уходят в ``daisy.wisard``. Гипотезник (Н3) перестаёт видеть
«нет данных» со словом, которое уже встречалось в диалоге.

REST (blueprint `wisard_bp`, зарегистрирован в neural_mesh):
  POST /api/nano/wisard/admit     {text} → {admitted, known, ticks, writes}
  POST /api/nano/wisard/recognize {text} → {familiar, novel, responses}
  GET  /api/nano/wisard/status
"""

from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional

import numpy as np
from flask import Blueprint, jsonify, request

try:  # оба стиля импорта (организм-путь / корень репо)
    from organism.daisy_chat import _TOK, encode_text, fold512, stem
except ImportError:  # pragma: no cover
    from matryoshka4.organism.daisy_chat import _TOK, encode_text, fold512, stem

wisard_bp = Blueprint("wisard", __name__)

N_BITS = 512          # образ слова (fold512, как у daisy)
RAMS = 64             # 512 / 8
ADDR_BITS = 8
COUNTER_CAP = 65535   # uint16 — потолок укрепления


def addresses(fold: bytes) -> np.ndarray:
    """512 бит →64 адреса (по8 бит, младший бит — младший разряд)."""
    bits = np.unpackbits(np.frombuffer(fold, dtype=np.uint8))[:N_BITS]
    grid = bits.reshape(RAMS, ADDR_BITS).astype(np.uint16)
    weights = (1 << np.arange(ADDR_BITS, dtype=np.uint16))
    return grid @ weights


def word_stems(text: str) -> List[str]:
    """Стемы токенов реплики: ≥2 символов, кириллица/латиница (без цифр)."""
    low = (text or "").lower().replace("ё", "е")
    out: List[str] = []
    seen = set()
    for tok in _TOK.findall(low):
        if not any(c.isalpha() for c in tok):
            continue
        s = stem(tok)
        if len(s) < 2 or s in seen:
            continue
        seen.add(s)
        out.append(s)
    return out


class WisardRegistry:
    """LUT-память оперативки: счётчики (64,256) + словарь стемов."""

    def __init__(self) -> None:
        self.counters = np.zeros((RAMS, 1 << ADDR_BITS), dtype=np.uint16)
        self.stems: Dict[str, int] = {}   # стем → число реплик
        self.ticks = 0                    # такты записи НОВЫХ слов
        self.writes = 0                   # всего проходов записи

    # ── такт ────────────────────────────────────────────────────────────
    def _write(self, addr: np.ndarray) -> None:
        idx = np.arange(RAMS)
        np.minimum(self.counters[idx, addr],
                   np.uint16(COUNTER_CAP - 1), out=self.counters[idx, addr])
        self.counters[idx, addr] += 1
        self.writes += 1

    def response(self, fold: bytes) -> float:
        """Средний отклик RAM по адресам входа: 0 — слова не было,
        1.0 — одно слово записано один такт (классика WiSARD: mean)."""
        addr = addresses(fold)
        return float(self.counters[np.arange(RAMS), addr].mean())

    def admit_text(self, text: str) -> Dict[str, Any]:
        """Запись новых слов реплики: ровно один такт на новое слово."""
        t0 = time.perf_counter()
        admitted: List[str] = []
        known = 0
        for s in word_stems(text):
            fold = fold512(encode_text(s))
            # новое = отклик <1.0: случайная коллизия адреса (0.0156)
            # не должна закрывать запись нового слова
            if self.response(fold) < 1.0:
                self._write(addresses(fold))
                self.ticks += 1
                admitted.append(s)
                self.stems[s] = 1
            else:
                known += 1
                self.stems[s] = self.stems.get(s, 0) + 1
                self._write(addresses(fold))   # укрепление, не запись
        return {"admitted": admitted, "known": known,
                "ticks": self.ticks, "writes": self.writes,
                "ms": round((time.perf_counter() - t0) * 1000, 3)}

    def recognize_text(self, text: str) -> Dict[str, Any]:
        responses: Dict[str, int] = {}
        familiar: List[str] = []
        novel: List[str] = []
        for s in word_stems(text):
            r = self.response(fold512(encode_text(s)))
            responses[s] = r
            (familiar if r >= 1 else novel).append(s)
        return {"familiar": familiar, "novel": novel, "responses": responses}

    def status(self) -> Dict[str, Any]:
        nonzero = int((self.counters > 0).sum())
        return {
            "concept": ("WiSARD/BTHOWeN «оперативка»: запись новых слов "
                        "за 1 такт (64 RAM × 8 бит, LUT без градиентов)"),
            "stems": len(self.stems),
            "ticks": self.ticks,
            "writes": self.writes,
            "nonzero_counters": nonzero,
            "capacity": int(self.counters.size),
            "n_bits": N_BITS,
            "rams": RAMS,
        }


# ── синглтон ────────────────────────────────────────────────────────────
_WISE: Optional[WisardRegistry] = None


def get_wisard() -> WisardRegistry:
    global _WISE
    if _WISE is None:
        _WISE = WisardRegistry()
    return _WISE


def reset_wisard() -> None:
    """Чистая оперативка (для тестов)."""
    global _WISE
    _WISE = WisardRegistry()


def admit_dialog(text: str) -> Dict[str, Any]:
    """Мост из daisy: реплика кормит оперативку (мета daisy.wisard)."""
    return get_wisard().admit_text(text)


# ── REST ────────────────────────────────────────────────────────────────
@wisard_bp.route("/api/nano/wisard/admit", methods=["POST"])
def _admit():
    d = request.get_json(force=True, silent=True) or {}
    return jsonify(get_wisard().admit_text(str(d.get("text", ""))))


@wisard_bp.route("/api/nano/wisard/recognize", methods=["POST"])
def _recognize():
    d = request.get_json(force=True, silent=True) or {}
    return jsonify(get_wisard().recognize_text(str(d.get("text", ""))))


@wisard_bp.route("/api/nano/wisard/status", methods=["GET"])
def _status():
    return jsonify(get_wisard().status())
