# -*- coding: utf-8 -*-
"""Тесты пилота value ↔ slot/role → вклад в смысл.

Важно проверять не только форму dict, но и то, что неподтверждённый proof
не меняет adapter, а source-only binding не выдаётся за physical slot.
"""
from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from matryoshka4.organism.value_meaning import (
    ROLE_NAMES,
    AdapterExample,
    ProvenanceError,
    SourceProof,
    ValueMeaningPilot,
)


class TestValueMeaningPilot(unittest.TestCase):
    def setUp(self):
        self.dictionary = {
            "дружба": {
                "definition": "Дружба — близкие отношения между людьми.",
                "sources": "test-dict",
            },
            "ненасилие": {
                "definition": "Ненасилие — отказ от насилия и непротивление злу.",
                "sources": "test-dict",
            },
            "дыра": {
                "definition": "Дыра — отверстие или пустота.",
                "sources": "test-dict",
            },
        }
        self.pilot = ValueMeaningPilot(
            available_slots={"slot-hdc", "slot-generic"},
            lattice_nodes={"node_дружба"},
        )
        self.pilot.bootstrap(dictionary=self.dictionary, limit=10)

    def test_bootstrap_has_ten_roles_but_only_source_slot_active(self):
        result = self.pilot.contribute("дружба")
        self.assertEqual(result["status"], "bootstrap")
        self.assertEqual(set(result["roles"]), set(ROLE_NAMES))
        self.assertEqual(len(ROLE_NAMES), 10)
        self.assertEqual(result["aggregation"]["n_active"], 1)
        self.assertEqual(result["aggregation"]["n_abstain"], 9)
        self.assertEqual(len(result["slot_bindings"]), 1)
        self.assertTrue(result["slot_bindings"][0]["slot_id"].startswith(
            "source:dictionary:"))
        self.assertFalse(result["adapter"]["trained"])

    def test_partial_component_is_not_a_value_adapter(self):
        # «дыра» есть, а «чёрная дыра» — нет: component match не bootstrap.
        result = self.pilot.contribute("чёрная дыра")
        self.assertEqual(result["status"], "unknown")
        self.assertEqual(result["slot_bindings"], [])

    def test_unconfirmed_binding_and_fit_are_rejected_without_mutation(self):
        bad = SourceProof("дружба", "book:bad", "Дружба — отношения.",
                          "book", confirmed=False)
        with self.assertRaises(ProvenanceError):
            self.pilot.bind_slot("дружба", "slot-hdc", "hdc", bad,
                                 node_id="node_дружба")
        with self.assertRaises(ProvenanceError):
            self.pilot.fit_adapter(
                "дружба", [AdapterExample(bad, [0.0] * 10)])
        self.assertEqual(self.pilot.adapters["дружба"].revision, 0)
        self.assertFalse(self.pilot.adapters["дружба"].trained)
        self.assertEqual(len(self.pilot.bindings["дружба"]), 1)

    def test_confirmed_slot_and_linear_adapter_contribute_to_aggregation(self):
        proof = SourceProof("дружба", "book:friendship",
                            "Дружба — близкие отношения между людьми.",
                            "book", confirmed=True)
        binding = self.pilot.bind_slot(
            "дружба", "slot-hdc", "hdc", proof, node_id="node_дружба")
        self.assertEqual(binding["node_id"], "node_дружба")
        targets = [0.8, 0, 0, 0, 0, 0, 0, 0, 0, 0.2]
        self.pilot.fit_adapter("дружба", [AdapterExample(proof, targets)])
        self.assertTrue(self.pilot.adapters["дружба"].trained)
        self.assertEqual(self.pilot.adapters["дружба"].revision, 1)
        result = self.pilot.contribute("дружба")
        self.assertEqual(result["status"], "trained")
        self.assertEqual(result["aggregation"]["n_active"], 2)
        self.assertEqual(result["aggregation"]["n_abstain"], 8)
        self.assertNotEqual(result["aggregation"]["verdict"][0], 0)
        self.assertIn("book:friendship", result["provenance"])

    def test_invalid_second_example_does_not_partially_update_adapter(self):
        good = SourceProof("дружба", "book:good",
                           "Дружба — близкие отношения.", "book",
                           confirmed=True)
        self.pilot.fit_adapter("дружба", [AdapterExample(good, [0.4] * 10)])
        before = copy.deepcopy(self.pilot.adapters["дружба"])
        bad = SourceProof("дружба", "book:bad", "Дружба — отношения.",
                          "book", confirmed=False)
        with self.assertRaises(ProvenanceError):
            self.pilot.fit_adapter(
                "дружба", [AdapterExample(good, [0.9] * 10),
                           AdapterExample(bad, [0.1] * 10)])
        after = self.pilot.adapters["дружба"]
        self.assertEqual(after.revision, before.revision)
        self.assertEqual(after.weights, before.weights)
        self.assertEqual(after.source_refs, before.source_refs)

    def test_all_ten_real_role_bindings_can_aggregate(self):
        # В этом тесте реестр содержит все role slot; в production реальный
        # реестр передаётся через available_slots, а не выдумывается.
        pilot = ValueMeaningPilot(
            available_slots={f"slot-{r}" for r in ROLE_NAMES})
        pilot.bootstrap(dictionary=self.dictionary, limit=10)
        proof = SourceProof("дружба", "book:all-roles",
                            "Дружба — близкие отношения между людьми.",
                            "book", confirmed=True)
        for role in ROLE_NAMES:
            pilot.bind_slot("дружба", f"slot-{role}", role, proof)
        result = pilot.contribute("дружба")
        self.assertEqual(result["aggregation"]["n_active"], 10)
        self.assertEqual(result["aggregation"]["n_abstain"], 0)
        self.assertEqual(len(result["aggregation"]["verdict"]), 12)

    def test_value_value_rwn_edges_are_loaded_from_real_format(self):
        with tempfile.TemporaryDirectory(prefix="value-rwn-") as tmp:
            base = Path(tmp)
            (base / "rwn_graph.json").write_text(json.dumps({
                "synsets": {
                    "s1": {"name": "ДРУЖБА", "definition": "отношения", "pos": "N"},
                    "s2": {"name": "ЛЮБОВЬ", "definition": "чувство", "pos": "N"},
                },
                "edges": [["s1", "hypernym", "s2"]],
            }, ensure_ascii=False), encoding="utf-8")
            (base / "rwn_links.json").write_text(json.dumps({
                "дружба": ["s1"], "любовь": ["s2"],
            }, ensure_ascii=False), encoding="utf-8")
            dictionary = dict(self.dictionary)
            dictionary["любовь"] = {
                "definition": "Любовь — глубокое чувство.", "sources": "test"}
            pilot = ValueMeaningPilot()
            report = pilot.bootstrap(dictionary=dictionary, limit=10,
                                     rwn_path=str(base))
            self.assertGreater(report["links"], 0)
            related = pilot.adapters["дружба"].related
            self.assertTrue(any(x["value"] == "любовь" for x in related))

    def test_pilot_limit_is_explicit_and_frequency_is_not_invented(self):
        with self.assertRaises(ValueError):
            self.pilot.bootstrap(dictionary=self.dictionary, limit=1001)
        pilot = ValueMeaningPilot()
        report = pilot.bootstrap(
            dictionary=self.dictionary, limit=2,
            frequencies={"ненасилие": 100, "дружба": 1})
        self.assertEqual(report["values"], 2)
        self.assertEqual(report["frequency_source"], "provided")
        self.assertIn("ненасилие", pilot.adapters)
        self.assertNotIn("дыра", pilot.adapters)


if __name__ == "__main__":
    unittest.main(verbosity=2)
