#!/usr/bin/env python3
"""Тесты Штаба Colab «Командир и команда» (organism/colab_hq.py).

Проверяют контракт очереди на Диске D (JSON ≤ 64 КБ), запись истории в Cozo,
приём ответов из outbox, наставление, белый список патчей, пакет дежурных
заданий и автосторож. Внешние службы не требуются: капсула и Cozo — временные.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from matryoshka4.organism import colab_hq as ch  # noqa: E402


class ColabHqTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="colab_hq_test_")
        self._env = {k: os.environ.get(k) for k in ("M4_COLAB_CAPSULE", "M4_COLAB_HQ_DB")}
        os.environ["M4_COLAB_CAPSULE"] = self.tmp.name
        os.environ["M4_COLAB_HQ_DB"] = os.path.join(self.tmp.name, "hq.db")
        cap = Path(self.tmp.name)
        (cap / "persona_and_memory").mkdir(parents=True, exist_ok=True)
        (cap / "bridge" / "inbox_to_colab").mkdir(parents=True, exist_ok=True)
        (cap / "bridge" / "outbox_to_laptop").mkdir(parents=True, exist_ok=True)
        ch._clear_cache()

    def tearDown(self):
        ch._clear_cache()
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def test_send_task_writes_inbox_and_cozo(self):
        r = ch.send_task(kind="knowledge", question="собери знания о проекте",
                         payload={"task": "knowledge_fill"})
        self.assertTrue(r["ok"])
        self.assertEqual(r["status"], "queued")
        p = Path(r["path"])
        self.assertTrue(p.exists())
        data = json.loads(p.read_text(encoding="utf-8"))
        self.assertEqual(data["id"], r["id"])
        self.assertEqual(data["kind"], "knowledge")
        self.assertEqual(data["limits"]["deadline_s"], 120)
        self.assertLessEqual(r["bytes"], ch.MAX_JSON_BYTES)
        tasks = ch.list_tasks()
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["status"], "queued")

    def test_send_empty_question_rejected(self):
        with self.assertRaises(ValueError):
            ch.send_task(question="   ")

    def test_sync_reply_marks_done(self):
        r = ch.send_task(kind="probe", question="проба контура", payload={"task": "probe"})
        out = ch.outbox_dir()
        (out / ("reply_" + r["file"])).write_text(
            json.dumps({"id": r["id"], "verdict": "OK: 42 стыка",
                        "node": "COLAB (Командир)", "metrics": {"duration_s": 7},
                        "artifacts": ["suite.log"]}, ensure_ascii=False),
            encoding="utf-8")
        os.remove(ch.inbox_dir() / r["file"])
        res = ch.sync_replies()
        self.assertGreaterEqual(res["done"], 1)
        self.assertGreaterEqual(res["taken"], 1)
        t = ch.list_tasks()[0]
        self.assertEqual(t["status"], "done")
        self.assertEqual(t["verdict"], "OK: 42 стыка")
        self.assertEqual(t["node"], "COLAB (Командир)")
        self.assertIn("duration_s", t["metrics"])

    def test_teach_writes_manual_and_queues_teach(self):
        res = ch.teach()
        self.assertTrue(res["ok"])
        mp = Path(res["manual"]["file"])
        self.assertTrue(mp.exists())
        text = mp.read_text(encoding="utf-8")
        self.assertIn("НАСТАВЛЕНИЕ КОМАНДИРУ", text)
        self.assertIn("patches_from_colab", text)
        self.assertIn("Наполнение своих баз", text)
        self.assertIn("Автономная поддержка", text)
        self.assertEqual(res["task"]["kind"], "teach")
        self.assertEqual(len(res["manual"]["sha256"]), 64)

    def test_patch_whitelist_dry_run_and_apply(self):
        pdir = ch.patches_dir()
        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / "proposal_bad.json").write_text(
            json.dumps({"id": "bad", "files": [{"path": "../evil.txt", "content": "x"}]}),
            encoding="utf-8")
        r_bad = ch.apply_patch("proposal_bad.json", confirm=True)
        self.assertFalse(r_bad["ok"])
        self.assertTrue(r_bad["problems"])

        (pdir / "proposal_bad2.json").write_text(
            json.dumps({"id": "bad2", "files": [{"path": "data/cozo/living.db", "content": "x"}]}),
            encoding="utf-8")
        self.assertFalse(ch.apply_patch("proposal_bad2.json", confirm=True)["ok"])

        rel = "organism/_tmp_colab_hq_test.txt"
        target = ch.BASE / rel
        self.addCleanup(lambda: target.exists() and target.unlink())
        (pdir / "proposal_ok.json").write_text(
            json.dumps({"id": "ok1", "summary": "tmp", "files": [
                {"path": rel, "content": "new"}]}), encoding="utf-8")
        r0 = ch.apply_patch("proposal_ok.json", confirm=False)
        self.assertTrue(r0["ok"])
        self.assertFalse(target.exists())
        r1 = ch.apply_patch("proposal_ok.json", confirm=True)
        self.assertTrue(r1["ok"])
        self.assertEqual(target.read_text(encoding="utf-8"), "new")
        self.assertIn("ok1", ch._applied_patch_ids())
        self.assertEqual([p["status"] for p in ch.list_patches()
                          if p["id"] == "ok1"], ["applied"])

        (pdir / "proposal_ok2.json").write_text(
            json.dumps({"id": "ok2", "files": [{"path": rel, "content": "new2"}]}),
            encoding="utf-8")
        r2 = ch.apply_patch("proposal_ok2.json", confirm=True)
        self.assertTrue(r2["ok"])
        self.assertEqual(target.read_text(encoding="utf-8"), "new2")

    def test_build_targets_has_project_help(self):
        res = ch.build_targets()
        self.assertTrue(res["ok"])
        kinds = {i["kind"] for i in res["items"]}
        self.assertTrue({"probe", "build", "recover", "knowledge", "patch", "watch"} <= kinds)

    def test_duty_pack_queues_and_dedups(self):
        first = ch.duty_pack(include_teach=False)
        self.assertTrue(first["ok"])
        self.assertGreaterEqual(len(first["created"]), 5)
        second = ch.duty_pack(include_teach=False)
        self.assertEqual(len(second["created"]), 0)
        self.assertTrue(any("уже в очереди" in s for s in second["skipped"]))

    def test_duty_tick_live_port_no_alert(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]
        stop = threading.Event()

        def _accept():
            while not stop.is_set():
                try:
                    srv.settimeout(0.2)
                    c, _ = srv.accept()
                    c.close()
                except Exception:
                    pass

        th = threading.Thread(target=_accept, daemon=True)
        th.start()
        try:
            with mock.patch.object(ch, "_failed_units", return_value=[]):
                res = ch.duty_tick(ports=[port])
            self.assertTrue(res["ok"])
            self.assertNotIn(port, res["down_ports"])
            self.assertEqual(res["alert"], {})
        finally:
            stop.set()
            srv.close()

    def test_duty_tick_failed_unit_alerts_recover(self):
        fake_diag = {"failed_units": ["matryoshka4-test.service"],
                     "dead_ports": [], "mem": {}, "disk": {},
                     "ports": {}, "port_names": {}, "units": {}, "cozo": {}}
        with mock.patch.object(ch, "_failed_units",
                               return_value=["matryoshka4-test.service"]), \
                mock.patch.object(ch, "diagnose_system", return_value=fake_diag):
            res = ch.duty_tick(ports=[1])  # порт 1 заведомо закрыт
            self.assertTrue(res["ok"])
            self.assertIn(1, res["down_ports"])
            self.assertIn("task_id", res["alert"])
            kinds = [p.get("kind") for p in ch._inbox_packages()]
            self.assertIn("recover", kinds)
            # повторный тик не плодит recover, пока задание в очереди
            res2 = ch.duty_tick(ports=[1], alert_every=0.0)
            self.assertIn("skipped", res2["alert"])

    def test_flask_endpoints(self):
        from flask import Flask
        app = Flask(__name__)
        app.register_blueprint(ch.colab_hq_bp)
        cli = app.test_client()
        st = cli.get("/api/colab_hq/status")
        self.assertEqual(st.status_code, 200)
        self.assertTrue(st.get_json()["ok"])
        sent = cli.post("/api/colab_hq/send", json={"kind": "question", "question": "Тестовый вопрос?"})
        self.assertEqual(sent.status_code, 200)
        self.assertTrue(sent.get_json()["ok"])
        tasks = cli.get("/api/colab_hq/tasks").get_json()
        self.assertEqual(len(tasks["tasks"]), 1)
        man = cli.get("/api/colab_hq/manual").get_json()
        self.assertIn("НАСТАВЛЕНИЕ КОМАНДИРУ", man["text"])
        patches = cli.get("/api/colab_hq/patches").get_json()
        self.assertTrue(patches["ok"])
        events = cli.get("/api/colab_hq/events").get_json()
        self.assertTrue(events["ok"])


if __name__ == "__main__":
    unittest.main()
