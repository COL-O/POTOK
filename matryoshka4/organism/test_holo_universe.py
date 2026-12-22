#!/usr/bin/env python3
"""Тесты Г1-блока1: единая координатная база образов (схема по решениям A1–A7)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import numpy as np  # noqa: E402
import pycozo  # noqa: E402

from matryoshka4.organism.hdc_semantic_space import hv_int8  # noqa: E402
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
            u.register_axis("", 0)
        # R7: -1 = внеэтажная ось-генератор (базис) — разрешён
        u.register_axis("внеэтажная_ось", -1)
        self.assertEqual(u.get_axis("внеэтажная_ось")["level_z"], -1)

    def test_basis_axes_seeded(self):
        """R7: ensure_schema складывает6 осей базиса отпочкования."""
        from matryoshka4.organism.holo_universe import BASIS_AXES
        u = _universe()
        u.ensure_schema()
        self.assertEqual(len(BASIS_AXES), 6)
        for name in BASIS_AXES:
            ax = u.get_axis(name)
            self.assertIsNotNone(ax, f"ось базиса «{name}» не в атласе")
            self.assertEqual(ax["level_z"], -1)
        u.ensure_schema()  # идемпотентность
        self.assertIsNotNone(u.get_axis(BASIS_AXES[0]))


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
        # №141: >порога больше не ошибка — один :put ≤LATTICE_PUT_MAX
        # (A2), а вызов режется на подбатчи; большая книга (Ганди,
        #258 чанков) должна записаться целиком. Порог занижаем, чтобы
        # тест не гнал тысячy строк через медленный HNSW-индекс.
        import matryoshka4.organism.holo_universe as hu
        u = _universe()
        u.ensure_schema()
        rows = [{"parent_id": "ROOT", "node_id": f"n{i}",
                 "prop_name": "х", "dx": 0.0, "dy": 0.0, "dz": 0.0,
                 "level_z": 0} for i in range(120)]
        old = hu.LATTICE_PUT_MAX
        hu.LATTICE_PUT_MAX = 50
        try:
            written = u.put_lattice_batch(rows)
        finally:
            hu.LATTICE_PUT_MAX = old
        self.assertEqual(written, 120)
        n = u.client.run("?[count(node_id)] := *coord_lattice{node_id}")
        self.assertEqual(int(n["rows"][0][0]), 120)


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


class TestCoreGenome(unittest.TestCase):
    """B1: «Кристалл Ядра» — relation core_genome + ручная закладка."""

    def setUp(self):
        self.u = _universe()
        self.u.ensure_schema()

    def test_schema_created(self):
        self.assertTrue(self.u._relation_exists("core_genome", "entry_id"))

    def test_seed_and_idempotency(self):
        n = self.u.seed_core_genome()
        self.assertGreaterEqual(n, 10)  # первая закладка:10 законов + архетипы
        self.assertEqual(self.u.seed_core_genome(), 0)  # повтор — пусто

    def test_seed_preserves_manual_edit(self):
        self.u.seed_core_genome()
        e = self.u.get_core_entry("law_ahimsa")
        e["text"] = "РУЧНАЯ ПРАВКА"
        self.u.put_core_entries([e])
        self.u.seed_core_genome()  # не должен затереть правку
        self.assertEqual(self.u.get_core_entry("law_ahimsa")["text"],
                         "РУЧНАЯ ПРАВКА")

    def test_get_entry_roundtrip(self):
        self.u.seed_core_genome()
        e = self.u.get_core_entry("arch_apple")
        self.assertEqual(e["kind"], "archetype")
        self.assertEqual(e["author"], "СООБЩЕНИЕ-11")
        self.assertEqual(e["polarity"], 1.0)
        self.assertEqual(e["level_z"], 2)  # этаж из скелета R5
        self.assertIsNone(self.u.get_core_entry("нет_такого"))

    def test_single_calibration_archetype(self):
        """R6 (ОТВЕТ-3): снят ручной скелет24 — остаётся1 калибровочный."""
        self.u.seed_core_genome()
        rows = self.u.client.run(
            "?[entry_id, level_z] := *core_genome{entry_id, kind: "
            "'archetype', level_z}")["rows"]
        self.assertEqual(len(rows), 1, "ручные архетипы должны быть сняты")
        self.assertEqual(rows[0][0], "arch_apple")
        self.assertEqual(rows[0][1], 2)

    def test_migration_adds_level_z(self):
        """Старая core_genome без level_z → миграция с сохранением записей."""
        u = _universe()
        u.client.run(
            ":create core_genome {entry_id: String => kind: String, "
            "title: String, text: String, author: String, polarity: Float, "
            "source: String, created_at: String}")
        u.client.run(
            "?[entry_id, kind, title, text, author, polarity, source, "
            "created_at] <- $d :put core_genome {entry_id, kind, title, "
            "text, author, polarity, source, created_at}",
            {"d": [["law_old", "law", "Старый", "текст", "кто-то", 1.0,
                    "manually_created", "2026-01-01"]]})
        info = u.ensure_schema()
        self.assertIn("core_genome", info["migrated"])
        e = u.get_core_entry("law_old")
        self.assertEqual(e["text"], "текст")
        self.assertEqual(e["level_z"], -1)

    def test_crystal_matches_formula(self):
        """Ω₀ = sign(∑ hv_int8(entry_id)) по законам — СООБЩЕНИЕ-02, п.24."""
        self.u.seed_core_genome()
        om = self.u.core_crystal()
        self.assertEqual(om.shape, (10_000,))
        self.assertEqual(om.dtype, np.int8)
        ids = [r[0] for r in self.u.client.run(
            "?[entry_id] := *core_genome{entry_id, kind: 'law'}")["rows"]]
        acc = np.zeros(10_000, dtype=np.int64)
        for eid in ids:
            acc += hv_int8(eid).astype(np.int64)
        self.assertTrue(np.array_equal(om, np.sign(acc).astype(np.int8)))
        self.assertTrue(np.array_equal(om, self.u.core_crystal()))

    def test_put_validation(self):
        with self.assertRaises(ValueError):
            self.u.put_core_entries([{"entry_id": "x"}])  # нет полей
        with self.assertRaises(ValueError):
            self.u.put_core_entries(
                [{"entry_id": "x", "kind": "zzz", "title": "t",
                  "text": "t", "author": "a", "polarity": 1.0}])
        with self.assertRaises(ValueError):
            self.u.put_core_entries(
                [{"entry_id": "x", "kind": "law", "title": "t",
                  "text": "t", "author": "a", "polarity": 1.0,
                  "level_z": 9}])  # этаж вне0..5


class TestSettingsOtvet5Ch6(unittest.TestCase):
    """ОТВЕТ-5 ч.6: индекс by_axis, ограничитель глубины, бэкенды."""

    def _fresh(self) -> HoloUniverse:
        tmp = tempfile.mkdtemp(prefix="set6_")
        u = HoloUniverse(str(Path(tmp) / "l.db"))
        u.ensure_schema()
        return u

    def test_by_axis_index_created(self):
        u = self._fresh()
        # повторное создание индекса падает → _try False = «уже есть»
        self.assertFalse(u._try(
            "::index create coord_lattice:by_axis "
            "{ axis_id, parent_id, node_id }"))
        # обратный поиск по axis_id (с биндингом полей — по правилу ч.6)
        u.put_lattice_batch([{
            "parent_id": "ROOT", "node_id": "node_резонанс",
            "prop_name": "резонанс", "dx": 0.0, "dy": 0.0, "dz": 0.0,
            "scale_factor": 1.0, "box_extent": 0.5, "level_z": 1,
            "status": 1, "source_book": "t", "phase_angle": 0.0}])
        aid = u.client.run("?[axis_id] := *axis_atlas"
                           "{prop_name: 'резонанс', axis_id}")["rows"][0][0]
        got = u.client.run("?[parent_id, node_id] := *coord_lattice"
                           "{axis_id: $a, parent_id, node_id}", {"a": aid})
        self.assertEqual(got["rows"], [["ROOT", "node_резонанс"]])

    def test_world_positions_depth_guard(self):
        """Правило5 ч.6: глубина ≤10 + склейка parent_id == node_id."""
        u = self._fresh()
        rows = []
        for i in range(13):
            parent = "ROOT" if i == 0 else f"node_{i - 1}"
            rows.append({"parent_id": parent, "node_id": f"node_{i}",
                         "prop_name": f"узел{i}", "dx": 1.0, "dy": 0.0,
                         "dz": 0.0, "scale_factor": 1.0, "box_extent": 0.1,
                         "level_z": min(i, 5), "status": 1,
                         "source_book": "t", "phase_angle": 0.0})
        u.put_lattice_batch(rows)
        pos = {r[0]: r for r in u.world_positions()}
        self.assertEqual(len(pos), 11)              # node_0..node_10
        self.assertIn("node_10", pos)
        self.assertNotIn("node_11", pos)            # отсечён ограничителем
        # координаты цепочки точные (склейка есть, не произведение)
        self.assertEqual(pos["node_5"][1], 6.0)

    def test_backend_fallback(self):
        tmp = tempfile.mkdtemp(prefix="be_")
        u = HoloUniverse(str(Path(tmp) / "r"), backend="rocksdb")
        self.assertIn(u.backend, ("rocksdb", "sqlite"))  # fallback допустим
        u.client.run(":create t {a: String => b: Int}")
        u.client.run("?[a, b] <- [['x', 1]] :put t {a, b}")
        self.assertEqual(u.client.run("?[b] := *t{a: 'x', b}")["rows"],
                         [[1]])


if __name__ == "__main__":
    unittest.main()
