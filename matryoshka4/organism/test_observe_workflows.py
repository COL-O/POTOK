#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Тесты рабочих процессов OpenObserve (наш клон): справочники, VRL-функции,
real-time и scheduled конвейеры, алерты→webhook, рефлекс-приёмник.

Сервер поднимается на ВРЕМЕННОЙ базе (OBSERVE_DB) — живые данные :5080
не затрагиваются.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

# временная база ДО импорта server (иначе откроется живая)
os.environ.setdefault(
    "OBSERVE_DB", str(Path(tempfile.mkdtemp(prefix="o2wf-")) / "o2.db"))

from matryoshka4.observe import server as o2srv  # noqa: E402
from matryoshka4.observe import workflows as wf  # noqa: E402


def _search(client, sql: str) -> list:
    res = client.post("/api/default/_search",
                      json={"query": {"sql": sql}})
    return res.get_json().get("hits", [])


def _ingest(client, stream: str, rec: dict) -> dict:
    res = client.post(f"/api/default/{stream}/_json", json=rec)
    return res.get_json()


class _Capture(BaseHTTPRequestHandler):
    received: list = []

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        _Capture.received.append(body.decode("utf-8"))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args):  # тишина
        pass


class TestVRLDialect(unittest.TestCase):
    def test_assign_coerce_extract(self):
        out = wf.run_vrl('.z = int(.z_raw)\n.t = downcase(.T)\n'
                         '.m = extract(.text, r"Z=(\\d+)")',
                         {"z_raw": "12", "T": "AbC", "text": "этаж Z=4"})
        self.assertEqual(out["z"], 12)
        self.assertEqual(out["t"], "abc")
        self.assertEqual(out["m"], "4")

    def test_del_and_nested(self):
        out = wf.run_vrl('.a.b = .src\ndel(.tmp)', {"src": 1, "tmp": 2})
        self.assertEqual(out["a"]["b"], 1)
        self.assertNotIn("tmp", out)

    def test_enrich_lookup(self):
        wf._ENRICH["_t_map"] = [{"id": "x1", "family": "ядро"}]
        out = wf.run_vrl('.fam = enrich("_t_map", .mid, "family")',
                         {"mid": "x1"})
        self.assertEqual(out["fam"], "ядро")

    def test_eval_rules(self):
        rec = {"severity_lc": "error", "n": 5}
        self.assertTrue(wf.eval_rules(
            rec, [{"field": "severity_lc", "operator": "in",
                   "value": ["error", "critical"]}]))
        self.assertTrue(wf.eval_rules(
            rec, [{"field": "n", "operator": "gt", "value": 3}]))
        self.assertFalse(wf.eval_rules(
            rec, [{"field": "n", "operator": "lt", "value": 3}]))


class TestPipelines(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = o2srv.app.test_client()

    def test_enrichment_crud(self):
        csv_text = ("module_id,family,purpose\n"
                    "polyphonic_biocenosis,нейросети,4.8M-хор\n"
                    "speech_unroll,речь,развёртка образа\n")
        res = self.c.post("/api/default/enrichment_tables",
                          json={"name": "module_map",
                                "csv": csv_text})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["rows"], 2)
        lst = self.c.get("/api/default/enrichment_tables").get_json()
        self.assertIn("module_map", [x["name"] for x in lst["list"]])

    def test_function_crud_and_validation(self):
        bad = self.c.post("/api/default/functions",
                          json={"name": "broken", "body": "нет присваивания"})
        self.assertEqual(bad.status_code, 400)
        ok = self.c.post("/api/default/functions",
                         json={"name": "mark",
                               "body": '.marked = upcase(string(.module))'})
        self.assertEqual(ok.status_code, 200)

    def test_realtime_pipeline_routes_and_enriches(self):
        self.c.post("/api/default/functions",
                    json={"name": "wf_mark",
                          "body": '.family = "по_умолчанию"\n'
                                  '.marked = upcase(string(.module))'})
        self.c.post("/api/default/pipelines", json={
            "name": "wf route errors", "type": "realtime",
            "config": {"source": {"stream": "wf_src"},
                       "nodes": [
                           {"type": "condition",
                            "rules": [{"field": "severity_lc",
                                       "operator": "in",
                                       "value": ["error", "critical"]}]},
                           {"type": "function", "function": "wf_mark"},
                           {"type": "destination", "stream": "wf_dst"}]}})
        # событие ПОДХОДИТ → уходит в wf_dst с обогащением
        _ingest(self.c, "wf_src",
                {"module": "polyphonic", "severity": "error", "n": 1})
        dst = _search(self.c, "SELECT * FROM wf_dst")
        self.assertTrue(dst, "нет записи в потоке-получателе")
        self.assertEqual(dst[0].get("marked"), "POLYPHONIC")
        # событие НЕ подходит → в wf_dst не попадает, но остаётся в wf_src
        _ingest(self.c, "wf_src",
                {"module": "ok", "severity": "info", "n": 2})
        src = _search(self.c, "SELECT * FROM wf_src")
        self.assertEqual(len(src), 2, "исходный поток обязан хранить всё")
        dst2 = _search(self.c, "SELECT * FROM wf_dst")
        self.assertEqual(len(dst2), 1, "условие должно отфильтровать info")

    def test_scheduled_pipeline_force_run(self):
        _ingest(self.c, "wf_hist", {"module": "a", "kind": "k1"})
        _ingest(self.c, "wf_hist", {"module": "a", "kind": "k1"})
        _ingest(self.c, "wf_hist", {"module": "b", "kind": "k2"})
        self.c.post("/api/default/pipelines", json={
            "name": "wf daily facts", "type": "scheduled",
            "config": {
                "query": "SELECT module, COUNT(*) AS cnt FROM wf_hist "
                         "GROUP BY module",
                "schedule": {"frequency": 24, "period": "hours"},
                "nodes": [{"type": "destination",
                           "stream": "wf_daily"}]}})
        res = self.c.post("/api/default/pipelines/wf_daily_facts/run")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.get_json()["result"]["ok"])
        rows = _search(self.c, "SELECT * FROM wf_daily")
        self.assertEqual(len(rows), 2)
        counts = {r["module"]: r["cnt"] for r in rows}
        self.assertEqual(counts.get("a"), 2)

    def test_alert_webhook_reflex(self):
        server = HTTPServer(("127.0.0.1", 0), _Capture)
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
        _Capture.received.clear()
        self.c.post("/api/default/alerts", json={
            "alert_id": "ALERT-WF-TEST", "stream": "wf_alert",
            "title": "тестовый рефлекс",
            "rules": [{"field": "severity_lc", "operator": "eq",
                       "value": "error"}],
            "webhook_url": f"http://127.0.0.1:{port}/hook",
            "cooldown_s": 0, "severity": "CRITICAL"})
        _ingest(self.c, "wf_alert", {"module": "x", "severity": "error"})
        # flush_remotes отрабатывает синхронно в конце ingest
        self.assertTrue(_Capture.received, "webhook не получил POST")
        payload = json.loads(_Capture.received[0])
        self.assertEqual(payload.get("alert_id"), "ALERT-WF-TEST")
        trig = self.c.get("/api/default/alerts").get_json()["triggered"]
        self.assertTrue(any(t["alert_id"] == "ALERT-WF-TEST" for t in trig))
        server.shutdown()


class TestReflexReceiver(unittest.TestCase):
    def test_reflex_endpoint_calls_module(self):
        from matryoshka4.observe import reflex
        c = reflex.app.test_client()
        health = c.get("/healthz")
        self.assertEqual(health.status_code, 200)
        # symbiosis.record_event — единая шина; при недоступности O2
        # вернёт False, но рефлекс обязан ответить 200
        res = c.post("/reflex/symbiosis/record_event",
                     json={"module": "test", "kind": "reflex_selftest",
                           "payload": {"selftest": True}})
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.get_json()["ok"])


if __name__ == "__main__":
    unittest.main()
