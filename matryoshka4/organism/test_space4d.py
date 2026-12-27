#!/usr/bin/env python3
"""Тесты системы координат большого расстояния (space4d)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask

from space4d import (space4d_bp, RANGE, DRAKON_FACTOR, _OBJECTS,
                     NANO_EPS, nano_offset, nano_lattice,
                     is_nano_close)


class TestSpace4d(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.register_blueprint(space4d_bp)
        self.client = app.test_client()

    def test_frame_large_range(self):
        r = self.client.get("/api/space4d/frame")
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertEqual(d["axes"]["X"]["range"], [-RANGE, RANGE])
        self.assertEqual(RANGE, 1_000_000)
        self.assertEqual(d["drakon_factor"], DRAKON_FACTOR)
        self.assertGreaterEqual(d["objects"], 8)

    def test_place_and_dist(self):
        r = self.client.post("/api/space4d/place", json={
            "id": "test_a", "x": 0, "y": 0, "z": 0})
        self.assertEqual(r.status_code, 200)
        r = self.client.post("/api/space4d/place", json={
            "id": "test_b", "x": 300_000, "y": 400_000, "z": 0})
        self.assertEqual(r.status_code, 200)
        r = self.client.get("/api/space4d/dist?a=test_a&b=test_b")
        d = r.get_json()
        #3-4-5: 300k,400k -> 500k шагов
        self.assertAlmostEqual(d["distance_steps"], 500_000.0, delta=1.0)

    def test_move_accumulates(self):
        self.client.post("/api/space4d/place", json={"id": "test_m", "x": 0, "y": 0, "z": 0})
        r = self.client.post("/api/space4d/move", json={"id": "test_m", "dx": 1000, "dy": 0, "dz": 0})
        d = r.get_json()
        self.assertEqual(d["status"], "MOVED")
        self.assertAlmostEqual(d["step"], 1000.0, delta=0.1)
        r = self.client.post("/api/space4d/move", json={"id": "test_m", "dx": -1000, "dy": 0, "dz": 0})
        d2 = r.get_json()
        self.assertAlmostEqual(d2["distance_total"], 2000.0, delta=0.1)

    def test_clamp_to_range(self):
        r = self.client.post("/api/space4d/place", json={
            "id": "test_c", "x": 9e9, "y": -9e9, "z": 0})
        o = r.get_json()["object"]
        self.assertEqual(o["x"], RANGE)
        self.assertEqual(o["y"], -RANGE)

    def test_near_orders_by_distance(self):
        r = self.client.get("/api/space4d/near?x=0&y=0&z=0&k=3")
        d = r.get_json()
        dists = [n["distance"] for n in d["nearest"]]
        self.assertEqual(dists, sorted(dists))
        self.assertTrue(all("id" in n for n in d["nearest"]))

    def test_move_unplaced_404(self):
        r = self.client.post("/api/space4d/move", json={"id": "нет_такого", "dx": 1, "dy": 0, "dz": 0})
        self.assertEqual(r.status_code, 404)

    def test_drakon_mapping(self):
        # координата Д-РА-КОН +100 (Борозда поля) = +1_000_000 шагов
        self.assertEqual(100 * DRAKON_FACTOR, RANGE)


    def test_beacon_gde_plus_chto(self):
        """Тема1: маячок несёт координату (где) + карточку (что) в байтах."""
        self.client.post("/api/space4d/place", json={
            "id": "test_beacon", "x": 100, "y": 200, "z": 300,
            "symbol": "разведчик", "fingerprint": "abcd1234"})
        self.client.post("/api/space4d/place", json={
            "id": "test_neighbor", "x": 150, "y": 200, "z": 300})
        r = self.client.get("/api/space4d/beacon?id=test_beacon")
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertTrue(d["ok"])
        self.assertEqual(d["x"], 100)
        self.assertEqual(d["symbol"], "разведчик")
        self.assertEqual(d["fingerprint"], "abcd1234")
        # карточка должна весить байты, а не видео
        self.assertGreater(d["card_bytes"], 0)
        self.assertLess(d["card_bytes"], 100)
        self.assertEqual(d["near_count"], 1)
        r404 = self.client.get("/api/space4d/beacon?id=нет_такого")
        self.assertEqual(r404.status_code, 404)




class TestNanoLattice(unittest.TestCase):
    """№154: все координатные сетки — смещение 1 нано от основной сетки."""

    def test_offset_moves_one_axis_only(self):
        base = {"x": 1.0, "y": 2.0, "z": 3.0, "t": 0.0}
        c = nano_offset(base, "x")
        self.assertAlmostEqual(c["x"] - base["x"], NANO_EPS)
        self.assertEqual(c["y"], base["y"])
        self.assertEqual(c["z"], base["z"])

    def test_base_unchanged(self):
        base = {"x": 1.0, "y": 2.0, "z": 3.0, "t": 0.0}
        nano_offset(base, "y")
        self.assertEqual(base["y"], 2.0)

    def test_lattice_all_axes(self):
        base = {"x": 0.0, "y": 0.0, "z": 0.0, "t": 0.0}
        lat = nano_lattice(base)
        self.assertEqual(set(lat), {"x", "y", "z", "t"})
        for axis, coord in lat.items():
            self.assertAlmostEqual(coord[axis] - base[axis], NANO_EPS)

    def test_grids_do_not_collide(self):
        base = {"x": 0.0, "y": 0.0, "z": 0.0, "t": 0.0}
        lat = nano_lattice(base)
        coords = list(lat.values())
        for i in range(len(coords)):
            for j in range(i + 1, len(coords)):
                # коллизия = ПОЛНАЯ идентичность; «нано-близость» (≤eps)
                # разных сеток — это и есть соседство без слияния
                self.assertNotEqual(coords[i], coords[j],
                                    f"сетки {i} и {j} слились")
                self.assertTrue(is_nano_close(coords[i], coords[j]))

    def test_nano_close_true_for_same_point(self):
        a = {"x": 1.0, "y": 1.0}
        b = nano_offset(a, "x")
        self.assertTrue(is_nano_close(a, b))
        self.assertFalse(is_nano_close(a, {"x": 5.0, "y": 1.0}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
