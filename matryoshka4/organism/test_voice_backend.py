"""Тесты настоящего речевого контура (Silero :8700 + Vosk :8702).

Что проверяем:
1. Юнит — клиент формирует правильный запрос и разбирает ответ, а ошибки
   службы не превращаются в выдуманную речь/текст.
2. Интеграция — если службы живы, синтез действительно даёт WAV, а
   распознавание — текст. Если службы нет, тест честно пропускается:
   красное на чужой машине не должно выглядеть поломкой кода.
"""

import io
import socket
import unittest
import wave
from unittest import mock

from organism import voice_backend


def _port_open(host: str, port: int) -> bool:
    s = socket.socket()
    s.settimeout(0.4)
    try:
        return s.connect_ex((host, port)) == 0
    finally:
        s.close()


def _silence_wav(seconds: float = 0.3, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(b"\x00\x00" * int(rate * seconds))
    return buf.getvalue()


class TestTtsClient(unittest.TestCase):
    def test_sends_json_and_returns_wav(self):
        wav = _silence_wav()
        resp = mock.Mock(status_code=200, content=wav, text="")
        with mock.patch.object(voice_backend.requests, "post", return_value=resp) as post:
            out = voice_backend.synthesize_wav("проверка", speaker="baya", sample_rate=24000)

        self.assertEqual(out, wav)
        args, kwargs = post.call_args
        self.assertEqual(args[0], voice_backend.TTS_URL)
        self.assertEqual(kwargs["json"]["text"], "проверка")
        self.assertEqual(kwargs["json"]["speaker"], "baya")

    def test_non_wav_answer_is_error(self):
        resp = mock.Mock(status_code=200, content=b"not a wav", text="")
        with mock.patch.object(voice_backend.requests, "post", return_value=resp):
            with self.assertRaises(voice_backend.VoiceServiceError):
                voice_backend.synthesize_wav("проверка")

    def test_http_error_is_error(self):
        resp = mock.Mock(status_code=503, content=b"", text="нет службы")
        with mock.patch.object(voice_backend.requests, "post", return_value=resp):
            with self.assertRaises(voice_backend.VoiceServiceError):
                voice_backend.synthesize_wav("проверка")

    def test_empty_text_is_error(self):
        with self.assertRaises(voice_backend.VoiceServiceError):
            voice_backend.synthesize_wav("   ")

    def test_falls_back_on_404_to_repo_path(self):
        """У службы другой версии путь /v1/tts отдаёт 404 → пробуем /tts."""
        wav = _silence_wav()
        resp404 = mock.Mock(status_code=404, content=b"not found", text="")
        resp200 = mock.Mock(status_code=200, content=wav, text="")
        with mock.patch.object(voice_backend.requests, "post",
                               side_effect=[resp404, resp200]) as post:
            out = voice_backend.synthesize_wav("проверка")

        self.assertEqual(out, wav)
        self.assertEqual(post.call_count, 2)
        self.assertTrue(post.call_args_list[1][0][0].endswith("/tts"))


class TestSttClient(unittest.TestCase):
    def test_parses_vosk_answer_into_old_format(self):
        payload = {
            "text": "статус портов",
            "words": [
                {"word": "статус", "start": 0.0, "end": 0.4, "conf": 1.0},
                {"word": "портов", "start": 0.5, "end": 0.9, "conf": 1.0},
            ],
        }
        resp = mock.Mock(status_code=200, json=lambda: payload, text="")
        with mock.patch.object(voice_backend.requests, "post", return_value=resp) as post:
            res = voice_backend.recognize_wav(_silence_wav())

        self.assertEqual(res["status"], "OK")
        self.assertEqual(res["text"], "статус портов")
        self.assertEqual(len(res["result"]), 2)
        self.assertAlmostEqual(res["confidence"], 1.0)
        self.assertIn("engine", res)
        args, kwargs = post.call_args
        self.assertEqual(args[0], voice_backend.STT_URL)

    def test_empty_audio_is_error(self):
        with self.assertRaises(voice_backend.VoiceServiceError):
            voice_backend.recognize_wav(b"")

    def test_parses_repo_result_key(self):
        """Репозиторные vosk_clean отдают слова в ключе result, не words."""
        payload = {
            "text": "статус портов",
            "result": [
                {"word": "статус", "start": 0.0, "end": 0.4, "conf": 0.9},
                {"word": "портов", "start": 0.5, "end": 0.9, "conf": 0.8},
            ],
        }
        resp = mock.Mock(status_code=200, json=lambda: payload, text="")
        with mock.patch.object(voice_backend.requests, "post", return_value=resp):
            res = voice_backend.recognize_wav(_silence_wav())

        self.assertEqual(len(res["result"]), 2)
        self.assertAlmostEqual(res["confidence"], 0.85)


class TestLiveServices(unittest.TestCase):
    """Живые службы дома. Нет службы — skip, а не FAIL."""

    @unittest.skipUnless(_port_open("127.0.0.1", 8700), "Silero TTS :8700 не запущен")
    def test_real_tts_gives_wav(self):
        wav = voice_backend.synthesize_wav("проверка связи", sample_rate=48000)
        self.assertTrue(wav.startswith(b"RIFF"))
        self.assertGreater(len(wav), 1000)

    @unittest.skipUnless(_port_open("127.0.0.1", 8702), "Vosk STT :8702 не запущен")
    def test_real_stt_returns_text(self):
        if not _port_open("127.0.0.1", 8700):
            self.skipTest("нужен живой TTS, чтобы было что распознавать")
        wav = voice_backend.synthesize_wav("статус портов", sample_rate=48000)
        res = voice_backend.recognize_wav(wav)
        self.assertEqual(res["status"], "OK")
        self.assertTrue(res["text"].strip(), "распознавание вернуло пустой текст")


if __name__ == "__main__":
    unittest.main()
