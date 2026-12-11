#!/usr/bin/env python3
"""
matryoshka4/organism/test_settings_department.py — Тесты Отдела настроек.

Проверяется канон «ОТДЕЛ-НАСТРОЕК-ИНВЕНТАРИЗАЦИЯ-И-ПЛАН»:
  * GET отдаёт группы, схему, значения и census;
  * запись — только белый список RW-ключей;
  * RO-ключи (порты, канон 12×400000) отклонить;
  * значения вне min/max и вне options отклонить;
  * допустимое значение сохраняется в settings.json и видно в GET;
  * «на лету» меняется такт пульса.

Тесты работают во временном каталоге и НЕ трогают data/settings.json.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

from flask import Flask

ORGANISM_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ORGANISM_DIR))

import settings_department as sd  # noqa: E402


class TestSettingsDepartment(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._old_dir, self._old_store = sd.DATA_DIR, sd.STORE
        sd.DATA_DIR = Path(self.tmp.name)
        sd.STORE = sd.DATA_DIR / "settings.json"

        app = Flask(__name__)
        app.register_blueprint(sd.settings_bp)
        self.client = app.test_client()

    def tearDown(self):
        sd.DATA_DIR, sd.STORE = self._old_dir, self._old_store
        self.tmp.cleanup()

    # ---------------------------------------------------------------- чтение
    def test_get_schema_groups_census(self):
        r = self.client.get("/api/organism/settings")
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertTrue(d["ok"])
        self.assertGreaterEqual(len(d["groups"]), 4)
        self.assertEqual({g["key"] for g in d["groups"]},
                         {g["key"] for g in sd.GROUPS})
        census = d["census"]
        self.assertEqual(census["keys_total"], len(sd.SCHEMA))
        self.assertEqual(census["rw"] + census["ro"], census["keys_total"])
        self.assertGreater(census["ro"], census["rw"])

    def test_defaults_without_file(self):
        d = self.client.get("/api/organism/settings").get_json()
        self.assertFalse(d["census"]["store_exists"])
        self.assertEqual(d["values"]["nanonet.pulse_interval_sec"], 3.0)
        self.assertEqual(d["values"]["general.viz_profile"], "auto")

    def test_schema_route(self):
        d = self.client.get("/api/organism/settings/schema").get_json()
        self.assertTrue(d["ok"])
        self.assertTrue(d["schema"])
        for item in d["schema"]:
            self.assertIn(item["access"], ("rw", "ro"))
            self.assertNotIn("source", item)  # служебное не утекает в UI

    # ---------------------------------------------------------------- запись
    def test_write_rw_key_persists(self):
        r = self.client.post("/api/organism/settings",
                             json={"nanonet.pulse_interval_sec": 7.5})
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertTrue(d["ok"])
        self.assertEqual(d["applied"]["nanonet.pulse_interval_sec"], 7.5)
        self.assertEqual(d["rejected"], {})
        saved = json.loads(sd.STORE.read_text(encoding="utf-8"))
        self.assertEqual(saved["nanonet.pulse_interval_sec"], 7.5)
        # повторное чтение из файла
        again = self.client.get("/api/organism/settings").get_json()
        self.assertEqual(again["values"]["nanonet.pulse_interval_sec"], 7.5)
        self.assertTrue(again["census"]["store_exists"])

    def test_multi_key_partial_update(self):
        d = self.client.post("/api/organism/settings", json={
            "general.viz_profile": "simple",
            "general.test_threshold_profile": "low_end",
        }).get_json()
        self.assertTrue(d["ok"])
        self.assertEqual(set(d["applied"]), {"general.viz_profile",
                                             "general.test_threshold_profile"})
        self.assertEqual(d["values"]["general.viz_profile"], "simple")
        self.assertEqual(d["values"]["general.test_threshold_profile"], "low_end")

    def test_values_wrapper_accepted(self):
        d = self.client.post("/api/organism/settings",
                             json={"values": {"general.viz_profile": "normal"}}).get_json()
        self.assertTrue(d["ok"])
        self.assertEqual(d["applied"]["general.viz_profile"], "normal")

    # ------------------------------------------------------- отказы и защита
    def test_unknown_key_rejected(self):
        r = self.client.post("/api/organism/settings", json={"hack.key": 1})
        self.assertEqual(r.status_code, 400)
        d = r.get_json()
        self.assertFalse(d["ok"])
        self.assertIn("hack.key", d["rejected"])
        self.assertFalse(sd.STORE.exists())

    def test_ro_port_rejected(self):
        r = self.client.post("/api/organism/settings", json={"system.port.hub": 9999})
        self.assertEqual(r.status_code, 400)
        self.assertIn("system.port.hub", r.get_json()["rejected"])

    def test_canon_size_rejected(self):
        r = self.client.post("/api/organism/settings", json={"canon.family_size": 1000})
        self.assertEqual(r.status_code, 400)
        self.assertIn("canon.family_size", r.get_json()["rejected"])

    def test_out_of_range_rejected(self):
        r = self.client.post("/api/organism/settings",
                             json={"nanonet.pulse_interval_sec": 10000})
        self.assertEqual(r.status_code, 400)
        self.assertIn("nanonet.pulse_interval_sec", r.get_json()["rejected"])

    def test_bad_option_rejected(self):
        r = self.client.post("/api/organism/settings",
                             json={"general.viz_profile": "ультра"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("general.viz_profile", r.get_json()["rejected"])

    def test_bad_type_rejected(self):
        r = self.client.post("/api/organism/settings",
                             json={"nanonet.pulse_interval_sec": "быстро"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("nanonet.pulse_interval_sec", r.get_json()["rejected"])

    def test_empty_body_rejected(self):
        self.assertEqual(self.client.post("/api/organism/settings", json={}).status_code, 400)
        self.assertEqual(self.client.post("/api/organism/settings").status_code, 400)

    def test_mixed_applied_and_rejected(self):
        d = self.client.post("/api/organism/settings", json={
            "general.viz_profile": "simple",
            "system.port.hub": 1,
        }).get_json()
        self.assertTrue(d["applied"])          # хороший ключ прошёл
        self.assertIn("system.port.hub", d["rejected"])  # плохой отклонён

    # ------------------------------------------------- кипящие RO-значения
    def test_ro_values_from_env(self):
        d = self.client.get("/api/organism/settings").get_json()
        # ключ, у которого env не задан, отдаётся как None (не выдуман)
        self.assertIn("system.port.hub", d["values"])
        self.assertIn("observe.health_url", d["values"])
        self.assertEqual(d["values"]["observe.health_url"], "runtime/health.sh")

    def test_get_setting_helper(self):
        self.assertEqual(sd.get_setting("nanonet.pulse_interval_sec"), 3.0)
        self.client.post("/api/organism/settings",
                         json={"nanonet.pulse_interval_sec": 5.0})
        self.assertEqual(sd.get_setting("nanonet.pulse_interval_sec"), 5.0)
        self.assertEqual(sd.get_setting("canon.family_size"), 400000)
        self.assertIsNone(sd.get_setting("нет.такого.ключа"))

    # ---------------------------------------------------------------- голос
    def test_voice_group_present(self):
        d = self.client.get("/api/organism/settings").get_json()
        keys = {s["key"] for s in d["schema"] if s["group"] == "voice"}
        self.assertEqual(keys, {"voice.speaker", "voice.emotion", "voice.muted",
                                "voice.tts_url", "voice.stt_url"})
        self.assertEqual(d["values"]["voice.speaker"], "baya")
        self.assertEqual(d["values"]["voice.emotion"], "neutral")
        self.assertFalse(d["values"]["voice.muted"])

    def test_voice_speaker_persists(self):
        d = self.client.post("/api/organism/settings",
                             json={"voice.speaker": "aidar", "voice.muted": True}).get_json()
        self.assertTrue(d["ok"])
        self.assertEqual(d["values"]["voice.speaker"], "aidar")
        self.assertTrue(d["values"]["voice.muted"])
        again = self.client.get("/api/organism/settings").get_json()
        self.assertEqual(again["values"]["voice.speaker"], "aidar")
        self.assertTrue(again["values"]["voice.muted"])

    def test_voice_bad_speaker_rejected(self):
        r = self.client.post("/api/organism/settings", json={"voice.speaker": "робот"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("voice.speaker", r.get_json()["rejected"])

    def test_voice_urls_have_fallback(self):
        d = self.client.get("/api/organism/settings").get_json()
        # env не задан — отдаётся запасной адрес, а не None
        self.assertEqual(d["values"]["voice.tts_url"], "http://127.0.0.1:8700")
        self.assertEqual(d["values"]["voice.stt_url"], "http://127.0.0.1:8702")
        self.assertEqual(d["values"]["observe.victoria_url"], "http://127.0.0.1:8428")


if __name__ == "__main__":
    unittest.main(verbosity=2)
