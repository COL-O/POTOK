#!/usr/bin/env python3
"""Тесты project_memory — память проекта (ОТВЕТ-5, барьеры 1–3).

Реестр83 органов (контракт обязательной стыковки), рефлекс dispatch,
телеметрия hits/last_used и аудит «мёртвых органов».
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism.holo_universe import (  # noqa: E402
    HoloUniverse, )
from matryoshka4.organism.project_memory import (  # noqa: E402
    ORGANS, audit_memory, dispatch_organs, register_organ, seed_memory,
    silent_organs, touch_organ)


def _fresh() -> HoloUniverse:
    tmp = tempfile.mkdtemp(prefix="pmem_")
    u = HoloUniverse(str(Path(tmp) / "living.db"))
    u.ensure_schema()
    return u


class TestRegistry(unittest.TestCase):
    """Барьер 1: реестр — контракт обязательной стыковки."""

    def test_manifest_shape(self):
        ids = [o["module_id"] for o in ORGANS]
        self.assertEqual(len(ids), 86)
        self.assertEqual(len(ids), len(set(ids)), "дубли в реестре")
        self.assertEqual(len({o["family"] for o in ORGANS}), 10)
        for o in ORGANS:
            self.assertTrue(o["purpose_desc"], o["module_id"])
            self.assertTrue(o["trigger_condition"], o["module_id"])
            self.assertGreaterEqual(o["priority"], 1)
            self.assertLessEqual(o["priority"], 10)

    def test_seed_full_and_idempotent(self):
        u = _fresh()
        mem = seed_memory(u)
        self.assertEqual(mem["in_db"], 86)
        self.assertEqual(mem["missing"], [])
        touch_organ(u, "speech_unroll")
        again = seed_memory(u)          # повторный сид не теряет hits
        self.assertEqual(again["in_db"], 86)
        self.assertIn("speech_unroll", audit_memory(u)["touched"])

    def test_capability_hv_canon(self):
        u = _fresh()
        seed_memory(u)
        row = u.client.run(
            "?[capability_hv] := *self_body_map{module_id: 'pulsation', "
            "capability_hv}")["rows"]
        self.assertEqual(len(row[0][0]), 10000)

    def test_contract_unknown_organ(self):
        u = _fresh()
        seed_memory(u)
        with self.assertRaises(KeyError):
            touch_organ(u, "нет_такого_органа")


class TestTelemetry(unittest.TestCase):
    """Барьер 3: телеметрия — «установлен, но не работает»."""

    def test_touch_moves_out_of_silent(self):
        u = _fresh()
        seed_memory(u)
        self.assertIn("speech_unroll", silent_organs(u))
        touch_organ(u, "speech_unroll")
        self.assertNotIn("speech_unroll", silent_organs(u))
        audit = audit_memory(u)
        self.assertEqual(audit["touched"], ["speech_unroll"])
        self.assertEqual(audit["missing_in_db"], [])
        self.assertEqual(audit["extra_in_db"], [])

    def test_audit_counts_manifest(self):
        u = _fresh()
        seed_memory(u)
        audit = audit_memory(u)
        self.assertEqual(audit["in_manifest"], 86)
        self.assertEqual(audit["in_db"], 86)
        self.assertEqual(len(audit["silent"]), 86)  # ни один не тронут


class TestReflex(unittest.TestCase):
    """Барьер 2: рефлекс — орган резонирует с задачей, а не по if-else."""

    def test_dispatch_phrase_finds_speech(self):
        u = _fresh()
        seed_memory(u)
        top = dispatch_organs(u, "собери живую русскую фразу из образа")
        self.assertTrue(top, "рефлекс молчит")
        self.assertEqual(top[0]["module_id"], "speech_unroll")

    def test_dispatch_pulse_and_holobiont(self):
        u = _fresh()
        seed_memory(u)
        top = [r["module_id"] for r in dispatch_organs(
            u, "нужен резонанс и пульсация контекстов")]
        self.assertEqual(top[0], "pulsation")
        top2 = [r["module_id"] for r in dispatch_organs(
            u, "холобионт 4800000 соратников жизнь 24/7")]
        self.assertEqual(top2[0], "polyphonic_biocenosis")

    def test_dispatch_conflict_shield(self):
        u = _fresh()
        seed_memory(u)
        top = [r["module_id"] for r in dispatch_organs(
            u, "конфликт знаний щит")]
        self.assertEqual(top[0], "belief_immune")

    def test_dispatch_empty_task(self):
        u = _fresh()
        seed_memory(u)
        self.assertEqual(dispatch_organs(u, ""), [])


if __name__ == "__main__":
    unittest.main()
