#!/usr/bin/env python3
"""Тесты pulsation (ОТВЕТ-4, шаг 4): Курамото, торможение Амосова,
нанопроволоки (проводимость)."""
from __future__ import annotations

import math
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import numpy as np  # noqa: E402

from matryoshka4.organism.holo_universe import HoloUniverse  # noqa: E402
from matryoshka4.organism.pulsation import (  # noqa: E402
    K_INHIBIT, WIRE_FIELD, conductivity_cycle, context_edges, kuramoto,
    load_oscillators, pulsate,
)


def _fresh() -> HoloUniverse:
    tmp = tempfile.mkdtemp(prefix="pulse_")
    return HoloUniverse(str(Path(tmp) / "living.db"))


def _row(parent, node, prop, z=4, status=1, phase=0.0, scale=1.0):
    return {"parent_id": parent, "node_id": node, "prop_name": prop,
            "dx": 0.0, "dy": 0.0, "dz": 0.0, "scale_factor": scale,
            "box_extent": 1.0, "level_z": z, "status": status,
            "source_book": "test", "phase_angle": phase}


def _wrap_pi(x: float) -> float:
    """Приведение к [−π, π)."""
    return (x + math.pi) % (2 * math.pi) - math.pi


class TestKuramotoMath(unittest.TestCase):
    """Живая проверка математики (ОТВЕТ-4): r 0.251 → 0.971."""

    def test_sync_of_context_ring(self):
        rng = np.random.default_rng(7)
        n = 6
        theta = rng.uniform(0, 2 * np.pi, n)
        edges = [(0, 1), (1, 2), (2, 0), (3, 4), (4, 5), (5, 3)]
        r0 = float(abs(np.exp(1j * theta).sum()) / n)
        theta2, r1 = kuramoto(theta, np.ones(n), edges, inhib=np.array([]),
                              steps=200)
        # контексты синхронизируются каждый в своей фазе
        for trio in (theta2[:3], theta2[3:]):
            rr = float(abs(np.exp(1j * trio).sum()) / len(trio))
            self.assertGreater(rr, 0.9, "контекст должен синхронизироваться")
        self.assertGreater(r1, r0)

    def test_amosov_brakes_noise_to_antiphase(self):
        rng = np.random.default_rng(3)
        n = 4
        theta = rng.uniform(0, 2 * np.pi, n)
        edges = [(0, 1), (1, 2), (2, 0), (0, 3)]
        inhib = np.array([3])
        theta2, r = kuramoto(theta, np.ones(n), edges, inhib=inhib, steps=400)
        pos = theta2[:3]
        phi = float(np.angle(np.exp(1j * pos).sum()))
        # шумовой узел защёлкнут в антифазу контекста (K ≫ ω)
        delta = abs(_wrap_pi(theta2[3] - phi - math.pi))
        self.assertLess(delta, 0.3, "торможение Амосова не погасило шум")
        self.assertGreater(r, 0.9)
        self.assertGreater(K_INHIBIT, 1.0)


class TestPulsateDB(unittest.TestCase):
    def setUp(self):
        self.u = _fresh()
        self.u.ensure_schema()

    def tearDown(self):
        try:
            self.u.client.close()
        except Exception:
            pass

    def _three_siblings(self, status_noise=False):
        rows = [_row("ROOT", "роща", "роща", z=2)]
        for i, prop in enumerate(("корень", "ветер", "свет")):
            rows.append(_row("роща", f"prop_{prop}", prop, z=1,
                             status=(-1 if status_noise and i == 2 else 1),
                             phase=float(i)))
        self.u.put_lattice_batch(rows)

    def test_pulsate_resonance_and_roundtrip(self):
        self._three_siblings()
        st = pulsate(self.u, steps=80)
        self.assertEqual(st["oscillators"], 4)
        self.assertGreaterEqual(st["coherence"], 0.9,
                                "контекст должен войти в резонанс")
        self.assertEqual(st["written"], 4)
        ph = self.u.client.run(
            "?[phase_angle] := *coord_lattice{parent_id: 'роща', "
            "node_id: 'prop_корень', phase_angle}")["rows"]
        self.assertTrue(ph, "phase_angle не записан обратно")
        self.assertGreaterEqual(float(ph[0][0]), 0.0)
        self.assertLess(float(ph[0][0]), 2 * math.pi + 0.01)

    def test_inhibitor_damped_and_excluded(self):
        self._three_siblings(status_noise=True)
        st = pulsate(self.u, steps=120)
        self.assertEqual(st["inhibitors"], 1)
        self.assertGreaterEqual(st["coherence"], 0.9,
                                "шум не должен ломать резонанс контекста")
        rows = dict(self.u.client.run(
            "?[node_id, phase_angle] := *coord_lattice{parent_id: 'роща', "
            "node_id, phase_angle}")["rows"])
        theta = {k: float(v) for k, v in rows.items()
                 if k.startswith("prop_")}
        pos = [v for k, v in theta.items() if k != "prop_свет"]
        phi = float(np.angle(np.exp(1j * np.array(pos)).sum()))
        delta = abs(_wrap_pi(theta["prop_свет"] - phi - math.pi))
        self.assertLess(delta, 0.35, "шумовой узел не в антифазе")

    def test_question_seeds_excited(self):
        self._three_siblings()
        st = pulsate(self.u, question="ветер", steps=10)
        self.assertIn("prop_ветер", st["excited"])

    def test_empty_db_is_graceful(self):
        st = pulsate(self.u)
        self.assertEqual(st["oscillators"], 0)


class TestNanowires(unittest.TestCase):
    def setUp(self):
        self.u = _fresh()
        self.u.ensure_schema()
        self.u.put_lattice_batch([
            _row("ROOT", "роща", "роща", z=2),
            _row("ROOT", "община", "община", z=4),
        ])
        self.u.put_union("bridge::роща::община", "Мост роща ↔ община",
                         [("роща", self.u.get_axis("роща")["axis_id"], 1.0),
                          ("община", self.u.get_axis("община")["axis_id"], 1.0)])

    def tearDown(self):
        try:
            self.u.client.close()
        except Exception:
            pass

    def _wire(self, a, b):
        """Ребро в любом направлении (пара хранится в отсортированном виде)."""
        for s, d in ((a, b), (b, a)):
            got = self.u.client.run(
                "?[w, hits] := *living_edge{src: $s, field: $f, dst: $d, "
                "w, hits}", {"s": s, "f": WIRE_FIELD, "d": d})["rows"]
            if got:
                return got
        return []

    def test_confirmed_union_boosts_conductivity(self):
        st = conductivity_cycle(self.u, lam=0.0)
        self.assertEqual(st["boosted"], 1)
        got = self._wire("роща", "община")
        self.assertTrue(got, "нанопроволока стыковки не создана")
        self.assertAlmostEqual(float(got[0][0]), 0.1, places=6)
        self.assertEqual(int(got[0][1]), 1)
        conductivity_cycle(self.u, lam=0.0)
        got = self._wire("роща", "община")
        self.assertAlmostEqual(float(got[0][0]), 0.2, places=6)
        self.assertEqual(int(got[0][1]), 2)

    def test_boost_capped_at_one(self):
        # пара хранится отсортированной: «община» < «роща»
        self.u.client.run(
            "?[src, field, dst, status, t_scale, p_scale, e_scale, w, "
            "last_used, hits, level_z] <- $d :put living_edge {src, field, "
            "dst, status, t_scale, p_scale, e_scale, w, last_used, hits, "
            "level_z}",
            {"d": [["община", WIRE_FIELD, "роща", 1, "", "", "", 0.95, 0.0,
                    0, 0]]})
        conductivity_cycle(self.u, lam=0.0)
        got = self._wire("роща", "община")
        self.assertAlmostEqual(float(got[0][0]), 1.0, places=6)

    def test_dead_wire_decays_and_dies(self):
        # w·e^(−λΔт) < 0.05 → отмирание (КОНСПЕКТ, сообщение 8)
        st = conductivity_cycle(self.u, lam=0.0)   # создана: w=0.1
        self.assertEqual(st["boosted"], 1)
        st2 = conductivity_cycle(self.u, lam=10.0)  # 0.1·e^-10 ≈ 4.5e-6
        self.assertEqual(st2["removed"], 1)
        self.assertFalse(self._wire("роща", "община"),
                         "мёртвая проволока не удалена")


class TestEdges(unittest.TestCase):
    def test_context_edges_siblings_and_star(self):
        osc = [
            {"key": ("ROOT", "роща"), "node_id": "роща", "parent_id": "ROOT",
             "axis_id": 1, "level_z": 2, "status": 1, "phase": 0.0},
            {"key": ("роща", "a"), "node_id": "a", "parent_id": "роща",
             "axis_id": 2, "level_z": 1, "status": 1, "phase": 0.0},
            {"key": ("роща", "b"), "node_id": "b", "parent_id": "роща",
             "axis_id": 3, "level_z": 1, "status": 1, "phase": 0.0},
        ]
        edges = context_edges(osc, [])
        self.assertIn((0, 1), edges)   # звезда: ROOT ↔ ребёнок
        self.assertIn((0, 2), edges)
        self.assertIn((1, 2), edges)   # кольцо братьев


if __name__ == "__main__":
    unittest.main()
