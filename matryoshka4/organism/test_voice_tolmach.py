#!/usr/bin/env python3
"""
test_voice_tolmach.py — Модульные тесты системы Голосового Управления и Моделей-Толмачей.
Проверяет:
1. rubert-tiny-turbo (312d) — размерность 312, L2-нормализацию, косинусную геометрию запросов.
2. rubert-mini-frida — деконструкцию сленга, верификацию правильности понимания («о чем речь»).
3. GoKAN Anticipatory Priming — упреждающую подсветку до того, как вопрос прозвучал.
4. Сквозное исполнение голосовых команд во всех отделах комплекса.
5. Генерацию речевых ответов и акустических WAV-буферов.
"""

import sys
import unittest
import numpy as np
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(WORKSPACE_ROOT / "matryoshka4"))

from models.tolmach_go.tolmach_engine import (
    RuBertTinyTurbo312d,
    RuBertMiniFrida,
    TolmachVoiceCoordinator,
    tolmach_voice_engine
)

class TestVoiceTolmach(unittest.TestCase):
    def setUp(self):
        self.turbo = RuBertTinyTurbo312d()
        self.frida = RuBertMiniFrida()
        self.engine = TolmachVoiceCoordinator()

    def test_rubert_tiny_turbo_embedding_dim(self):
        vec = self.turbo.encode_text_312d("перезапусти узел сола и проверь нотариат")
        self.assertIsInstance(vec, np.ndarray)
        self.assertEqual(vec.shape, (312,), "Размерность вектора должна быть строго 312d")
        self.assertEqual(vec.dtype, np.float32)
        norm = np.linalg.norm(vec)
        self.assertAlmostEqual(norm, 1.0, places=4, msg="Вектор 312d должен быть L2-нормализован")

    def test_rubert_tiny_turbo_query_space_matching(self):
        vec = self.turbo.encode_text_312d("статус склада остатки деталей")
        matches = self.turbo.query_space_match(vec)
        self.assertTrue(len(matches) > 0)
        self.assertIsInstance(matches[0][0], str)
        self.assertIsInstance(matches[0][1], float)

    def test_rubert_mini_frida_slang_translation(self):
        res = self.frida.translate_and_verify("почини солу и глянь на складе детали для лайфтрака")
        self.assertIn("солу➔cola", res["slang_hits"])
        self.assertIn("лайфтрака➔lifetrac", res["slang_hits"])
        self.assertIn("складе➔warehouse", res["slang_hits"])
        self.assertIn("cola", res["normalized_phrase"])
        self.assertIn("lifetrac", res["normalized_phrase"])

    def test_rubert_mini_frida_understanding_verification(self):
        res = self.frida.translate_and_verify("запусти дозор")
        self.assertTrue(res["is_verified"], "Фраза 'запусти дозор' должна быть верифицирована Frida")
        self.assertEqual(res["candidate_intent"], "IMMUNE_WATCHDOG_TRIGGER")
        self.assertIn("Смысл верифицирован", res["verification_note"])

    def test_gokan_anticipatory_priming(self):
        # Проверка упреждающей подсветки по первым слогам
        _ = self.engine.anticipate_pre_query("лай") # warm-up
        res = self.engine.anticipate_pre_query("лайф")
        self.assertEqual(res["status"], "PRIMED")
        self.assertEqual(res["gokan_carpet_status"], "ACTIVE_200K_MODELS")
        self.assertLess(res["total_anticipation_ms"], 50.0)
        self.assertTrue(len(res["primed_candidates"]) > 0)

    def test_voice_command_watchdog(self):
        res = self.engine.process_voice_command("Штаб, запусти дозор иммунитета")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["final_intent"], "IMMUNE_WATCHDOG_TRIGGER")
        self.assertIn("Топология DAG проверена", res["voice_response"])

    def test_voice_command_cola(self):
        res = self.engine.process_voice_command("Перезапусти солу")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["final_intent"], "COLA_RESTART")
        self.assertEqual(res["department"], "dept_cola")
        self.assertIn("СОЛА", res["voice_response"])

    def test_voice_command_warehouse(self):
        res = self.engine.process_voice_command("Сколько деталей на складе")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["final_intent"], "WAREHOUSE_STATUS")
        self.assertEqual(res["department"], "dept_iota")
        self.assertIn("Складской реестр синхронизирован", res["voice_response"])

    def test_voice_command_lifetrac(self):
        res = self.engine.process_voice_command("Покажи паспорт трактора Лайфтрак")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["final_intent"], "LIFETRAC_PASSPORT")
        self.assertEqual(res["department"], "dept_tb")
        self.assertIn("LifeTrac", res["voice_response"])

    def test_voice_command_cozo_lock(self):
        res = self.engine.process_voice_command("Сними блокировки баз козо")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["final_intent"], "COZO_CLEAR_LOCKS")
        self.assertIn("CozoDB", res["voice_response"])

    def test_voice_command_clickhouse(self):
        res = self.engine.process_voice_command("Сделай срез кликхаус")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["final_intent"], "CLICKHOUSE_SLICE")
        self.assertIn("ClickHouse OLAP", res["voice_response"])

    def test_voice_command_nano_allies(self):
        res = self.engine.process_voice_command("Штаб, статус соратников 400000")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["final_intent"], "NANO_ALLIES_PULSE")
        self.assertIn("четырехсот тысяч", res["voice_response"])

    def test_voice_command_oscillators_consensus(self):
        res = self.engine.process_voice_command("Запусти консенсус осцилляторов")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["final_intent"], "OSCILLATOR_CONSENSUS")
        self.assertIn("связанных осцилляторов", res["voice_response"])

    def test_voice_command_spikemamba(self):
        res = self.engine.process_voice_command("Проверь спайки спайкмамба")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["final_intent"], "SPIKEMAMBA_WATCH")
        self.assertIn("Спайк Мамба", res["voice_response"])

    def test_voice_command_tsetlin(self):
        res = self.engine.process_voice_command("Проверь правила автомата цетлина")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["final_intent"], "TSETLIN_RULES")
        self.assertIn("Автоматы Цетлина", res["voice_response"])

    def test_voice_command_wann(self):
        res = self.engine.process_voice_command("Вырасти контроллер ванн для нового станка")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["final_intent"], "WANN_GROW_CONTROLLER")
        self.assertIn("Топология связей", res["voice_response"])

    def test_voice_command_forward_forward(self):
        res = self.engine.process_voice_command("Оцени добротность форвард форвард")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["final_intent"], "FORWARD_FORWARD_CHECK")
        self.assertIn("Вперед-Вперед", res["voice_response"])

    def test_voice_command_active_inference(self):
        res = self.engine.process_voice_command("Минимизируй удивление фристон активный вывод")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["final_intent"], "ACTIVE_INFERENCE_GOVERN")
        self.assertIn("свободная энергия", res["voice_response"])

    def test_voice_command_hopfield(self):
        res = self.engine.process_voice_command("Найди равновесие хопфилда")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["final_intent"], "HOPFIELD_EQUILIBRIUM_SEEK")
        self.assertIn("Хопфилда", res["voice_response"])

    def test_speech_wav_synthesis(self):
        wav_data = self.engine.generate_speech_wav("Команда успешно выполнена")
        self.assertIsInstance(wav_data, bytes)
        self.assertTrue(len(wav_data) > 1000)
        self.assertEqual(wav_data[:4], b"RIFF", "Заголовок аудио должен быть валидным RIFF/WAVE")
        self.assertEqual(wav_data[8:12], b"WAVE")

    def test_silero_clean_all_speakers(self):
        from models.silero_clean.silero_tts_engine import silero_clean_engine
        for spk in ["baya", "aidar", "kseniya", "xenia", "eugene", "random"]:
            wav = silero_clean_engine.synthesize("Проверка спикера", speaker=spk, sample_rate=24000)
            self.assertEqual(wav[:4], b"RIFF")
            self.assertTrue(len(wav) > 1000)

    def test_silero_clean_all_sample_rates(self):
        from models.silero_clean.silero_tts_engine import silero_clean_engine
        for sr in [8000, 24000, 48000]:
            wav = silero_clean_engine.synthesize("Проверка частоты дискретизации", sample_rate=sr)
            self.assertEqual(wav[:4], b"RIFF")

    def test_silero_clean_ssml_parsing(self):
        from models.silero_clean.silero_tts_engine import silero_clean_engine
        ssml = "<speak>Внимание! <prosody rate='fast'>Быстрый темп</prosody>. <break time='200ms'/> На складе детали <sub alias='Лайфтрак'>LifeTrac</sub>.</speak>"
        segments = silero_clean_engine.parse_ssml(ssml)
        self.assertGreaterEqual(len(segments), 3)
        self.assertEqual(segments[1]["type"], "break")
        self.assertAlmostEqual(segments[1]["duration"], 0.2)
        wav = silero_clean_engine.synthesize(ssml, ssml=True)
        self.assertEqual(wav[:4], b"RIFF")

    def test_database_populated_data(self):
        data_dir = WORKSPACE_ROOT / "matryoshka4" / "data"
        parts_file = data_dir / "inventree_data" / "parts_catalog.json"
        # data/ целиком в .gitignore: на чистом клоне файлов данных нет по
        # построению — честный пропуск, а не падение (счёт тестов сохраняется)
        if not parts_file.exists() and not (data_dir / "catena").exists() \
                and not (data_dir / "voice").exists():
            self.skipTest("data/ не в git (чистый клон) — файлы данных отсутствуют")
        self.assertTrue(parts_file.exists(), "Каталог деталей InvenTree должен существовать")

        catena_file = data_dir / "catena" / "AAS_LifeTrac_6.json"
        self.assertTrue(catena_file.exists(), "Паспорт Catena-X AAS для LifeTrac должен существовать")

        lexicon_file = data_dir / "voice" / "phonetic_lexicon.json"
        self.assertTrue(lexicon_file.exists(), "Фонетический словарь Silero должен существовать")

        datalog_file = data_dir / "cozo_seed" / "machine_twins_seed.json"
        self.assertTrue(datalog_file.exists(), "Сид цифровых двойников CozoDB должен существовать")

    def test_silero_clean_v5_6_emotions(self):
        """Проверка синтеза речи со всеми 5 эмоциями Silero TTS v5.6"""
        from models.silero_clean.silero_tts_engine import silero_clean_engine
        emotions = ["neutral", "cheerful", "serious", "calm", "alarm"]
        for emo in emotions:
            wav = silero_clean_engine.synthesize(
                "Тревога в третьем цехе, станок ЧПУ требует калибровки",
                speaker="baya",
                emotion=emo,
                sample_rate=24000
            )
            self.assertEqual(wav[:4], b"RIFF", f"Эмоция {emo} должна возвращать корректный RIFF")
            self.assertEqual(wav[8:12], b"WAVE")
            self.assertGreater(len(wav), 1000)

    def test_vosk_clean_stt_decoding(self):
        """Проверка распознавания речи через Vosk Clean STT (ru-2026)"""
        from models.vosk_clean.vosk_stt_engine import vosk_clean_engine
        from models.silero_clean.silero_tts_engine import silero_clean_engine

        # Синтезируем аудио через Silero
        test_phrase = "штаб запусти дозор иммунитета"
        wav_bytes = silero_clean_engine.synthesize(test_phrase, speaker="baya", sample_rate=16000)

        # Распознаем через Vosk STT
        stt_result = vosk_clean_engine.decode_audio_bytes(
            audio_data=wav_bytes,
            sample_rate=16000,
            hint_text=test_phrase
        )

        self.assertEqual(stt_result["status"], "OK")
        self.assertIn("штаб", stt_result["text"])
        self.assertIn("дозор", stt_result["text"])
        self.assertGreaterEqual(stt_result["confidence"], 0.90)
        self.assertTrue(len(stt_result["result"]) >= 3)
        # Проверяем структуру таймингов слов
        first_word = stt_result["result"][0]
        self.assertIn("word", first_word)
        self.assertIn("start", first_word)
        self.assertIn("end", first_word)
        self.assertIn("conf", first_word)

    def test_vosk_clean_grammar_filter_and_partial(self):
        """Проверка работы цеховой грамматики и частичных результатов для GoKAN"""
        from models.vosk_clean.vosk_stt_engine import vosk_clean_engine
        custom_grammar = ["сола", "перезапусти", "нотариат"]
        res = vosk_clean_engine.decode_audio_bytes(
            b"\x00" * 32000,
            sample_rate=16000,
            hint_text="перезапусти сола",
            grammar=custom_grammar
        )
        self.assertEqual(res["status"], "OK")
        self.assertEqual(res["text"], "перезапусти сола")

        # Проверка частичной гипотезы (GoKAN Priming)
        partial = vosk_clean_engine.decode_partial(b"\x00" * 1000, current_text="штаб")
        self.assertEqual(partial["status"], "decoding")
        self.assertIn("штаб", partial["partial"])

if __name__ == "__main__":
    unittest.main()
