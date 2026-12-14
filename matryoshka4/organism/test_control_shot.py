#!/usr/bin/env python3
"""Тест «Контрольный выстрел» (ОТВЕТ-5): сквозной цикл целиком.

фраза → тензоры → Ω₀-фильтр (в т.ч. ветка −1) → природный мост →
речь Мельчука (Oper1 + морфология) → память проекта (сид/рефлекс/hits).
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism.control_shot import run_control_shot  # noqa: E402


class TestControlShot(unittest.TestCase):
    def _run(self) -> dict:
        tmp = tempfile.mkdtemp(prefix="shot_")
        return run_control_shot(str(Path(tmp) / "living.db"))

    def test_full_cycle(self):
        out = self._run()
        #1–2. тензоры + Ω₀
        self.assertEqual(out["statuses"], [1, 1, 1])
        self.assertEqual(out["anti_status"], -1)
        #3. природный мост ≥3 общих осей
        self.assertTrue(out["unions"])
        self.assertGreaterEqual(out["unions"][0][2], 3)
        #4. речь Мельчука: Oper1 «помощь» + датив моста «корню»
        self.assertEqual(out["invariant"], "помощь")
        self.assertEqual(out["bridge"], "корень")
        self.assertIn("Роща окажет помощь корню.", out["phrase"])
        #5. память:83 органа, цепь тронута, мёртвых в цепи нет
        self.assertEqual(out["memory"]["registered"], 83)
        self.assertGreaterEqual(len(out["memory"]["touched"]), 5)
        for organ in ("book_to_holo", "speech_unroll", "hdc_semantic_space",
                      "holo_universe", "nature_bridge"):
            self.assertIn(organ, out["memory"]["touched"])

    def test_idempotent_rerun(self):
        """Повторный выстрел на той же базе не ломает стыки (гейт дублей)."""
        tmp = tempfile.mkdtemp(prefix="shot2_")
        db = str(Path(tmp) / "living.db")
        first = run_control_shot(db)
        second = run_control_shot(db)
        self.assertEqual(first["phrase"], second["phrase"])
        self.assertEqual(second["anti_status"], -1)
        self.assertTrue(second["unions"])


if __name__ == "__main__":
    unittest.main()
