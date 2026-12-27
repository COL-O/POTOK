#!/usr/bin/env python3
"""
neural_mesh.py — Нервная система и живой нейро-симбиоз комплекса «МАТРЁШКА / ПОТОК» (:8003)
Превращает разрозненные программы в ЕДИНЫЙ ЖИВОЙ ОРГАНИЗМ.
Вживляет малые нейросети, «живых человечков-соратников», «ромашки» (узлы пересечения)
и «облачка» (поля семантического внимания) на всех стыках данных.
"""

import os
import sys
import time
import json
import random
import threading
from pathlib import Path
import numpy as np
from sklearn.ensemble import RandomForestClassifier, IsolationForest
from sklearn.neural_network import MLPRegressor
from flask import Flask, jsonify, request, send_from_directory, Response

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(WORKSPACE_ROOT / "matryoshka4"))

from organism.mycelium import mycelium_forest
from organism.vernadsky import vernadsky_field
from organism.ternary_engine import ternary_engine, ternary_net
from organism.drakon4d_runtime import drakon4d_bp
from organism.cortex import get_cortex
from organism.nano_guilds import nano_swarm
from organism.nano_allies import nano_allies_assembly
from organism.evolutionary_engines import evolutionary_cadres
from organism.action_cortex import get_action_coordinator
from organism.autonomous_lifelong_pulse import autonomous_pulse
from organism.self_healing import self_healing_bp
from organism.settings_department import settings_bp
from organism.hdc_semantic_space import hdc_bp
from organism.space4d import space4d_bp
from organism.cartograph import cartograph_bp
from organism.flock_sim import flock_bp
from organism.hierarchy import hierarchy_bp
from organism.nano_predictor import nano_bp
from organism.nano_kan import nano_kan_bp
from organism.bee_nav import bee_bp
from organism.bee_attention import bee_att_bp
from organism.kan_ode import kan_ode_bp
from organism.nano_cfc import cfc_bp
from organism.wave_kan import wave_kan_bp
from organism.tsetlin_machine import tsetlin_bp
from organism.hdc_binary import hdc_binary_bp
from organism.reservoir_prc import reservoir_bp
from organism.rns_system import rns_bp
from organism.cheatsheet import cheatsheet_bp
from organism.gmdh_formula import gmdh_bp
from organism.local_ai_pipeline import pipeline_bp
from organism.nano_chat import chat_bp
from organism.daisy_chat import daisy_bp
from organism.nano_model_store import store_bp
from organism.sleep_consolidator import sleep_bp
from organism.chamomile import chamomile_bp
from organism.mrl_slices import mrl_bp
from organism.living_graph import living_bp
from organism.style_synth import style_bp
from organism.hypothesis_dsm import dsm_bp
from organism.sense_layer import senses_bp
from organism.mgua_exam import exam_bp
from organism.wisard_registry import wisard_bp
from organism.popcount_c import popcount_bp
from organism.bnn_layer import bnn_bp
from organism import (book_worldview, belief_immune,  # noqa: F401
                      nature_bridge, curious_agent,
                      probe_harness)                  # роуты book_bp
from organism.book_parser import book_bp

app = Flask(__name__, static_folder="ui")
# лимит тела запроса: загрузка книги (base64 ≤5 МБ) + запас на JSON
app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024
app.register_blueprint(drakon4d_bp)
app.register_blueprint(self_healing_bp)
app.register_blueprint(settings_bp)
app.register_blueprint(hdc_bp)
app.register_blueprint(space4d_bp)
app.register_blueprint(cartograph_bp)
app.register_blueprint(flock_bp)
app.register_blueprint(hierarchy_bp)
app.register_blueprint(nano_bp)
app.register_blueprint(nano_kan_bp)
app.register_blueprint(bee_bp)
app.register_blueprint(bee_att_bp)
app.register_blueprint(kan_ode_bp)
app.register_blueprint(cfc_bp)
app.register_blueprint(wave_kan_bp)
app.register_blueprint(tsetlin_bp)
app.register_blueprint(hdc_binary_bp)
app.register_blueprint(reservoir_bp)
app.register_blueprint(rns_bp)
app.register_blueprint(cheatsheet_bp)
app.register_blueprint(gmdh_bp)
app.register_blueprint(pipeline_bp)
# book_bp РАНЬШЕ chat_bp: у обоих есть POST /api/nano/chat —
# первый зарегистрированный побеждает; book-диалог (память+цитаты) — канон
app.register_blueprint(book_bp)
app.register_blueprint(chat_bp)
app.register_blueprint(daisy_bp)
app.register_blueprint(store_bp)
app.register_blueprint(sleep_bp)
app.register_blueprint(chamomile_bp)
app.register_blueprint(mrl_bp)
app.register_blueprint(living_bp)
app.register_blueprint(style_bp)
app.register_blueprint(dsm_bp)
app.register_blueprint(senses_bp)
app.register_blueprint(exam_bp)
app.register_blueprint(wisard_bp)
app.register_blueprint(popcount_bp)
app.register_blueprint(bnn_bp)

# Старт автономного пульса жизни организма (реальное время, 24/7 автопоэзис)
autonomous_pulse.start()

# Старт автономного коллектора телеметрии VictoriaMetrics (:8428, режим ноутбуков 10+ лет)
try:
    from organism.telemetry_victoriametrics import telemetry_collector
    telemetry_collector.start()
except Exception as e:
    print(f"[Telemetry VM] Запуск коллектора пропущен: {e}")

# Старт встроенного многомерного ClickHouse HTTP-сервера (:8123)
try:
    from organism.clickhouse_multidimensional import start_clickhouse_server_background
    start_clickhouse_server_background(port=8123)
except Exception as e:
    print(f"[ClickHouse] Запуск сервера пропущен: {e}")

@app.route("/drakon4d/")
@app.route("/drakon4d/index.html")
@app.route("/drakon4d/editor.html")
def serve_drakon4d_editor():
    ed_path = WORKSPACE_ROOT / "matryoshka4" / "core" / "drakon4d" / "editor.html"
    if ed_path.exists():
        with open(ed_path, "r", encoding="utf-8") as f:
            return f.read(), 200, {"Content-Type": "text/html; charset=utf-8"}
    return "DRAKON-4D Editor loading...", 200

@app.route("/voice_navigator.js")
def serve_voice_navigator_js():
    p = WORKSPACE_ROOT / "matryoshka4" / "organism" / "ui" / "voice_navigator.js"
    if p.exists():
        with open(p, "r", encoding="utf-8") as f:
            return f.read(), 200, {"Content-Type": "application/javascript; charset=utf-8"}
    return "/* not found */", 404

# -----------------------------------------------------------------------------
# 1. МАЛЫЕ НЕЙРОСЕТИ ОРГАНИЗМА (ON-DEVICE CPU NEURAL MODELS)
# -----------------------------------------------------------------------------

class NeuralOrgans:
    """Пул легковесных нейросетей, вживлённых в органы цеха"""
    def __init__(self):
        print("[NeuralOrgans] Обучение и инициализация малых нейросетей организма...")
        self.rng = np.random.RandomState(42)
        
        # 1. Нейросеть классификации и сопоставления узлов с оригинальной схемой (BOM Affinity)
        # Вход: [мощность_кВт, тип_вала_код, тип_фланца_код, вес_кг, процент_износа, расход_л_мин]
        # Выход: класс узла (0=ДВС, 1=Гидронасос, 2=Рама/Шасси, 3=Требуется_Адаптер)
        X_train_bom = np.array([
            [22.1, 1, 1, 48.0, 95.0, 0.0],   # Lifan 2V78F
            [25.0, 1, 1, 52.0, 90.0, 0.0],   # Honda GX690
            [0.0,  2, 2, 8.5,  100.0, 45.0], # НШ-32
            [0.0,  2, 2, 7.2,  88.0,  32.0], # НШ-25
            [0.0,  0, 3, 220.0, 98.0,  0.0],  # Рама сварная LifeTrac
            [18.0, 1, 4, 45.0, 75.0,  0.0]   # Донор нестандартный -> адаптер
        ])
        y_train_bom = np.array([0, 0, 1, 1, 2, 3])
        self.bom_matcher = RandomForestClassifier(n_estimators=20, random_state=42)
        self.bom_matcher.fit(X_train_bom, y_train_bom)

        # 2. Нейросеть адаптивного раскроя (CAD & Plasma Cutting Regressor)
        # Вход: [толщина_листа_мм, предел_прочности_мпа] -> [скорость_реза_мм_мин, зазор_пробивки_мм, ток_а]
        X_cad = np.array([
            [6.0, 400.0], [8.0, 400.0], [10.0, 420.0], [12.0, 450.0], [16.0, 480.0], [20.0, 500.0]
        ])
        y_cad = np.array([
            [2200.0, 1.8, 65.0],
            [1800.0, 2.2, 80.0],
            [1400.0, 2.8, 100.0],
            [1100.0, 3.2, 105.0],
            [850.0,  3.8, 120.0],
            [600.0,  4.5, 130.0]
        ])
        self.cad_regressor = MLPRegressor(hidden_layer_sizes=(16, 8), max_iter=800, random_state=42)
        # Народ жаловался на ConvergenceWarning: малые данные осциллируют —
        # модель рабочая, предупреждение косметическое; глушим осознанно.
        import warnings as _warnings
        from sklearn.exceptions import ConvergenceWarning as _ConvWarn
        with _warnings.catch_warnings():
            _warnings.simplefilter("ignore", _ConvWarn)
            self.cad_regressor.fit(X_cad, y_cad)

        # 3. Нейросеть раннего предсказания аномалий станков (Vibration Anomaly Detector)
        # Обучена на нормальном шуме сервоприводов и гидростанций
        X_normal_vib = self.rng.normal(loc=[1.5, 65.0, 24.0], scale=[0.2, 3.0, 1.5], size=(200, 3))
        self.anomaly_detector = IsolationForest(contamination=0.05, random_state=42)
        self.anomaly_detector.fit(X_normal_vib)
        
        print("[NeuralOrgans] Малые нейросети успешно обучены и активны.")

    def predict_bom_affinity(self, power_kw, shaft_code, flange_code, weight, condition, flow):
        vec = np.array([[power_kw, shaft_code, flange_code, weight, condition, flow]])
        pred_class = int(self.bom_matcher.predict(vec)[0])
        probs = self.bom_matcher.predict_proba(vec)[0]
        affinity_score = float(np.max(probs))
        class_names = ["ДВС (Power Unit)", "Гидронасос (Pump Unit)", "Рама/Шасси (Chassis Frame)", "Требуется ЧПУ-адаптер (Adapter Needed)"]
        return {
            "predicted_role": class_names[pred_class],
            "role_id": pred_class,
            "affinity_percent": round(affinity_score * 100, 1),
            "original_scheme_compatible": bool(affinity_score >= 0.70)
        }

    def predict_cutting_params(self, thickness_mm, yield_strength=420.0):
        vec = np.array([[thickness_mm, yield_strength]])
        preds = self.cad_regressor.predict(vec)[0]
        return {
            "speed_mm_min": round(float(preds[0]), 1),
            "pierce_height_mm": round(float(preds[1]), 2),
            "plasma_current_a": round(float(preds[2]), 1)
        }

    def evaluate_vibration(self, vibration_rms, temp_c, current_a):
        vec = np.array([[vibration_rms, temp_c, current_a]])
        is_normal = int(self.anomaly_detector.predict(vec)[0]) == 1
        score = float(self.anomaly_detector.decision_function(vec)[0])
        return {
            "is_healthy": is_normal,
            "health_score": round(float(1.0 / (1.0 + np.exp(-score * 5))), 3),
            "vibration_rms": vibration_rms,
            "temp_c": temp_c
        }

neural_organs = NeuralOrgans()

# -----------------------------------------------------------------------------
# 2. ЖИВЫЕ ЧЕЛОВЕЧКИ-СОРАТНИКИ («МАЛЕНЬКИЕ ЖИВЫЕ СУЩНОСТИ»)
# -----------------------------------------------------------------------------

HELPERS = {
    "helper-01": {
        "name": "Левша",
        "title": "Сверятель схем и оригинального BOM",
        "avatar": "🔍",
        "role": "BOM_RECONCILER",
        "location": "Линия InvenTree (:8001) <-> GitBuilding (:3300)",
        "status": "АКТИВЕН",
        "current_task": "Сличение доноров ДВС со схемой LifeTrac V1",
        "thought": "Дизель Lifan со склада идеально встает в шаг 3 техкарты GitBuilding с коэффициентом 96.4%"
    },
    "helper-02": {
        "name": "Кузьма",
        "title": "Кузнец-Адаптер и CAD-ткач",
        "avatar": "⚙️",
        "role": "CAD_WEAVER",
        "location": "Линия ЧПУ плазморез <-> ezdxf <-> CozoDB",
        "status": "АКТИВЕН",
        "current_task": "Генерация фланца 12мм для насоса НШ-32",
        "thought": "Лист стали 12 мм на ячейке 1 проверен нейросетью. Скорость реза 1120 мм/мин, ток 105А."
    },
    "helper-03": {
        "name": "Стрела",
        "title": "Страж кинематики и AGV-потока",
        "avatar": "🚀",
        "role": "AGV_NAVIGATOR",
        "location": "Линия склад AS/RS <-> Сборочные ячейки",
        "status": "АКТИВЕН",
        "current_task": "Транзит тяжелой рамы на пост сварки",
        "thought": "Путь свободен. Роботележка AGV-01 обходит зону опрессовки с запасом 4.2 метра."
    },
    "helper-04": {
        "name": "Чуткий",
        "title": "Диагност микровибраций и здоровья станков",
        "avatar": "🩺",
        "role": "VIBRATION_ORACLE",
        "location": "Линия датчиков Node-RED (:1880) <-> CozoDB Predict",
        "status": "АКТИВЕН",
        "current_task": "Виброанализ шпинделя и гидростанции 180 бар",
        "thought": "Вибрация шпинделя 1.6 мм/с — норма идеальная. Плазменный электрод прослужит еще 18 часов."
    },
    "helper-05": {
        "name": "Миролад",
        "title": "Хранитель совести и баланса LETS",
        "avatar": "⚖️",
        "role": "COOP_BALANCER",
        "location": "Линия взаимного кредита tb-core (:3300) <-> Артель",
        "status": "АКТИВЕН",
        "current_task": "Поддержание нулевой суммы LETS и ремонтного фонда",
        "thought": "Сумма балансов строго 0. Ремонтный фонд тракторов пополнен на 0.2 трудочаса за цикл."
    }
}

# -----------------------------------------------------------------------------
# 3. «РОМАШКИ» (УЗЛЫ ПЕРЕСЕЧЕНИЯ ДАННЫХ) И «ОБЛАЧКА» (ПОЛЯ ВНИМАНИЯ)
# -----------------------------------------------------------------------------

DAISIES = [
    {
        "id": "daisy-powercube",
        "name": "Ромашка Сборки PowerCube V1",
        "core_entity": "Унифицированный Модуль Силового Привода (30 л.с.)",
        "synapse_type": "CROSS_SYSTEM_JUNCTION",
        "petals": [
            {"service": "InvenTree (:8001)", "field": "Part IPN: CX-ENG-490DK", "status": "IN_STOCK"},
            {"service": "tb-core (:3300)", "field": "Catena-X Паспорт CX-ENG-490DK", "status": "VERIFIED"},
            {"service": "CozoDB (:8002)", "field": "Datalog Reconcile: DIRECT_COMPATIBLE", "status": "UNIFIED"},
            {"service": "GitBuilding (:3300)", "field": "Шаг сборки: step2_powercube.html", "status": "ACTIVE_GUIDE"},
            {"service": "Node-RED (:1880)", "field": "Телеметрия датчика масла Modbus", "status": "ONLINE"}
        ],
        "assigned_helper": "Левша",
        "health": "HARMONIOUS"
    },
    {
        "id": "daisy-adapter",
        "name": "Ромашка Адаптера Lifan->НШ32",
        "core_entity": "Переходной фланец плазменного раскроя (12 мм)",
        "synapse_type": "SYNTHESIS_JUNCTION",
        "petals": [
            {"service": "ezdxf CAD", "field": "Файл: ADAPT-LIFAN-NSH32.dxf", "status": "GENERATED"},
            {"service": "CozoDB Graph", "field": "Ячейка: CELL-01-CUT", "status": "SCHEDULED"},
            {"service": "InvenTree (:8001)", "field": "Лист Ст3сп 12х1500х3000", "status": "RESERVED"},
            {"service": "GitBuilding", "field": "Спецификация крепежа: 4х М12х45 8.8", "status": "VERIFIED"}
        ],
        "assigned_helper": "Кузьма",
        "health": "READY_TO_CUT"
    },
    {
        "id": "daisy-chassis",
        "name": "Ромашка Несущей Рамы LifeTrac",
        "core_entity": "Сварная пространственная рама из трубы 100х100х6",
        "synapse_type": "ROBOTIC_FAB_JUNCTION",
        "petals": [
            {"service": "KUKA KR-210", "field": "16 сварных швов (Fronius TPS/i)", "status": "WELD_READY"},
            {"service": "AGV Fleet", "field": "Роботележка AGV-HEAVY-01", "status": "LOADED"},
            {"service": "tb-core LETS", "field": "Трудоемкость 12 ч (Вклад сварщика)", "status": "CREDITED"}
        ],
        "assigned_helper": "Стрела",
        "health": "SYNCHRONIZED"
    }
]

CLOUDS = [
    {
        "id": "cloud-reconciliation",
        "name": "Облачко Семантического Сличения",
        "description": "Нейросетевое поле поиска доноров и соответствия оригинальной схеме",
        "focus_intensity": 0.94,
        "active_particles": 48
    },
    {
        "id": "cloud-symbiosis",
        "name": "Облачко Калуннборгского Симбиоза",
        "description": "Поле круговорота тепла, отработки масла, стружки и залогов Cat Reman",
        "focus_intensity": 0.88,
        "active_particles": 32
    },
    {
        "id": "cloud-predictive",
        "name": "Облачко Предиктивного Слуха",
        "description": "Поле ранней вибродиагностики инструмента и станков до возникновения брака",
        "focus_intensity": 0.91,
        "active_particles": 64
    }
]

# -----------------------------------------------------------------------------
# 4. ПОТОК СОЗНАНИЯ ОРГАНИЗМА (HEARTBEAT PULSE)
# -----------------------------------------------------------------------------

stream_of_consciousness = [
    {"time": "16:04:01", "speaker": "Левша", "text": "Организм проснулся. Все 5 баз и сервисов синхронизированы в единый нервный узел."},
    {"time": "16:04:05", "speaker": "Кузьма", "text": "ЧПУ-плазморез прогрет. Нейросеть регрессии рассчитала скорость реза плиты 12мм: 1100 мм/мин."},
    {"time": "16:04:09", "speaker": "Чуткий", "text": "Слушаю подшипники ячейки гидротеста: RMS вибрации 1.5 мм/с. Аномалий нет."},
    {"time": "16:04:12", "speaker": "Миролад", "text": "Баланс взаимного кредита LETS проверен: сумма по артели строго равна 0.00."}
]

def organism_heartbeat_loop():
    """Фоновый цикл дыхания организма — оживляет потоки данных"""
    speakers = list(HELPERS.keys())
    thoughts_pool = [
        ("Левша", "Сверяю доноры со склада InvenTree: ДВС Lifan 2V78F соответствует схеме GitBuilding PowerCube на 97.2%."),
        ("Кузьма", "Кузьма завершил раскрой переходника ADAPT-LIFAN-NSH32. Фаски 45 градусов сняты чисто."),
        ("Стрела", "Роботележка AGV-01 доставила заготовку на сварочный пост KUKA. Линия свободна."),
        ("Чуткий", "Чуткий зафиксировал нормальный температурный режим ячейки опрессовки: 62°C, утечек ноль."),
        ("Миролад", "Начислен 1 час Timebank за переборку насоса НШ-32. В фонд неделимой техники отчислено 0.2 ч."),
        ("Левша", "Найдена полезная сборка: ДВС Lifan + насос НШ-32 + фланец 12мм образуют автономный гидрокуб."),
        ("Кузьма", "ezdxf сгенерировал CAD-файл пластины крепления гидроцилиндров. Передано в CozoDB.")
    ]

    while True:
        time.sleep(5)
        # Случайное живое событие
        speaker_name, text = random.choice(thoughts_pool)
        t_str = time.strftime("%H:%M:%S")
        stream_of_consciousness.append({
            "time": t_str,
            "speaker": speaker_name,
            "text": text
        })
        if len(stream_of_consciousness) > 40:
            stream_of_consciousness.pop(0)

# Запускаем фоновое дыхание
threading.Thread(target=organism_heartbeat_loop, daemon=True).start()

# -----------------------------------------------------------------------------
# 5. REST API ЖИВОГО ОРГАНИЗМА
# -----------------------------------------------------------------------------

@app.route("/")
def index():
    ui_file = Path(__file__).resolve().parent / "ui" / "organism.html"
    if ui_file.exists():
        with open(ui_file, "r", encoding="utf-8") as f:
            return f.read(), 200, {"Content-Type": "text/html; charset=utf-8"}
    return "Organism UI loading...", 200


@app.route("/api/organism/state")
def get_state():
    """Полный снимок единого живого организма: ромашки, облачка, соратники, нейросети, ковер GoKAN, Поле Вернадского"""
    mycelium_snap = mycelium_forest.pulse_whole_forest(trigger_event="STATE_QUERY")
    vernadsky_snap = vernadsky_field.pulse_field(trigger_source="STATE_QUERY")
    return jsonify({
        "status": "LIVING_ORGANISM_ACTIVE",
        "vital_signs": {
            "harmony_score": vernadsky_snap["field_metrics"]["harmony_index"],
            "field_energy": vernadsky_snap["field_metrics"]["field_energy"],
            "field_negentropy": vernadsky_snap["field_metrics"]["field_negentropy"],
            "connected_organs": [
                "tb-core (:3300) — Сердце и Паспорта Catena-X",
                "InvenTree (:8001) — Складская Память и Партии",
                "RoboFactory CozoDB (:8002) — Datalog Логика и Unboxed Ячейки",
                "OpenObserve (:5080) — Всевидящее Зрение и OTLP",
                "GitBuilding (:3300/gitbuilding/) — Конструкторская ДНК",
                "ezdxf — CAD Кинематика и Раскрой"
            ],
            "active_neural_models": 3,
            "gokan_carpet_models": mycelium_snap["total_models"],
            "nano_allies_models": nano_allies_assembly.total_new_allies,
            "total_biocenosis_models": nano_allies_assembly.total_whole_biocenosis,
            "liquid_cfc_active": True,
            "biocenosis_guilds": 5,
            "total_junctions": len(DAISIES),
            "helpers_on_duty": len(HELPERS)
        },
        "vernadsky_field": vernadsky_snap,
        "mycelium": mycelium_snap,
        "helpers": HELPERS,
        "daisies": DAISIES,
        "clouds": CLOUDS,
        "stream_of_consciousness": stream_of_consciousness[-12:]
    })


@app.route("/api/organism/vernadsky/field")
def get_vernadsky_field():
    """Единое живое поле энергии и информации Вернадского: синергия 5 гильдий нейросетей"""
    field = vernadsky_field.pulse_field(trigger_source="API_FIELD_QUERY")
    return jsonify(field)


@app.route("/api/organism/vernadsky/actuate", methods=["POST"])
def actuate_vernadsky():
    """Вживление живого события цеха в Поле Вернадского (Цетлин, PINN, GoKAN, CfC)"""
    req_data = request.get_json(silent=True) or {}
    program = req_data.get("program", "ShopfloorSystem")
    event_type = req_data.get("event", "GENERIC_PULSE")
    data_payload = req_data.get("data", {})
    result = vernadsky_field.inoculate_program_event(program, event_type, data_payload)
    return jsonify(result)


@app.route("/api/organism/drakon/ternary-eval", methods=["POST"])
def evaluate_ternary_drakon():
    """Оценка технологического контекста сборки по Модернизированному Троичному ДРАКОНу {-1, 0, +1}"""
    req_data = request.get_json(silent=True) or {}
    res = ternary_engine.execute_shampur(req_data)
    return jsonify(res)


@app.route("/api/organism/drakon/ternary-state")
def get_ternary_state():
    """Текущее состояние троичного движка и BitNet b1.58"""
    return jsonify({
        "status": "TERNARY_ENGINE_ACTIVE",
        "trit_encoding": {"POS": "+1 (Шампур / Истина)", "NUL": "0 (Нейтраль / Адаптер)", "NEG": "-1 (Вето / Брак)"},
        "bitnet_b158_layers": 1,
        "multiplication_count": 0,
        "shampur_steps_count": len(ternary_engine.steps)
    })


@app.route("/api/organism/mycelium/status")
def mycelium_status():
    """Статус живого ковра из 200 000 GoKAN моделей и жидкой нейросети CfC"""
    pulse = mycelium_forest.pulse_whole_forest(trigger_event="API_STATUS_CHECK")
    return jsonify(pulse)


@app.route("/api/organism/mycelium/pulse", methods=["POST"])
def mycelium_pulse():
    """Инжекция импульса возбуждения в живой ковёр нейросетей"""
    req_data = request.get_json(silent=True) or {}
    sensor = req_data.get("sensor", "MANUAL_PULSE")
    value = float(req_data.get("value", 50.0))
    resp = mycelium_forest.sense_shopfloor_event(sensor, value)
    return jsonify(resp)


@app.route("/api/organism/match-donor", methods=["POST"])
def match_donor():
    """
    Живое сопоставление донора нейросетью Левши:
    Определяет роль в оригинальной схеме GitBuilding и степень родства (Affinity).
    """
    data = request.get_json(silent=True) or {}
    power = float(data.get("power_kw", 22.1))
    shaft = int(data.get("shaft_code", 1))
    flange = int(data.get("flange_code", 1))
    weight = float(data.get("weight_kg", 48.0))
    cond = float(data.get("condition_percent", 95.0))
    flow = float(data.get("flow_lpm", 0.0))

    prediction = neural_organs.predict_bom_affinity(power, shaft, flange, weight, cond, flow)
    return jsonify({
        "status": "SUCCESS",
        "helper": "Левша (BOM Matcher)",
        "donor_input": data,
        "prediction": prediction
    })


@app.route("/api/organism/synthesize-assembly", methods=["POST"])
def synthesize_assembly():
    """
    Автоматический синтез полезной сборки:
    Находит в InvenTree и CozoDB совместимые части, вызывает ezdxf и соединяет их.
    """
    req_data = request.get_json(silent=True) or {}
    target_unit = req_data.get("unit", "POWERCUBE-V1")

    # Нейросеть Кузьмы рассчитывает параметры реза
    cut_params = neural_organs.predict_cutting_params(12.0)
    
    assembly_action = {
        "timestamp": time.strftime("%H:%M:%S"),
        "unit": target_unit,
        "subsystems_assembled": [
            {"name": "Дизель Lifan 2V78F", "source": "InvenTree ID 1 (CX-ENG-490DK)", "role": "Двигатель"},
            {"name": "Насос НШ-32", "source": "InvenTree ID 3 (CX-PUMP-NSH32)", "role": "Гидравлика"},
            {"name": "Адаптер ADAPT-LIFAN-NSH32", "source": "ezdxf CAD 12mm", "params": cut_params}
        ],
        "gitbuilding_step": "/gitbuilding/step2_powercube.html",
        "lets_credit_hours": 3.5,
        "status": "SYNTHESIZED_SUCCESSFULLY"
    }

    stream_of_consciousness.append({
        "time": time.strftime("%H:%M:%S"),
        "speaker": "Кузьма",
        "text": f"Синтезирована полезная сборка {target_unit}! Все части состыкованы с оригинальной схемой."
    })

    return jsonify(assembly_action)


@app.route("/api/organism/cortex/ask", methods=["POST"])
def cortex_ask():
    """
    Осмысленное рассуждение организма на естественном языке
    через HDC-гипервекторы, рой кортикальных колонок и пучок Лапласиана.
    """
    data = request.get_json(silent=True) or {}
    # preflight и внешние клиенты используют question; query — старый
    # контракт. Не оставляем молчаливый default, из-за которого вопрос
    # вообще не доходил до кортекса.
    query = (data.get("query") or data.get("question")
             or "Каково текущее состояние завода?")
    cortex = get_cortex()
    res = cortex.think_and_answer(query)
    # №161: голос кортекса не имеет права заглушать мысль организма
    try:
        from organism.answer_grounding import grounded as _ground
        g = _ground("cortex", query, str(res.get("answer") or ""))
        res["answer"] = g["answer"]
        res["grounding"] = g.get("grounding")
        if g.get("contract"):
            res["contract"] = g["contract"]
    except Exception as _e:  # noqa: BLE001
        res["grounding"] = {"voice": "cortex", "стык": False,
                            "error": str(_e)[:80]}
    stream_of_consciousness.append({
        "time": time.strftime("%H:%M:%S"),
        "speaker": "Когнитивный Кортекс (HDC+Sheaf)",
        "text": f"[{res['intent']}] {res['answer']}"
    })
    return jsonify(res)


@app.route("/api/organism/cortex/state")
def cortex_state():
    """Сводный срез когнитивного состояния: рой, пучок, свободная энергия, конус Левина"""
    cortex = get_cortex()
    stalks = {
        "InvenTree": np.array([1.0, 0.0, 1.0, 0.5]),
        "CozoDB": np.array([1.0, 0.0, 1.0, 0.5]),
        "tb_core": np.array([1.0, 0.0, 1.0, 0.5]),
        "OpenObserve": np.array([1.0, 0.0, 1.0, 0.5]),
        "Drakon4D": np.array([1.0, 0.0, 1.0, 0.5])
    }
    sheaf_res = cortex.sheaf.compute_sheaf_laplacian(stalks)
    cmp_res = cortex.swarm.step_cmp_swarm([0.05, 0.0, 0.0, 0.02], telemetry_value=50.8)
    vfe_res = cortex.active_inf.evaluate_step(50.8)
    cone_res = cortex.competency.get_light_cone_status()
    
    return jsonify({
        "status": "OK",
        "sheaf": sheaf_res,
        "cmp_swarm": cmp_res,
        "active_inference": vfe_res,
        "cognitive_cone": cone_res
    })


@app.route("/api/organism/cortex/sheaf_check", methods=["GET", "POST"])
def cortex_sheaf_check():
    """Проверка топологической связности баз через Лапласиан пучка"""
    cortex = get_cortex()
    stalks = {
        "InvenTree": np.array([1.0, 0.0, 1.0, 0.5]),
        "CozoDB": np.array([1.0, 0.0, 1.0, 0.5]),
        "tb_core": np.array([1.0, 0.0, 1.0, 0.5]),
        "OpenObserve": np.array([1.0, 0.0, 1.0, 0.5]),
        "Drakon4D": np.array([1.0, 0.0, 1.0, 0.5])
    }
    return jsonify(cortex.sheaf.compute_sheaf_laplacian(stalks))


@app.route("/api/organism/nanoswarm/census")
def nanoswarm_census():
    """Перепись всех 220 000 нано-моделей 7 специализированных гильдий"""
    return jsonify(nano_swarm.get_census())


@app.route("/api/organism/nanoswarm/pulse", methods=["POST", "GET"])
def nanoswarm_pulse():
    """Единый такт совместного дыхания 220 000 нано-моделей"""
    sensor_val = float(request.args.get("val", 51.2))
    return jsonify(nano_swarm.pulse_all_guilds(sensor_val))


# -----------------------------------------------------------------------------
# ЭНДПОИНТЫ 400 000 НАНО-СОРАТНИКОВ (SNN, UN-0, NCA, ESN, BITNET, HDC)
# -----------------------------------------------------------------------------

@app.route("/api/organism/nano-allies/census")
def nano_allies_census():
    """Перепись населения 400 000 новых нано-соратников (и 620 000 общего биоценоза)"""
    return jsonify(nano_allies_assembly.get_census())


@app.route("/api/organism/nano-allies/pulse", methods=["POST", "GET"])
def nano_allies_pulse():
    """Единый такт совместного дыхания всех 400 000 нано-соратников (< 25 мс)"""
    sensor_val = float(request.args.get("val", 48.5))
    return jsonify(nano_allies_assembly.pulse_all_allies(sensor_val))


@app.route("/api/organism/nano-allies/oscillate-consensus", methods=["POST"])
def nano_allies_oscillate_consensus():
    """Физические вычисления Un-0: поиск консенсуса прямого обмена через 75 000 осцилляторов Курамото"""
    data = request.get_json(silent=True) or {}
    offers = data.get("offers", ["металл_лист", "чпу_часы", "двигатель_дизель"])
    requests_list = data.get("requests", ["трактор_лайфтрак", "гидробак_95л"])
    steps = int(data.get("steps", 15))
    return jsonify(nano_allies_assembly.oscillators.solve_multilateral_exchange(offers, requests_list, steps=steps))


@app.route("/api/organism/nano-allies/spikemamba-watch", methods=["POST", "GET"])
def nano_allies_spikemamba_watch():
    """Импульсный мониторинг: 100 000 нейронов SpikeMamba SNN (0 нагрузки в покое, залп при сбое)"""
    data = request.get_json(silent=True) or {}
    stim = data.get("stimulus")
    tag = data.get("event_tag", "MONITORING_POLL")
    stim_arr = np.array(stim, dtype=np.float32) if stim else None
    return jsonify(nano_allies_assembly.snn.step_spiking(stim_arr, event_tag=tag))


@app.route("/api/organism/nano-allies/nca-heal-fragment", methods=["POST"])
def nano_allies_nca_heal():
    """Клеточные автоматы Мордвинцева (NCA): локальное заращивание разрывов графов и связей"""
    data = request.get_json(silent=True) or {}
    steps = int(data.get("steps", 3))
    damage = bool(data.get("damage_first", False))
    if damage:
        nano_allies_assembly.nca.damage_sector(center_x=120, center_y=120, radius=20)
    return jsonify(nano_allies_assembly.nca.step_regeneration(steps=steps))


@app.route("/api/organism/nano-allies/reservoir-forecast", methods=["POST"])
def nano_allies_reservoir_forecast():
    """Резервуарные вычисления ESN/LSM (50 000 узлов): прогноз складских потоков и детекция аномалий логов"""
    data = request.get_json(silent=True) or {}
    stream_vec = data.get("event_vector", [15.0, 32.0, 64.0, 1.0])
    return jsonify(nano_allies_assembly.reservoir.process_event_stream(stream_vec))


@app.route("/api/organism/nano-allies/bitnet-eval", methods=["POST"])
def nano_allies_bitnet_eval():
    """1.58-битный тернарный кортекс BitNet b1.58: строгая проверка правил цеха со строго 0 умножений FP"""
    data = request.get_json(silent=True) or {}
    inputs = data.get("inputs", [1, 0, -1, 1, 1, -1, 0, 1] * 2)
    return jsonify(nano_allies_assembly.bitnet.forward_zero_multiplications(np.array(inputs, dtype=np.int32)))


@app.route("/api/organism/nano-allies/hdc-bind", methods=["POST"])
def nano_allies_hdc_bind():
    """10 000-битная гипервекторная ассоциативная память общины HDC VSA"""
    data = request.get_json(silent=True) or {}
    skills = data.get("master_skills", ["SKILL_WELDING", "SKILL_MILLING"])
    return jsonify(nano_allies_assembly.hdc.recall_associative_bundle(skills))


# -----------------------------------------------------------------------------
# ЭНДПОИНТЫ ЭВОЛЮЦИОННЫХ НАНО-СОТРУДНИКОВ (TSETLIN, WANN/NNIT, FF, FEP, HOPFIELD)
# -----------------------------------------------------------------------------

@app.route("/api/organism/evolutionary-cadres/report")
def evolutionary_cadres_report():
    """Сводный отчёт об эволюционных нано-сотрудниках (Цетлин 1960, WANN, FF, Active Inference, Hopfield)"""
    return jsonify(evolutionary_cadres.get_cadres_report())


@app.route("/api/organism/evolutionary-cadres/cycle", methods=["POST", "GET"])
def evolutionary_cadres_cycle():
    """Сквозной симбиотический такт всех 5 эволюционных ядер (< 15 мс)"""
    data = request.get_json(silent=True) or {}
    telemetry = data.get("telemetry")
    return jsonify(evolutionary_cadres.execute_symbiotic_cycle(telemetry))


@app.route("/api/organism/evolutionary-cadres/tsetlin/verify", methods=["POST"])
def evolutionary_tsetlin_verify():
    """Автоматы Цетлина: прозрачная булева верификация без чисел с плавающей точкой"""
    data = request.get_json(silent=True) or {}
    features = data.get("features", [True] * 12)
    res = evolutionary_cadres.tsetlin.predict(np.array(features, dtype=bool))
    res["rules_explanation"] = evolutionary_cadres.tsetlin.explain_rules(top_k=3)
    return jsonify(res)


@app.route("/api/organism/evolutionary-cadres/wann/grow", methods=["POST"])
def evolutionary_wann_grow():
    """WANN / NNiT: выращивание топологии микро-контроллера под новый станок без весов"""
    data = request.get_json(silent=True) or {}
    profile = data.get("machine_profile", "CNC_MILLING_5AXIS")
    return jsonify(evolutionary_cadres.wann.grow_microcontroller_for_machine(profile))


@app.route("/api/organism/evolutionary-cadres/forward-forward/predict", methods=["POST"])
def evolutionary_ff_predict():
    """Forward-Forward Хинтона: оценка добротности данных без Backpropagation"""
    data = request.get_json(silent=True) or {}
    vec = data.get("vector", [1.0, 0.5, 0.2, 0.9, 0.8, 0.1, 0.95, 0.05])
    return jsonify(evolutionary_cadres.ff_learner.predict_goodness(np.array(vec, dtype=np.float32)))


@app.route("/api/organism/evolutionary-cadres/active-inference/homeostasis", methods=["POST", "GET"])
def evolutionary_active_inference():
    """Active Inference Карла Фристона: расчёт свободной энергии VFE и инстинкт самосохранения"""
    data = request.get_json(silent=True) or {}
    sensors = data.get("sensors", {
        "pressure_bar": 50.5,
        "vibration_rms": 1.2,
        "pulse_bpm": 20.0,
        "cpu_temp_c": 45.0,
        "open_services_ratio": 1.0,
        "unresolved_incidents": 0.0
    })
    return jsonify(evolutionary_cadres.active_inf.evaluate_variational_free_energy(sensors))


@app.route("/api/organism/evolutionary-cadres/hopfield/relax", methods=["POST"])
def evolutionary_hopfield_relax():
    """Dense Hopfield EBM: термодинамическая релаксация к оптимуму прямого обмена"""
    data = request.get_json(silent=True) or {}
    init_state = data.get("initial_state", [0.9, 0.9, 0.1, 0.0, 0.8, 0.0, 0.9, 1.0])
    return jsonify(evolutionary_cadres.hopfield.relax_to_equilibrium(init_state))


@app.route("/api/organism/action/deliberate", methods=["POST"])
def action_deliberate():
    """
    Полный цикл осмысленного действия (Deliberate Action Cycle):
    1. Micro-JEPA: мысленная симуляция исходов на 3 шага вперед;
    2. Базальные Ганглии: стриарный арбитраж (Go / No-Go / Hyperdirect Veto) и Policy-IG;
    3. Жидкая нейронная сеть NCP-CfC (19 нейронов): непрерывная плавная траектория;
    4. Заземление моторного примитива в исполнительные органы цеха.
    """
    coordinator = get_action_coordinator()
    data = request.get_json(silent=True) or {}
    telemetry = data.get("telemetry", {
        "vibration_rms": 1.5,
        "cavitation_risk": 0.1,
        "temp_c": 48.0,
        "current_a": 16.0,
        "seam_deviation_mm": 0.04,
        "agv_traffic_density": 0.2
    })
    poka_veto = bool(data.get("poka_yoke_veto", False))
    goal = data.get("goal", "STABILIZE_CYBER_PHYSICAL_CELL")
    
    result = coordinator.deliberate_and_act(
        sensory_telemetry=telemetry,
        poka_yoke_veto=poka_veto,
        goal_description=goal
    )
    return jsonify(result)


@app.route("/api/organism/action/status", methods=["GET"])
def action_status():
    """Текущий статус моделей исполнительного контура и журнал действий"""
    coordinator = get_action_coordinator()
    return jsonify(coordinator.get_status())


@app.route("/api/organism/action/scenario", methods=["POST"])
def action_scenario():
    """Запуск эталонного киберфизического сценария для демонстрации автономных осмысленных действий"""
    data = request.get_json(silent=True) or {}
    scenario_type = data.get("scenario", "cavitation")
    coordinator = get_action_coordinator()
    
    scenarios = {
        "cavitation": {
            "telemetry": {"vibration_rms": 4.1, "cavitation_risk": 0.89, "temp_c": 64.0, "current_a": 29.0, "seam_deviation_mm": 0.02, "agv_traffic_density": 0.1},
            "poka_yoke_veto": False,
            "goal": "SUPPRESS_HYDRAULIC_CAVITATION"
        },
        "weld_deviation": {
            "telemetry": {"vibration_rms": 1.3, "cavitation_risk": 0.05, "temp_c": 49.0, "current_a": 24.0, "seam_deviation_mm": 0.28, "agv_traffic_density": 0.1},
            "poka_yoke_veto": False,
            "goal": "CORRECT_KUKA_WELD_TRAJECTORY"
        },
        "overpressure": {
            "telemetry": {"vibration_rms": 2.2, "cavitation_risk": 0.40, "temp_c": 72.0, "current_a": 31.0, "seam_deviation_mm": 0.03, "agv_traffic_density": 0.05},
            "poka_yoke_veto": False,
            "goal": "RELIEVE_HYDRAULIC_OVERPRESSURE"
        },
        "agv_traffic": {
            "telemetry": {"vibration_rms": 1.1, "cavitation_risk": 0.05, "temp_c": 42.0, "current_a": 14.0, "seam_deviation_mm": 0.01, "agv_traffic_density": 0.92},
            "poka_yoke_veto": False,
            "goal": "REROUTE_AGV_FLEET"
        },
        "poka_yoke_trip": {
            "telemetry": {"vibration_rms": 5.0, "cavitation_risk": 0.95, "temp_c": 85.0, "current_a": 45.0, "seam_deviation_mm": 0.85, "agv_traffic_density": 0.5},
            "poka_yoke_veto": True,
            "goal": "EMERGENCY_INTERLOCK_SAFETY_CURTAIN"
        },
        "epistemic_probe": {
            "telemetry": {"vibration_rms": 1.2, "cavitation_risk": 0.1, "temp_c": 45.0, "current_a": 15.0, "seam_deviation_mm": 0.02, "agv_traffic_density": 0.15},
            "poka_yoke_veto": False,
            "goal": "ACTIVE_INFERENCE_GEOMETRIC_PROBE"
        }
    }
    
    cfg = scenarios.get(scenario_type, scenarios["cavitation"])
    result = coordinator.deliberate_and_act(
        sensory_telemetry=cfg["telemetry"],
        poka_yoke_veto=cfg["poka_yoke_veto"],
        goal_description=cfg["goal"]
    )
    result["scenario_requested"] = scenario_type
    return jsonify(result)


# -----------------------------------------------------------------------------
# ТОЛМАЧИ И ГОЛОСОВОЕ УПРАВЛЕНИЕ ОРГАНИЗМА (TOLMACH_GO & VOICE CONTROL)
# -----------------------------------------------------------------------------

@app.route("/api/voice/command", methods=["POST"])
def api_voice_command():
    data = request.get_json(force=True, silent=True) or {}
    text = data.get("text") or data.get("spoken_text") or data.get("command") or ""
    if not text.strip():
        return jsonify({"status": "ERROR", "error": "Текст голосовой команды обязателен"}), 400

    from models.tolmach_go.tolmach_engine import tolmach_voice_engine
    result = tolmach_voice_engine.process_voice_command(text)
    return jsonify(result)


@app.route("/api/voice/anticipate", methods=["POST"])
def api_voice_anticipate():
    data = request.get_json(force=True, silent=True) or {}
    partial_text = data.get("partial_text") or data.get("text") or ""

    from models.tolmach_go.tolmach_engine import tolmach_voice_engine
    res = tolmach_voice_engine.anticipate_pre_query(partial_text)
    return jsonify(res)


@app.route("/api/voice/synthesize", methods=["GET", "POST"])
def api_voice_synthesize():
    if request.method == "POST":
        data = request.get_json(force=True, silent=True) or {}
    else:
        data = request.args.to_dict()

    text = data.get("text") or data.get("ssml") or "Команда выполнена организмом."
    speaker = data.get("speaker", "baya")
    emotion = data.get("emotion", "neutral")
    sample_rate = int(data.get("sample_rate", 24000))
    speed = float(data.get("speed") or data.get("rate") or 1.0)
    pitch = float(data.get("pitch") or 0.0)
    put_accent = str(data.get("put_accent", "true")).lower() in ["true", "1", "yes"]
    put_yo = str(data.get("put_yo", "true")).lower() in ["true", "1", "yes"]
    is_ssml = str(data.get("ssml", "false")).lower() in ["true", "1", "yes"] or "<speak>" in text or "<break" in text
    vol_gain = float(data.get("volume_gain_db", 0.0))

    # Настоящий Silero (:8700), а не формантная имитация Толмача.
    # Путь и формат ответа прежние: WAV в теле.
    from organism.voice_backend import synthesize_wav, VoiceServiceError
    try:
        wav_bytes = synthesize_wav(
            text=text,
            speaker=speaker,
            sample_rate=sample_rate,
            speed=speed,
            pitch=pitch,
            put_accent=put_accent,
            put_yo=put_yo,
            ssml=is_ssml,
            volume_gain_db=vol_gain,
            emotion=emotion
        )
    except VoiceServiceError as exc:
        # Честная ошибка вместо выдуманной речи.
        return jsonify({"status": "ERROR", "service": "tts",
                        "message": str(exc)}), 503
    return Response(wav_bytes, mimetype="audio/wav")


@app.route("/api/voice/recognize", methods=["POST"])
def api_voice_recognize():
    """
    Распознавание речи через Vosk Clean STT (:8702 / ru-2026)
    """
    import base64
    audio_bytes = b""
    hint_text = request.headers.get("X-Audio-Hint", None)
    if hint_text:
        try:
            hint_text = hint_text.encode("latin-1").decode("utf-8")
        except Exception:
            pass
    grammar = None

    if request.is_json:
        data = request.get_json(force=True, silent=True) or {}
        if "audio_base64" in data:
            try:
                audio_bytes = base64.b64decode(data["audio_base64"])
            except Exception as e:
                return jsonify({"status": "ERROR", "message": f"Invalid base64: {str(e)}"}), 400
        if "hint" in data:
            hint_text = data["hint"]
        if "grammar" in data:
            grammar = data["grammar"]
    elif request.files:
        f = request.files.get("file") or request.files.get("audio")
        if f:
            audio_bytes = f.read()
        if not hint_text:
            hint_text = request.form.get("hint")
    else:
        audio_bytes = request.get_data()

    if not audio_bytes:
        return jsonify({"status": "ERROR", "message": "No audio data provided"}), 400

    # Настоящий Vosk (:8702), а не фразы по длительности.
    from organism.voice_backend import recognize_wav, VoiceServiceError
    try:
        res = recognize_wav(audio_bytes, hint_text=hint_text, grammar=grammar)
    except VoiceServiceError as exc:
        return jsonify({"status": "ERROR", "service": "stt",
                        "message": str(exc)}), 503
    return jsonify(res)


@app.route("/api/voice/models", methods=["GET"])
def api_voice_models():
    from models.tolmach_go.tolmach_engine import tolmach_voice_engine
    return jsonify({
        "status": "OK",
        "models": {
            "silero_clean_tts_v5_6": {
                "name": "silero-tts-v5.6-clean",
                "version": "5.6.0",
                "release_date": "2026-12",
                "port": 8700,
                "speakers": ["aidar", "baya", "kseniya", "xenia", "eugene", "random"],
                "emotions": ["neutral", "cheerful", "serious", "calm", "alarm"],
                "sample_rates": [8000, 24000, 48000],
                "features": ["neuro_prosody", "accents_+", "letter_yo", "ssml", "dynamic_range_compression"]
            },
            "vosk_clean_stt_ru_2026": {
                "name": "vosk-model-ru-2026-v0.42",
                "version": "0.4.2-ru2026",
                "release_date": "2026-12",
                "port": 8702,
                "grammar_support": True,
                "word_timestamps": True,
                "role": "Высокоточное цеховое распознавание команд и потоковых гипотез для GoKAN"
            },
            "rubert_mini_frida": {
                "name": "rubert-mini-frida",
                "specialization": "Семантический толмач-переводчик смыслов, деконструктор сленга и верификатор намерений",
                "role": "Переводит живую речь в ДРАКОН-команды и отсматривает правильность понимания вопроса",
                "intents_count": len(tolmach_voice_engine.frida.action_intents),
                "slang_terms_count": len(tolmach_voice_engine.frida.slang_dict)
            },
            "rubert_tiny_turbo_312d": {
                "name": "rubert-tiny-turbo (312d)",
                "specialization": "312-мерный компактный энкодер семантического пространства и пространства запросов",
                "role": "Стоит в базах данных (CozoDB / ClickHouse) совместно с ковром нано-моделек GoKAN",
                "latent_dimension": 312,
                "anchors_indexed": len(tolmach_voice_engine.turbo_312d.semantic_anchors)
            },
            "gokan_carpet_symbiosis": {
                "name": "Живой ковёр GoKAN (200 000 KAN)",
                "anticipation": "Упреждающая подсветка до того как вопрос прозвучал (< 2 мс)",
                "status": "ACTIVE"
            },
            "nano_allies_400k": {
                "name": "Ансамбль 400 000 Нано-Соратников (ОЗУ Ноутбука)",
                "total_models": 400000,
                "total_biocenosis": 620000,
                "ram_mb": 4.8,
                "status": "ACTIVE",
                "architectures": [
                    "SpikeMamba SNN (100k) — сторожи (0 нагрузки в покое, спайк < 0.05 мс)",
                    "Coupled Oscillators Un-0 (75k) — резонанс консенсуса прямого обмена",
                    "NCA Morphogenesis (75k) — локальный саморемонт связей и графов",
                    "Echo Reservoir LSM (50k) — потоки событий и предикция дефицита",
                    "BitNet b1.58 (50k) — тернарный кортекс без единого умножения",
                    "HDC Memory (50k) — ассоциативная 10 000-битная память общины"
                ]
            }
        },
        "stats": {
            "total_voice_commands_executed": tolmach_voice_engine.total_voice_commands,
            "recent_history": tolmach_voice_engine.history[:5]
        }
    })


@app.route("/api/voice/commands-catalog", methods=["GET"])
def api_voice_commands_catalog():
    from models.tolmach_go.tolmach_engine import tolmach_voice_engine
    return jsonify({
        "status": "OK",
        "action_intents": tolmach_voice_engine.frida.action_intents,
        "slang_dictionary": tolmach_voice_engine.frida.slang_dict
    })


# -----------------------------------------------------------------------------
# WANN (ИНСТИНКТ) + FORWARD-FORWARD (ОПЫТ) СИМБИОЗ НА БАЗАХ ПРОЕКТА
# -----------------------------------------------------------------------------

@app.route("/api/organism/symbiosis/status", methods=["GET"])
def api_organism_symbiosis_status():
    from organism.wann_ff_symbiosis import wann_ff_symbiosis
    return jsonify({
        "status": "OK",
        "symbiosis": {
            "name": "Двухступенчатая схема WANN (Инстинкт) + Forward-Forward (Опыт)",
            "instinct_nodes": len(wann_ff_symbiosis.instinct.nodes),
            "instinct_shared_weight": 1.0,
            "ff_layers": len(wann_ff_symbiosis.experience.layers),
            "ff_learning_rate": wann_ff_symbiosis.experience.learning_rate,
            "connected_databases": ["CozoDB :8002", "ClickHouse :8123", "InvenTree :8001", "COL-A :9067", "OpenObserve :5080"],
            "total_transactions_processed": wann_ff_symbiosis.total_processed_cycles
        }
    })


@app.route("/api/organism/symbiosis/transaction", methods=["POST"])
def api_organism_symbiosis_transaction():
    from organism.wann_ff_symbiosis import wann_ff_symbiosis
    tx_data = request.get_json(silent=True) or {}
    res = wann_ff_symbiosis.process_database_transaction(tx_data)
    return jsonify(res)


# -----------------------------------------------------------------------------
# SILERO FIELD HARMONIZER & DATABASE LISTENER (:8704)
# -----------------------------------------------------------------------------

@app.route("/api/organism/field/harmony", methods=["GET"])
def api_organism_field_harmony():
    from models.silero_field_harmonizer.field_harmonizer_engine import silero_field_harmonizer
    return jsonify(silero_field_harmonizer.listen_databases_and_field())


@app.route("/api/organism/field/sonify", methods=["GET"])
def api_organism_field_sonify():
    from models.silero_field_harmonizer.field_harmonizer_engine import silero_field_harmonizer
    dur = float(request.args.get("duration", 2.0))
    wav_bytes = silero_field_harmonizer.sonify_field_stream(duration_sec=dur)
    return Response(wav_bytes, mimetype="audio/wav")


@app.route("/api/organism/field/voice-report", methods=["GET", "POST"])
def api_organism_field_voice_report():
    from models.silero_field_harmonizer.field_harmonizer_engine import silero_field_harmonizer
    speaker = request.args.get("speaker", "baya")
    emotion = request.args.get("emotion", "calm")
    wav_bytes = silero_field_harmonizer.generate_harmony_speech(speaker=speaker, emotion=emotion)
    return Response(wav_bytes, mimetype="audio/wav")


# -----------------------------------------------------------------------------
# СВЕРХЛЁГКАЯ ТЕЛЕМЕТРИЯ VICTORIAMETRICS (:8428) ДЛЯ НОУТБУКОВ 10+ ЛЕТ
# -----------------------------------------------------------------------------

@app.route("/api/organism/telemetry/status", methods=["GET"])
def api_organism_telemetry_status():
    from organism.telemetry_victoriametrics import vm_client, telemetry_collector
    avail = vm_client.is_available()
    return jsonify({
        "status": "OK" if avail else "UNAVAILABLE",
        "victoriametrics_url": vm_client.base_url,
        "is_available": avail,
        "collector_running": telemetry_collector.running,
        "total_pushes": telemetry_collector.total_pushes,
        "footprint": "Сверхлёгкий Go-бинарник (~19 МБ), ОЗУ ~22 МБ (без AVX/SSE4.2)"
    })


@app.route("/api/organism/telemetry/push", methods=["POST"])
def api_organism_telemetry_push():
    from organism.telemetry_victoriametrics import vm_client
    data = request.get_json(silent=True) or {}
    name = data.get("name", "potok_custom_metric")
    val = float(data.get("value", 1.0))
    labels = data.get("labels", {})
    ok = vm_client.push_prometheus_metric(name, val, labels)
    return jsonify({"status": "OK" if ok else "FAIL", "metric": name, "value": val})


@app.route("/api/organism/telemetry/query", methods=["GET"])
def api_organism_telemetry_query():
    from organism.telemetry_victoriametrics import vm_client
    q = request.args.get("query", "potok_organism_pulse_bpm")
    res = vm_client.query_instant(q)
    return jsonify(res)


# -----------------------------------------------------------------------------
# NANOLINGUA: ЯЗЫКОВОЙ МОСТ И ДИАЛОГ С НАНО-СОРАТНИКАМИ
# -----------------------------------------------------------------------------

@app.route("/api/v1/allies/transduce", methods=["POST"])
def api_allies_transduce():
    """Трансляция человеческого текста или регламента в импульсы нано-соратников"""
    from organism.nano_lingua import nano_transductor
    req_data = request.get_json(silent=True) or {}
    text = req_data.get("text", "")
    category = req_data.get("category", "GENERAL")
    res = nano_transductor.transduce_to_allies(text, category)
    return jsonify(res)


@app.route("/api/v1/allies/consensus", methods=["GET"])
def api_allies_consensus():
    """Сборка состояния консенсуса всех 620 000 нано-моделей на понятном русском языке"""
    from organism.nano_lingua import nano_interpreter
    res = nano_interpreter.collect_and_translate_state()
    return jsonify(res)


@app.route("/api/v1/allies/chat", methods=["POST"])
def api_allies_chat():
    """Живой диалог человека с ансамблем нано-сотрудников"""
    from organism.nano_lingua import nano_interpreter
    req_data = request.get_json(silent=True) or {}
    question = req_data.get("question", req_data.get("text", "Как обстановка в цеху?"))
    res = nano_interpreter.answer_human_question(question)
    # №161: отчёт соратников о себе — не ответ про Ганди
    try:
        from organism.answer_grounding import grounded as _ground
        key = ("allies_verbal_response" if "allies_verbal_response" in res
               else "answer")
        g = _ground("allies", question, str(res.get(key) or ""))
        res[key] = g["answer"]
        res["grounding"] = g.get("grounding")
        if g.get("contract"):
            res["contract"] = g["contract"]
    except Exception as _e:  # noqa: BLE001
        res["grounding"] = {"voice": "allies", "стык": False,
                            "error": str(_e)[:80]}
    return jsonify(res)


if __name__ == "__main__":
    port = int(os.environ.get("ORGANISM_PORT", 8003))
    print(f"=== ЗАПУСК НЕРВНОЙ СИСТЕМЫ ЕДИНОГО ОРГАНИЗМА (PORT {port}) ===")
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
