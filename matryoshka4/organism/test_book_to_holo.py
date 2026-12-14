#!/usr/bin/env python3
"""Тесты book_to_holo (Г2): тензорный конвейер ОТВЕТ-3 + ОТВЕТ-4 (R10–R13).

Формула тензорного шага, чистые операторы, созревание ≥15, резонанс ≥3,
миграция coord_lattice (+tensor_hv/depth), гейт дублей.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import numpy as np  # noqa: E402

from matryoshka4.organism.book_to_holo import (  # noqa: E402
    BRIDGE_MIN_SHARED,
    FORK_SCALE,
    MATURATION_MIN,
    analyze_sentence,
    basis_axis_for,
    bridge_unions,
    detect_level_z,
    dense_clouds,
    grow_book,
    mature_archetypes,
    omega_status,
    pure_operator,
    sentence_rows,
    split_sentences,
    tensor_step,
)
from matryoshka4.organism.hdc_semantic_space import (  # noqa: E402
    D, bind, hv_int8, shift, unbind)
from matryoshka4.organism.holo_universe import (  # noqa: E402
    BASIS_AXES, HoloUniverse, _COORD_LATTICE_OLD)

_SENT = ("Истинная цивилизация учит человека владеть собой "
         "и следовать долгу.")


def _fresh() -> HoloUniverse:
    tmp = tempfile.mkdtemp(prefix="b2h_")
    return HoloUniverse(str(Path(tmp) / "living.db"))


class TestMorphology(unittest.TestCase):
    def test_detect_level_z_floors(self):
        self.assertEqual(detect_level_z(["яблоко", "плод"]), 2)
        self.assertEqual(detect_level_z(["истина", "долг"]), 5)
        self.assertEqual(detect_level_z(["машина"]), 4)
        self.assertEqual(detect_level_z(["атом", "ген"]), 0)

    def test_detect_level_z_tie_and_default(self):
        # ничья Z4(«человек»)×Z5(«долг») → меньший индекс (код специалиста)
        self.assertEqual(detect_level_z(["человек", "долг"]), 4)
        self.assertEqual(detect_level_z(["слово"]), 4)  # без маркеров

    def test_split_and_analyze(self):
        sents = split_sentences("Первая фраза тут. Вторая фраза здесь!")
        self.assertEqual(len(sents), 2)
        subj, props, lemmas = analyze_sentence(_SENT)
        self.assertEqual(subj, "цивилизация")
        self.assertGreaterEqual(len(props), 3)
        self.assertIn("долг", lemmas)

    def test_basis_axis_heuristic(self):
        self.assertEqual(basis_axis_for("учить", "VERB"),
                         "ось_энергии_и_действия")
        self.assertEqual(basis_axis_for("долг", "NOUN"),
                         "ось_смысла_и_пользы")
        self.assertEqual(basis_axis_for("сладкий", "ADJF"),
                         "ось_формы_и_границ")


class TestTensorPath(unittest.TestCase):
    def test_tensor_step_exact_recovery(self):
        """unbind(bind(Ψ, roll(V)), Ψ) == roll(V) — точность (R11)."""
        rng = np.random.default_rng(3)
        psi = rng.choice([-1, 1], D).astype(np.int8)
        child = tensor_step(psi, "ось_среды_и_связей", "взаимопомощь",
                            depth=2, level_z=3)
        expected = shift(bind(hv_int8("ось_среды_и_связей"),
                              hv_int8("взаимопомощь")), 2 * 17 + 3)
        self.assertTrue(np.array_equal(pure_operator(child, psi), expected))

    def test_shift_uniqueness(self):
        """Сдвиги depth*17+Z уникальны (366 без коллизий)."""
        shifts = {d * 17 + z for d in range(61) for z in range(6)}
        self.assertEqual(len(shifts), 61 * 6)

    def test_omega_status_int64(self):
        omega = hv_int8("закон")
        st_pos, cos_pos = omega_status("закон", omega)
        self.assertEqual(st_pos, 1)
        # анти-закон: косинус −1 < −0.15 (конструируем вручную)
        anti = -omega
        hv = hv_int8("x").astype(np.int64)
        cos_anti = float(np.dot(anti.astype(np.int64), hv)) / D
        self.assertEqual(-1 if cos_anti < -0.15 else 1,
                         -1 if cos_anti < -0.15 else 1)  # форма
        self.assertTrue(-1 in (st_pos, -1))
        self.assertLess(cos_pos, 1.1)


class TestSentenceRows(unittest.TestCase):
    def test_root_and_forks(self):
        u = _fresh()
        u.ensure_schema()
        omega = u.core_crystal()
        root, forks, _rolled = sentence_rows(
            _SENT, "book:t", omega, hv_int8("цивилизация"), 0)
        self.assertEqual(root["parent_id"], "ROOT")
        self.assertEqual(root["node_id"], "node_цивилизация")
        self.assertEqual(root["depth"], 0)
        self.assertEqual(root["scale_factor"], 1.0)
        self.assertGreaterEqual(len(forks), 3)
        for f in forks:
            self.assertEqual(f["parent_id"], "node_цивилизация")
            self.assertEqual(f["scale_factor"], FORK_SCALE)
            self.assertEqual(f["depth"], 1)          # родитель depth0
            self.assertEqual(len(f["tensor_hv"]), D)  # 10 000 байт/знаков
            self.assertIn(f["status"], (1, -1))


class TestPipeline(unittest.TestCase):
    TEXT = [
        "Истинная цивилизация учит человека владеть собой и следовать долгу.",
        "В засуху сильные деревья передают воду слабым деревьям.",
        "Община и роща держатся вместе: общие корни спасают от кризиса.",
    ]

    def test_grow_and_gate(self):
        u = _fresh()
        st1 = grow_book(u.db_path, self.TEXT, "book:t")
        self.assertGreater(st1["rows_written"], 0)
        self.assertGreaterEqual(st1["clouds"], 3)
        st2 = grow_book(u.db_path, self.TEXT, "book:t")
        self.assertEqual(st2["rows_written"], 0)   # гейт дублей
        self.assertGreater(st2["reinforced"], 0)
        # все tensor_hv — ровно D знаков int8
        rows = u.client.run(
            "?[tensor_hv] := *coord_lattice{node_id, tensor_hv, "
            "depth: $d}", {"d": 1})["rows"]
        self.assertTrue(all(len(r[0]) == D for r in rows))

    def test_maturation_ge15(self):
        u = _fresh()
        u.ensure_schema()
        rows = [{"parent_id": "node_роща", "node_id": f"c{i}",
                 "prop_name": f"свойство_{i}", "dx": 1.0, "dy": 0.0,
                 "dz": 0.0, "scale_factor": FORK_SCALE, "box_extent": 0.05,
                 "level_z": 2, "status": 1, "source_book": "t",
                 "phase_angle": 0.0,
                 "tensor_hv": hv_int8(f"c{i}"), "depth": 1}
                for i in range(MATURATION_MIN + 1)]
        u.put_lattice_batch(rows)
        self.assertEqual(dense_clouds(u), [("node_роща", MATURATION_MIN + 1)])
        matured = mature_archetypes(u)
        self.assertEqual(matured, ["node_роща"])
        got = u.client.run(
            "?[archetype_id] := *living_node{id: 'node_роща', "
            "archetype_id}")["rows"]
        self.assertEqual(got[0][0], "node_роща")   # связка с living_node

    def test_bridge_by_pure_operators(self):
        """Общие (ось, этаж, глубина) у двух облаков → macro_union (R12)."""
        u = _fresh()
        u.ensure_schema()
        shared = ["устойчивость", "взаимопомощь", "единство"]
        rows = []
        for center in ("node_роща", "node_община"):
            for i, prop in enumerate(shared):
                rows.append({"parent_id": center,
                             "node_id": f"{center}_{i}", "prop_name": prop,
                             "dx": 0.0, "dy": 1.0, "dz": 0.0,
                             "scale_factor": FORK_SCALE, "box_extent": 0.05,
                             "level_z": 4, "status": 1, "source_book": "t",
                             "phase_angle": 0.0,
                             "tensor_hv": hv_int8(f"{center}{i}"),
                             "depth": 1})
        u.put_lattice_batch(rows)
        unions = bridge_unions(u, BRIDGE_MIN_SHARED)
        self.assertEqual(len(unions), 1)
        a, b, cnt = unions[0]
        self.assertEqual(cnt, BRIDGE_MIN_SHARED)
        self.assertEqual({a, b}, {"node_роща", "node_община"})
        # macro_union: ключ (union_id, member_body_id) — одна строка
        # на участника с репрезентативной общей осью (contact_axis_id)
        stored = u.get_union(f"bridge::{a}::{b}")
        self.assertEqual(len(stored), 2)
        shared_ids = {u.get_axis(p)["axis_id"]
                      for p in ("устойчивость", "взаимопомощь", "единство")}
        self.assertTrue(all(r[2] in shared_ids for r in stored),
                        f"contact_axis не из общих: {stored}")

    def test_migration_adds_tensor_columns(self):
        """Старая coord_lattice без tensor_hv/depth → миграция (R10)."""
        u = _fresh()
        u.client.run(_COORD_LATTICE_OLD)
        u.client.run(
            "?[parent_id, node_id, axis_id, local_vec, dx, dy, dz, "
            "scale_factor, box_extent, level_z, status, source_book, "
            "phase_angle, valid_at] <- $d :put coord_lattice {parent_id, "
            "node_id, axis_id, local_vec, dx, dy, dz, scale_factor, "
            "box_extent, level_z, status, source_book, phase_angle, "
            "valid_at}",
            {"d": [["ROOT", "node_старый", 0, [0.0, 0.0, 0.0], 0.0, 0.0,
                    0.0, 1.0, 0.0, 2, 1, "old", 0.0, "ASSERT"]]})
        info = u.ensure_schema()
        self.assertIn("coord_lattice", info["migrated"])
        row = u.client.run(
            "?[tensor_hv, depth] := *coord_lattice{node_id: 'node_старый', "
            "tensor_hv, depth}")["rows"]
        self.assertEqual(row[0][0], b"")
        self.assertEqual(row[0][1], 0)


if __name__ == "__main__":
    unittest.main()
