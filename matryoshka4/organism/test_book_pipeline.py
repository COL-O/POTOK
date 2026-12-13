#!/usr/bin/env python3
"""Тесты «Книжной памяти»: парсер → инжест → сцены → иммунитет → мосты →
автономный агент (концепт загрузки книг в живую память)."""

from __future__ import annotations

import io
import sys
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism import book_parser  # noqa: E402
from matryoshka4.organism.belief_immune import BeliefImmune  # noqa: E402
from matryoshka4.organism.book_worldview import (  # noqa: E402
    BookWorldview, get_book_worldview)
from matryoshka4.organism.curious_agent import CuriousAgent  # noqa: E402
from matryoshka4.organism.nature_bridge import synthesize_answer  # noqa: E402

TALE = """
Глава 1. Ветер и роща

Сильный ветер сломал одинокое дерево в поле, но роща устояла, потому что деревья сплелись корнями и защитили друг друга.
Деревья стояли вместе, их корни были связаны под землёй и помогли друг другу выжить в засуху.
Пчёлы спасли улей от мороза, сплотившись в плотный клуб и передавая тепло друг другу, спасая слабых пчёл.
Роща держалась вместе, корни были сплетены крепко, и деревья выстояли вместе в любую бурю.
"""


class TestParse(unittest.TestCase):
    def test_txt_clean_and_chapters(self):
        raw = ("Глава 1. Начало\n\n"
               "Это достаточно длинный абзац для микросцены, чтобы пройти "
               "фильтр длины и сохраниться как смысловая ситуация [12].\n"
               "стр. 5\n"
               "Оглавление\n"
               "Второй абзац тоже длинный и содержит описание природы и "
               "законов, поэтому он тоже станет чанком сцены.\n")
        parsed = book_parser.parse_bytes(raw.encode("utf-8"), "txt")
        chs = parsed["chapters"]
        self.assertTrue(chs)
        text = " ".join(p for c in chs for p in c["paragraphs"])
        self.assertNotIn("[12]", text)
        self.assertNotIn("стр. 5", text)
        self.assertNotIn("Оглавление", text)

    def test_fb2(self):
        fb2 = """<?xml version="1.0" encoding="utf-8"?>
<FictionBook xmlns="http://www.gribuser.ru/xml/fictionbook/2.0">
  <description><title-info><book-title>Лес</book-title></title-info></description>
  <body>
    <section><title><p>Глава первая</p></title>
      <p>Деревья стояли вместе, их корни были сплетены под землёй, и лес выстоял в бурю.</p>
      <p>Ветер дул сильно, но роща держалась крепко, потому что деревья были связаны.</p>
    </section>
  </body>
</FictionBook>"""
        parsed = book_parser.parse_bytes(fb2.encode("utf-8"), "fb2")
        self.assertEqual(parsed["title"], "Лес")
        self.assertTrue(parsed["chapters"])
        self.assertGreaterEqual(len(book_parser.chunks(parsed)), 2)

    def test_epub(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr(
                "ch1.xhtml",
                "<html><body><p>Деревья стояли вместе, их корни были "
                "сплетены крепко под землёй в лесу.</p>"
                "<p>Роща выстояла вместе, потому что корни были связаны и "
                "деревья держались друг за друга.</p></body></html>")
        parsed = book_parser.parse_bytes(buf.getvalue(), "epub")
        self.assertGreaterEqual(len(book_parser.chunks(parsed)), 2)

    def test_lemmatize(self):
        lemmas = book_parser.lemmatize("Деревья сплелись корнями вместе")
        self.assertIn("дерево", lemmas)
        self.assertIn("корень", lemmas)


class TestIngest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bw = get_book_worldview()
        parsed = book_parser.parse_bytes(TALE.encode("utf-8"), "txt")
        cls.st = cls.bw.ingest(parsed, title="Притча о роще (тест)",
                               layer="nature")
        cls.book_id = cls.st["book_id"]

    def test_ingest_ok(self):
        self.assertEqual(self.st["status"], "ok")
        self.assertGreaterEqual(self.st["atoms"], 3)
        self.assertGreaterEqual(self.st["edges"], 1)
        self.assertGreaterEqual(self.st["scene_nodes"], 3)

    def test_library_contains_book(self):
        ids = [b["id"] for b in self.bw.library()]
        self.assertIn(self.book_id, ids)

    def test_nature_z_and_role(self):
        node = self.bw.g.get_node("n:дерево")
        self.assertIsNotNone(node)
        self.assertEqual(node["image"]["z"], 1)
        self.assertIn(node["image"]["role"],
                      ("ядро", "граница", "ингрессия_мост"))

    def test_vepol_has_field_and_status(self):
        res = self.bw.g.client.run(
            "?[field, status] := *living_edge{src: $id, field, status}",
            {"id": "n:дерево"})
        self.assertTrue(res["rows"])
        for field, status in res["rows"]:
            self.assertTrue(str(field).strip())
            self.assertIn(int(status), (-1, 0, 1))

    def test_taboo_filter(self):
        """destructive-цепочка → табу −1 (Ахимса)."""
        text = ("Глава 1\n\nЗлой обманщик решил обмануть доверчивого "
                "друга и украсть его корни, чтобы разрушить рощу и погубить "
                "деревья.\n"
                "Обманщик снова пытался обмануть и украсть, разрушая всё "
                "вокруг и погубляя жизнь.\n")
        parsed = book_parser.parse_bytes(text.encode("utf-8"), "txt")
        st = self.bw.ingest(parsed, title="Книга обмана (тест)",
                            layer="nature")
        self.assertGreaterEqual(st["taboo"], 1)
        res = self.bw.g.client.run(
            "?[status] := *living_edge{src: $id, status}",
            {"id": "n:обманщик"})
        statuses = [int(r[0]) for r in res["rows"]]
        self.assertIn(-1, statuses)


class TestScene(unittest.TestCase):
    def test_coords_deterministic_and_finite(self):
        bw = get_book_worldview()
        parsed = book_parser.parse_bytes(TALE.encode("utf-8"), "txt")
        bw.ingest(parsed, title="Притча о роще (тест)", layer="nature")
        a = bw.build_scene("book:притча-о-роще-тест", iters=8)
        res = bw.g.client.run(
            "?[x, y, z] := *scene_node{scene_id: $s, node_id, x, y, z}",
            {"s": "book:притча-о-роще-тест"})
        self.assertGreater(a["nodes"], 0)
        for x, y, z in res["rows"]:
            self.assertTrue(abs(float(x)) < 100 and abs(float(y)) < 100)
            self.assertIn(int(z), (1, 2, 3, 4, 5))
        # детерминированность: тот же seed → те же координаты
        b = bw.build_scene("book:притча-о-роще-тест", iters=8)
        res2 = bw.g.client.run(
            "?[x, y] := *scene_node{scene_id: $s, node_id, x, y}",
            {"s": "book:притча-о-роще-тест"})
        self.assertEqual([r[0] for r in res["rows"]],
                         [r[0] for r in res2["rows"]])


class TestImmune(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.imm = BeliefImmune()
        cls.g = cls.imm.g
        bw = get_book_worldview()
        parsed = book_parser.parse_bytes(TALE.encode("utf-8"), "txt")
        st = bw.ingest(parsed, title="Притча о роще (тест)", layer="nature")
        cls.book_id = st["book_id"]

    def test_contradiction_blocks_edges(self):
        nid = "n:противоречие-тест"
        self.g.put_node(nid, image={"z": 3, "vec": [0, 0, 0, 0]},
                        sense={"polarity": 0.5})
        self.g.put_edge(nid, "следовать", "n:дерево", status=1, w=0.5)
        self.g.put_edge(nid, "обходить", "n:роща", status=-1, w=0.5)
        out = self.imm.detect_contradiction(nid)
        self.assertTrue(out["blocked"])
        self.assertTrue(out["collisions"])
        res = self.g.client.run(
            "?[status] := *living_edge{src: $id, status}", {"id": nid})
        self.assertTrue(all(int(r[0]) == 0 for r in res["rows"]))

    def test_truth_weight_positive_for_nature(self):
        out = self.imm.truth_weight("n:дерево")
        self.assertIn("weight", out)
        self.assertGreater(out["weight"], 0)
        self.assertEqual(out["z"], 1)

    def test_quarantine_cascades(self):
        """Провокция аксиомы (книги) → карантин потомков + иммунная память."""
        before = self.g.client.run(
            "?[pattern] := *immune_memory{pattern, note, at}")
        out = self.imm.quarantine("book:притча-о-роще-тест")
        self.assertGreaterEqual(out["nodes"], 1)
        self.assertGreaterEqual(out["edges"], 1)
        node = self.g.get_node("n:дерево")
        self.assertTrue(node["sense"].get("quarantined"))
        after = self.g.client.run(
            "?[pattern, note] := *immune_memory{pattern, note, at}")
        # база живёт между прогонами: либо память приросла, либо запись
        # про этот книжный аксий-карантин уже есть (идемпотентность)
        grew = len(after["rows"]) > len(before["rows"])
        has_note = any(self.book_id in str(r[1]) for r in after["rows"])
        self.assertTrue(grew or has_note)
        # разкарантиним для других тестов
        self.g.client.run(
            "?[id, image, sense, hdc, lex, energy] := "
            "*living_node{id, image, sense, hdc, lex, energy}")
        node = self.g.get_node("n:дерево")
        node["sense"].pop("quarantined", None)
        node["sense"].pop("contradiction", None)
        self.g.put_node("n:дерево", image=node["image"],
                        sense=node["sense"], hdc=node["hdc"])


class TestBridge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # живая книга-притча (перечитка — идемпотентна)
        bw = get_book_worldview()
        parsed = book_parser.parse_bytes(TALE.encode("utf-8"), "txt")
        bw.ingest(parsed, title="Притча о роще (тест)", layer="nature")

    def test_bridge_found_with_source(self):
        q = ("Почему наш маленький стартап разваливается при первом же "
             "кризисе?")
        out = synthesize_answer(q)
        self.assertEqual(out["status"], "law")
        self.assertIsNotNone(out["bridge"])
        self.assertLessEqual(out["bridge"]["z"], 2)
        self.assertTrue(out["bridge"]["book_title"])
        self.assertTrue(out["bridge"]["coords"])
        self.assertIn("изоморфизм", out["answer"])

    def test_no_bridge_honest_zero(self):
        out = synthesize_answer("Абракадабра дзынь-фьююю")
        self.assertEqual(out["status"], "hypothesis")
        self.assertIsNone(out["bridge"])
        self.assertIn("Статус 0", out["answer"])


class TestAgent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ag = CuriousAgent()
        bw = get_book_worldview()
        parsed = book_parser.parse_bytes(TALE.encode("utf-8"), "txt")
        bw.ingest(parsed, title="Притча о роще (тест)", layer="nature")
        bw.g.put_node(
            "n:стартап-тест",
            image={"layer": "society", "z": 4,
                   "vec": [0.0, 0.7, 0.9, 0.0], "role": "граница"},
            sense={"polarity": 0.3, "source": "test"})

    def test_hunger_and_law(self):
        h = self.ag.hunger("n:стартап-тест")
        self.assertEqual(h["F"], 1.0)
        out = self.ag.step("n:стартап-тест")
        self.assertEqual(out["status"], "law")
        self.assertGreaterEqual(out["sim"], 0.90)
        self.assertTrue(out["source"].startswith("book:"))

    def test_query_structure(self):
        q = self.ag.formulate("n:стартап-тест")
        self.assertTrue(q["query_terms"])
        self.assertEqual(len(q["vec"]), 4)


class TestEndpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from flask import Flask
        from matryoshka4.organism.book_parser import book_bp
        app = Flask(__name__)
        app.register_blueprint(book_bp)
        cls.c = app.test_client()

    def test_parse_route(self):
        res = self.c.post("/api/nano/book/parse",
                          json={"text": TALE, "format": "txt"})
        self.assertEqual(res.status_code, 200)
        self.assertGreaterEqual(res.get_json()["chunks"], 3)

    def test_ingest_and_library(self):
        res = self.c.post("/api/nano/book/ingest",
                          json={"text": TALE, "title": "Притча о роще "
                               "(тест)", "layer": "nature"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["status"], "ok")
        res2 = self.c.get("/api/nano/book/library")
        self.assertTrue(any(b["id"] == "book:притча-о-роще-тест"
                            for b in res2.get_json()["books"]))

    def test_bridge_route(self):
        res = self.c.post("/api/nano/bridge/answer",
                          json={"question": "Почему стартап разваливается "
                                            "при кризисе?"})
        self.assertEqual(res.status_code, 200)
        self.assertIn(res.get_json()["status"], ("law", "hypothesis"))

    def test_immune_and_agent_routes(self):
        res = self.c.post("/api/nano/immune/truth",
                          json={"node_id": "n:дерево"})
        self.assertEqual(res.status_code, 200)
        self.assertIn("weight", res.get_json())
        res = self.c.post("/api/nano/agent/step",
                          json={"node_id": "стартап-тест"})
        self.assertEqual(res.status_code, 200)
        self.assertIn(res.get_json()["status"],
                      ("law", "hypothesis", "hunger", "sated"))

    def test_status_routes(self):
        for url in ("/api/nano/book/status", "/api/nano/bridge/status",
                    "/api/nano/agent/status"):
            self.assertEqual(self.c.get(url).status_code, 200)


if __name__ == "__main__":
    unittest.main()
