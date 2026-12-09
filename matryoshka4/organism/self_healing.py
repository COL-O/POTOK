#!/usr/bin/env python3
"""
self_healing.py — Штаб Самопомощи и Иммунного Исцеления Организма МАТРЁШКА-4.0 (:8003).

Реализует:
1. Автоматический перехват и сбор контекста ошибок (Error Telemetry, Stacktrace, Env).
2. Маршрутизацию по специализированным отделам самопомощи:
   - COL-A (СОЛА) & Доверенный Реестр DLT
   - IOTA-SDK ERP & Производственный Склад
   - tb-core Catena-X AAS & Техкарты OSE
   - Живой Организм, CozoDB & ClickHouse
   - Сетевые Службы & Порты (30 служб)
   - GitHub Инженер & MCP Интеграция (Issues, Discussions, PRs)
3. Автоматическое исцеление (Auto-Heal Engine: перезапуск демонов, очистка lock-файлов, сброс портов).
4. Локальную базу знаний и симптомов (работает 100% автономно без интернета).
5. GitHub-ассистента через GitHub CLI (`gh`):
   - Поиск существующих решений в репозитории COL-O/POTOK.
   - Оформление стандартизированных технических багрепортов.
   - Создание Issue на GitHub в один клик.
6. Интерактивный диалоговый ассистент технической поддержки на естественном языке.
"""

import os
import sys
import time
import json
import socket
import subprocess
from pathlib import Path
from typing import Dict, List, Any, Optional
from flask import Blueprint, request, jsonify, render_template_string, Response

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent

self_healing_bp = Blueprint("self_healing", __name__)

# -----------------------------------------------------------------------------
# 1. СТРУКТУРЫ ДАННЫХ И ХРАНИЛИЩЕ ИНЦИДЕНТОВ
# -----------------------------------------------------------------------------

class Incident:
    def __init__(self, incident_id: str, module: str, department: str,
                 error_message: str, error_code: Optional[int] = None,
                 url: str = "", stack_trace: str = "", user_action: str = ""):
        self.incident_id = incident_id
        self.timestamp = int(time.time())
        self.module = module
        self.department = department
        self.error_message = error_message
        self.error_code = error_code
        self.url = url
        self.stack_trace = stack_trace
        self.user_action = user_action
        self.status = "NEW"  # NEW, ANALYZING, AUTO_HEALED, ESCALATED_GITHUB, RESOLVED
        self.diagnosis = ""
        self.suggested_fix = ""
        self.auto_heal_action = ""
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
            "status": self.status,
            "diagnosis": self.diagnosis,
            "suggested_fix": self.suggested_fix,
            "auto_heal_action": self.auto_heal_action,
            "github_issue_url": self.github_issue_url,
        }

# -----------------------------------------------------------------------------
# 2. ОТДЕЛЫ САМОПОМОЩИ И БАЗА ЗНАНИЙ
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

# -----------------------------------------------------------------------------
# 3. ДВИЖОК ДИАГНОСТИКИ И САМОИСЦЕЛЕНИЯ (SELF-HEALING ENGINE)
# -----------------------------------------------------------------------------

class SelfHealingEngine:
    def __init__(self):
        self.incidents: List[Incident] = []
        self.incident_counter = 1
        self.repo = "COL-O/POTOK"
        self._init_mock_incidents()

    def _init_mock_incidents(self):
        # Базовый пример для заполнения журнала
        pass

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
                       url: str = "", stack_trace: str = "", user_action: str = "") -> Incident:
        dept_id = self.route_to_department(module, error_message)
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
            user_action=user_action
        )

        # Диагностика и рецепт решения
        self.diagnose_incident(incident)

        self.incidents.insert(0, incident)
        # Ограничение истории 100 записями
        if len(self.incidents) > 100:
            self.incidents = self.incidents[:100]

        return incident

    def diagnose_incident(self, inc: Incident):
        msg = inc.error_message.lower()
        dept = inc.department

        if "connection refused" in msg or "econnrefused" in msg or inc.error_code in [502, 503]:
            if dept == "dept_cola":
                inc.diagnosis = "Сервер доверенного реестра COL-A (:9067) не запущен или упал."
                inc.suggested_fix = "Запустите или перезапустите узел COL-A через бинарник cola-node."
                inc.auto_heal_action = "restart_cola"
            elif dept == "dept_iota":
                inc.diagnosis = "Сервер IOTA-SDK ERP (:8081) не отвечает по HTTP."
                inc.suggested_fix = "Перезапустите демон iota-server."
                inc.auto_heal_action = "restart_iota"
            elif dept == "dept_tb":
                inc.diagnosis = "Служба Catena-X tb-core (:3300) не слушает сетевой порт."
                inc.suggested_fix = "Запустите бинарный сервер tb-core."
                inc.auto_heal_action = "restart_tb_core"
            else:
                inc.diagnosis = "Сетевой сервис не слушает требуемый порт."
                inc.suggested_fix = "Проведите полный аудит портов и перезапустите упавшие службы."
                inc.auto_heal_action = "run_full_health_audit"
        elif "locked" in msg or "sqlite busy" in msg:
            inc.diagnosis = "Файл базы данных заблокирован параллельной операцией (Lock contention)."
            inc.suggested_fix = "Освободите устаревшие файловые дескрипторы и снимите lock-файлы."
            inc.auto_heal_action = "clear_cozo_lock"
        elif "budding" in msg or "delta" in msg:
            inc.diagnosis = "Сбой цикла автономного отпочковывания или рассинхронизация дельты с материнским узлом."
            inc.suggested_fix = "Проверьте валидность JSON пакета и контрольную сумму Ed25519."
            inc.auto_heal_action = "package_budding"
        else:
            inc.diagnosis = f"Зафиксирован функциональный сбой в модуле '{inc.module}'."
            inc.suggested_fix = "Рекомендуется проверить системные журналы, поискать решение в закрытых Issues на GitHub или сгенерировать автоматический тикет."
            inc.auto_heal_action = "search_github_issues"

    def execute_auto_heal(self, action_id: str, incident_id: Optional[str] = None) -> Dict[str, Any]:
        """Исполнение действия иммунного самоисцеления"""
        t0 = time.time()
        log_lines = []
        success = False

        if action_id == "restart_cola":
            log_lines.append("[Самоисцеление] Проверка бинарного файла COL-A...")
            cola_bin = WORKSPACE_ROOT / "matryoshka4" / "erp" / "cola" / "cola-node"
            if not cola_bin.exists():
                subprocess.run(
                    ["go", "build", "-o", str(cola_bin), "matryoshka4/erp/cola/*.go"],
                    cwd=str(WORKSPACE_ROOT),
                    capture_output=True,
                    text=True
                )
            subprocess.run(["pkill", "-f", "cola-node"], capture_output=True)
            time.sleep(0.5)
            cmd = f"./matryoshka4/erp/cola/cola-node -node 0 -port 9067 -p2p 9066 > /tmp/cola_autoheal.log 2>&1 &"
            os.system(cmd)
            time.sleep(1.0)
            success = self.check_port(9067)
            log_lines.append(f"[Самоисцеление] Порт :9067 активен: {success}")

        elif action_id == "restart_iota":
            log_lines.append("[Самоисцеление] Перезапуск службы IOTA-SDK (:8081)...")
            iota_bin = WORKSPACE_ROOT / "matryoshka4" / "erp" / "iota" / "bin" / "iota-server"
            subprocess.run(["pkill", "-f", "iota-server"], capture_output=True)
            time.sleep(0.5)
            cmd = f"{iota_bin} -port 8081 -data matryoshka4/data/iota -cola http://127.0.0.1:9067 > /tmp/iota_autoheal.log 2>&1 &"
            os.system(cmd)
            time.sleep(1.0)
            success = self.check_port(8081)
            log_lines.append(f"[Самоисцеление] Порт :8081 активен: {success}")

        elif action_id == "restart_tb_core":
            log_lines.append("[Самоисцеление] Перезапуск микросервиса tb-core (:3300)...")
            tb_bin = WORKSPACE_ROOT / "matryoshka4" / "erp" / "tb-core" / "tb-core"
            subprocess.run(["pkill", "-f", "tb-core"], capture_output=True)
            time.sleep(0.5)
            cmd = f"PORT=3300 {tb_bin} > /tmp/tb_core_autoheal.log 2>&1 &"
            os.system(cmd)
            time.sleep(1.0)
            success = self.check_port(3300)
            log_lines.append(f"[Самоисцеление] Порт :3300 активен: {success}")

        elif action_id == "run_full_health_audit":
            log_lines.append("[Самоисцеление] Запуск полного аудита здоровья комплекса health.sh...")
            res = subprocess.run(
                ["bash", "matryoshka4/runtime/health.sh"],
                cwd=str(WORKSPACE_ROOT),
                capture_output=True,
                text=True,
                timeout=10
            )
            log_lines.append(res.stdout[-1500:] if len(res.stdout) > 1500 else res.stdout)
            success = (res.returncode == 0)

        elif action_id == "clear_cozo_lock":
            log_lines.append("[Самоисцеление] Проверка и сброс блокировок баз данных...")
            lock_files = list(WORKSPACE_ROOT.glob("matryoshka4/data/**/*.lock"))
            for lf in lock_files:
                try:
                    lf.unlink()
                    log_lines.append(f"Удален lock-файл: {lf.name}")
                except Exception as e:
                    log_lines.append(f"Ошибка удаления {lf.name}: {e}")
            success = True

        else:
            log_lines.append(f"[Самоисцеление] Неизвестное действие: {action_id}")
            success = False

        duration = round(time.time() - t0, 3)

        if incident_id:
            for inc in self.incidents:
                if inc.incident_id == incident_id:
                    if success:
                        inc.status = "AUTO_HEALED"
                    break

        return {
            "status": "OK" if success else "WARN",
            "action_id": action_id,
            "success": success,
            "duration_sec": duration,
            "logs": "\n".join(log_lines)
        }

    def check_port(self, port: int) -> bool:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1.0):
                return True
        except OSError:
            return False

    # -------------------------------------------------------------------------
    # GITHUB INTELLIGENCE VIA CLI (gh)
    # -------------------------------------------------------------------------

    def search_github_issues(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """Поиск похожих проблем в GitHub репозитории COL-O/POTOK"""
        cmd = ["gh", "issue", "list", "-R", self.repo, "--limit", str(limit)]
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
                        "number": num,
                        "state": state,
                        "title": title,
                        "labels": labels,
                        "date": date,
                        "url": f"https://github.com/{self.repo}/issues/{num}"
                    })
            return issues
        except Exception as e:
            return [{"error": str(e)}]

    def generate_issue_draft(self, incident: Incident) -> Dict[str, str]:
        """Генерация структурированного технического багрепорта для GitHub"""
        title = f"[{incident.module.upper()}] Сбой: {incident.error_message[:60]}"
        body = f"""### Описание проблемы
В модуле **`{incident.module}`** зафиксирован сбой во время выполнения операции:
> `{incident.error_message}`

---

### Системное Окружение комплекса МАТРЁШКА-4.0
- **Отделение самопомощи:** {incident.department}
- **Идентификатор инцидента:** `{incident.incident_id}`
- **URL эндпоинта:** `{incident.url or 'Н/Д'}`
- **Код ошибки:** `{incident.error_code or 'Н/Д'}`
- **Время инцидента:** `{time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime(incident.timestamp))}`

---

### Стектрейс и диагностический вывод
```text
{incident.stack_trace or incident.error_message}
```

---

### Диагноз и предположительная причина
{incident.diagnosis or 'Требуется экспертный анализ разработчиков модуля.'}

### Предложенные шаги устранения
{incident.suggested_fix or 'Выполнить диагностику портов и перезапуск службы.'}
"""
        return {"title": title, "body": body}

    def create_github_issue(self, title: str, body: str, labels: str = "bug,самопомощь") -> Dict[str, Any]:
        """Создание Issue на GitHub через gh CLI"""
        cmd = ["gh", "issue", "create", "-R", self.repo, "--title", title, "--body", body]
        if labels:
            cmd.extend(["--label", labels])

        try:
            res = subprocess.run(cmd, cwd=str(WORKSPACE_ROOT), capture_output=True, text=True, timeout=12)
            if res.returncode == 0:
                url = res.stdout.strip()
                return {"status": "OK", "url": url, "message": f"Issue успешно создан: {url}"}
            else:
                return {"status": "ERROR", "error": res.stderr}
        except Exception as e:
            return {"status": "ERROR", "error": str(e)}

    # -------------------------------------------------------------------------
    # ИИ-АССИСТЕНТ ТЕХПОДДЕРЖКИ (NATURAL LANGUAGE ADVISOR)
    # -------------------------------------------------------------------------

    def ask_assistant(self, user_text: str) -> Dict[str, Any]:
        q = user_text.lower().strip()
        dept_id = self.route_to_department("", q)
        dept = DEPARTMENTS.get(dept_id, DEPARTMENTS["dept_network"])

        recommendations = []
        action = None

        if "не работает" in q or "упал" in q or "ошибка" in q or "отказ" in q:
            if "cola" in q or "реестр" in q or "9067" in q:
                recommendations.append("Проверьте статус ноды COL-A через `GET /api/v1/cola/status`.")
                recommendations.append("При необходимости перезапустите процесс через кнопку самоисцеления.")
                action = "restart_cola"
            elif "iota" in q or "склад" in q or "8081" in q:
                recommendations.append("Убедитесь, что демон iota-server запущен и соединен со складом.")
                action = "restart_iota"
            elif "tb" in q or "catena" in q or "3300" in q:
                recommendations.append("Проверьте генератор паспортов Catena-X AAS на порту :3300.")
                action = "restart_tb_core"
            else:
                recommendations.append("Запустите общий скрипт аудита `health.sh` для выявления упавших портов.")
                action = "run_full_health_audit"
        elif "отпочков" in q or "стан" in q or "edge" in q:
            recommendations.append("Для отпочковывания автономного узла используйте утилиту `matryoshka4/runtime/scripts/budding.sh`.")
            recommendations.append("Сгенерируйте пакет `package <device_name>`, скопируйте на устройство и запустите.")
            action = "package_budding"
        elif "github" in q or "тикет" in q or "issue" in q:
            recommendations.append("Используйте интеграцию с GitHub CLI для поиска аналогичных закрытых проблем.")
            action = "search_github_issues"
        else:
            recommendations.append("Опишите возникшую ошибку или укажите модуль, и модуль самопомощи запустит адресную диагностику.")

        return {
            "status": "OK",
            "department": dept,
            "answer": f"Ассистент Отделения «{dept['name']}» проанализировал ваш запрос.",
            "recommendations": recommendations,
            "recommended_action": action
        }


# Глобальный инстанс движка самопомощи
self_healing_engine = SelfHealingEngine()


# -----------------------------------------------------------------------------
# 4. HTTP REST API И МАРШРУТЫ БЭКЕНДА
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


@self_healing_bp.route("/api/self-help/status", methods=["GET"])
def api_status():
    ports_status = {}
    test_ports = [9067, 9066, 8081, 3300, 8003, 8002, 8001, 5080, 8123, 8200]
    for p in test_ports:
        ports_status[p] = self_healing_engine.check_port(p)

    return jsonify({
        "status": "OK",
        "incidents_count": len(self_healing_engine.incidents),
        "recent_incidents": [i.to_dict() for i in self_healing_engine.incidents[:5]],
        "departments": list(DEPARTMENTS.values()),
        "ports_health": ports_status,
        "github_repo": self_healing_engine.repo,
        "uptime_sec": int(time.time())
    })


@self_healing_bp.route("/api/self-help/report-error", methods=["POST"])
def api_report_error():
    data = request.get_json(force=True, silent=True) or {}
    module = data.get("module", "unknown")
    error_message = data.get("error_message", "Неизвестная ошибка")
    error_code = data.get("error_code")
    url = data.get("url", "")
    stack_trace = data.get("stack_trace", "")
    user_action = data.get("user_action", "")

    incident = self_healing_engine.register_error(
        module=module,
        error_message=error_message,
        error_code=error_code,
        url=url,
        stack_trace=stack_trace,
        user_action=user_action
    )

    return jsonify({
        "status": "OK",
        "incident": incident.to_dict(),
        "self_help_url": f"/self-help/?incident_id={incident.incident_id}&dept={incident.department}"
    })


@self_healing_bp.route("/api/self-help/incidents", methods=["GET"])
def api_get_incidents():
    return jsonify({
        "status": "OK",
        "incidents": [i.to_dict() for i in self_healing_engine.incidents]
    })


@self_healing_bp.route("/api/self-help/departments", methods=["GET"])
def api_get_departments():
    return jsonify({
        "status": "OK",
        "departments": DEPARTMENTS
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
    else:
        query = request.args.get("query", "")

    issues = self_healing_engine.search_github_issues(query)
    return jsonify({
        "status": "OK",
        "query": query,
        "repo": self_healing_engine.repo,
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
    labels = data.get("labels", "bug,самопомощь")

    if not title or not body:
        return jsonify({"status": "ERROR", "error": "title и body обязательны"}), 400

    res = self_healing_engine.create_github_issue(title, body, labels)
    return jsonify(res)


@self_healing_bp.route("/api/self-help/assistant/ask", methods=["POST"])
def api_assistant_ask():
    data = request.get_json(force=True, silent=True) or {}
    text = data.get("text", "")
    if not text:
        return jsonify({"status": "ERROR", "error": "Текст вопроса обязателен"}), 400

    ans = self_healing_engine.ask_assistant(text)
    return jsonify(ans)
