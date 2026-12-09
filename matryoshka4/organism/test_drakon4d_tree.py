#!/usr/bin/env python3
"""
test_drakon4d_tree.py — Тесты Большого 4D Дерева и межагентного языка Д-РА-КОН.
"""

import unittest
from matryoshka4.organism.drakon4d_communicator import grand_drakon_tree

class TestGrandDrakon4DTree(unittest.TestCase):
    def test_grand_tree_structure(self):
        tree = grand_drakon_tree.get_grand_tree()
        self.assertEqual(tree["id"], "potok_grand_4d_tree")
        self.assertGreaterEqual(len(tree["nodes"]), 15)
        self.assertGreaterEqual(len(tree["edges"]), 15)
        self.assertIn("dimensions", tree)
        self.assertIn("X", tree["dimensions"])
        self.assertIn("t", tree["dimensions"])

    def test_inter_model_communication(self):
        msg = grand_drakon_tree.send_drakon_message(
            source_model="GoKAN-Allies",
            target_model="KUKA-Cell-02",
            node_id=7,
            trit=1,
            intent="SEAM_VERIFIED",
            payload={"seam_ok": True}
        )
        self.assertEqual(msg["status"], "MESSAGE_TRANSMITTED")
        p = msg["drakon_packet"]
        self.assertEqual(p["node_id"], 7)
        self.assertEqual(p["trit"], 1)
        self.assertIn("coords_4d", p)
        self.assertEqual(p["coords_4d"]["X_program"], 20.0)

    def test_telemetry_projection(self):
        proj = grand_drakon_tree.project_telemetry_onto_tree()
        self.assertEqual(proj["status"], "TREE_PROJECTED")
        self.assertGreater(proj["active_shampur_coherence"], 0.8)
        self.assertIn("APPROVED", proj["shampur_status"])

    def test_node_languages_translation(self):
        trans = grand_drakon_tree.translate_node_to_model_languages(node_id=8)
        self.assertEqual(trans["node_id"], 8)
        self.assertIn("representations", trans)
        reps = trans["representations"]
        self.assertIn("gokan_b_spline", reps)
        self.assertIn("tsetlin_machine", reps)
        self.assertIn("hdc_10k_trits", reps)
        self.assertIn("kuramoto_oscillator", reps)

if __name__ == "__main__":
    unittest.main()
