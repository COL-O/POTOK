#!/usr/bin/env python3
"""Сервер «Единого окна» (:8200).

Заменяет голый `python3 -m http.server`:
  • статика хаба (index.html, modules.html, …) — как раньше;
  • GET  /api/modules                — каталог 84 модулей (module_catalog.json);
  • GET  /api/settings               — все настройки модулей разом;
  • GET  /api/modules/<id>/settings  — настройки одного модуля;
  • PUT  /api/modules/<id>/settings  — сохранить {enabled, params};
  • ANY  /proxy/<порт>/<путь>        — прокси на 127.0.0.1:<порт>
                                       (лечит CORS для связей окна);
  • CORS `*` на /api и /proxy (OPTIONS-прелифлайт).

Настройки хранятся в Cozo `module_settings` живой базы (worldview),
простая таблица — НЕ system_modules (диспетчер NCP запрещён без слова).
"""
import json
import re
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HUB = Path(__file__).resolve().parent
ROOT = HUB.parents[2]
LIVING = ROOT / "data" / "cozo" / "living.db"
CATALOG = HUB / "module_catalog.json"
PORT = 8200

_db = None


def db():
    """Ленивый клиент Cozo (living.db) + идемпотентное создание таблицы."""
    global _db
    if _db is None:
        import pycozo
        LIVING.parent.mkdir(parents=True, exist_ok=True)
        _db = pycozo.Client("sqlite", str(LIVING), dataframe=False)
        try:
            # :create (ОДНО двоеточие) — так принимает эта версия Cozo
            _db.create("module_settings", "module_id => enabled", "params_json")
        except Exception:
            pass  # уже существует
    return _db


DEFAULTS = HUB / "module_settings_defaults.json"


def _defaults() -> dict:
    """Дефолты из module_settings_defaults.json (настройки по умолчанию,
    например пороги ромашек) — файл версионируется в git."""
    try:
        return json.loads(DEFAULTS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def settings_get(mid: str) -> dict:
    base = _defaults().get(mid, {"enabled": True, "params": {}})
    # все проецируемые поля обязаны быть в паттерне (правило Cozo)
    rows = db().run(
        "?[enabled, params_json] := *module_settings"
        "{module_id: $m, enabled, params_json}",
        {"m": mid})["rows"]
    if rows:
        try:
            params = json.loads(rows[0][1] or "{}")
        except Exception:
            params = {}
        return {"enabled": bool(rows[0][0]), "params": params}
    return {"enabled": bool(base.get("enabled", True)),
            "params": dict(base.get("params", {}))}


def settings_all() -> dict:
    # база — дефолты (romашки и прочие пороги), сверху — перекрытия из Cozo
    out = {mid: {"enabled": bool(v.get("enabled", True)),
                 "params": dict(v.get("params", {}))}
           for mid, v in _defaults().items() if not mid.startswith("_")}
    rows = db().run(
        "?[module_id, enabled, params_json] := *module_settings{module_id, "
        "enabled, params_json}")["rows"]
    for mid, en, pj in rows:
        try:
            params = json.loads(pj or "{}")
        except Exception:
            params = {}
        out[mid] = {"enabled": bool(en), "params": params}
    return out


def settings_put(mid: str, data: dict) -> dict:
    enabled = bool(data.get("enabled", True))
    params = data.get("params", {}) or {}
    db().put("module_settings",
             {"module_id": mid, "enabled": enabled,
              "params_json": json.dumps(params, ensure_ascii=False)})
    return {"ok": True, "enabled": enabled}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # тихий режим

    # ── ответы ──────────────────────────────────────────
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods",
                         "GET, POST, PUT, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self._cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # ── маршруты ────────────────────────────────────────
    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/modules":
            if not CATALOG.exists():
                self._json({"error": "каталог не сгенерирован: "
                                     "python3 matryoshka4/core/hub/gen_catalog.py"},
                           500)
                return
            self._json(json.loads(CATALOG.read_text(encoding="utf-8")))
            return
        if path == "/api/settings":
            try:
                self._json(settings_all())
            except Exception as e:
                self._json({"error": str(e)}, 500)
            return
        m = re.match(r"^/api/modules/([A-Za-z0-9_\-]+)/settings$", path)
        if m:
            try:
                self._json(settings_get(m.group(1)))
            except Exception as e:
                self._json({"error": str(e)}, 500)
            return
        if path.startswith("/proxy/"):
            self._proxy(path[len("/proxy/"):])
            return
        self._static(path)

    def do_PUT(self):
        path = self.path.split("?", 1)[0]
        if path.startswith("/proxy/"):
            # POST/PUT через прокси (загрузка книги и прочие живые вызовы)
            self._proxy(path[len("/proxy/"):])
            return
        m = re.match(r"^/api/modules/([A-Za-z0-9_\-]+)/settings$", path)
        if m:
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n) if n else b"{}"
            try:
                data = json.loads(raw or b"{}")
                self._json(settings_put(m.group(1), data))
            except Exception as e:
                self._json({"error": str(e)}, 400)
            return
        self._json({"error": "not found"}, 404)

    def do_POST(self):
        # POST = PUT (форма настроек)
        self.do_PUT()

    # ── статика ─────────────────────────────────────────
    def _static(self, path):
        if path == "/":
            path = "/index.html"
        fp = (HUB / path.lstrip("/")).resolve()
        if not str(fp).startswith(str(HUB.resolve())) or not fp.is_file():
            self._json({"error": "not found"}, 404)
            return
        ctype = ("text/html; charset=utf-8" if fp.suffix == ".html" else
                 "application/json; charset=utf-8" if fp.suffix == ".json" else
                 "text/css; charset=utf-8" if fp.suffix == ".css" else
                 "application/javascript; charset=utf-8"
                 if fp.suffix in (".js", ".mjs") else
                 "image/png" if fp.suffix == ".png" else
                 "image/svg+xml" if fp.suffix == ".svg" else
                 "application/octet-stream")
        body = fp.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # ── прокси (COSR-лечение связей окна) ───────────────
    def _proxy(self, rest):
        parts = rest.split("/", 1)
        try:
            port = int(parts[0])
            sub = "/" + (parts[1] if len(parts) > 1 else "")
        except ValueError:
            self._json({"error": "bad proxy target"}, 400)
            return
        url = f"http://127.0.0.1:{port}{sub}"
        body = None
        if self.command in ("POST", "PUT"):
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else None
        req = urllib.request.Request(url, data=body, method=self.command)
        if body is not None:
            req.add_header("Content-Type",
                           self.headers.get("Content-Type",
                                            "application/json"))
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                data, code = r.read(), r.status
                ct = r.headers.get("Content-Type",
                                   "application/octet-stream")
        except urllib.error.HTTPError as e:
            data, code = e.read(), e.code
            ct = e.headers.get("Content-Type", "application/octet-stream")
        except Exception as e:
            self._json({"error": f"proxy: {e}"}, 502)
            return
        self.send_response(code)
        self._cors()
        self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main():
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"окно :{PORT} — статика + /api/modules + /api/settings + "
          f"/proxy/<port>/… (db: {LIVING})")
    srv.serve_forever()


if __name__ == "__main__":
    main()
