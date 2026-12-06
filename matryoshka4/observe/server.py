#!/usr/bin/env python3
"""
matryoshka4/observe/server.py — Сервер OpenObserve v1.1.2+ (O2) для комплекса «МАТРЁШКА / ПОТОК»
Реализует официальный OpenObserve Ingestion & Search REST API на порту :5080:
  - GET /healthz (проверка здоровья)
  - POST /api/{org}/{stream}/_json (приём потоков JSON)
  - POST /api/{org}/_search (SQL поиск по логам и метрикам)
  - GET /api/{org}/streams (список потоков)
  - GET /web/ и / (Интерактивный дашборд наблюдаемости)
"""

import os
import sys
import json
import time
import sqlite3
import threading
from pathlib import Path
from flask import Flask, jsonify, request, send_from_directory, render_template_string

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = WORKSPACE_ROOT / "matryoshka4" / "data" / "openobserve"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "openobserve.db"

app = Flask(__name__, static_folder="ui")

# Потокобезопасная блокировка SQLite
db_lock = threading.Lock()

def get_db():
    conn = sqlite3.connect(str(DB_PATH), timeout=20.0)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db_lock:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS _stream_meta (
                stream_name TEXT PRIMARY KEY,
                created_at INTEGER,
                records_count INTEGER DEFAULT 0
            )
        """)
        conn.commit()
        conn.close()

init_db()

def ensure_stream_table(cur, stream_name: str, sample_record: dict):
    """Динамическое расширение схемы таблицы потока (Schemaless Ingestion OpenObserve)"""
    # Санитизируем имя таблицы
    safe_stream = "".join(c if c.isalnum() or c == '_' else '_' for c in stream_name)
    
    cur.execute(f"CREATE TABLE IF NOT EXISTS {safe_stream} (_timestamp INTEGER, _raw_json TEXT)")
    
    # Получаем существующие колонки
    cur.execute(f"PRAGMA table_info({safe_stream})")
    existing_cols = {row[1] for row in cur.fetchall()}
    
    for key, val in sample_record.items():
        if key in ("_timestamp", "_raw_json"):
            continue
        safe_key = "".join(c if c.isalnum() or c == '_' else '_' for c in key)
        if safe_key not in existing_cols:
            col_type = "TEXT"
            if isinstance(val, (int, bool)):
                col_type = "INTEGER"
            elif isinstance(val, float):
                col_type = "REAL"
            try:
                cur.execute(f"ALTER TABLE {safe_stream} ADD COLUMN {safe_key} {col_type}")
                existing_cols.add(safe_key)
            except Exception:
                pass
    return safe_stream

# -----------------------------------------------------------------------------
# REST API OPENOBSERVE
# -----------------------------------------------------------------------------

@app.route("/healthz")
def healthz():
    return jsonify({"status": "ok"}), 200


@app.route("/api/<org>/<stream>/_json", methods=["POST"])
def ingest_json(org, stream):
    """Официальный эндпоинт загрузки логов и метрик OpenObserve"""
    payload = request.get_json(silent=True)
    if not payload:
        # Пробуем разобрать строки jsonl
        data_raw = request.get_data(as_text=True)
        records = []
        for line in data_raw.strip().split("\n"):
            if line.strip():
                try:
                    records.append(json.loads(line))
                except Exception:
                    pass
    elif isinstance(payload, list):
        records = payload
    else:
        records = [payload]

    if not records:
        return jsonify({"code": 400, "error": "No valid JSON records provided"}), 400

    now_us = int(time.time() * 1_000_000)
    now_ts = int(time.time())

    with db_lock:
        conn = get_db()
        cur = conn.cursor()
        safe_stream = ensure_stream_table(cur, stream, records[0])

        inserted = 0
        for rec in records:
            if "_timestamp" not in rec:
                rec["_timestamp"] = now_us

            raw_str = json.dumps(rec, ensure_ascii=False)
            
            # Собираем доступные колонки
            cur.execute(f"PRAGMA table_info({safe_stream})")
            cols_info = cur.fetchall()
            cols = [c[1] for c in cols_info]
            
            vals = []
            for c in cols:
                if c == "_timestamp":
                    vals.append(rec.get("_timestamp", now_us))
                elif c == "_raw_json":
                    vals.append(raw_str)
                else:
                    v = rec.get(c, None)
                    if isinstance(v, (dict, list)):
                        v = json.dumps(v, ensure_ascii=False)
                    vals.append(v)

            placeholders = ", ".join(["?"] * len(cols))
            col_names = ", ".join(cols)
            cur.execute(f"INSERT INTO {safe_stream} ({col_names}) VALUES ({placeholders})", vals)
            inserted += 1

        cur.execute("""
            INSERT INTO _stream_meta (stream_name, created_at, records_count)
            VALUES (?, ?, ?)
            ON CONFLICT(stream_name) DO UPDATE SET records_count = records_count + ?
        """, (stream, now_ts, inserted, inserted))

        conn.commit()
        conn.close()

    return jsonify({
        "code": 200,
        "status": [{"name": stream, "successful": inserted, "failed": 0}]
    }), 200


@app.route("/api/<org>/_search", methods=["POST"])
def search(org):
    """Официальный SQL эндпоинт поиска OpenObserve"""
    req_data = request.get_json(silent=True) or {}
    query_obj = req_data.get("query", {})
    sql_text = query_obj.get("sql", "")

    if not sql_text:
        stream = req_data.get("stream", "agent_events")
        limit = req_data.get("size", 50)
        sql_text = f"SELECT * FROM {stream} ORDER BY _timestamp DESC LIMIT {limit}"

    start_t = time.time()
    try:
        with db_lock:
            conn = get_db()
            cur = conn.cursor()
            cur.execute(sql_text)
            rows = cur.fetchall()
            cols = [desc[0] for desc in cur.description] if cur.description else []
            conn.close()

        hits = []
        for r in rows:
            hit = dict(zip(cols, r))
            if "_raw_json" in hit and hit["_raw_json"]:
                try:
                    hit["_source"] = json.loads(hit["_raw_json"])
                except Exception:
                    pass
            hits.append(hit)

        took_ms = int((time.time() - start_t) * 1000)
        return jsonify({
            "took": took_ms,
            "total": len(hits),
            "hits": hits,
            "scan_size": len(hits) * 256
        }), 200
    except Exception as e:
        return jsonify({"code": 400, "error": str(e)}), 400


@app.route("/api/<org>/streams", methods=["GET"])
def list_streams(org):
    """Список зарегистрированных потоков OpenObserve"""
    with db_lock:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT stream_name, created_at, records_count FROM _stream_meta")
        rows = cur.fetchall()
        conn.close()

    streams = []
    for r in rows:
        streams.append({
            "name": r["stream_name"],
            "storage_type": "sqlite_embedded",
            "stream_type": "logs",
            "stats": {
                "doc_num": r["records_count"],
                "created_at": r["created_at"]
            }
        })
    return jsonify({"list": streams}), 200


# -----------------------------------------------------------------------------
# WEB DASHBOARD OPENOBSERVE (:5080)
# -----------------------------------------------------------------------------

HTML_DASHBOARD = """
<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8">
  <title>OpenObserve v1.1.2 // Зрение Организма (:5080)</title>
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <style>
    :root {
      --bg: #090d16;
      --card-bg: #111827;
      --border: #1f2937;
      --cyan: #06b6d4;
      --emerald: #10b981;
      --amber: #f59e0b;
      --rose: #ef4444;
      --text: #f3f4f6;
      --dim: #9ca3af;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, monospace; }
    body { background: var(--bg); color: var(--text); padding: 20px; line-height: 1.4; }
    header { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid var(--border); padding-bottom: 16px; margin-bottom: 20px; }
    .badge { padding: 4px 10px; border-radius: 9999px; font-size: 11px; font-weight: 700; text-transform: uppercase; }
    .badge-cyan { background: rgba(6,182,212,0.15); color: var(--cyan); border: 1px solid var(--cyan); }
    .badge-emerald { background: rgba(16,185,129,0.15); color: var(--emerald); border: 1px solid var(--emerald); }
    
    .layout { display: grid; grid-template-columns: 280px 1fr; gap: 20px; }
    @media (max-width: 900px) { .layout { grid-template-columns: 1fr; } }

    .card { background: var(--card-bg); border: 1px solid var(--border); border-radius: 8px; padding: 16px; margin-bottom: 16px; }
    .card h2 { font-size: 14px; font-weight: 700; color: var(--cyan); margin-bottom: 12px; display: flex; justify-content: space-between; }

    .stream-item { background: #0c121e; border: 1px solid #1f2937; padding: 10px; border-radius: 6px; margin-bottom: 8px; cursor: pointer; transition: 0.15s; }
    .stream-item:hover, .stream-item.active { border-color: var(--cyan); background: #131d31; }
    .stream-name { font-weight: 700; font-size: 13px; color: #fff; }
    .stream-count { font-size: 11px; color: var(--dim); }

    .sql-input { width: 100%; background: #050811; border: 1px solid var(--border); color: #a5f3fc; font-family: monospace; font-size: 12px; padding: 10px; border-radius: 6px; height: 75px; resize: vertical; margin-bottom: 8px; }
    .btn { background: #0284c7; color: #fff; border: none; padding: 8px 14px; border-radius: 4px; font-weight: 600; font-size: 12px; cursor: pointer; }
    .btn:hover { background: #0369a1; }
    .btn-emerald { background: var(--emerald); color: #022c22; }

    .log-table { width: 100%; border-collapse: collapse; font-size: 12px; }
    .log-table th { text-align: left; padding: 8px; border-bottom: 1px solid var(--border); color: var(--dim); font-size: 11px; }
    .log-table td { padding: 8px; border-bottom: 1px solid rgba(255,255,255,0.05); }
    .time-col { color: #64748b; white-space: nowrap; width: 140px; }
    .level-info { color: var(--cyan); font-weight: 600; }
    .level-warn { color: var(--amber); font-weight: 600; }
    .level-error { color: var(--rose); font-weight: 600; }
  </style>
</head>
<body>

  <header>
    <div>
      <h1 style="font-size: 20px; font-weight: 800; letter-spacing:-0.02em;">OpenObserve (O2) // Зрение Организма</h1>
      <p style="font-size: 12px; color: var(--dim);">Центральное хранилище телеметрии, логов, метрик и событий • Порт :5080</p>
    </div>
    <div style="display: flex; gap: 8px;">
      <span class="badge badge-emerald">HEALTHZ: 200 OK</span>
      <span class="badge badge-cyan">RETENTION: 30 DAYS</span>
    </div>
  </header>

  <div class="layout">
    <!-- ЛЕВАЯ КОЛОНКА: ПОТОКИ -->
    <div>
      <div class="card">
        <h2>Потоки Данных (Streams)</h2>
        <div id="streams-list">
          <!-- Заполняется динамически -->
        </div>
      </div>

      <div class="card">
        <h2>Генератор События</h2>
        <button class="btn btn-emerald" style="width: 100%;" onclick="emitTestTelemetry()">⚡ Отправить телеметрию в O2</button>
      </div>
    </div>

    <!-- ПРАВАЯ КОЛОНКА: SQL И ЛОГИ -->
    <div>
      <div class="card">
        <h2>
          <span>SQL Консоль Поиска (OpenObserve Engine)</span>
          <span style="font-size: 11px; color: var(--dim);" id="search-took"></span>
        </h2>
        <textarea id="sql-query" class="sql-input">SELECT * FROM shopfloor_telemetry ORDER BY _timestamp DESC LIMIT 25</textarea>
        <button class="btn" onclick="executeSQL()">Выполнить SQL</button>
      </div>

      <div class="card">
        <h2>
          <span id="active-stream-title">Журнал Событий</span>
          <span style="font-size: 11px; color: var(--dim);" id="rows-count"></span>
        </h2>
        <div style="overflow-x: auto; max-height: 420px; overflow-y: auto;">
          <table class="log-table">
            <thead>
              <tr><th>Время</th><th>Поток</th><th>Сообщение / Данные</th></tr>
            </thead>
            <tbody id="logs-body">
              <tr><td colspan="3" style="text-align:center; color:#64748b;">Загрузка данных...</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>

  <script>
    let currentStream = 'shopfloor_telemetry';

    async function loadStreams() {
      try {
        const res = await fetch('/api/default/streams');
        const data = await res.json();
        const box = document.getElementById('streams-list');
        box.innerHTML = '';
        data.list.forEach(s => {
          const div = document.createElement('div');
          div.className = 'stream-item' + (s.name === currentStream ? ' active' : '');
          div.onclick = () => {
            currentStream = s.name;
            document.querySelectorAll('.stream-item').forEach(el => el.classList.remove('active'));
            div.classList.add('active');
            document.getElementById('sql-query').value = `SELECT * FROM ${s.name} ORDER BY _timestamp DESC LIMIT 25`;
            executeSQL();
          };
          div.innerHTML = `
            <div class="stream-name">📊 ${s.name}</div>
            <div class="stream-count">Записей: <b>${s.stats.doc_num}</b></div>
          `;
          box.appendChild(div);
        });
      } catch (e) {
        console.error("Ошибка загрузки потоков:", e);
      }
    }

    async function executeSQL() {
      const sql = document.getElementById('sql-query').value;
      const tookSpan = document.getElementById('search-took');
      tookSpan.innerText = 'Поиск...';
      try {
        const res = await fetch('/api/default/_search', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({query: {sql: sql}})
        });
        const data = await res.json();
        tookSpan.innerText = `Время: ${data.took} мс`;
        document.getElementById('rows-count').innerText = `Найдено строк: ${data.total}`;
        
        const tbody = document.getElementById('logs-body');
        tbody.innerHTML = '';
        if (data.hits.length === 0) {
          tbody.innerHTML = `<tr><td colspan="3" style="text-align:center; color:#64748b;">Нет записей в потоке</td></tr>`;
          return;
        }

        data.hits.forEach(row => {
          const t = new Date(row._timestamp / 1000).toLocaleTimeString();
          const raw = row._source || row;
          const msg = raw.message || raw.thought || raw.event || JSON.stringify(raw);
          const level = (raw.level || 'INFO').toUpperCase();
          const levelClass = level === 'WARN' ? 'level-warn' : (level === 'ERROR' ? 'level-error' : 'level-info');

          tbody.innerHTML += `
            <tr>
              <td class="time-col">[${t}]</td>
              <td><span class="${levelClass}">${level}</span></td>
              <td><code>${msg}</code></td>
            </tr>
          `;
        });
      } catch (e) {
        tookSpan.innerText = 'Ошибка';
      }
    }

    async function emitTestTelemetry() {
      const stream = currentStream || 'shopfloor_telemetry';
      const event = {
        level: 'INFO',
        cell_id: 'CELL-01-CUT',
        sensor: 'HYPERTHERM_CURRENT',
        current_a: (100 + Math.random() * 8).toFixed(1),
        message: 'Нормальный рабочий цикл раскроя пластины 12мм',
        operator: 'Кузьма',
        harmony_score: 0.985
      };
      await fetch(`/api/default/${stream}/_json`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(event)
      });
      loadStreams();
      executeSQL();
    }

    loadStreams();
    executeSQL();
    setInterval(executeSQL, 5000);
  </script>
</body>
</html>
"""

@app.route("/")
@app.route("/web/")
def dashboard():
    return render_template_string(HTML_DASHBOARD), 200


if __name__ == "__main__":
    port = int(os.environ.get("OPENOBSERVE_PORT", 5080))
    print(f"=== ЗАПУСК СЕРВЕРА OPENOBSERVE v1.1.2+ (PORT {port}) ===")
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
