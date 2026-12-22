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


class TestQuote(unittest.TestCase):
    """Ответ-цитата: философская книга без природного моста."""

    # Вопрос «…по Ганди?» даёт леммы [ненасилие, ганди] — обе должны быть
    # в книге, иначе IDF-покрытие < порога и на чистом клоне цитата не
    # находится (прогретая база прощала это наличием «Хинд Сварадж»).
    PHILO = ("Ненасилие — закон жизни. Ганди учил: тот, кто следует "
             "ненасилию, идёт путём любви и правды. Ненасилие требует "
             "мужества и полного отказа от насилия над любым живым "
             "существом. Ненасилие — это сила души, а не слабость.")

    def setUp(self):
        bw = get_book_worldview()
        parsed = book_parser.parse_bytes(self.PHILO.encode("utf-8"), "txt")
        bw.ingest(parsed, title="Ненасилие (тест-цитата)", layer="philosophy")

    def test_quote_found_with_source(self):
        out = synthesize_answer("Что такое ненасилие по Ганди?")
        self.assertIsNotNone(out.get("quote"),
                             f"цитата не найдена: {out['status']}")
        q = out["quote"]
        # в общей базе может победить реальный «Хинд Сварадж» (там тоже
        # «ненасилие») — приемлемы оба источника
        self.assertTrue(
            "Ненасилие" in q["book_title"] or "Хинд" in q["book_title"],
            q["book_title"])
        self.assertGreaterEqual(q["score"], 0.30)
        self.assertTrue(q["chapter"])
        self.assertIn("Цитата", out["answer"])
        # 20.12 (№141): «что такое…» → определение словаря — голова
        # (status dict), цитата/мост остаются дополнением
        self.assertIn(out["status"], ("quote", "law", "dict"))

    def test_no_quote_no_bridge_honest_zero(self):
        out = synthesize_answer("Абракадабра дзынь мурчащая ложка")
        self.assertEqual(out["status"], "hypothesis")
        self.assertIsNone(out.get("quote"))


class TestChat(unittest.TestCase):
    """Диалог с памятью сессии."""

    @classmethod
    def setUpClass(cls):
        from flask import Flask
        from matryoshka4.organism import nature_bridge  # noqa: F401
        from matryoshka4.organism.book_parser import book_bp
        bw = get_book_worldview()
        parsed = book_parser.parse_bytes(TALE.encode("utf-8"), "txt")
        bw.ingest(parsed, title="Притча о роще (тест)", layer="nature")
        app = Flask(__name__)
        app.register_blueprint(book_bp)
        cls.c = app.test_client()

    def test_session_memory_grows(self):
        sid = "test-sess-1"
        r1 = self.c.post("/api/nano/chat",
                         json={"session": sid, "message": "Почему роща устояла?"})
        self.assertEqual(r1.status_code, 200)
        d1 = r1.get_json()
        self.assertIn(d1["status"], ("law", "quote", "hypothesis"))
        self.assertEqual(len(d1["session"]), 2)
        r2 = self.c.post("/api/nano/chat",
                         json={"session": sid, "message": "А деревья?"})
        d2 = r2.get_json()
        self.assertEqual(len(d2["session"]), 4)
        # память: первая реплика пользователя на месте
        self.assertTrue(d2["session"][0]["text"].startswith("Почему"))

    def test_chat_validation(self):
        r = self.c.post("/api/nano/chat", json={"session": "x", "message": ""})
        self.assertEqual(r.status_code, 400)


class TestGrowth(unittest.TestCase):
    """Саморост: Error > 0.25 → рост; λ-затухание связей."""

    CAND = ("Пчёлы носили нектар в улей усердно, облака плыли над рощей "
            "медленно. Пчёлы носили нектар в улей каждый день, облака "
            "плыли над рощей тихо.")

    @classmethod
    def setUpClass(cls):
        from matryoshka4.organism.self_growth import get_self_growth
        cls.growth = get_self_growth()
        bw = get_book_worldview()
        parsed = book_parser.parse_bytes(cls.CAND.encode("utf-8"), "txt")
        bw.ingest(parsed, title="Кандидаты самороста (тест)", layer="nature")

    def setUp(self):
        self.growth.reset()

    def tearDown(self):
        self.growth.reset()

    def test_error_triggers_growth_and_decay(self):
        st = None
        for i in range(16):
            st = self.growth.record(0.0, False)
        self.assertEqual(st["trigger"], "error", st)
        self.assertGreater(st["error_rate"], 0.25)
        # рост: кандидат-связи status=0 place=саморост
        st2 = self.growth.status()
        self.assertGreaterEqual(st2["seed_edges"], 1,
                                "связи самороста не выращены")
        # λ-затухание «на 100 дней вперёд»: w=0.3·e^(−0.08·100) < 0.05
        import time as _t
        out = self.growth.decay(now=_t.time() + 100 * 86400)
        self.assertGreaterEqual(out["removed"], 1, out)
        self.assertEqual(self.growth.status()["seed_edges"], 0)

    def test_dq_momentum_trigger(self):
        # качество подросло:10 провалов, затем10 успехов
        for _ in range(10):
            self.growth.record(0.0, False)
        for _ in range(10):
            self.growth.record(0.95, True)
        st = self.growth.status()
        self.assertIsNotNone(st["dq"])
        self.assertGreater(st["dq"], 0.05)


class TestDeleteReplace(unittest.TestCase):
    """Жизненный цикл книги: удаление и замена."""

    def test_delete_and_replace(self):
        bw = get_book_worldview()
        title = "Удаляемая книга (тест)"
        parsed = book_parser.parse_bytes(
            "Долгий текст про рощу и деревья, чтобы получить атомы и "
            "рёбра в живой памяти нано-контура.".encode("utf-8"), "txt")
        out1 = bw.ingest(parsed, title=title, layer="fiction")
        bid = out1["book_id"]
        self.assertIn(bid, [b["id"] for b in bw.library()])
        # замена: повторный инжест той же книги
        out2 = bw.ingest(parsed, title=title, layer="fiction")
        self.assertTrue(out2["replaced"])
        # удаление
        d = bw.delete_book(bid)
        self.assertEqual(d["status"], "deleted")
        self.assertNotIn(bid, [b["id"] for b in bw.library()])
        rows = bw.g.client.run("?[idx] := *book_chunk{book_id: $b, idx}",
                               {"b": bid})
        self.assertEqual(len(rows["rows"]), 0)


class TestSearchBackup(unittest.TestCase):
    """Поиск по чанкам и бэкап/восстановление памяти."""

    def test_search_finds_tale(self):
        from flask import Flask
        from matryoshka4.organism.book_parser import book_bp
        bw = get_book_worldview()
        parsed = book_parser.parse_bytes(TALE.encode("utf-8"), "txt")
        bw.ingest(parsed, title="Притча о роще (тест)", layer="nature")
        app = Flask(__name__)
        app.register_blueprint(book_bp)
        c = app.test_client()
        r = c.post("/api/nano/book/search", json={"q": "вместе корни"})
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertGreater(len(d["results"]), 0)
        self.assertTrue(any("вместе" in r2["hits"] or "корень" in r2["hits"]
                            for r2 in d["results"]))

    def test_backup_restore_roundtrip(self):
        from flask import Flask
        from matryoshka4.organism.book_parser import book_bp
        app = Flask(__name__)
        app.register_blueprint(book_bp)
        c = app.test_client()
        r = c.get("/api/nano/book/backup")
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertEqual(d["format"], "potok-book-backup/1")
        self.assertGreater(len(d["relations"]["book"]["rows"]), 0)
        self.assertGreater(len(d["relations"]["book_chunk"]["rows"]), 0)
        r2 = c.post("/api/nano/book/restore", json=d)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.get_json()["status"], "restored")


class TestUploadAsync(unittest.TestCase):
    """Фоновая загрузка: job → прогресс → результат."""

    def test_upload_job_completes(self):
        import base64
        import time as _t
        from flask import Flask
        from matryoshka4.organism.book_parser import book_bp
        app = Flask(__name__)
        app.register_blueprint(book_bp)
        c = app.test_client()
        txt = ("Загрузочный тест: пчёлы спасли улей от мороза, сплотившись "
               "в плотный клуб. Деревья стояли вместе, их корни были "
               "связаны под землёй и помогли выжить в засуху.")
        r = c.post("/api/nano/book/upload", json={
            "filename": "загрузка-тест.txt",
            "content_b64": base64.b64encode(txt.encode()).decode(),
            "layer": "nature", "title": "Загрузка (тест-async)"})
        self.assertEqual(r.status_code, 202)
        jid = r.get_json()["job"]
        job, deadline = {}, _t.time() + 60
        while _t.time() < deadline:
            job = c.get(f"/api/nano/book/job/{jid}").get_json()
            if job.get("status") in ("done", "error"):
                break
            _t.sleep(0.25)
        self.assertEqual(job.get("status"), "done", job)
        self.assertGreater(job["result"]["chunks"], 0)
        self.assertEqual(job["result"]["filename"], "загрузка-тест.txt")
        # убираем за собой
        get_book_worldview().delete_book(job["result"]["book_id"])

    def test_upload_limits(self):
        import base64
        from flask import Flask
        from matryoshka4.organism.book_parser import book_bp, MAX_FILE_BYTES
        app = Flask(__name__)
        app.register_blueprint(book_bp)
        c = app.test_client()
        big = b"x" * (MAX_FILE_BYTES + 1)
        r = c.post("/api/nano/book/upload", json={
            "filename": "big.txt",
            "content_b64": base64.b64encode(big).decode()})
        self.assertEqual(r.status_code, 413)
        r2 = c.post("/api/nano/book/upload", json={
            "filename": "bad.exe", "content_b64": "eA=="})
        self.assertEqual(r2.status_code, 400)


class TestNewRoutes(unittest.TestCase):
    """Свежие роуты: страница, саморост, валидации."""

    @classmethod
    def setUpClass(cls):
        from flask import Flask
        from matryoshka4.organism import nature_bridge  # noqa: F401
        from matryoshka4.organism import self_growth  # noqa: F401
        from matryoshka4.organism.book_parser import book_bp
        app = Flask(__name__)
        app.register_blueprint(book_bp)
        cls.c = app.test_client()

    def test_book_page(self):
        r = self.c.get("/book")
        self.assertEqual(r.status_code, 200)
        self.assertIn("КНИЖНАЯ ПАМЯТЬ", r.get_data(as_text=True))

    def test_growth_routes(self):
        r = self.c.get("/api/nano/growth/status")
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertIn("constants", d)
        self.assertEqual(d["constants"]["ERROR_MAX"], 0.25)
        r2 = self.c.post("/api/nano/growth/record",
                         json={"sim": 0.9, "ok": True})
        self.assertEqual(r2.status_code, 200)
        r3 = self.c.post("/api/nano/growth/decay", json={})
        self.assertEqual(r3.status_code, 200)

    def test_validations(self):
        self.assertEqual(
            self.c.post("/api/nano/book/delete", json={}).status_code, 400)
        self.assertEqual(
            self.c.post("/api/nano/book/search", json={}).status_code, 400)
        self.assertEqual(
            self.c.get("/api/nano/book/job/nope").status_code, 404)
        self.assertEqual(
            self.c.post("/api/nano/book/restore", json={}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
