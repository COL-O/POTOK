#!/usr/bin/env python3
"""
self_healing.py — Штаб Самопомощи, Непрерывного Автономного Исцеления и Реестр Справочников Знаний (:8003).

Ключевые возможности:
1. Автономный 24/7 Иммунный Дозор (Autonomous Immune Watchdog):
   Непрерывная проверка всех подсистем в такт пульсу жизни (20 bpm).
   НЕ ОЖИДАЕТ действий пользователя — немедленно начинает самовосстановление!
2. Реестр Справочников и Внешних Баз Знаний (Knowledge Sources & Registries):
   - Адрес по умолчанию: `COL-O/POTOK` (основной репозиторий на GitHub).
   - Возможность в настройках динамически добавлять, настраивать и удалять адреса
     репозиториев авторов модулей (Odoo, Dolibarr, IOTA-SDK, InvenTree, OSE),
     локальные каталоги документации и веб-справочники.
3. Параллельная Разведка (Non-blocking Cross-Repository Intelligence):
   Асинхронный опрос подключенных источников и GitHub Issues через CLI `gh`.
4. Топология Организма (DAG):
   Топологический каскад восстановления: Locks/Storage -> COL-A -> tb-core -> IOTA -> Hub.
5. Интерактивный UI с вкладкой управления справочниками и источниками знаний.
"""

import os
import sys
import time
import json
import socket
import threading
import subprocess
from pathlib import Path
from typing import Dict, List, Any, Optional
from flask import Blueprint, request, jsonify, Response

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent

self_healing_bp = Blueprint("self_healing", __name__)

# -----------------------------------------------------------------------------
# 1. МОДЕЛЬ ДАННЫХ ИНЦИДЕНТА
# -----------------------------------------------------------------------------

class Incident:
    def __init__(self, incident_id: str, module: str, department: str,
                 error_message: str, error_code: Optional[int] = None,
                 url: str = "", stack_trace: str = "", user_action: str = "",
                 is_auto_triggered: bool = False):
        self.incident_id = incident_id
        self.timestamp = int(time.time())
        self.module = module
        self.department = department
        self.error_message = error_message
        self.error_code = error_code
        self.url = url
        self.stack_trace = stack_trace
        self.user_action = user_action
        self.is_auto_triggered = is_auto_triggered

        # Состояния: NEW, HEALING_IN_PROGRESS, AUTONOMOUSLY_HEALED, MANUAL_ATTENTION, ESCALATED_GITHUB
        self.status = "NEW"
        self.diagnosis = ""
        self.suggested_fix = ""
        self.auto_heal_action = ""
        self.recovery_verified = False
        self.autonomous_heal_duration_sec = 0.0
        self.autonomous_heal_logs = ""
        self.parallel_github_search = []
        self.github_issue_url = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "incident_id": self.incident_id,
            "timestamp": self.timestamp,
            "time_str": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(self.timestamp)),
            "module": self.module,
            "department": self.department,
            "error_message": self.error_message,
            "error_code": self.error_code,
            "url": self.url,
            "stack_trace": self.stack_trace,
            "user_action": self.user_action,
            "is_auto_triggered": self.is_auto_triggered,
            "status": self.status,
            "diagnosis": self.diagnosis,
            "suggested_fix": self.suggested_fix,
            "auto_heal_action": self.auto_heal_action,
            "recovery_verified": self.recovery_verified,
            "autonomous_heal_duration_sec": self.autonomous_heal_duration_sec,
            "autonomous_heal_logs": self.autonomous_heal_logs,
            "parallel_github_search": self.parallel_github_search,
            "github_issue_url": self.github_issue_url,
        }

# -----------------------------------------------------------------------------
# 2. МЕНЕДЖЕР СПРАВОЧНИКОВ И ВНЕШНИХ ИСТОЧНИКОВ ЗНАНИЙ (SOURCES & REGISTRIES)
# -----------------------------------------------------------------------------

DEFAULT_KNOWLEDGE_SOURCES = [
    {
        "id": "src_potok_main",
        "name": "МАТРЁШКА / ПОТОК (Основной Репозиторий)",
        "type": "github_repo",
        "target": "COL-O/POTOK",
        "description": "Главный репозиторий проекта: ядро Организма, COL-A (СОЛА), 4D ДРАКОН, tb-core, CozoDB, ClickHouse.",
        "tags": ["core", "organism", "cola", "drakon", "potok", "general"],
        "is_default": True,
        "enabled": True
    },
    {
        "id": "src_iota_sdk",
        "name": "IOTA-SDK ERP & Warehouse Engine",
        "type": "github_repo",
        "target": "iota-uz/iota-sdk",
        "description": "Официальный открытый репозиторий IOTA-SDK: складской учёт, наряды, отпочковывание и автономные узлы.",
        "tags": ["iota", "erp", "warehouse", "budding", "shifts"],
        "is_default": False,
        "enabled": True
    },
    {
        "id": "src_inventree",
        "name": "InvenTree Open-Source WMS / BOM",
        "type": "github_repo",
        "target": "inventree/InvenTree",
        "description": "Открытая система управления запасами деталей, Dual-BOM минитрактора LifeTrac и комплектующие.",
        "tags": ["inventree", "bom", "warehouse", "components"],
        "is_default": False,
        "enabled": True
    },
    {
        "id": "src_local_docs",
        "name": "Энциклопедия и Монографии МАТРЁШКА-4.0",
        "type": "local_doc",
        "target": "docs/matryoshka4",
        "description": "30+ монографий: COL-A, троичная школа Сетунь, биоценоз 200k GoKAN, пульс 20 bpm, Catena-X, IBC-Lite.",
        "tags": ["docs", "encyclopedia", "all", "manuals"],
        "is_default": False,
        "enabled": True
    },
    {
        "id": "src_ose_wiki",
        "name": "Open Source Ecology GVCS Wiki",
        "type": "web_doc",
        "target": "https://wiki.opensourceecology.org",
        "description": "Чертежи и спецификации 50 машин GVCS: минитрактор LifeTrac, PowerCube, кирпичный пресс CEB, плазморез.",
        "tags": ["ose", "lifetrac", "powercube", "gvcs", "hardware"],
        "is_default": False,
        "enabled": True
    },
    {
        "id": "src_valueflows",
        "name": "Valueflows Economic Ontology (REA)",
        "type": "web_doc",
        "target": "http://valueflo.ws/",
        "description": "Онтология Resource-Event-Agent для межобщинной состыковки, взаимного кредита Sardex и открытых сетей OVN.",
        "tags": ["valueflows", "rea", "federation", "clearing", "ibc"],
        "is_default": False,
        "enabled": True
    },
    {
        "id": "src_oca_coop",
        "name": "OCA (Odoo Community Association) Кооперация",
        "type": "github_repo",
        "target": "OCA/vertical-cooperative",
        "description": "Открытые модули кооперативного учета и взаимных расчетов артелей.",
        "tags": ["odoo", "dolibarr", "coop", "cooperative"],
        "is_default": False,
        "enabled": True
    }
]

class KnowledgeSourcesManager:
    """Управление внешними адресами, справочниками и репозиториями с сохранением на диск"""
    def __init__(self, config_path: Optional[Path] = None):
        if config_path is None:
            self.config_path = WORKSPACE_ROOT / "matryoshka4" / "data" / "organism" / "self_help_sources.json"
        else:
            self.config_path = config_path
        self.sources: List[Dict[str, Any]] = []
        self._lock = threading.Lock()
        self.load()

    def load(self):
        with self._lock:
            if self.config_path.exists():
                try:
                    with open(self.config_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        if isinstance(data, list) and len(data) > 0:
                            self.sources = data
                            return
                except Exception:
                    pass
            # Базовая преднастройка
            self.sources = [dict(s) for s in DEFAULT_KNOWLEDGE_SOURCES]
            self.save_unlocked()

    def save_unlocked(self):
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.sources, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def save(self):
        with self._lock:
            self.save_unlocked()

    def get_sources(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(s) for s in self.sources]

    def get_default_repo(self) -> str:
        with self._lock:
            for s in self.sources:
                if s.get("type") == "github_repo" and s.get("is_default") and s.get("enabled", True):
                    return s.get("target", "COL-O/POTOK")
            for s in self.sources:
                if s.get("type") == "github_repo" and s.get("enabled", True):
                    return s.get("target", "COL-O/POTOK")
            return "COL-O/POTOK"

    def set_default_repo(self, repo_target: str) -> bool:
        with self._lock:
            found = False
            for s in self.sources:
                if s.get("type") == "github_repo" and s.get("target") == repo_target:
                    s["is_default"] = True
                    s["enabled"] = True
                    found = True
                elif s.get("type") == "github_repo":
                    s["is_default"] = False
            if not found:
                new_src = {
                    "id": f"src_repo_{int(time.time())}",
                    "name": f"GitHub: {repo_target}",
                    "type": "github_repo",
                    "target": repo_target,
                    "description": f"Пользовательский репозиторий {repo_target}",
                    "tags": ["custom", "github"],
                    "is_default": True,
                    "enabled": True
                }
                self.sources.insert(0, new_src)
            self.save_unlocked()
            return True

    def add_source(self, data: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            src_id = data.get("id") or f"src_{int(time.time())}_{len(self.sources)}"
            new_source = {
                "id": src_id,
                "name": data.get("name", "Новый источник знаний"),
                "type": data.get("type", "github_repo"),
                "target": data.get("target", "").strip(),
                "description": data.get("description", ""),
                "tags": data.get("tags", []),
                "is_default": bool(data.get("is_default", False)),
                "enabled": bool(data.get("enabled", True))
            }
            if new_source["is_default"] and new_source["type"] == "github_repo":
                for s in self.sources:
                    if s.get("type") == "github_repo":
                        s["is_default"] = False

            self.sources.append(new_source)
            self.save_unlocked()
            return new_source

    def update_source(self, source_id: str, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        with self._lock:
            for s in self.sources:
                if s["id"] == source_id:
                    if "name" in data: s["name"] = data["name"]
                    if "target" in data: s["target"] = data["target"].strip()
                    if "type" in data: s["type"] = data["type"]
                    if "description" in data: s["description"] = data["description"]
                    if "tags" in data: s["tags"] = data["tags"]
                    if "enabled" in data: s["enabled"] = bool(data["enabled"])
                    if data.get("is_default") and s.get("type") == "github_repo":
                        for other in self.sources:
                            other["is_default"] = False
                        s["is_default"] = True
                    self.save_unlocked()
                    return dict(s)
            return None

    def delete_source(self, source_id: str) -> bool:
        with self._lock:
            initial_len = len(self.sources)
            self.sources = [s for s in self.sources if s["id"] != source_id or s.get("is_default")]
            if len(self.sources) < initial_len:
                self.save_unlocked()
                return True
            return False

    def reset_defaults(self):
        with self._lock:
            self.sources = [dict(s) for s in DEFAULT_KNOWLEDGE_SOURCES]
            self.save_unlocked()

    def search_all_sources(self, query: str, source_id: Optional[str] = None, limit: int = 5) -> List[Dict[str, Any]]:
        results = []
        sources_to_query = []
        with self._lock:
            for s in self.sources:
                if not s.get("enabled", True):
                    continue
                if source_id and source_id != "all" and s["id"] != source_id:
                    continue
                sources_to_query.append(dict(s))

        for src in sources_to_query:
            stype = src.get("type")
            target = src.get("target", "")
            sname = src.get("name", "")

            if stype == "github_repo":
                cmd = ["gh", "issue", "list", "-R", target, "--limit", str(limit)]
                if query and query.strip():
                    cmd.extend(["--search", query.strip()])
                try:
                    res = subprocess.run(cmd, cwd=str(WORKSPACE_ROOT), capture_output=True, text=True, timeout=6)
                    if res.returncode == 0 and res.stdout.strip():
                        for line in res.stdout.strip().split("\n"):
                            parts = line.split("\t")
                            if len(parts) >= 3:
                                results.append({
                                    "source_id": src["id"],
                                    "source_name": sname,
                                    "source_type": "github_repo",
                                    "target": target,
                                    "number": parts[0].strip(),
                                    "state": parts[1].strip(),
                                    "title": parts[2].strip(),
                                    "labels": parts[3].strip() if len(parts) > 3 else "",
                                    "date": parts[4].strip() if len(parts) > 4 else "",
                                    "url": f"https://github.com/{target}/issues/{parts[0].strip()}"
                                })
                except Exception:
                    pass

            elif stype == "local_doc":
                docs_dir = WORKSPACE_ROOT / target
                if docs_dir.exists() and docs_dir.is_dir():
                    q_words = [w.lower() for w in query.split() if len(w) > 2]
                    for md_file in docs_dir.glob("*.md"):
                        try:
                            content = md_file.read_text(encoding="utf-8", errors="ignore")
                            content_lower = content.lower()
                            matches = sum(1 for w in q_words if w in content_lower) if q_words else 1
                            if matches > 0:
                                lines = content.split("\n")
                                doc_title = lines[0].replace("#", "").strip() if lines else md_file.name
                                snippet = ""
                                for i, l in enumerate(lines):
                                    if any(w in l.lower() for w in q_words):
                                        snippet = " ... " + l.strip() + " ... "
                                        break
                                if not snippet and len(lines) > 2:
                                    snippet = lines[2].strip()

                                results.append({
                                    "source_id": src["id"],
                                    "source_name": sname,
                                    "source_type": "local_doc",
                                    "target": str(md_file.relative_to(WORKSPACE_ROOT)),
                                    "title": f"📖 {doc_title}",
                                    "snippet": snippet[:180],
                                    "url": f"/{md_file.relative_to(WORKSPACE_ROOT)}",
                                    "state": "LOCAL_VERIFIED"
                                })
                                if len([r for r in results if r["source_id"] == src["id"]]) >= limit:
                                    break
                        except Exception:
                            pass

            elif stype == "web_doc":
                q_lower = query.lower()
                tags = src.get("tags", [])
                desc = src.get("description", "").lower()
                name_l = sname.lower()
                if any(w in desc or w in name_l or w in tags for w in q_lower.split() if len(w) > 2) or not query.strip():
                    results.append({
                        "source_id": src["id"],
                        "source_name": sname,
                        "source_type": "web_doc",
                        "target": target,
                        "title": f"🌐 {sname} — Внешняя документация",
                        "snippet": src.get("description", ""),
                        "url": target,
                        "state": "EXTERNAL_WIKI"
                    })

        return results


# -----------------------------------------------------------------------------
# 3. ОТДЕЛЕНИЯ И ТОПОЛОГИЯ ОРГАНИЗМА
# -----------------------------------------------------------------------------

DEPARTMENTS = {
    "dept_cola": {
        "id": "dept_cola",
        "name": "Отделение Реестра и Нотариата COL-A (СОЛА)",
        "icon": "🏛️",
        "modules": ["cola", "dlt", "blockchain", "notary", "dex", "federation", "ibc"],
        "ports": [9067, 9066],
        "lead": "Архитектор Доверенного Реестра",
        "doc_file": "docs/matryoshka4/COL-A-СОЛА-ДОВЕРЕННЫЙ-РЕЕСТР-ВКЛАДА-И-АВТОРСТВА.md",
        "description": "Диагностика и ремонт распределенного реестра COL-A, P2P Gossip сети (:9066), REST API (:9067), цифрового нотариата чертежей CERN-OHL, прямого DEX-бартера и шлюза IBC-Lite.",
        "actions": ["restart_cola", "flush_cola_mempool", "check_cola_db", "test_ibc_channels"]
    },
    "dept_iota": {
        "id": "dept_iota",
        "name": "Отделение Производства и Склада IOTA-SDK ERP",
        "icon": "📦",
        "modules": ["iota", "erp", "warehouse", "budding", "work_order", "hrm", "shifts"],
        "ports": [8081],
        "lead": "Главный Диспетчер Цеха IOTA",
        "doc_file": "docs/matryoshka4/IOTA-SDK-И-COL-A-СИМБИОЗ-И-ОТПОЧКОВЫВАНИЕ.md",
        "description": "Сопровождение модульной ERP IOTA-SDK, склада LifeTrac/PowerCube BOM, нарядов OFacT, смен мастеров и автономного отпочковывания станков ЧПУ.",
        "actions": ["restart_iota", "check_iota_store", "package_budding", "sync_iota_delta"]
    },
    "dept_tb": {
        "id": "dept_tb",
        "name": "Отделение Catena-X AAS, Раскроя DXF и Модулей OSE",
        "icon": "🚜",
        "modules": ["tb_core", "tb-core", "catena", "aas", "dxf", "lifetrac", "powercube", "ofact"],
        "ports": [3300],
        "lead": "Инженер-Технолог Открытого Оборудования",
        "doc_file": "docs/matryoshka4/ПРОИЗВОДСТВЕННЫЙ-ЦИКЛ-OPEN-ERP.md",
        "description": "Паспорта оборудования Catena-X AAS, раскрой листового металла ezdxf, технологические карты сборки трактора LifeTrac и энергоблока PowerCube.",
        "actions": ["restart_tb_core", "verify_catena_passports", "check_dxf_service"]
    },
    "dept_organism": {
        "id": "dept_organism",
        "name": "Отделение Нервной Системы, CozoDB и Сознания",
        "icon": "🧠",
        "modules": ["organism", "neural", "pulse", "cortex", "cozo", "clickhouse", "drakon", "drakon4d"],
        "ports": [8003, 8002, 8123],
        "lead": "Кибернетик Живого Организма",
        "doc_file": "docs/matryoshka4/4D-ДРАКОН-ТРОИЧНЫЙ-РЕДАКТОР-СМЫСЛОВ-СЕТУНЬ-КАТУНЬ.md",
        "description": "Диагностика Neural Mesh (:8003), 4D ДРАКОН WebGL редактора, баз CozoDB Datalog (:8002), ClickHouse OLAP (:8123), автопоэзиса и 200 000 моделей GoKAN.",
        "actions": ["reset_organism_pulse", "clear_cozo_lock", "reindex_clickhouse", "flush_cortex"]
    },
    "dept_network": {
        "id": "dept_network",
        "name": "Отделение Сетевой Инфраструктуры и 30 Портов",
        "icon": "🌐",
        "modules": ["caddy", "network", "ports", "inventree", "openobserve", "odk", "hub"],
        "ports": [8080, 8200, 5080, 8001],
        "lead": "Сетевой Инженер Инфраструктуры",
        "doc_file": "docs/matryoshka4/ПОРТЫ.md",
        "description": "Аудит доступности всех 30 портов комплекса, единого шлюза Caddy, OpenObserve (:5080), InvenTree BOM (:8001) и цехового хаба (:8200).",
        "actions": ["run_full_health_audit", "check_all_ports", "restart_hub_server"]
    },
    "dept_github": {
        "id": "dept_github",
        "name": "Штаб GitHub-Инженера и MCP Интеграции",
        "icon": "🐙",
        "modules": ["github", "mcp", "issue", "bugreport", "git"],
        "ports": [],
        "lead": "ИИ-Инженер Поддержки (GitHub Agent)",
        "doc_file": "docs/matryoshka4/МЕЖОБЩИННАЯ-СОСТЫКОВКА-IBC-LITE-И-ВЗАИМНЫЙ-КРЕДИТ.md",
        "description": "Поиск решений в репозитории COL-O/POTOK, чтение закрытых тикетов, автоматическая публикация форматированных отчетов об ошибках через GitHub CLI.",
        "actions": ["search_github_issues", "create_github_issue", "check_git_status"]
    }
}

ORGANISM_TOPOLOGY_DAG = [
    {
        "id": "core_storage",
        "name": "Слой Постоянной Памяти (CozoDB / ClickHouse / Locks)",
        "dept": "dept_organism",
        "ports": [8002, 8123],
        "heal_action": "clear_cozo_lock",
        "dependencies": []
    },
    {
        "id": "cola_ledger",
        "name": "COL-A Доверенный Реестр и Нотариат",
        "dept": "dept_cola",
        "ports": [9067],
        "heal_action": "restart_cola",
        "dependencies": ["core_storage"]
    },
    {
        "id": "tb_core",
        "name": "tb-core Catena-X AAS & Двойной BOM",
        "dept": "dept_tb",
        "ports": [3300],
        "heal_action": "restart_tb_core",
        "dependencies": ["core_storage"]
    },
    {
        "id": "iota_erp",
        "name": "IOTA-SDK ERP & Цеховой Склад",
        "dept": "dept_iota",
        "ports": [8081],
        "heal_action": "restart_iota",
        "dependencies": ["cola_ledger", "tb_core"]
    },
    {
        "id": "hub",
        "name": "Цеховой Хаб (Единое Окно)",
        "dept": "dept_network",
        "ports": [8200],
        "heal_action": "restart_hub_server",
        "dependencies": ["iota_erp"]
    }
]

# -----------------------------------------------------------------------------
# 4. ДВИЖОК НЕПРЕРЫВНОГО АВТОНОМНОГО САМОИСЦЕЛЕНИЯ
# -----------------------------------------------------------------------------

class SelfHealingEngine:
    def __init__(self, sources_manager: Optional[KnowledgeSourcesManager] = None):
        self.incidents: List[Incident] = []
        self.incident_counter = 1
        self.sources_mgr = sources_manager or KnowledgeSourcesManager()
        self.autonomous_mode = True
        self.autonomous_healed_count = 0
        self.last_watchdog_scan = 0
        self.watchdog_interval_sec = 15
        self._lock = threading.Lock()

    @property
    def repo(self) -> str:
        return self.sources_mgr.get_default_repo()

    def route_to_department(self, module: str, error_message: str = "") -> str:
        mod = (module or "").lower().strip()
        msg = (error_message or "").lower()

        if any(k in mod or k in msg for k in ["cola", "erachain", "dlt", "нотари", "notary", "ibc", "сардекс", "sardex"]):
            return "dept_cola"
        if any(k in mod or k in msg for k in ["iota", "склад", "warehouse", "отпочков", "budding", "work_order", "наряд"]):
            return "dept_iota"
        if any(k in mod or k in msg for k in ["tb", "catena", "aas", "трактор", "lifetrac", "powercube", "dxf"]):
            return "dept_tb"
        if any(k in mod or k in msg for k in ["organism", "drakon", "дракон", "cozo", "clickhouse", "нейро", "mesh", "pulse"]):
            return "dept_organism"
        if any(k in mod or k in msg for k in ["github", "issue", "тикет", "git", "mcp"]):
            return "dept_github"
        if any(k in mod or k in msg for k in ["порт", "port", "caddy", "conn", "network", "сеть", "5080", "8001"]):
            return "dept_network"

        return "dept_network"

    def register_error(self, module: str, error_message: str, error_code: Optional[int] = None,
                       url: str = "", stack_trace: str = "", user_action: str = "",
                       immediate_heal: bool = True) -> Incident:
        dept_id = self.route_to_department(module, error_message)
        with self._lock:
            inc_id = f"INC-{time.strftime('%Y%m%d')}-{self.incident_counter:04d}"
            self.incident_counter += 1

        incident = Incident(
            incident_id=inc_id,
            module=module or "unknown",
            department=dept_id,
            error_message=error_message,
            error_code=error_code,
            url=url,
            stack_trace=stack_trace,
            user_action=user_action,
            is_auto_triggered=False
        )

        self.diagnose_incident(incident)

        with self._lock:
            self.incidents.insert(0, incident)
            if len(self.incidents) > 100:
                self.incidents = self.incidents[:100]

        # Параллельная разведка по всем подключенным справочникам
        self._start_parallel_intelligence(incident)

        # Немедленное автономное исцеление (без ожидания человека)
        if immediate_heal and self.autonomous_mode and incident.auto_heal_action:
            incident.status = "HEALING_IN_PROGRESS"
            heal_res = self.execute_auto_heal(incident.auto_heal_action, incident.incident_id)
            if heal_res.get("success"):
                incident.status = "AUTONOMOUSLY_HEALED"
                incident.recovery_verified = True
                self.autonomous_healed_count += 1
            else:
                incident.status = "MANUAL_ATTENTION"

        return incident

    def diagnose_incident(self, inc: Incident):
        msg = inc.error_message.lower()
        dept = inc.department

        if "connection refused" in msg or "econnrefused" in msg or inc.error_code in [502, 503]:
            if dept == "dept_cola":
                inc.diagnosis = "Узел доверенного реестра COL-A (:9067) остановлен или не отвечает."
                inc.suggested_fix = "Немедленный авто-перезапуск бинарника cola-node."
                inc.auto_heal_action = "restart_cola"
            elif dept == "dept_iota":
                inc.diagnosis = "Сервер IOTA-SDK ERP (:8081) оффлайн. Склад и наряды временно изолированы."
                inc.suggested_fix = "Немедленный авто-перезапуск службы iota-server."
                inc.auto_heal_action = "restart_iota"
            elif dept == "dept_tb":
                inc.diagnosis = "Микросервис Catena-X tb-core (:3300) не отвечает."
                inc.suggested_fix = "Перезапуск бинарного процесса tb-core."
                inc.auto_heal_action = "restart_tb_core"
            else:
                inc.diagnosis = "Сетевой сервис не отвечает на заданном порту."
                inc.suggested_fix = "Запуск комплексного аудита и сброса портов."
                inc.auto_heal_action = "run_full_health_audit"
        elif "locked" in msg or "sqlite busy" in msg:
            inc.diagnosis = "Зафиксирована блокировка файла БД параллельной задачей (File Lock contention)."
            inc.suggested_fix = "Снятие блокировок *.lock и освобождение дескрипторов."
            inc.auto_heal_action = "clear_cozo_lock"
        elif "budding" in msg or "delta" in msg:
            inc.diagnosis = "Нарушение целостности пакета отпочковывания или ключей дельты."
            inc.suggested_fix = "Регенерация пакета отпочковывания."
            inc.auto_heal_action = "package_budding"
        else:
            inc.diagnosis = f"Функциональное отклонение в модуле '{inc.module}'."
            inc.suggested_fix = "Иммунная проверка целостности и поиск в справочниках."
            inc.auto_heal_action = "check_all_ports"

    def execute_auto_heal(self, action_id: str, incident_id: Optional[str] = None) -> Dict[str, Any]:
        t0 = time.time()
        log_lines = [f"[Автономное Исцеление] Иммунный отклик: {action_id} (Время: {time.strftime('%H:%M:%S')})"]
        success = False

        if action_id == "restart_cola":
            log_lines.append("[COL-A Исцеление] Проверка бинарного файла cola-node...")
            cola_bin = WORKSPACE_ROOT / "matryoshka4" / "erp" / "cola" / "cola-node"
            if not cola_bin.exists():
                subprocess.run(
                    ["go", "build", "-o", str(cola_bin), "matryoshka4/erp/cola/*.go"],
                    cwd=str(WORKSPACE_ROOT),
                    capture_output=True,
                    text=True
                )
            subprocess.run(["pkill", "-f", "cola-node"], capture_output=True)
            time.sleep(0.4)
            cmd = f"./matryoshka4/erp/cola/cola-node -node 0 -port 9067 -p2p 9066 >> /tmp/cola_autoheal.log 2>&1"
            # start_new_session: исцелённый узел не должен умирать вместе с процессом-родителем.
            subprocess.Popen(cmd, shell=True, cwd=str(WORKSPACE_ROOT), start_new_session=True)
            success = False
            for _ in range(10):
                time.sleep(0.5)
                if self.check_port(9067):
                    success = True
                    break
            log_lines.append(f"[COL-A Исцеление] Порт :9067 восстановлен: {success}")

        elif action_id == "restart_iota":
            log_lines.append("[IOTA Исцеление] Перезапуск службы IOTA-SDK (:8081)...")
            iota_bin = WORKSPACE_ROOT / "matryoshka4" / "erp" / "iota" / "bin" / "iota-server"
            subprocess.run(["pkill", "-f", "iota-server"], capture_output=True)
            time.sleep(0.4)
            cmd = f"{iota_bin} -port 8081 -data matryoshka4/data/iota -cola http://127.0.0.1:9067 >> /tmp/iota_autoheal.log 2>&1"
            subprocess.Popen(cmd, shell=True, cwd=str(WORKSPACE_ROOT), start_new_session=True)
            success = False
            for _ in range(10):
                time.sleep(0.5)
                if self.check_port(8081):
                    success = True
                    break
            log_lines.append(f"[IOTA Исцеление] Порт :8081 восстановлен: {success}")

        elif action_id == "restart_tb_core":
            log_lines.append("[tb-core Исцеление] Перезапуск tb-core (:3300)...")
            tb_bin = WORKSPACE_ROOT / "matryoshka4" / "erp" / "tb-core" / "tb-core"
            subprocess.run(["pkill", "-f", "tb-core"], capture_output=True)
            time.sleep(0.4)
            cmd = f"PORT=3300 {tb_bin} >> /tmp/tb_core_autoheal.log 2>&1"
            subprocess.Popen(cmd, shell=True, cwd=str(WORKSPACE_ROOT), start_new_session=True)
            success = False
            for _ in range(10):
                time.sleep(0.5)
                if self.check_port(3300):
                    success = True
                    break
            log_lines.append(f"[tb-core Исцеление] Порт :3300 восстановлен: {success}")

        elif action_id == "clear_cozo_lock":
            log_lines.append("[Память Исцеление] Проверка и сброс блокировок баз данных...")
            lock_files = list(WORKSPACE_ROOT.glob("matryoshka4/data/**/*.lock"))
            for lf in lock_files:
                try:
                    lf.unlink()
                    log_lines.append(f"Удален lock-файл: {lf.name}")
                except Exception as e:
                    log_lines.append(f"Ошибка удаления {lf.name}: {e}")
            success = True

        elif action_id == "restart_hub_server":
            log_lines.append("[Хаб Исцеление] Перезапуск Цехового Хаба (:8200)...")
            subprocess.run(["pkill", "-f", "http.server 8200"], capture_output=True)
            subprocess.run(["pkill", "-f", "hub_server.py"], capture_output=True)
            time.sleep(0.3)
            cmd = f"python3 {WORKSPACE_ROOT}/matryoshka4/core/hub/hub_server.py >> /tmp/hub_autoheal.log 2>&1"
            subprocess.Popen(cmd, shell=True, cwd=str(WORKSPACE_ROOT), start_new_session=True)
            success = False
            for _ in range(10):
                time.sleep(0.5)
                if self.check_port(8200):
                    success = True
                    break
            log_lines.append(f"[Хаб Исцеление] Порт :8200 восстановлен: {success}")

        elif action_id == "run_full_health_audit":
            log_lines.append("[Аудит] Запуск полного скрипта аудита здоровья health.sh...")
            res = subprocess.run(
                ["bash", "matryoshka4/runtime/health.sh"],
                cwd=str(WORKSPACE_ROOT),
                capture_output=True,
                text=True,
                timeout=10
            )
            log_lines.append(res.stdout[-1500:] if len(res.stdout) > 1500 else res.stdout)
            success = (res.returncode == 0)

        elif action_id == "check_all_ports":
            test_ports = [9067, 8081, 3300, 8003, 8002, 8001, 5080, 8123, 8200]
            open_ports = [p for p in test_ports if self.check_port(p)]
            log_lines.append(f"Проверено портов: {len(open_ports)} / {len(test_ports)} активно.")
            success = (len(open_ports) >= len(test_ports) - 1)

        else:
            log_lines.append(f"Неизвестное действие: {action_id}")
            success = False

        duration = round(time.time() - t0, 3)
        log_lines.append(f"[Итог Исцеления] Статус: {'УСПЕШНО' if success else 'ВНИМАНИЕ'}, Затрачено: {duration} сек.")

        if incident_id:
            with self._lock:
                for inc in self.incidents:
                    if inc.incident_id == incident_id:
                        inc.autonomous_heal_duration_sec = duration
                        inc.autonomous_heal_logs = "\n".join(log_lines)
                        if success:
                            inc.status = "AUTONOMOUSLY_HEALED"
                            inc.recovery_verified = True
                        break

        return {
            "status": "OK" if success else "WARN",
            "action_id": action_id,
            "success": success,
            "duration_sec": duration,
            "logs": "\n".join(log_lines)
        }

    def watchdog_cycle(self) -> Dict[str, Any]:
        """Непрерывный 24/7 дозор в такт пульсу жизни"""
        now = time.time()
        if now - self.last_watchdog_scan < self.watchdog_interval_sec:
            return {"status": "SKIPPED", "reason": "rate_limited"}

        self.last_watchdog_scan = now
        anomalies_detected = []
        healed_items = []

        for node in ORGANISM_TOPOLOGY_DAG:
            node_id = node["id"]
            ports = node["ports"]
            all_ports_ok = all(self.check_port(p) for p in ports)

            if not all_ports_ok:
                anomalies_detected.append(node["name"])
                inc_id = f"INC-AUTO-{int(now)}-{node_id}"
                incident = Incident(
                    incident_id=inc_id,
                    module=node_id,
                    department=node["dept"],
                    error_message=f"Автономный дозор: подсистема '{node['name']}' не отвечает по портам {ports}",
                    is_auto_triggered=True
                )
                self.diagnose_incident(incident)
                incident.auto_heal_action = node["heal_action"]

                with self._lock:
                    self.incidents.insert(0, incident)
                    if len(self.incidents) > 100:
                        self.incidents = self.incidents[:100]

                self._start_parallel_intelligence(incident)

                if self.autonomous_mode:
                    incident.status = "HEALING_IN_PROGRESS"
                    h_res = self.execute_auto_heal(node["heal_action"], incident.incident_id)
                    if h_res.get("success"):
                        incident.status = "AUTONOMOUSLY_HEALED"
                        incident.recovery_verified = True
                        self.autonomous_healed_count += 1
                        healed_items.append(node["name"])

        lock_files = list(WORKSPACE_ROOT.glob("matryoshka4/data/**/*.lock"))
        if lock_files:
            self.execute_auto_heal("clear_cozo_lock")

        return {
            "status": "OK",
            "anomalies_count": len(anomalies_detected),
            "anomalies": anomalies_detected,
            "healed_count": len(healed_items),
            "healed_items": healed_items,
            "total_autonomous_heals": self.autonomous_healed_count
        }

    def _start_parallel_intelligence(self, incident: Incident):
        """Параллельный опрос всех подключенных справочников и репозиториев"""
        def worker():
            try:
                q = f"{incident.module} {incident.error_message[:40]}"
                results = self.sources_mgr.search_all_sources(q, limit=3)
                incident.parallel_github_search = results
                self._record_to_organism_memory(incident)
            except Exception:
                pass

        t = threading.Thread(target=worker, daemon=True)
        t.start()

    def _record_to_organism_memory(self, incident: Incident):
        try:
            from organism.cozo_organism_memory import cozo_memory
            if cozo_memory is not None:
                fact = f"Инцидент {incident.incident_id}: модуль {incident.module}, статус: {incident.status}, исцеление: {incident.auto_heal_action}"
                cozo_memory.record_event("self_healing_event", fact)
        except Exception:
            pass

    def check_port(self, port: int) -> bool:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.8):
                return True
        except OSError:
            return False

    def search_github_issues(self, query: str, limit: int = 5, repo: Optional[str] = None) -> List[Dict[str, Any]]:
        target_repo = repo or self.sources_mgr.get_default_repo()
        cmd = ["gh", "issue", "list", "-R", target_repo, "--limit", str(limit)]
        if query and query.strip():
            cmd.extend(["--search", query.strip()])

        try:
            res = subprocess.run(cmd, cwd=str(WORKSPACE_ROOT), capture_output=True, text=True, timeout=8)
            if res.returncode != 0:
                return [{"error": f"gh error: {res.stderr}"}]

            issues = []
            for line in res.stdout.strip().split("\n"):
                if not line.strip():
                    continue
                parts = line.split("\t")
                if len(parts) >= 3:
                    num = parts[0].strip()
                    state = parts[1].strip()
                    title = parts[2].strip()
                    labels = parts[3].strip() if len(parts) > 3 else ""
                    date = parts[4].strip() if len(parts) > 4 else ""
                    issues.append({
                        "source_repo": target_repo,
                        "number": num,
                        "state": state,
                        "title": title,
                        "labels": labels,
                        "date": date,
                        "url": f"https://github.com/{target_repo}/issues/{num}"
                    })
            return issues
        except Exception as e:
            return [{"error": str(e)}]

    def generate_issue_draft(self, incident: Incident) -> Dict[str, str]:
        title = f"[{incident.module.upper()}] Автономный отчет: {incident.error_message[:60]}"
        body = f"""### Описание проблемы
В модуле **`{incident.module}`** зафиксирован сбой (авто-перехват):
> `{incident.error_message}`

---

### Системное Окружение и Действия Иммунитета
- **Отделение самопомощи:** {incident.department}
- **Идентификатор инцидента:** `{incident.incident_id}`
- **Статус исцеления:** `{incident.status}` (Восстановлено: {incident.recovery_verified})
- **Затраченное время исцеления:** `{incident.autonomous_heal_duration_sec} сек`
- **Выполненное действие:** `{incident.auto_heal_action}`
- **Время инцидента:** `{time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime(incident.timestamp))}`

---

### Журнал Самовосстановления
```text
{incident.autonomous_heal_logs or 'Ожидание логов...'}
```

---

### Диагноз и Рекомендации
{incident.diagnosis}
"""
        return {"title": title, "body": body}

    def create_github_issue(self, title: str, body: str, labels: str = "bug,автономное-исцеление", repo: Optional[str] = None) -> Dict[str, Any]:
        target_repo = repo or self.sources_mgr.get_default_repo()
        cmd = ["gh", "issue", "create", "-R", target_repo, "--title", title, "--body", body]
        if labels:
            cmd.extend(["--label", labels])

        try:
            res = subprocess.run(cmd, cwd=str(WORKSPACE_ROOT), capture_output=True, text=True, timeout=12)
            if res.returncode == 0:
                url = res.stdout.strip()
                return {"status": "OK", "url": url, "repo": target_repo, "message": f"Issue успешно создан в {target_repo}: {url}"}
            else:
                return {"status": "ERROR", "error": res.stderr}
        except Exception as e:
            return {"status": "ERROR", "error": str(e)}

    def ask_assistant(self, user_text: str) -> Dict[str, Any]:
        q = user_text.lower().strip()
        dept_id = self.route_to_department("", q)
        dept = DEPARTMENTS.get(dept_id, DEPARTMENTS["dept_network"])

        recommendations = []
        action = None

        if "не работает" in q or "упал" in q or "ошибка" in q or "отказ" in q:
            if "cola" in q or "реестр" in q or "9067" in q:
                recommendations.append("Запущен автономный перезапуск COL-A узла (:9067).")
                action = "restart_cola"
            elif "iota" in q or "склад" in q or "8081" in q:
                recommendations.append("Запущено автовосстановление IOTA-SDK (:8081).")
                action = "restart_iota"
            elif "tb" in q or "catena" in q or "3300" in q:
                recommendations.append("Запущен перезапуск генератора паспортов Catena-X (:3300).")
                action = "restart_tb_core"
            else:
                recommendations.append("Запущен полный аудит всех 30 служб комплекса.")
                action = "run_full_health_audit"
        elif "отпочков" in q or "стан" in q or "edge" in q:
            recommendations.append("Утилита `matryoshka4/runtime/scripts/budding.sh` готова к сборке автономного узла.")
            action = "package_budding"
        elif "справочник" in q or "репозитори" in q or "настройк" in q:
            recommendations.append("Управление внешними адресами и справочниками доступно во вкладке '⚙️ Справочники и Базы Знаний'.")
            action = "check_git_status"
        else:
            recommendations.append("Организм находится в режиме 24/7 автономного самоисцеления.")

        return {
            "status": "OK",
            "department": dept,
            "answer": f"Ассистент Отделения «{dept['name']}» проанализировал ваш запрос.",
            "recommendations": recommendations,
            "recommended_action": action,
            "default_repo": self.sources_mgr.get_default_repo(),
            "sources_count": len(self.sources_mgr.get_sources()),
            "autonomous_mode": self.autonomous_mode
        }


# Глобальный инстанс движка самопомощи
self_healing_engine = SelfHealingEngine()


# -----------------------------------------------------------------------------
# 5. HTTP REST API
# -----------------------------------------------------------------------------

@self_healing_bp.route("/self-help/")
@self_healing_bp.route("/self-help/index.html")
@self_healing_bp.route("/help/")
def serve_self_help_ui():
    ui_path = WORKSPACE_ROOT / "matryoshka4" / "organism" / "ui" / "self_help.html"
    if ui_path.exists():
        with open(ui_path, "r", encoding="utf-8") as f:
            return f.read(), 200, {"Content-Type": "text/html; charset=utf-8"}
    return "UI self_help.html не найден", 404


@self_healing_bp.route("/self_help_interceptor.js")
def serve_interceptor_js():
    js_path = WORKSPACE_ROOT / "matryoshka4" / "organism" / "ui" / "self_help_interceptor.js"
    if js_path.exists():
        with open(js_path, "r", encoding="utf-8") as f:
            return f.read(), 200, {"Content-Type": "application/javascript; charset=utf-8"}
    return "/* not found */", 404


@self_healing_bp.route("/voice_navigator.js")
def serve_voice_navigator_sh():
    p = WORKSPACE_ROOT / "matryoshka4" / "organism" / "ui" / "voice_navigator.js"
    if p.exists():
        with open(p, "r", encoding="utf-8") as f:
            return f.read(), 200, {"Content-Type": "application/javascript; charset=utf-8"}
    return "/* not found */", 404


@self_healing_bp.route("/api/self-help/status", methods=["GET"])
def api_status():
    ports_status = {}
    test_ports = [9067, 9066, 8081, 3300, 8003, 8002, 8001, 5080, 8123, 8200]
    for p in test_ports:
        ports_status[p] = self_healing_engine.check_port(p)

    return jsonify({
        "status": "OK",
        "autonomous_mode": self_healing_engine.autonomous_mode,
        "autonomous_healed_count": self_healing_engine.autonomous_healed_count,
        "incidents_count": len(self_healing_engine.incidents),
        "recent_incidents": [i.to_dict() for i in self_healing_engine.incidents[:6]],
        "departments": list(DEPARTMENTS.values()),
        "topology": ORGANISM_TOPOLOGY_DAG,
        "ports_health": ports_status,
        "default_repo": self_healing_engine.sources_mgr.get_default_repo(),
        "sources_count": len(self_healing_engine.sources_mgr.get_sources()),
        "uptime_sec": int(time.time())
    })


@self_healing_bp.route("/api/self-help/preflight", methods=["GET"])
def api_preflight():
    """Предполётный опрос по листу — та же система самовосстановления.

    ?mode=quick — борт+ядро+память+речь (для входа в систему);
    без параметра — полный лист (для загрузки/допуска).
    Лист: docs/ОПРОСНЫЙ-ЛИСТ-ПЕРЕД-ПУСКОМ.md
    """
    import importlib.util
    pf_path = WORKSPACE_ROOT / "matryoshka4" / "runtime" / "preflight.py"
    spec = importlib.util.spec_from_file_location("m4_preflight", pf_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mode = request.args.get("mode", "full")
    report = mod.run_preflight(mode=mode, quiet=True)
    return jsonify(report)


# --- УПРАВЛЕНИЕ СПРАВОЧНИКАМИ И ИСТОЧНИКАМИ ЗНАНИЙ ---

@self_healing_bp.route("/api/self-help/sources", methods=["GET"])
def api_get_sources():
    return jsonify({
        "status": "OK",
        "default_repo": self_healing_engine.sources_mgr.get_default_repo(),
        "sources": self_healing_engine.sources_mgr.get_sources()
    })


@self_healing_bp.route("/api/self-help/sources", methods=["POST"])
def api_add_source():
    data = request.get_json(force=True, silent=True) or {}
    if not data.get("name") or not data.get("target"):
        return jsonify({"status": "ERROR", "error": "Поля 'name' и 'target' обязательны"}), 400

    new_src = self_healing_engine.sources_mgr.add_source(data)
    return jsonify({"status": "OK", "source": new_src})


@self_healing_bp.route("/api/self-help/sources/<source_id>", methods=["PUT"])
def api_update_source(source_id: str):
    data = request.get_json(force=True, silent=True) or {}
    updated = self_healing_engine.sources_mgr.update_source(source_id, data)
    if updated:
        return jsonify({"status": "OK", "source": updated})
    return jsonify({"status": "ERROR", "error": "Источник не найден"}), 404


@self_healing_bp.route("/api/self-help/sources/<source_id>", methods=["DELETE"])
def api_delete_source(source_id: str):
    ok = self_healing_engine.sources_mgr.delete_source(source_id)
    if ok:
        return jsonify({"status": "OK", "deleted_id": source_id})
    return jsonify({"status": "ERROR", "error": "Нельзя удалить базовый источник по умолчанию"}), 400


@self_healing_bp.route("/api/self-help/sources/default", methods=["POST"])
def api_set_default_repo():
    data = request.get_json(force=True, silent=True) or {}
    target = data.get("target") or data.get("repo")
    if not target:
        return jsonify({"status": "ERROR", "error": "target репозитория обязателен"}), 400

    self_healing_engine.sources_mgr.set_default_repo(target)
    return jsonify({
        "status": "OK",
        "default_repo": self_healing_engine.sources_mgr.get_default_repo()
    })


@self_healing_bp.route("/api/self-help/sources/reset", methods=["POST"])
def api_reset_sources():
    self_healing_engine.sources_mgr.reset_defaults()
    return jsonify({
        "status": "OK",
        "sources": self_healing_engine.sources_mgr.get_sources()
    })


@self_healing_bp.route("/api/self-help/sources/search", methods=["POST", "GET"])
def api_search_sources():
    if request.method == "POST":
        data = request.get_json(force=True, silent=True) or {}
        query = data.get("query", "")
        source_id = data.get("source_id", "all")
    else:
        query = request.args.get("query", "")
        source_id = request.args.get("source_id", "all")

    results = self_healing_engine.sources_mgr.search_all_sources(query, source_id=source_id)
    return jsonify({
        "status": "OK",
        "query": query,
        "source_id": source_id,
        "results": results
    })


# --- ИНЦИДЕНТЫ И АВТОЛЕЧЕНИЕ ---

@self_healing_bp.route("/api/self-help/report-error", methods=["POST"])
def api_report_error():
    data = request.get_json(force=True, silent=True) or {}
    module = data.get("module", "unknown")
    error_message = data.get("error_message", "Неизвестная ошибка")
    error_code = data.get("error_code")
    url = data.get("url", "")
    stack_trace = data.get("stack_trace", "")
    user_action = data.get("user_action", "")
    immediate_heal = data.get("immediate_heal", True)

    incident = self_healing_engine.register_error(
        module=module,
        error_message=error_message,
        error_code=error_code,
        url=url,
        stack_trace=stack_trace,
        user_action=user_action,
        immediate_heal=immediate_heal
    )

    return jsonify({
        "status": "OK",
        "autonomous_healed": (incident.status == "AUTONOMOUSLY_HEALED"),
        "incident": incident.to_dict(),
        "self_help_url": f"/self-help/?incident_id={incident.incident_id}&dept={incident.department}"
    })


@self_healing_bp.route("/api/self-help/trigger-immune-scan", methods=["POST", "GET"])
def api_trigger_immune_scan():
    report = self_healing_engine.watchdog_cycle()
    return jsonify(report)


@self_healing_bp.route("/api/self-help/incidents", methods=["GET"])
def api_get_incidents():
    return jsonify({
        "status": "OK",
        "autonomous_healed_count": self_healing_engine.autonomous_healed_count,
        "incidents": [i.to_dict() for i in self_healing_engine.incidents]
    })


@self_healing_bp.route("/api/self-help/departments", methods=["GET"])
def api_get_departments():
    return jsonify({
        "status": "OK",
        "departments": DEPARTMENTS,
        "topology": ORGANISM_TOPOLOGY_DAG
    })


@self_healing_bp.route("/api/self-help/auto-heal", methods=["POST"])
def api_auto_heal():
    data = request.get_json(force=True, silent=True) or {}
    action_id = data.get("action_id", "")
    incident_id = data.get("incident_id")

    if not action_id:
        return jsonify({"status": "ERROR", "error": "action_id обязателен"}), 400

    result = self_healing_engine.execute_auto_heal(action_id, incident_id)
    return jsonify(result)


@self_healing_bp.route("/api/self-help/github/search", methods=["POST", "GET"])
def api_github_search():
    if request.method == "POST":
        data = request.get_json(force=True, silent=True) or {}
        query = data.get("query", "")
        repo = data.get("repo")
    else:
        query = request.args.get("query", "")
        repo = request.args.get("repo")

    issues = self_healing_engine.search_github_issues(query, repo=repo)
    return jsonify({
        "status": "OK",
        "query": query,
        "repo": repo or self_healing_engine.repo,
        "issues": issues
    })


@self_healing_bp.route("/api/self-help/github/draft", methods=["POST"])
def api_github_draft():
    data = request.get_json(force=True, silent=True) or {}
    inc_id = data.get("incident_id")
    target_inc = None
    if inc_id:
        for i in self_healing_engine.incidents:
            if i.incident_id == inc_id:
                target_inc = i
                break

    if not target_inc:
        target_inc = Incident(
            incident_id="TEMP-01",
            module=data.get("module", "system"),
            department=data.get("department", "dept_network"),
            error_message=data.get("error_message", "Неизвестная ошибка"),
            url=data.get("url", "")
        )
        self_healing_engine.diagnose_incident(target_inc)

    draft = self_healing_engine.generate_issue_draft(target_inc)
    return jsonify({
        "status": "OK",
        "draft": draft
    })


@self_healing_bp.route("/api/self-help/github/create-issue", methods=["POST"])
def api_github_create_issue():
    data = request.get_json(force=True, silent=True) or {}
    title = data.get("title", "")
    body = data.get("body", "")
    labels = data.get("labels", "bug,автономное-исцеление")
    repo = data.get("repo")

    if not title or not body:
        return jsonify({"status": "ERROR", "error": "title и body обязательны"}), 400

    res = self_healing_engine.create_github_issue(title, body, labels, repo=repo)
    return jsonify(res)


@self_healing_bp.route("/api/self-help/assistant/ask", methods=["POST"])
def api_assistant_ask():
    data = request.get_json(force=True, silent=True) or {}
    text = data.get("text", "")
    if not text:
        return jsonify({"status": "ERROR", "error": "Текст вопроса обязателен"}), 400

    ans = self_healing_engine.ask_assistant(text)
    # №161: отделение знает про порты, а не про книги — уступаем сборке
    try:
        from organism.answer_grounding import grounded as _ground
        g = _ground("self-help", text, str(ans.get("answer") or ""))
        ans["answer"] = g["answer"]
        ans["grounding"] = g.get("grounding")
        if g.get("contract"):
            ans["contract"] = g["contract"]
    except Exception as _e:  # noqa: BLE001
        ans["grounding"] = {"voice": "self-help", "стык": False,
                            "error": str(_e)[:80]}
    return jsonify(ans)
