#!/usr/bin/env python3
"""
matryoshka4/organism/clickhouse_multidimensional.py — Многомерная Аналитическая Система ClickHouse (OLAP Гиперкуб)
Встраиваемый С++ движок chdb (ClickHouse v26.11) для тензорных гиперкубов, векторных проекций и сенсорных рядов.

Архитектура многомерного гиперкуба Организма:
1. Оси измерений (Dimensions):
   - Время t: DateTime64(3)
   - План Бытия: plan_id (UInt8, M1..M10)
   - Гильдия Биоценоза: guild_id (UInt8, G1..G5)
   - Соматический Орган: organ_id (LowCardinality(String))
   - Троичное Состояние: trit_state (Int8, {-1, 0, +1})
   - Пространственные координаты: spatial_coords Tuple(Float32, Float32, Float32)
2. Метрики (Metrics):
   - Биоэлектрический потенциал V_mem (Float32, эталон -55 мВ)
   - Интеграция Информации Phi_max (Float32, IIT 4.0)
   - Избыточность (R) и Синергия (S)
   - Вариационная Свободная Энергия VFE (Float32)
   - Гидравлическое давление (бар), вибрация (Гц), температура (°C)
   - Интеллект Роя (Swarm IQ)
3. Многомерные Векторы и Проекции (Hypervectors & Embeddings):
   - T-HDC Троичный Гипервектор: Array(Int8)
   - Семантический Вектор Смысла: Array(Float32) с вычислением cosineDistance на SIMD
"""

import os
import sys
import json
import time
import math
import random
import threading
import urllib.request
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, quote_plus
from pathlib import Path
from typing import Dict, List, Any, Optional

try:
    import chdb
    import chdb.session
    HAS_CHDB = True
except Exception:
    HAS_CHDB = False

try:
    import duckdb
    HAS_DUCKDB = True
except Exception:
    HAS_DUCKDB = False

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
CH_DATA_DIR = WORKSPACE_ROOT / "matryoshka4" / "data" / "clickhouse"
CH_DATA_DIR.mkdir(parents=True, exist_ok=True)


class MultiDimensionalClickHouseEngine:
    """
    Многомерное аналитическое ядро на базе ClickHouse (chdb v26.11 C++ embedded)
    с автоматическим прозрачным переключением на DuckDB для ноутбуков 10+ лет (без SSE4.2/AVX).
    Поддерживает гибридный режим: прямой in-process движок или прозрачный HTTP fallback (:8123)
    при межпроцессных блокировках.
    """
    def __init__(self, data_path: str = str(CH_DATA_DIR), http_port: int = 8123):
        self.data_path = data_path
        self.http_port = http_port
        self._lock = threading.Lock()
        self.mode = "inprocess"
        self.backend = "chdb"
        self.session = None
        self.duck_conn = None

        force_duck = os.environ.get("M4_FORCE_DUCKDB", "0") == "1"

        if not force_duck and HAS_CHDB:
            try:
                self.session = chdb.session.Session(path=self.data_path)
                self.mode = "inprocess"
                self.backend = "chdb"
                self.init_database_and_hypercube()
            except Exception as e:
                # Если порт 8123 уже слушает HTTP сервер ClickHouse, работаем через HTTP
                if self._is_http_server_live():
                    self.mode = "http"
                    self.backend = "http"
                elif HAS_DUCKDB:
                    print(f"[ClickHouse OLAP] chdb недоступен или заблокирован ({e}). Переключение на DuckDB (режим ноутбуков 10+ лет)...")
                    self._init_duckdb()
                else:
                    self.mode = "http"
                    self.backend = "http"
        elif HAS_DUCKDB:
            print("[ClickHouse OLAP] Включен режим максимальной совместимости для ноутбуков 10+ лет (DuckDB embedded)...")
            self._init_duckdb()
        else:
            self.mode = "http"
            self.backend = "http"

    def _is_http_server_live(self) -> bool:
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{self.http_port}/ping", method="GET")
            with urllib.request.urlopen(req, timeout=0.5) as resp:
                return resp.status == 200
        except Exception:
            return False

    def _init_duckdb(self):
        """Инициализация сверхлегкого DuckDB движка (0 МБ ОЗУ в покое) для старых процессоров"""
        self.mode = "duckdb"
        self.backend = "duckdb"
        duck_file = str(Path(self.data_path) / "duck_organism.db")
        try:
            self.duck_conn = duckdb.connect(duck_file)
        except Exception as e:
            # Файл уже занят живым процессом Организма (DuckDB держит эксклюзивную
            # блокировку). Открываем изолированное зеркало в памяти, чтобы тесты и
            # второй процесс не падали на блокировке и не портили боевые данные.
            print(f"[ClickHouse OLAP] Файл гиперкуба занят ({e}); открываю изолированное зеркало в памяти.")
            self.duck_conn = duckdb.connect(":memory:")
        with self._lock:
            self.duck_conn.execute("""
            CREATE TABLE IF NOT EXISTS organism_hypercube (
                timestamp TIMESTAMP,
                plan_id UTINYINT,
                guild_id UTINYINT,
                organ_id VARCHAR,
                trit_state TINYINT,
                spatial_coords FLOAT[3],
                v_mem FLOAT,
                phi_max FLOAT,
                synergy FLOAT,
                redundancy FLOAT,
                free_energy_vfe FLOAT,
                hydraulic_pressure FLOAT,
                cnc_vibration FLOAT,
                temperature_c FLOAT,
                swarm_iq FLOAT,
                hypervector INTEGER[],
                semantic_embedding DOUBLE[]
            )
            """)
            self.duck_conn.execute("""
            CREATE TABLE IF NOT EXISTS causal_anomalies (
                timestamp TIMESTAMP,
                anomaly_type VARCHAR,
                severity VARCHAR,
                plane_source UTINYINT,
                description VARCHAR,
                v_mem_delta FLOAT,
                phi_before FLOAT,
                phi_after FLOAT
            )
            """)

    def init_database_and_hypercube(self):
        """Инициализация базы данных, многомерной таблицы гиперкуба и агрегатов."""
        if self.mode != "inprocess" or not self.session:
            return

        with self._lock:
            self.session.query("CREATE DATABASE IF NOT EXISTS potok")
            
            # 1. Основной многомерный гиперкуб телеметрии и осознанности
            self.session.query("""
            CREATE TABLE IF NOT EXISTS potok.organism_hypercube (
                timestamp DateTime64(3),
                plan_id UInt8,
                guild_id UInt8,
                organ_id LowCardinality(String),
                trit_state Int8,
                spatial_coords Tuple(Float32, Float32, Float32),
                v_mem Float32,
                phi_max Float32,
                synergy Float32,
                redundancy Float32,
                free_energy_vfe Float32,
                hydraulic_pressure Float32,
                cnc_vibration Float32,
                temperature_c Float32,
                swarm_iq Float32,
                hypervector Array(Int8),
                semantic_embedding Array(Float32)
            ) ENGINE = MergeTree()
            ORDER BY (plan_id, guild_id, timestamp)
            SETTINGS index_granularity = 8192
            """)

            # 2. Таблица логов каузальных аномалий и фазовых скачков
            self.session.query("""
            CREATE TABLE IF NOT EXISTS potok.causal_anomalies (
                timestamp DateTime64(3),
                anomaly_type LowCardinality(String),
                severity LowCardinality(String),
                plane_source UInt8,
                description String,
                v_mem_delta Float32,
                phi_before Float32,
                phi_after Float32
            ) ENGINE = MergeTree()
            ORDER BY (anomaly_type, timestamp)
            """)

            # 3. База знаний открытого машиностроения, спецификаций и кооперативов
            self.session.query("""
            CREATE TABLE IF NOT EXISTS potok.knowledge_base (
                doc_id String,
                category LowCardinality(String),
                title String,
                author String,
                source String,
                content String,
                summary String,
                tags Array(String),
                created_at DateTime64(3),
                embedding Array(Float32)
            ) ENGINE = MergeTree()
            ORDER BY (category, doc_id)
            SETTINGS index_granularity = 8192
            """)

    def execute_sql(self, sql_query: str, format_str: str = "JSON") -> str:
        """Прямое выполнение SQL запроса (chdb in-process, DuckDB fallback или HTTP)."""
        if self.mode == "inprocess" and self.session is not None:
            with self._lock:
                try:
                    res = self.session.query(sql_query, format_str)
                    return str(res)
                except Exception as e:
                    return json.dumps({"error": str(e), "query": sql_query})
        elif self.mode == "duckdb" and self.duck_conn is not None:
            with self._lock:
                try:
                    # Адаптация диалекта: замена now64(3) на CURRENT_TIMESTAMP, убираем префикс potok.
                    clean_sql = sql_query.replace("potok.", "").replace("now64(3)", "CURRENT_TIMESTAMP")
                    # ClickHouse count() без аргумента -> DuckDB count(*) с тем же именем колонки.
                    clean_sql = clean_sql.replace("count()", 'count(*) AS "count()"')
                    # ClickHouse cosineDistance(a, b) -> DuckDB list_cosine_similarity(a, b).
                    import re as _re
                    clean_sql = _re.sub(
                        r"cosineDistance\(\s*semantic_embedding\s*,\s*(\[[^\]]*\])\s*\)",
                        r"(1.0 - list_cosine_similarity(semantic_embedding, \1))",
                        clean_sql,
                    )
                    rel = self.duck_conn.execute(clean_sql)
                    if rel.description:
                        cols = [c[0] for c in rel.description]
                        rows = [dict(zip(cols, row)) for row in rel.fetchall()]
                        return json.dumps({"data": rows, "rows": len(rows), "engine": "duckdb-embedded-10yr-compatible"}, default=str)
                    else:
                        return json.dumps({"status": "OK", "engine": "duckdb-embedded-10yr-compatible"})
                except Exception as e:
                    return json.dumps({"error": str(e), "query": sql_query, "engine": "duckdb"})
        else:
            # HTTP Fallback к порту :8123
            try:
                url = f"http://127.0.0.1:{self.http_port}/?query={quote_plus(sql_query)}&default_format={format_str}"
                req = urllib.request.Request(url, method="GET")
                with urllib.request.urlopen(req, timeout=5) as response:
                    return response.read().decode("utf-8")
            except Exception as e:
                # В случае неудачи попытка POST с телом запроса
                try:
                    url = f"http://127.0.0.1:{self.http_port}/?default_format={format_str}"
                    data = sql_query.encode("utf-8")
                    req = urllib.request.Request(url, data=data, method="POST")
                    with urllib.request.urlopen(req, timeout=5) as response:
                        return response.read().decode("utf-8")
                except Exception as e2:
                    return json.dumps({"error": f"HTTP query failed: {e2}", "query": sql_query})

    def ingest_telemetry_point(
        self,
        plan_id: int,
        guild_id: int,
        organ_id: str,
        trit_state: int,
        coords: tuple,
        v_mem: float,
        phi_max: float,
        synergy: float,
        redundancy: float,
        vfe: float,
        hydraulic_pressure: float,
        cnc_vibration: float,
        temperature: float,
        swarm_iq: float,
        hypervector: List[int],
        semantic_embedding: List[float]
    ):
        """Вставка точки данных в многомерный гиперкуб ClickHouse."""
        coords_str = f"({coords[0]:.2f}, {coords[1]:.2f}, {coords[2]:.2f})"
        if self.mode == "duckdb":
            # DuckDB хранит FLOAT[3] как список, а не Tuple.
            coords_str = f"[{coords[0]:.2f}, {coords[1]:.2f}, {coords[2]:.2f}]"
        hvec_str = "[" + ",".join(str(x) for x in hypervector) + "]"
        sem_str = "[" + ",".join(f"{x:.4f}" for x in semantic_embedding) + "]"

        sql = f"""
        INSERT INTO potok.organism_hypercube VALUES (
            now64(3), {plan_id}, {guild_id}, '{organ_id}', {trit_state},
            {coords_str}, {v_mem:.2f}, {phi_max:.3f}, {synergy:.3f}, {redundancy:.3f},
            {vfe:.3f}, {hydraulic_pressure:.2f}, {cnc_vibration:.2f}, {temperature:.2f},
            {swarm_iq:.2f}, {hvec_str}, {sem_str}
        )
        """
        self.execute_sql(sql)

    def generate_synthetic_historical_telemetry(self, count: int = 200):
        """Генерация базового массива многомерной истории организма."""
        for _ in range(count):
            p = random.randint(1, 10)
            g = random.randint(1, 5)
            organs = ["HEART_PUMP", "LOGIC_BRAIN", "BREATH_CANAL", "MYO_ACTUATOR", "SENSE_EYE", "NOOSPHERE_LINK"]
            organ = organs[g % len(organs)]
            trit = random.choice([-1, 0, 1])
            coords = (random.uniform(-10.0, 10.0), random.uniform(-10.0, 10.0), random.uniform(0.0, 20.0))
            
            # Биоэлектрика вокруг эталона -55 мВ
            v_mem = -55.0 + random.gauss(0.0, 1.8)
            phi = 4.5 + random.uniform(0.1, 1.8)
            syn = 2.1 + random.uniform(0.0, 0.9)
            red = 1.0 + random.uniform(0.0, 0.4)
            vfe = 0.45 + random.gauss(0.0, 0.05)
            hydr = 180.0 + random.gauss(0.0, 2.5)
            vib = 32.0 + random.gauss(0.0, 4.0)
            temp = 42.0 + random.gauss(0.0, 1.5)
            swarm_iq = 145.0 + random.uniform(0.0, 20.0)

            # Троичный гипервектор (16 тритов)
            hvec = [random.choice([-1, 0, 1]) for _ in range(16)]
            # 8-мерный семантический вектор
            sem = [round(random.uniform(-1.0, 1.0), 4) for _ in range(8)]

            self.ingest_telemetry_point(
                plan_id=p, guild_id=g, organ_id=organ, trit_state=trit,
                coords=coords, v_mem=v_mem, phi_max=phi, synergy=syn,
                redundancy=red, vfe=vfe, hydraulic_pressure=hydr,
                cnc_vibration=vib, temperature=temp, swarm_iq=swarm_iq,
                hypervector=hvec, semantic_embedding=sem
            )

    def query_multidimensional_slice(self, plan_id: Optional[int] = None, guild_id: Optional[int] = None, limit: int = 50) -> Dict[str, Any]:
        """Срез (Slice & Dice) многомерного гиперкуба по осям Plan / Guild."""
        where_clauses = []
        if plan_id is not None:
            where_clauses.append(f"plan_id = {plan_id}")
        if guild_id is not None:
            where_clauses.append(f"guild_id = {guild_id}")
        
        where_str = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
        sql = f"""
        SELECT 
            timestamp, plan_id, guild_id, organ_id, trit_state,
            v_mem, phi_max, synergy, redundancy, free_energy_vfe,
            hydraulic_pressure, cnc_vibration, temperature_c, swarm_iq
        FROM potok.organism_hypercube
        {where_str}
        ORDER BY timestamp DESC
        LIMIT {limit}
        """
        raw_json = self.execute_sql(sql, "JSON")
        try:
            return json.loads(raw_json)
        except Exception:
            return {"error": "Failed to parse json", "raw": raw_json}

    def query_hypercube_aggregations(self) -> Dict[str, Any]:
        """Многомерная агрегация (Roll-up OLAP) по всем 10 планам и 5 гильдиям."""
        sql = """
        SELECT 
            plan_id,
            guild_id,
            count(*) as sample_count,
            round(avg(v_mem), 2) as avg_v_mem,
            round(avg(phi_max), 3) as avg_phi,
            round(avg(synergy) / (avg(redundancy) + 0.0001), 3) as grokking_ratio,
            round(avg(free_energy_vfe), 3) as avg_vfe,
            round(avg(hydraulic_pressure), 2) as avg_pressure_bar,
            round(avg(swarm_iq), 1) as avg_swarm_iq
        FROM potok.organism_hypercube
        GROUP BY plan_id, guild_id
        ORDER BY plan_id, guild_id
        """
        raw_json = self.execute_sql(sql, "JSON")
        try:
            return json.loads(raw_json)
        except Exception:
            return {"error": "Failed to parse json", "raw": raw_json}

    def vector_semantic_similarity_search(self, target_vector: List[float], top_k: int = 5) -> Dict[str, Any]:
        """
        Многомерный векторный поиск по семантическому сходству (cosineDistance)
        прямо внутри ClickHouse на аппаратных SIMD инструкциях!
        """
        vec_str = "[" + ",".join(f"{x:.4f}" for x in target_vector) + "]"
        sql = f"""
        SELECT 
            timestamp, plan_id, guild_id, organ_id, phi_max, v_mem,
            round(cosineDistance(semantic_embedding, {vec_str}), 4) as cosine_distance
        FROM potok.organism_hypercube
        WHERE length(semantic_embedding) = {len(target_vector)}
        ORDER BY cosine_distance ASC
        LIMIT {top_k}
        """
        raw_json = self.execute_sql(sql, "JSON")
        try:
            return json.loads(raw_json)
        except Exception:
            return {"error": "Failed to parse vector search", "raw": raw_json}

    def ingest_knowledge_document(
        self,
        doc_id: str,
        category: str,
        title: str,
        author: str,
        source: str,
        content: str,
        summary: str,
        tags: List[str],
        embedding: Optional[List[float]] = None
    ) -> bool:
        """Вставка документа в базу знаний ClickHouse / DuckDB."""
        if embedding is None:
            embedding = [0.0] * 8
        emb_str = "[" + ",".join(f"{x:.4f}" for x in embedding) + "]"
        tags_str = "[" + ",".join(f"'{t.replace(chr(39), '')}'" for t in tags) + "]"
        clean_content = content.replace("'", "''").replace("\\", "\\\\")
        clean_summary = summary.replace("'", "''").replace("\\", "\\\\")
        clean_title = title.replace("'", "''")
        clean_author = author.replace("'", "''")
        clean_source = source.replace("'", "''")

        sql = f"""
        INSERT INTO potok.knowledge_base VALUES (
            '{doc_id}', '{category}', '{clean_title}', '{clean_author}', '{clean_source}',
            '{clean_content}', '{clean_summary}', {tags_str}, now64(3), {emb_str}
        )
        """
        self.execute_sql(sql)
        return True

    def search_knowledge_base(self, query_text: str = "", category: Optional[str] = None, limit: int = 20) -> Dict[str, Any]:
        """Полнотекстовый и категориальный поиск по базе знаний (с поддержкой UTF-8 кириллицы)."""
        where_parts = []
        if category:
            where_parts.append(f"category = '{category}'")
        if query_text:
            clean_q = query_text.replace("'", "''")
            where_parts.append(f"(positionCaseInsensitiveUTF8(title, '{clean_q}') > 0 OR positionCaseInsensitiveUTF8(content, '{clean_q}') > 0 OR positionCaseInsensitiveUTF8(summary, '{clean_q}') > 0)")
        
        where_sql = ("WHERE " + " AND ".join(where_parts)) if where_parts else ""
        sql = f"""
        SELECT doc_id, category, title, author, source, summary, tags, created_at
        FROM potok.knowledge_base
        {where_sql}
        LIMIT {limit}
        """
        raw = self.execute_sql(sql, "JSON")
        try:
            return json.loads(raw)
        except Exception:
            return {"raw": raw}

    def vector_search_knowledge(self, target_vector: List[float], top_k: int = 5) -> Dict[str, Any]:
        """Векторный семантический поиск по документам базы знаний."""
        vec_str = "[" + ",".join(f"{x:.4f}" for x in target_vector) + "]"
        sql = f"""
        SELECT 
            doc_id, category, title, author, source, summary, tags,
            round(cosineDistance(embedding, {vec_str}), 4) as cosine_distance
        FROM potok.knowledge_base
        ORDER BY cosine_distance ASC
        LIMIT {top_k}
        """
        raw = self.execute_sql(sql, "JSON")
        try:
            return json.loads(raw)
        except Exception:
            return {"raw": raw}

    def close(self):
        with self._lock:
            if self.session is not None:
                try:
                    self.session.close()
                except Exception:
                    pass


# Синглтон аналитического ядра
clickhouse_engine = MultiDimensionalClickHouseEngine()


class ClickHouseHTTPHandler(BaseHTTPRequestHandler):
    """
    HTTP Обработчик, реализующий стандартный интерфейс ClickHouse HTTP Protocol на порту 8123.
    Позволяет отправлять SQL запросы через curl, Grafana, OpenObserve, DBeaver или REST.
    """
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        params = parse_qs(parsed.query)

        if path in ("/", "/ping"):
            if "query" in params:
                query = params["query"][0]
                self._handle_sql_query(query, params.get("default_format", ["JSON"])[0])
            else:
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.end_headers()
                self.wfile.write(b"Ok.\n")
            return

        if path == "/api/clickhouse/hypercube":
            agg_data = clickhouse_engine.query_hypercube_aggregations()
            self._send_json(agg_data)
            return

        if path == "/api/clickhouse/slice":
            plan_id = int(params["plan_id"][0]) if "plan_id" in params else None
            guild_id = int(params["guild_id"][0]) if "guild_id" in params else None
            limit = int(params.get("limit", [50])[0])
            slice_data = clickhouse_engine.query_multidimensional_slice(plan_id, guild_id, limit)
            self._send_json(slice_data)
            return

        if path == "/api/knowledge/search":
            q = params.get("q", [""])[0]
            cat = params.get("category", [None])[0]
            limit = int(params.get("limit", [20])[0])
            res = clickhouse_engine.search_knowledge_base(q, cat, limit)
            self._send_json(res)
            return

        if path == "/api/knowledge/list":
            cat = params.get("category", [None])[0]
            limit = int(params.get("limit", [50])[0])
            res = clickhouse_engine.search_knowledge_base("", cat, limit)
            self._send_json(res)
            return

        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        params = parse_qs(parsed.query)
        content_len = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_len).decode("utf-8") if content_len > 0 else ""

        # Стандартный эндпоинт ClickHouse HTTP SQL
        if path in ("/", "/query"):
            query = body.strip() if body.strip() else params.get("query", ["SELECT 1"])[0]
            fmt = params.get("default_format", ["JSON"])[0]
            self._handle_sql_query(query, fmt)
            return

        if path == "/api/knowledge/search":
            try:
                data = json.loads(body) if body else {}
                q = data.get("q", "")
                cat = data.get("category")
                limit = int(data.get("limit", 20))
                res = clickhouse_engine.search_knowledge_base(q, cat, limit)
                self._send_json(res)
            except Exception as e:
                self._send_json({"error": str(e)}, status=400)
            return

        if path == "/api/knowledge/vector-search":
            try:
                data = json.loads(body)
                target_vec = data.get("vector", [0.0]*8)
                top_k = int(data.get("top_k", 5))
                res = clickhouse_engine.vector_search_knowledge(target_vec, top_k)
                self._send_json(res)
            except Exception as e:
                self._send_json({"error": str(e)}, status=400)
            return

        if path == "/api/knowledge/ingest":
            try:
                data = json.loads(body)
                clickhouse_engine.ingest_knowledge_document(
                    doc_id=data["doc_id"],
                    category=data.get("category", "GENERAL"),
                    title=data["title"],
                    author=data.get("author", "POTOK Core"),
                    source=data.get("source", "Internal"),
                    content=data["content"],
                    summary=data.get("summary", ""),
                    tags=data.get("tags", []),
                    embedding=data.get("embedding")
                )
                self._send_json({"status": "INGESTED", "doc_id": data["doc_id"]})
            except Exception as e:
                self._send_json({"error": str(e)}, status=400)
            return

        if path == "/api/clickhouse/vector-search":
            try:
                data = json.loads(body)
                target_vec = data.get("vector", [0.0]*8)
                top_k = int(data.get("top_k", 5))
                res = clickhouse_engine.vector_semantic_similarity_search(target_vec, top_k)
                self._send_json(res)
            except Exception as e:
                self._send_json({"error": str(e)}, status=400)
            return

        self.send_response(404)
        self.end_headers()

    def _handle_sql_query(self, query: str, fmt: str):
        res_text = clickhouse_engine.execute_sql(query, fmt)
        self.send_response(200)
        self.send_header("Content-Type", "application/json" if "JSON" in fmt else "text/plain; charset=utf-8")
        self.send_header("X-ClickHouse-Server-Display-Name", "POTOK-ClickHouse-chdb-v26.11")
        self.end_headers()
        self.wfile.write(res_text.encode("utf-8"))

    def _send_json(self, data: Any, status: int = 200):
        body = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass


def run_clickhouse_http_server(host: str = "0.0.0.0", port: int = 8123):
    """Запуск ClickHouse HTTP сервера на порту 8123 (блокирующий вызов)."""
    server = HTTPServer((host, port), ClickHouseHTTPHandler)
    print(f"[ClickHouse OLAP] Многомерный HTTP-сервер запущен на http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        clickhouse_engine.close()


def start_clickhouse_server_background(host: str = "0.0.0.0", port: int = 8123) -> threading.Thread:
    """Запуск ClickHouse HTTP сервера в фоновом потоке (для интеграции с neural_mesh)."""
    try:
        server = HTTPServer((host, port), ClickHouseHTTPHandler)
        t = threading.Thread(target=server.serve_forever, daemon=True, name="ClickHouse-HTTP-8123")
        t.start()
        print(f"[ClickHouse OLAP] Фоновый сервер успешно запущен на порту {port}")
        return t
    except Exception as e:
        print(f"[ClickHouse OLAP] Не удалось запустить фоновый сервер на {port} ({e})")
        return None


if __name__ == "__main__":
    check_rows = clickhouse_engine.execute_sql("SELECT count() FROM potok.organism_hypercube", "JSON")
    try:
        count = json.loads(check_rows)["data"][0]["count()"]
    except Exception:
        count = 0

    if count == 0:
        print("[ClickHouse OLAP] Инициализация первого набора многомерной телеметрии (200 точек)...")
        clickhouse_engine.generate_synthetic_historical_telemetry(200)
        print("[ClickHouse OLAP] Данные успешно записаны в MergeTree!")

    print("=" * 75)
    print("  МНОГОМЕРНЫЙ АНАЛИТИЧЕСКИЙ ГИПЕРКУБ CLICKHOUSE (chdb v26.11)")
    print("=" * 75)
    aggs = clickhouse_engine.query_hypercube_aggregations()
    print(f"Всего агрегатных срезов: {len(aggs.get('data', []))}")
    if aggs.get("data"):
        sample = aggs["data"][0]
        print(f"Пример среза: План M{sample['plan_id']}, Гильдия G{sample['guild_id']} -> V_mem={sample['avg_v_mem']}мВ, Phi={sample['avg_phi']}, Grokking={sample['grokking_ratio']}")

    # Векторный поиск
    vec_res = clickhouse_engine.vector_semantic_similarity_search([0.5, -0.2, 0.8, -0.1, 0.0, 0.3, -0.4, 0.9], top_k=2)
    print(f"Векторный поиск SIMD cosineDistance: {len(vec_res.get('data', []))} совпадений")

    if "--server" in sys.argv:
        run_clickhouse_http_server()
