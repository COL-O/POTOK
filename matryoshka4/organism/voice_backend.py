"""voice_backend.py — настоящие речевые службы дома вместо имитаций.

Зачем этот модуль
-----------------
До него организм ходил в `models/tolmach_go/tolmach_engine.py`, который
внутри использует:
  * `models/silero_clean/silero_tts_engine.py` — синтез формантными
    синусами (плавная огибающая без слогов; Vosk такой WAV не распознаёт);
  * `models/vosk_clean/vosk_stt_engine.py` — «распознавание» по одному лишь
    времени звучания (фразы «штаб статус» и т.п.), акустика не читается.

В доме при этом живут настоящие службы:
  * Silero TTS  — `POST :8700/v1/tts`  (JSON → WAV, 48 кГц, речь);
  * Vosk  STT   — `POST :8702/v1/stt`  (WAV → {"text","words"}, слух).

Этот модуль — единственная точка правды для `/api/voice/synthesize` и
`/api/voice/recognize`. Формат ответов API сохранён: WAV наружу и тот же
набор полей распознавания (status/text/confidence/result/duration/…),
чтобы клиенты не заметили подмены начинки.

Если служба недоступна — честная ошибка `VoiceServiceError`, без подделки
речи и без «угадывания» текста.
"""

from __future__ import annotations

import io
import os
import time
import urllib.parse
import wave
from typing import Any, Dict, List, Optional

import requests

# Адреса можно переопределить окружением (systemd-юниты, отдельные порты).
TTS_URL = os.environ.get("MATRYOSHKA_TTS_URL", "http://127.0.0.1:8700/v1/tts")
STT_URL = os.environ.get("MATRYOSHKA_STT_URL", "http://127.0.0.1:8702/v1/stt")
TTS_TIMEOUT = float(os.environ.get("MATRYOSHKA_TTS_TIMEOUT", "30"))
STT_TIMEOUT = float(os.environ.get("MATRYOSHKA_STT_TIMEOUT", "120"))

# Развёртывания служб различаются: у сборщика — OpenAI-совместимые
# /v1/tts и /v1/stt, в репозиторных silero_clean/vosk_clean — /tts и
# /stt (+ /api/v1/*). Primary из env/выше остаётся первым, ниже —
# запасные пути того же хоста: 404 → следующий, успех → дальше без проб.
_TTS_FALLBACK_PATHS = ("/tts", "/api/v1/synthesize")
_STT_FALLBACK_PATHS = ("/stt", "/api/v1/stt")

ENGINE_NAME = "Silero TTS :8700 (настоящая речь) + Vosk STT :8702 (настоящий слух)"
MODEL_NAME = "silero-tts-8700 / vosk-model-small-ru-0.22"


class VoiceServiceError(RuntimeError):
    """Речевая служба недоступна или ответила ошибкой.

    Отдельный тип нужен, чтобы HTTP-слой мог отдать честный 503, а не
    подставить выдуманный WAV или выдуманный текст.
    """

    def __init__(self, message: str, status_code: int = 0) -> None:
        super().__init__(message)
        self.status_code = status_code  # 0 = сеть/сокет, иначе HTTP


def _post(url: str, *, timeout: float, **kwargs) -> requests.Response:
    try:
        resp = requests.post(url, timeout=timeout, **kwargs)
    except requests.RequestException as exc:  # сеть/сокет/таймаут
        raise VoiceServiceError(f"Служба {url} недоступна: {exc}") from exc
    if resp.status_code >= 400:
        raise VoiceServiceError(
            f"Служба {url} ответила {resp.status_code}: {resp.text[:300]}",
            status_code=resp.status_code,
        )
    return resp


def _host_root(url: str) -> str:
    """scheme://host:port — для запасных путей того же хоста."""
    parts = urllib.parse.urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def _candidate_urls(primary: str, fallback_paths: tuple) -> List[str]:
    """Primary первым, затем запасные пути того же хоста (без дублей)."""
    root = _host_root(primary)
    urls = [primary]
    for path in fallback_paths:
        alt = root + path
        if alt not in urls:
            urls.append(alt)
    return urls


def _post_first(urls: List[str], *, timeout: float, **kwargs) -> requests.Response:
    """Первый успех; 404 → следующий кандидат; прочие ошибки — сразу наружу.

    404 означает «пути у этой версии службы нет» — пробуем запасной путь.
    Остальные ошибки (503, сеть) — честный отказ без гонки по адресам.
    """
    last_404: Optional[VoiceServiceError] = None
    for url in urls:
        try:
            return _post(url, timeout=timeout, **kwargs)
        except VoiceServiceError as exc:
            if exc.status_code == 404:
                last_404 = exc
                continue
            raise
    assert last_404 is not None
    raise VoiceServiceError(
        f"Ни один путь не найден: {', '.join(urls)} — {last_404}",
        status_code=404,
    )


def synthesize_wav(
    text: str,
    speaker: str = "baya",
    emotion: str = "neutral",
    sample_rate: int = 24000,
    speed: float = 1.0,
    pitch: float = 0.0,
    put_accent: bool = True,
    put_yo: bool = True,
    ssml: bool = False,
    volume_gain_db: float = 0.0,
    timeout: Optional[float] = None,
) -> bytes:
    """Озвучить текст настоящим Silero и вернуть WAV-байты.

    Параметры сохранены ради совместимости с прежним вызовом; служба
    принимает текст, голос и частоту, остальное — на её усмотрение.
    """
    if not (text or "").strip():
        raise VoiceServiceError("Пустой текст: нечего озвучивать")

    payload: Dict[str, Any] = {
        "text": text,
        "speaker": speaker,
        "sample_rate": int(sample_rate),
    }
    # Необязательные поля передаём только если они заданы не по умолчанию:
    # лишние ключи чужим службам ни к чему.
    if emotion and emotion != "neutral":
        payload["emotion"] = emotion
    if speed != 1.0:
        payload["speed"] = speed
    if pitch != 0.0:
        payload["pitch"] = pitch
    if not put_accent:
        payload["put_accent"] = False
    if not put_yo:
        payload["put_yo"] = False
    if ssml:
        payload["ssml"] = True
    if volume_gain_db:
        payload["volume_gain_db"] = volume_gain_db

    resp = _post_first(
        _candidate_urls(TTS_URL, _TTS_FALLBACK_PATHS),
        timeout=timeout or TTS_TIMEOUT, json=payload)
    wav = resp.content or b""
    if not wav.startswith(b"RIFF"):
        raise VoiceServiceError(
            f"Служба {TTS_URL} вернула не WAV ({len(wav)} байт)"
        )
    return wav


def _wav_info(wav_bytes: bytes) -> Dict[str, Any]:
    """Длительность и частота WAV — для полей совместимости."""
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            rate = wf.getframerate() or 0
            frames = wf.getnframes() or 0
            return {
                "duration": round(frames / float(rate), 2) if rate else 0.0,
                "sample_rate": rate,
            }
    except Exception:
        return {"duration": 0.0, "sample_rate": 0}


def recognize_wav(
    audio_bytes: bytes,
    hint_text: Optional[str] = None,
    grammar: Optional[List[str]] = None,
    timeout: Optional[float] = None,
) -> Dict[str, Any]:
    """Распознать речь настоящим Vosk и вернуть ответ в прежнем формате.

    Vosk отвечает `{"text": str, "words": [{word,start,end,conf}]}`.
    Наружу отдаём привычный набор полей (status/text/confidence/result/…),
    потому что клиенты Хаба и организма читают именно их.
    """
    if not audio_bytes:
        raise VoiceServiceError("Нет аудиоданных: нечего распознавать")

    t0 = time.perf_counter()
    headers = {"Content-Type": "audio/wav"}
    if hint_text:
        # Подсказка — только метаданные, распознавание всё равно акустическое.
        headers["X-Audio-Hint"] = hint_text
    resp = _post_first(
        _candidate_urls(STT_URL, _STT_FALLBACK_PATHS),
        timeout=timeout or STT_TIMEOUT,
        data=audio_bytes,
        headers=headers,
    )
    try:
        data = resp.json()
    except ValueError as exc:
        raise VoiceServiceError(f"Служба {STT_URL} вернула не JSON") from exc

    text = str(data.get("text") or "").strip()
    # Службы отдают слова по-разному: /v1/stt — "words", репозиторные
    # vosk_clean — "result" (та же форма {word,start,end,conf}).
    words_in = data.get("words") or data.get("result") or []
    result = []
    for w in words_in:
        if isinstance(w, dict):
            result.append(
                {
                    "word": w.get("word", ""),
                    "start": w.get("start", 0.0),
                    "end": w.get("end", 0.0),
                    "conf": w.get("conf", 0.0),
                }
            )

    confs = [w["conf"] for w in result if isinstance(w.get("conf"), (int, float))]
    if confs:
        confidence = round(sum(confs) / len(confs), 3)
    else:
        confidence = 0.0

    info = _wav_info(audio_bytes)
    latency_ms = round((time.perf_counter() - t0) * 1000, 2)

    if grammar:
        valid = {g.lower() for g in grammar}
        # Грамматика — фильтр-подсказка, а не способ выдумать текст.
        text = " ".join(
            w for w in text.split() if w.lower() in valid or len(w) > 3
        )

    return {
        "status": "OK",
        "text": text,
        "confidence": confidence,
        "result": result,
        "duration": info["duration"],
        "sample_rate": info["sample_rate"],
        "latency_ms": latency_ms,
        "engine": ENGINE_NAME,
        "model": MODEL_NAME,
    }


def services_status() -> Dict[str, Any]:
    """Короткая правда о службах: живы или нет (без подмен)."""
    out: Dict[str, Any] = {}
    for name, url in (("tts", TTS_URL), ("stt", STT_URL)):
        base = url.split("/v1/")[0]
        try:
            r = requests.get(base + "/health", timeout=2)
            out[name] = {"url": base, "alive": r.status_code < 500}
        except requests.RequestException:
            out[name] = {"url": base, "alive": False}
    return out
