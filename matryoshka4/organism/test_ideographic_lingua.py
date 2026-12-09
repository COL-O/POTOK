#!/usr/bin/env python3
"""
test_ideographic_lingua.py — Тесты Идеографического Семантического Языка Значков 4D Д-РА-КОН.
"""

import unittest
from matryoshka4.organism.ideographic_lingua import ideographic_lingua_engine, COLOR_SCHEMES

class TestIdeographicLinguaEngine(unittest.TestCase):
    def test_atoms_catalog(self):
        atoms = ideographic_lingua_engine.get_all_atoms()
        self.assertGreaterEqual(len(atoms), 15)
        categories = {a["category"] for a in atoms}
        self.assertIn("SUBJECT", categories)
        self.assertIn("ACTION", categories)
        self.assertIn("OBJECT", categories)
        self.assertIn("CONTEXT", categories)

    def test_molecules_composition(self):
        mols = ideographic_lingua_engine.get_all_molecules()
        self.assertGreaterEqual(len(mols), 10)
        mol1 = mols[0]
        self.assertIn("formula", mol1)
        self.assertIn("shampur_step", mol1)

    def test_relief_badge_svg_generation(self):
        svg = ideographic_lingua_engine.generate_relief_badge_svg("MOL-04")
        self.assertIn("<svg", svg)
        self.assertIn("gradSub", svg)
        self.assertIn("gradAct", svg)
        self.assertIn("emboss", svg)
        self.assertIn("KUKA", svg)

    def test_custom_composition(self):
        res = ideographic_lingua_engine.compose_molecule(
            subject_id="ATOM-SUB-01",
            action_id="ATOM-ACT-03",
            context_id="ATOM-CTX-01",
            name_ru="Тестовая опрессовка в цехе",
            name_en="Test Bench Pressure in Shop"
        )
        self.assertEqual(res["status"], "COMPOSED")
        m = res["molecule"]
        self.assertIn("Мастер", m["formula"])
        self.assertIn("Опрессовка", m["formula"])

    def test_node_badge_binding(self):
        mol_node_7 = ideographic_lingua_engine.get_molecule_by_node(7)
        self.assertIsNotNone(mol_node_7)
        self.assertEqual(mol_node_7["id"], "MOL-04")

if __name__ == "__main__":
    unittest.main()
