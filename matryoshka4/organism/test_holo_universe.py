#!/usr/bin/env python3
"""Тесты Г1-блока1: единая координатная база образов (схема по решениям A1–A7)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import pycozo  # noqa: E402

from matryoshka4.organism.holo_universe import (  # noqa: E402
    HoloUniverse,
    axis_id_of,
    fibonacci_direction,
)


def _universe() -> HoloUniverse:
    tmp = tempfile.mkdtemp(prefix="holo_")
    return HoloUniverse(str(Path(tmp) / "living.db"))


def _legacy_db() -> HoloUniverse:
    """База со СТАРОЙ схемой (до Г1) и наполненными живыми таблицами."""
    u = _universe()
    u.client.run(
        ":create living_node {id: String => image: String, sense: String, "
        "hdc: Bytes, lex: String, energy: Float}")
    u.client.run(
        ":create living_edge {src: String, field: String, dst: String => "
        "status: Int, t_scale: String, p_scale: String, e_scale: String, "
        "w: Float, last_used: Float, hits: Int}")
    u.client.run(
        "?[id, image, sense, hdc, lex, energy] <- $d :put living_node "
        "{id => image, sense, hdc, lex, energy}",
        {"d": [["яблоко", "{}", "{}", b"\x01\x02", "{}", 0.5]]})
    u.client.run(
        "?[src, field, dst, status, t_scale, p_scale, e_scale, w, "
        "last_used, hits] <- $d :put living_edge {src, field, dst => "
        "status, t_scale, p_scale, e_scale, w, last_used, hits}",
        {"d": [["пчела", "ОПЫЛЯЕТ", "яблоко", 1, "—", "—", "—",
                0.9, 100.0, 3]]})
    return u


class TestSchema(unittest.TestCase):
    def test_idempotent(self):
        u = _universe()
        first = u.ensure_schema()
        self.assertIn("coord_lattice", first["created"])
        self.assertIn("axis_atlas", first["created"])
        self.assertIn("macro_union", first["created"])
        self.assertIn("coord_lattice:macro_idx", first["created"])
        second = u.ensure_schema()
        self.assertEqual(second["created"], [])
        self.assertEqual(second["migrated"], [])

    def test_migration_preserves_live_data(self):
        u = _legacy_db()
        info = u.ensure_schema()
        self.assertIn("living_node", info["migrated"])
        self.assertIn("living_edge", info["migrated"])
        node = u.client.run(
            "?[image, hdc, archetype_id, polarity] := "
            "*living_node{id: 'яблоко', image, hdc, archetype_id, polarity}")
        self.assertEqual(node["rows"][0][0], "{}")
        self.assertEqual(node["rows"][0][1], b"\x01\x02")
        self.assertEqual(node["rows"][0][2], "")   # default A3
        self.assertEqual(node["rows"][0][3], 0.0)  # default A3
        edge = u.client.run(
            "?[w, level_z] := *living_edge{src: 'пчела', dst: 'яблоко', "
            "w, level_z}")
        self.assertEqual(edge["rows"][0][0], 0.9)
        self.assertEqual(edge["rows"][0][1], -1)  # default A4: не назначен

    def test_second_migration_is_noop(self):
        u = _legacy_db()
        u.ensure_schema()
        info = u.ensure_schema()
        self.assertEqual(info["migrated"], [])


class TestAxisAtlas(unittest.TestCase):
    def test_deterministic_canon_hv_int8(self):
        a1 = axis_id_of("морозостойкость")
        a2 = axis_id_of("морозостойкость")
        self.assertEqual(a1, a2)
        self.assertTrue(0 <= a1 < 10_000)
        # ось другого свойства из того же канона (не должна совпасть в лоб)
        self.assertNotEqual(a1, axis_id_of("сахаристость"))

    def test_register_and_get_roundtrip(self):
        u = _universe()
        u.ensure_schema()
        reg = u.register_axis("сахаристость", 2, complement_prop="кислотность")
        got = u.get_axis("сахаристость")
        self.assertEqual(got["axis_id"], reg["axis_id"])
        self.assertEqual(got["level_z"], 2)
        self.assertEqual(got["complement_prop"], "кислотность")
        # единичность направления
        ux, uy, uz = got["u"]
        self.assertAlmostEqual(ux * ux + uy * uy + uz * uz, 1.0, places=5)

    def test_level_range_enforced(self):
        u = _universe()
        u.ensure_schema()
        with self.assertRaises(ValueError):
            u.register_axis("ось", 6)
        with self.assertRaises(ValueError):
            u.register_axis("ось", -1)
        with self.assertRaises(ValueError):
            u.register_axis("", 0)


class TestLattice(unittest.TestCase):
    def _apple(self, u: HoloUniverse) -> None:
        u.put_lattice_batch([
            {"parent_id": "ROOT", "node_id": "apple", "prop_name": "яблоко",
             "dx": 10.0, "dy": 10.0, "dz": 5.0, "level_z": 2},
            {"parent_id": "apple", "node_id": "dna", "prop_name": "днк",
             "dx": 0.1, "dy": 0.0, "dz": 0.0, "scale_factor": 1e-3,
             "level_z": 0},
            {"parent_id": "dna", "node_id": "frost", "prop_name": "ген",
             "dx": 0.02, "dy": 0.05, "dz": 0.0, "scale_factor": 1e-6,
             "level_z": 0},
        ])

    def test_batch_and_world_positions(self):
        u = _universe()
        u.ensure_schema()
        n = 0
        self._apple(u)
        n = len(u.client.run("?[node_id] := *coord_lattice{node_id}")["rows"])
        self.assertEqual(n, 3)
        world = {r[0]: r for r in u.world_positions()}
        self.assertIn("apple", world)
        self.assertIn("dna", world)
        self.assertIn("frost", world)
        self.assertAlmostEqual(world["apple"][1], 10.0, places=6)
        self.assertAlmostEqual(world["dna"][1], 10.0001, places=6)
        self.assertAlmostEqual(world["frost"][1], 10.00010002, places=6)
        self.assertAlmostEqual(world["frost"][2], 10.00000005, places=6)

    def test_macro_index_filters_micro_nodes(self):
        u = _universe()
        u.ensure_schema()
        u.put_lattice_batch([
            {"parent_id": "ROOT", "node_id": "apple", "prop_name": "яблоко",
             "dx": 10.0, "dy": 10.0, "dz": 5.0, "level_z": 2},
            {"parent_id": "ROOT", "node_id": "bee", "prop_name": "пчела",
             "dx": 10.04, "dy": 9.98, "dz": 5.1, "level_z": 4},
            {"parent_id": "apple", "node_id": "micro", "prop_name": "вкус",
             "dx": 0.001, "dy": 0.0, "dz": 0.0, "scale_factor": 1e-9,
             "level_z": 2},
        ])
        neighbors = u.macro_neighbors("apple", k=5)
        self.assertIn("apple", neighbors)
        self.assertIn("bee", neighbors)   # макро-сосед виден
        self.assertNotIn("micro", neighbors)  # микро-сдвиг отфильтрован

    def test_batch_limit(self):
        u = _universe()
        u.ensure_schema()
        rows = [{"parent_id": "ROOT", "node_id": f"n{i}",
                 "prop_name": "х", "dx": 0.0, "dy": 0.0, "dz": 0.0,
                 "level_z": 0} for i in range(2001)]
        with self.assertRaises(ValueError):
            u.put_lattice_batch(rows)


class TestUnion(unittest.TestCase):
    def test_stitching_roundtrip(self):
        u = _universe()
        u.ensure_schema()
        u.put_union("garden", "Плодоносящий сад", [
            ("apple", 101, 0.95), ("bee", 102, 0.92)])
        rows = u.get_union("garden")
        self.assertEqual(len(rows), 2)
        titles = {r[0]: r[1] for r in rows}
        self.assertEqual(titles["apple"], "Плодоносящий сад")
        self.assertEqual(titles["bee"], "Плодоносящий сад")


if __name__ == "__main__":
    unittest.main()
