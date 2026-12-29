# -*- coding: utf-8 -*-
"""Тесты методологического реестра (№154: рекомендации полностью).

Тестируем СИСТЕМУ навигации: тип знания, профили, маршрут, реестр
характеристик, фасеты, tiered-index — три таблицы + данные (note71/72).
"""
import unittest

try:
    from .method_registry import (
        BASE_PROFILES, CHARACTERISTICS_REGISTRY, FACETS,
        KNOWLEDGE_TYPES, ROUTE_TABLE, TIERED_INDEX_RULES,
        TYPE_TO_FACETS, characteristics_for, facets_for,
        knowledge_type, route, tiered_index_for,
    )
except ImportError:  # pragma: no cover
    from method_registry import (
        BASE_PROFILES, CHARACTERISTICS_REGISTRY, FACETS,
        KNOWLEDGE_TYPES, ROUTE_TABLE, TIERED_INDEX_RULES,
        TYPE_TO_FACETS, characteristics_for, facets_for,
        knowledge_type, route, tiered_index_for,
    )


class TestKnowledgeType(unittest.TestCase):
    """Слой1: второй ярлык вопроса — 7 типов знания."""

    def test_definition(self):
        self.assertEqual(knowledge_type("Что такое GoKAN?"), "definition")
        self.assertEqual(knowledge_type("Что означает M10?"), "definition")

    def test_time(self):
        self.assertEqual(knowledge_type("Когда родился Ганди?"), "time")
        self.assertEqual(knowledge_type("Что было раньше: X или Y?"),
                         "time")

    def test_comparison(self):
        self.assertEqual(
            knowledge_type("Чем HNSW отличается от IVF?"), "comparison")
        # «против» в обычном факте — не признак сравнения двух индексов.
        self.assertEqual(
            knowledge_type("Почему Ганди выступал против паровозов и телеграфа?"),
            "fact")

    def test_procedure(self):
        self.assertEqual(knowledge_type("Как устроен голосовой двойник?"),
                         "procedure")
        self.assertEqual(knowledge_type("Как сделать кластеризацию?"),
                         "procedure")

    def test_relation(self):
        self.assertEqual(knowledge_type("Как связаны словарь и корпус?"),
                         "relation")

    def test_fact_default(self):
        self.assertEqual(knowledge_type("Кто написал Войну и мир?"), "fact")
        self.assertEqual(knowledge_type("Сколько матрёшек в проекте?"),
                         "fact")
        self.assertEqual(knowledge_type(""), "fact")

    def test_refusal(self):
        self.assertEqual(knowledge_type("Есть противоречие в данных?"),
                         "refusal")

    def test_eight_types_covered(self):
        # 7 типов (№152) + clock (№160: «Который час?» — показание
        # приборов, а не корпус)
        seen = {knowledge_type(q) for q in (
            "Что такое X?", "Кто автор?", "Как связаны A и B?",
            "Как сделать?", "Когда было?", "Чем отличается?", 
            "Противоречие в источнике?", "Который час?")}
        self.assertTrue(seen <= set(KNOWLEDGE_TYPES))
        self.assertEqual(len(KNOWLEDGE_TYPES), 8)
        self.assertIn("clock", KNOWLEDGE_TYPES)


class TestProfilesAndRoute(unittest.TestCase):
    """Слои2–3: профили баз и таблица маршрутизации (C1/C2)."""

    def test_profiles_nonempty(self):
        self.assertGreaterEqual(len(BASE_PROFILES), 4)
        for profile, methods in BASE_PROFILES.items():
            self.assertTrue(methods, profile)

    def test_route_table_keys_valid(self):
        for (kt, profile), methods in ROUTE_TABLE.items():
            self.assertIn(kt, KNOWLEDGE_TYPES, (kt, profile))
            self.assertIn(profile, BASE_PROFILES, (kt, profile))
            self.assertTrue(methods, (kt, profile))

    def test_route_returns_full_contract(self):
        rt = route("Что такое GoKAN?", profile="dictionaries")
        self.assertEqual(rt["knowledge_type"], "definition")
        self.assertEqual(rt["profile"], "dictionaries")
        self.assertIn("dict_meaning", rt["methods"])
        self.assertTrue(rt["facets"])
        self.assertTrue(rt["characteristics"])

    def test_route_fallback_for_unknown_pair(self):
        rt = route("Непонятный вопрос про звёзды", profile="living")
        self.assertEqual(rt["methods"], ["hnsw", "provenance"])


class TestRegistryAndFacets(unittest.TestCase):
    """Реестр характеристик и фасеты (C6/C7)."""

    def test_facets_twenty(self):
        self.assertEqual(len(FACETS), 20)

    def test_every_facet_mapped_or_known(self):
        for kt in KNOWLEDGE_TYPES:
            for f in facets_for(kt):
                self.assertIn(f, FACETS, (kt, f))

    def test_registry_fields(self):
        self.assertGreaterEqual(len(CHARACTERISTICS_REGISTRY), 20)
        for c in CHARACTERISTICS_REGISTRY:
            for key in ("name", "type", "dim", "index", "facet", "weight"):
                self.assertIn(key, c, c.get("name"))
            self.assertIn(c["facet"], FACETS, c["name"])

    def test_characteristics_filter_by_facets(self):
        hits = characteristics_for("time")
        self.assertTrue(hits)
        for c in hits:
            self.assertIn(c["facet"], TYPE_TO_FACETS["time"])

    def test_characteristics_sorted_by_weight(self):
        hits = characteristics_for("fact", limit=10)
        weights = [c["weight"] for c in hits]
        self.assertEqual(weights, sorted(weights, reverse=True))


class TestTieredIndex(unittest.TestCase):
    """C8: HNSW только векторам — «ложки лазером» не сортируем."""

    def test_vector_dim_ge8_hnsw(self):
        self.assertEqual(
            tiered_index_for({"type": "vector", "dim": 384}), "hnsw")

    def test_scalar_btree(self):
        self.assertEqual(
            tiered_index_for({"type": "scalar", "dim": 1}), "btree/range")

    def test_category_inverted(self):
        self.assertEqual(
            tiered_index_for({"type": "category", "dim": 1}), "inverted")

    def test_time_btree(self):
        self.assertEqual(tiered_index_for({"type": "time"}), "btree")

    def test_graph_native(self):
        self.assertEqual(
            tiered_index_for({"type": "graph"}), "native (CozoDB)")

    def test_rules_documented(self):
        self.assertGreaterEqual(len(TIERED_INDEX_RULES), 5)
        kinds = {r["kind"] for r in TIERED_INDEX_RULES}
        self.assertIn("vector>=8d", kinds)
        self.assertIn("scalar", kinds)


if __name__ == "__main__":
    unittest.main()
