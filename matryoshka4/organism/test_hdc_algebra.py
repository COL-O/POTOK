"""Г1-блок2: алгебра HDC и compose_with_surprise (ответ специалиста, B3).

Канон: int8 ±1 длины D=10000; аккумулятор surprise — float (см. докстринг
compose_with_surprise), чтение — readback.
"""
import unittest

import numpy as np

from hdc_semantic_space import (
    D,
    SURPRISE_THRESHOLD,
    bind,
    unbind,
    bundle,
    shift,
    solve_by_analogy,
    project_slice,
    readback,
    surprise_of,
    compose_with_surprise,
)


def _vec(seed: int) -> np.ndarray:
    return np.random.default_rng(seed).choice([-1, 1], D).astype(np.int8)


def _flip(v: np.ndarray, p: float, seed: int) -> np.ndarray:
    """Переворот доли p битов (шум/новизна)."""
    mask = np.random.default_rng(seed).random(D) < p
    out = v.copy()
    out[mask] *= -1
    return out


def _adoption(state: np.ndarray, novelty: np.ndarray, original: np.ndarray) -> int:
    """Сколько спорных битов (где novelty != original) перешло к novelty."""
    r = readback(state)
    return int(np.sum((r == novelty) & (original != novelty)))


class TestAlgebra(unittest.TestCase):
    def test_bind_unbind_roundtrip(self):
        a, b = _vec(1), _vec(2)
        self.assertTrue(np.array_equal(unbind(bind(a, b), a), b))

    def test_bind_identity_and_commutative(self):
        a, b = _vec(3), _vec(4)
        self.assertTrue(np.array_equal(bind(a, np.ones(D, np.int8)), a))
        self.assertTrue(np.array_equal(bind(a, b), bind(b, a)))

    def test_bundle_majority(self):
        a = _vec(5)
        self.assertTrue(np.array_equal(bundle([a, a, a]), a))
        m = bundle([a, _vec(6), _vec(7)])
        # dot в int8 переполняется (D=10000) — считаем в int64
        cos = float(m.astype(np.int64) @ a.astype(np.int64)) / D
        self.assertGreater(cos, 0.3)  # у случайных ~0.5

    def test_shift_roundtrip(self):
        a = _vec(8)
        self.assertTrue(np.array_equal(shift(shift(a, 7), -7), a))
        self.assertTrue(np.array_equal(shift(a, D), a))
        self.assertFalse(np.array_equal(shift(a, 1), a))

    def test_solve_by_analogy(self):
        a, b, c = _vec(9), _vec(10), _vec(11)
        d = solve_by_analogy(a, b, c)
        self.assertTrue(np.array_equal(unbind(d, c), bind(a, b)))
        self.assertTrue(np.array_equal(d, (a * b * c).astype(np.int8)))

    def test_project_slice(self):
        a = _vec(12)
        ids = [0, 5, D - 1]
        self.assertTrue(np.array_equal(project_slice(a, ids), a[ids]))


class TestSurprise(unittest.TestCase):
    def test_surprise_formula(self):
        a = _vec(13)
        self.assertAlmostEqual(surprise_of(a, a), 0.0, places=6)
        self.assertAlmostEqual(surprise_of(a, -a), 1.0, places=6)
        self.assertAlmostEqual(surprise_of(a, _vec(14)), 0.5, delta=0.05)

    def test_gate_duplicate_unchanged(self):
        a = _vec(15)
        state = a.astype(np.float64)
        s, p = compose_with_surprise(state, a)
        self.assertLess(p, SURPRISE_THRESHOLD)
        self.assertTrue(np.array_equal(s, state))

    def test_gate_threshold_param(self):
        a, b = _vec(16), _vec(17)
        state = a.astype(np.float64)
        s, _ = compose_with_surprise(state, b, threshold=0.99)
        self.assertTrue(np.array_equal(s, state))  # случайная: surprise~0.5 < 0.99

    def test_novel_full_imprint_fresh_state(self):
        a, b = _vec(18), _vec(19)
        s, p = compose_with_surprise(a.astype(np.float64), b)
        self.assertGreaterEqual(p, SURPRISE_THRESHOLD)
        self.assertTrue(np.array_equal(readback(s), b))

    def test_readback_zero_is_plus_one(self):
        self.assertTrue(np.all(readback(np.zeros(5)) == 1))

    def test_accumulator_grows(self):
        # повтор той же новизны после импринта загейкан (дубли не пишутся),
        # поэтому рост даёт следующая РАЗНАЯ сцена
        a, b, c = _vec(20), _vec(21), _vec(27)
        s1, _ = compose_with_surprise(a.astype(np.float64), b, gain=0.1)
        s2, p2 = compose_with_surprise(s1, c, gain=0.1)
        self.assertGreaterEqual(p2, SURPRISE_THRESHOLD)
        self.assertGreater(float(np.max(np.abs(s2))),
                           float(np.max(np.abs(s1))))

    def test_graded_adoption_on_consolidated(self):
        """Закреплённая память: mild-новизна впечатывается частично,
        сильная — сильнее; под порогом — ничего (гейт)."""
        v = _vec(22)
        # закрепляем состояние на v (свежая память после импринта)
        state, _ = compose_with_surprise(_vec(23).astype(np.float64), v)

        gated = _flip(v, 0.10, 24)          # surprise=0.10 < 0.15 -> гейк
        s_gated, p_gated = compose_with_surprise(state, gated)
        self.assertLess(p_gated, SURPRISE_THRESHOLD)
        self.assertEqual(_adoption(s_gated, gated, v), 0)

        mild = _flip(v, 0.19, 25)           # surprise=0.19: λ=3.53
        strong = _flip(v, 0.40, 26)         # surprise=0.40: λ=6.33
        s_mild, p_mild = compose_with_surprise(state, mild)
        s_strong, p_strong = compose_with_surprise(state, strong)
        self.assertGreater(p_mild, SURPRISE_THRESHOLD)
        self.assertLess(p_mild, p_strong)
        # градация: больше сюрприз -> больше битов перешло к новизне
        self.assertLess(_adoption(s_mild, mild, v),
                        _adoption(s_strong, strong, v))
        # mild не захватывает всё (частичное впечатление)
        self.assertFalse(np.array_equal(readback(s_mild), mild))


if __name__ == "__main__":
    unittest.main()
