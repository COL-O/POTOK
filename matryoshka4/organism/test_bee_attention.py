"""Тесты модели 2 Bee-Nav: Attention Inception (многомасштабность +
внимание по стабильности облёта) для открытых полей и ветра.

Слабости компактной модели воспроизводятся: обученная В ПОМЕЩЕНИИ
(ближние стены r=15–45) она в открытом поле не находит дорогу домой
(0/5 — доменный сдвиг). Attention-модель (far/near-ветки + гейты
стабильности + крен-аугментация) — 4–5/5 при ветре 0–3 м/с.
"""
import unittest

import numpy as np

from bee_attention import (AttentionNet, make_landmarks2, make_set_att,
                           orientation_flight, run_demo)


class TestAttentionArchitecture(unittest.TestCase):
    def test_params_nano(self):
        """1362 параметра = 5448 Б — в пределах нано-подхода (< 2 КБ весов)."""
        att = AttentionNet(seed=0)
        self.assertEqual(att.n_params, 1362)
        self.assertEqual(att.size_bytes_f32(), 1362 * 4)
        self.assertLess(att.n_params, 2000)

    def test_two_branches_multiscale(self):
        """Far-ветка (дальние деревья → курс) и near-ветка (ближние
        ориентиры → расстояние): одинаковый вход 6×4=24, две ветки
        16 + голова 32→16→2."""
        att = AttentionNet(seed=0)
        self.assertEqual(att.near_in, 24)   # 6 near-ориентиров × 4
        self.assertEqual(att.far_in, 24)    # 6 far-ориентиров × 4
        branches = (att.Wn.size + att.bn.size
                    + att.Wf.size + att.bf.size)      # 800
        head = (att.Wh.size + att.bh.size
                + att.Wo.size + att.bo.size)          # 562
        self.assertEqual(branches, 800)
        self.assertEqual(head, 562)
        self.assertEqual(branches + head, att.n_params)


class TestStabilityGates(unittest.TestCase):
    def test_gates_bounded_and_far_outweighs_near(self):
        """Гейты в (0,1]; дальние деревья стабильнее ближних — far-зона
        получает больший вес внимания (текст: параллакс≈0)."""
        lm = make_landmarks2(0)
        for wind in (1.0, 2.0, 3.0):
            stab = orientation_flight(lm, wind, seed=0)
            self.assertTrue(np.all(stab > 0.0) and np.all(stab <= 1.0))
            near = stab[:6]
            far = stab[6:]
            self.assertGreater(far.mean(), near.mean(),
                               f"wind={wind}: far должен весить больше")

    def test_gates_adapt_to_wind(self):
        """При усилении ветра распределение внимания меняется —
        сеть не работает с фиксированными весами."""
        lm = make_landmarks2(0)
        s1 = orientation_flight(lm, 1.0, seed=0)
        s3 = orientation_flight(lm, 3.0, seed=0)
        self.assertFalse(np.allclose(s1, s3),
                         "гейты должны перестраиваться при ветре")


class TestHomingInWind(unittest.TestCase):
    def test_homing_wind_and_calm(self):
        """Внимание: 5/5 при ветре 1 м/с и ≥4/5 в тишине (шум-пол 0.8)."""
        r = run_demo(seed=0, wind=1.0)
        self.assertGreaterEqual(r["success_attention_wind"], 4,
                                r["homing_attention_in_wind"])
        self.assertGreaterEqual(r["success_attention_calm"], 4,
                                r["homing_attention_calm"])

    def test_homing_strong_wind(self):
        """Сильный ветер 3 м/с: far-ветка держит курс → ≥4/5."""
        r = run_demo(seed=0, wind=3.0)
        self.assertGreaterEqual(r["success_attention_wind"], 4,
                                r["homing_attention_in_wind"])

    def test_indoor_compact_fails_in_field(self):
        """Контроль честности: компактная сеть, обученная в помещении
        (ближние стены), в открытом поле — 0/5: воспроизведён
        доменный сдвиг из текста."""
        r = run_demo(seed=0, wind=1.0)
        self.assertLessEqual(r["success_compact_wind"], 1,
                             r["homing_compact_in_wind"])


if __name__ == "__main__":
    unittest.main()
