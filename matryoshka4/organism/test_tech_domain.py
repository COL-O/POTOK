#!/usr/bin/env python3
"""Тесты tech_domain — второе полушарие (ОТВЕТ-5, часть 5).

Два файла CozoDB, побитовая идентичность hv_int8, ленивая активация по
техническим маркерам, этажи Z0..5 техпласта, мост «мозолистого тела»
(encode → природный принцип worldview с честным None) и изоляция
полушарий (tech-строки не попадают в worldview).
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism.hdc_semantic_space import hv_int8  # noqa: E402
from matryoshka4.organism.holo_universe import axis_id_of  # noqa: E402
from matryoshka4.organism.tech_domain import (  # noqa: E402
    BRIDGE_COS_MIN, TECHNICAL_MARKERS, detect_tech_z, ingest_tech,
    is_technical, tech_universe, worldview_principle, worldview_universe)


class TestMarkers(unittest.TestCase):
    def test_is_technical(self):
        self.assertTrue(is_technical("как отводить тепло от двигателя"))
        self.assertTrue(is_technical("прочность детали при вибрации"))
        self.assertFalse(is_technical("роща устояла от ветра"))
        self.assertFalse(is_technical(""))

    def test_tech_z_floors(self):
        self.assertEqual(detect_tech_z(["деталь", "материал"]), 0)
        self.assertEqual(detect_tech_z(["тепло", "энергия"]), 1)
        self.assertEqual(detect_tech_z(["производство"]), 4)
        self.assertEqual(detect_tech_z(["идеал", "кпд"]), 5)
        self.assertEqual(detect_tech_z(["прочность"]), 4)  # дефолт


class TestHemispheres(unittest.TestCase):
    def test_lazy_open_and_singleton(self):
        tmp = tempfile.mkdtemp(prefix="tech_")
        path = str(Path(tmp) / "tech_domain.db")
        self.assertFalse(Path(path).exists())
        u = tech_universe(path)
        self.assertTrue(Path(path).exists())
        self.assertIs(tech_universe(path), u)

    def test_coord_identity_across_files(self):
        """Один hv_int8 → побитово одинаковые координаты в обоих файлах."""
        tmp = tempfile.mkdtemp(prefix="tech_")
        u = tech_universe(str(Path(tmp) / "tech_domain.db"))
        u.put_lattice_batch([{
            "parent_id": "ROOT", "node_id": "node_резонанс",
            "prop_name": "резонанс", "dx": 0.0, "dy": 0.0, "dz": 0.0,
            "scale_factor": 1.0, "box_extent": 0.5, "level_z": 1,
            "status": 1, "source_book": "tech", "phase_angle": 0.0}])
        got = u.client.run("?[axis_id] := *axis_atlas"
                           "{prop_name: 'резонанс', axis_id}")["rows"]
        self.assertEqual(int(got[0][0]), axis_id_of("резонанс"))
        # stateless: одинаковая строка — одинаковый образ в любом файле
        self.assertEqual(hv_int8("резонанс").tobytes(),
                         hv_int8("резонанс").tobytes())

    def test_isolation_between_files(self):
        """tech-строки не попадают в worldview-файл и наоборот."""
        w_path = str(Path(tempfile.mkdtemp(prefix="wv_")) / "w.db")
        t_path = str(Path(tempfile.mkdtemp(prefix="tech_")) / "t.db")
        w = worldview_universe(w_path)
        res = ingest_tech(["Двигатель отводит тепло через радиатор."],
                          db_path=t_path)
        self.assertGreater(res["rows_written"], 0)
        w_rows = w.client.run(
            "?[count(node_id)] := *coord_lattice{node_id}")["rows"][0][0]
        t = tech_universe(t_path)
        t_rows = t.client.run(
            "?[count(node_id)] := *coord_lattice{node_id}")["rows"][0][0]
        self.assertEqual(int(w_rows), 0, "tech-строки просочились в worldview")
        self.assertGreater(int(t_rows), 0)
        # после ingest в worldview пусто — смысловое ядро чистое
        self.assertEqual(
            int(w.client.run("?[count(node_id)] := "
                             "*coord_lattice{node_id}")["rows"][0][0]), 0)

    def test_no_omega_seed_in_tech(self):
        """Другая строгость фильтров: Ω₀-законы в tech-файле не сеются."""
        t = tech_universe(str(Path(tempfile.mkdtemp(prefix="tech_")) / "t.db"))
        rows = t.client.run(
            "?[entry_id] := *core_genome{entry_id, kind: 'law'}")["rows"]
        self.assertEqual(rows, [])


class TestBridge(unittest.TestCase):
    def test_bridge_finds_nature(self):
        w = worldview_universe(str(Path(tempfile.mkdtemp(prefix="wv_"))
                                   / "w.db"))
        pr = worldview_principle("как отводить тепло от двигателя", u=w)
        self.assertEqual(pr["principle"], "тепло")
        self.assertGreaterEqual(pr["cos"], BRIDGE_COS_MIN)
        self.assertEqual(pr["laws_in_worldview"], 10)

    def test_bridge_honest_none_on_noise(self):
        """Нет общих токенов с природой → честный None, не шум."""
        w = worldview_universe(str(Path(tempfile.mkdtemp(prefix="wv_"))
                                   / "w.db"))
        pr = worldview_principle("прочность детали при вибрации", u=w)
        self.assertIsNone(pr["principle"])
        self.assertLess(pr["cos"], BRIDGE_COS_MIN)

    def test_bridge_deterministic(self):
        w = worldview_universe(str(Path(tempfile.mkdtemp(prefix="wv_"))
                                   / "w.db"))
        a = worldview_principle("устойчивость корня при ветре", u=w)
        b = worldview_principle("устойчивость корня при ветре", u=w)
        self.assertEqual(a, b)


class TestBackend(unittest.TestCase):
    def test_tech_default_rocksdb_or_fallback(self):
        """ОТВЕТ-5 ч.6: tech-полушарие на rocksdb (или sqlite-fallback)."""
        path = str(Path(tempfile.mkdtemp(prefix="tech-be_")) / "tech")
        u = tech_universe(path, backend="rocksdb")
        self.assertIn(u.backend, ("rocksdb", "sqlite"))
        res = ingest_tech(["Вибрация разрушает сварной шов."], db_path=path)
        self.assertGreater(res["rows_written"], 0)

    def test_worldview_stays_sqlite(self):
        path = str(Path(tempfile.mkdtemp(prefix="wv-be_")) / "w.db")
        w = worldview_universe(path)
        self.assertEqual(w.backend, "sqlite")


if __name__ == "__main__":
    unittest.main()


class TestModuleSurvey(unittest.TestCase):
    """Опрос модулей: что могут + документация → tech-база (слово основателя)."""

    def test_survey_all_organs(self):
        from matryoshka4.organism.project_memory import ORGANS
        from matryoshka4.organism.tech_domain import survey_modules
        s = survey_modules()
        self.assertEqual(len(s), len(ORGANS))
        self.assertFalse(any(r["missing"] for r in s))
        b2h = next(r for r in s if r["module_id"] == "book_to_holo")
        self.assertIn("grow_book", b2h["api"])
        self.assertTrue(b2h["has_test"])
        holo = next(r for r in s if r["module_id"] == "polyphonic_biocenosis")
        self.assertGreater(holo["lines"], 500)

    def test_ingest_and_learn_roundtrip(self):
        from matryoshka4.organism.tech_domain import (
            ingest_module_docs, learn_modules, survey_modules)
        tmp = str(Path(tempfile.mkdtemp(prefix="docs_")) / "tech")
        ing = ingest_module_docs(db_path=tmp, survey=survey_modules())
        # живые документы модулей пополняются (было84 на19.12,86 на
        # 22.12) — система должна переваривать НЕ МЕНЬШЕ прежнего минимума
        self.assertGreaterEqual(ing["ingested"], 84)
        found = learn_modules("4800000 соратники холобионт", db_path=tmp)
        self.assertTrue(found)
        self.assertEqual(found[0]["module_id"], "polyphonic_biocenosis")
        found2 = learn_modules("живая русская фраза развёртка образа",
                               db_path=tmp)
        self.assertEqual(found2[0]["module_id"], "speech_unroll")
        # идемпотентно: повторное вливание не удваивает строки
        # (сравниваем с ПЕРВЫМ вливанием этого же теста, а не с
        # магическим84 — документы модулей пополняются, №141)
        ingest_module_docs(db_path=tmp, survey=survey_modules())
        u = tech_universe(tmp)
        n = u.client.run("?[count(module_id)] := *organ_docs{module_id}")
        self.assertEqual(int(n["rows"][0][0]), ing["ingested"])

    def test_holobiont_gap_reported(self):
        """Аудит стыковки: Холобионт-семейство — честный отчёт о разрыве."""
        from matryoshka4.organism.tech_domain import survey_modules
        s = {r["module_id"]: r for r in survey_modules()}
        for m in ("polyphonic_biocenosis", "nano_allies", "mycelium"):
            names = s[m].get("refs_out_names", [])
            stack = [k for k in ("coord_lattice", "holo_universe",
                                 "project_memory", "tech_domain",
                                 "book_to_holo", "speech_unroll")
                     if k in names]
            self.assertEqual(stack, [],
                             f"{m} неожиданно стыкуется со стеком: {stack}")
