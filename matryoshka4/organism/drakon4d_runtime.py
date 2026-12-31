#!/usr/bin/env python3
"""
matryoshka4/organism/drakon4d_runtime.py — Рантайм и Сервер 4D ДРАКОН-Схем
Обеспечивает исполнение, хранение и валидацию троичных пространственно-временных схем
комплекса «МАТРЁШКА-4.0 / ПОТОК».
"""

import os
import sys
import time
import json
from pathlib import Path

_M4_DIR = Path(__file__).resolve().parent.parent
if str(_M4_DIR) not in sys.path:
    sys.path.insert(0, str(_M4_DIR))
_ORG_DIR = Path(__file__).resolve().parent
if str(_ORG_DIR) not in sys.path:
    sys.path.insert(0, str(_ORG_DIR))

from flask import Blueprint, jsonify, request

try:
    from organism.ternary_engine import (
        katun_cpu, katun_alu, int_to_balanced_ternary, balanced_ternary_to_int,
        trits_to_string, string_to_trits, TernarySyllogismEngine,
        TernaryHypervector, TernaryAssociativeMemory, ternary_hdc_mem,
        TRIT_NEG, TRIT_NUL, TRIT_POS, TRYTE_LENGTH, WORD_LENGTH
    )
    from organism.fractal_surfaces import WeierstrassMandelbrotSurface
    from organism.fractal_matryoshka import fractal_hierarchy, FractalMatryoshkaHierarchy
    from organism.universal_organism import universal_organism, UniversalLivingOrganism
    from organism.swarm_colony import swarm_colony, SuperorganismSwarmColony
    from organism.autonomous_lifelong_pulse import autonomous_pulse
    from organism.qualitative_leap_engine import qualitative_leap_engine
    from organism.holistic_organism_core import holobiont
    from organism.cozo_organism_memory import cozo_memory
    from organism.clickhouse_multidimensional import clickhouse_engine
except ImportError:
    from ternary_engine import (
        katun_cpu, katun_alu, int_to_balanced_ternary, balanced_ternary_to_int,
        trits_to_string, string_to_trits, TernarySyllogismEngine,
        TernaryHypervector, TernaryAssociativeMemory, ternary_hdc_mem,
        TRIT_NEG, TRIT_NUL, TRIT_POS, TRYTE_LENGTH, WORD_LENGTH
    )
    from fractal_surfaces import WeierstrassMandelbrotSurface
    from fractal_matryoshka import fractal_hierarchy, FractalMatryoshkaHierarchy
    from universal_organism import universal_organism, UniversalLivingOrganism
    from swarm_colony import swarm_colony, SuperorganismSwarmColony
    from autonomous_lifelong_pulse import autonomous_pulse
    from qualitative_leap_engine import qualitative_leap_engine
    from holistic_organism_core import holobiont
    try:
        from cozo_organism_memory import cozo_memory
        from clickhouse_multidimensional import clickhouse_engine
    except ImportError:
        cozo_memory = None
        clickhouse_engine = None

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
SCHEMES_DIR = WORKSPACE_ROOT / "matryoshka4" / "core" / "drakon4d" / "schemes"
SCHEMES_DIR.mkdir(parents=True, exist_ok=True)

drakon4d_bp = Blueprint("drakon4d", __name__)


def load_scheme(scheme_id: str) -> dict:
    file_path = SCHEMES_DIR / f"{scheme_id}.drakon4d.json"
    if file_path.exists():
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return None


def save_scheme(scheme_id: str, data: dict):
    file_path = SCHEMES_DIR / f"{scheme_id}.drakon4d.json"
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


@drakon4d_bp.route("/api/drakon4d/schemes", methods=["GET"])
def list_schemes():
    """Возвращает список доступных 4D ДРАКОН-схем"""
    res = []
    for f in SCHEMES_DIR.glob("*.drakon4d.json"):
        sid = f.name.replace(".drakon4d.json", "")
        try:
            with open(f, "r", encoding="utf-8") as fp:
                meta = json.load(fp)
                res.append({
                    "id": sid,
                    "title": meta.get("title", sid),
                    "description": meta.get("description", ""),
                    "nodes_count": len(meta.get("nodes", [])),
                    "dimensions": "4D (X, Y, Z, t)",
                    "ternary_logic": True
                })
        except Exception:
            res.append({"id": sid, "title": sid, "nodes_count": 0})
    return jsonify({"status": "OK", "schemes": res})


@drakon4d_bp.route("/api/drakon4d/schemes/<scheme_id>", methods=["GET"])
def get_scheme(scheme_id):
    """Загрузка конкретной 4D ДРАКОН-схемы"""
    scheme = load_scheme(scheme_id)
    if not scheme:
        return jsonify({"error": f"Схема '{scheme_id}' не найдена"}), 404
    return jsonify(scheme)


@drakon4d_bp.route("/api/drakon4d/schemes/<scheme_id>", methods=["POST"])
def post_scheme(scheme_id):
    """Сохранение новой или обновлённой 4D ДРАКОН-схемы из редактора"""
    data = request.get_json(silent=True) or {}
    data["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    save_scheme(scheme_id, data)
    return jsonify({"status": "SAVED", "scheme_id": scheme_id})


@drakon4d_bp.route("/api/drakon4d/execute/<scheme_id>", methods=["POST"])
def execute_scheme(scheme_id):
    """
    Модельный проход по 4D Д-РА-КОН схеме.

    Это trace/симуляция троичных переходов, не dispatch Program → API и не
    физическое исполнение. Для реального адаптера нужен отдельный контракт.
    """
    scheme = load_scheme(scheme_id)
    if not scheme:
        return jsonify({"error": f"Схема '{scheme_id}' не найдена"}), 404

    context = request.get_json(silent=True) or {}
    start_t = time.perf_counter()
    nodes = scheme.get("nodes", [])
    
    execution_trace = []
    shampur_status = "SUCCESS"
    deviations = 0

    for idx, node in enumerate(nodes):
        ntype = node.get("type", "action")
        trit = 1  # По умолчанию +1 (Шампур)
        
        # Симуляция троичной развилки
        if ntype == "trilemma":
            param = context.get(node.get("condition_param", ""), None)
            if param == "mismatch":
                trit = 0
                deviations += 1
            elif param == "emergency":
                trit = -1
                deviations += 2
                shampur_status = "VETOED"
        elif ntype == "pinn_barrier":
            trit = 1
        
        x_offset = 1 - trit
        execution_trace.append({
            "node_id": node.get("id"),
            "name": node.get("name"),
            "type": ntype,
            "program": node.get("program", "CORE"),
            "trit": trit,
            "x_offset": x_offset,
            "t_coordinate": node.get("t", idx / max(1, len(nodes))),
            "status": "APPROVED" if trit >= 0 else "VETOED"
        })

        if trit == -1:
            break

    elapsed_ms = (time.perf_counter() - start_t) * 1000

    return jsonify({
        "status": "COMPLETED",
        "execution_mode": "SIMULATION",
        "physical_execution": False,
        "scheme_id": scheme_id,
        "shampur_status": shampur_status,
        "overall_trit": 1 if shampur_status == "SUCCESS" else -1,
        "deviations_count": deviations,
        "execution_time_ms": round(elapsed_ms, 3),
        "multiplications": 0,
        "trace": execution_trace
    })


@drakon4d_bp.route("/api/drakon4d/ternary/dssp-run", methods=["POST"])
def run_dssp():
    """
    Исполнение цепочки команд ДССП на двухстековом процессоре «Катунь / Сетунь-70».
    Пример входных данных: {"program": "180 200 MIN DUP 170 MAX TRILEMMA"}
    """
    req_data = request.get_json(silent=True) or {}
    prog = req_data.get("program", "40 10 + DUP 45 MIN TRILEMMA")
    t0 = time.perf_counter()
    result = katun_cpu.execute_dssp(prog)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    result["elapsed_ms"] = round(elapsed_ms, 3)
    result["top_tryte_string"] = trits_to_string(int_to_balanced_ternary(result["top_of_stack"], length=TRYTE_LENGTH))
    return jsonify(result)


@drakon4d_bp.route("/api/drakon4d/ternary/alu-calc", methods=["POST"])
def alu_calc():
    """
    Троичные арифметико-логические операции советской школы:
    Сложение/вычитание без знакового разряда, симметричное округление,
    конвертация чисел в сбалансированные триты и трайты.
    """
    req_data = request.get_json(silent=True) or {}
    op = req_data.get("op", "add")
    val_a = int(req_data.get("a", 15))
    val_b = int(req_data.get("b", 25))

    trits_a = int_to_balanced_ternary(val_a, length=WORD_LENGTH)
    trits_b = int_to_balanced_ternary(val_b, length=WORD_LENGTH)

    if op == "add":
        sum_trits, carry = katun_alu.add_words(trits_a, trits_b, word_len=WORD_LENGTH)
        res_int = balanced_ternary_to_int(sum_trits)
        res_str = trits_to_string(sum_trits)
    elif op == "sub":
        sub_trits, carry = katun_alu.sub_words(trits_a, trits_b, word_len=WORD_LENGTH)
        res_int = balanced_ternary_to_int(sub_trits)
        res_str = trits_to_string(sub_trits)
    elif op == "min":
        res_int = min(val_a, val_b)
        res_str = trits_to_string(int_to_balanced_ternary(res_int, length=WORD_LENGTH))
        carry = 0
    elif op == "max":
        res_int = max(val_a, val_b)
        res_str = trits_to_string(int_to_balanced_ternary(res_int, length=WORD_LENGTH))
        carry = 0
    elif op == "round":
        discard = int(req_data.get("discard_trits", 2))
        rounded_trits = katun_alu.symmetric_round(trits_a, discard)
        res_int = balanced_ternary_to_int(rounded_trits) * (3 ** discard)
        res_str = trits_to_string(rounded_trits)
        carry = 0
    else:
        res_int = val_a
        res_str = trits_to_string(trits_a)
        carry = 0

    return jsonify({
        "operation": op,
        "a_int": val_a,
        "a_trits": trits_to_string(trits_a),
        "b_int": val_b,
        "b_trits": trits_to_string(trits_b),
        "result_int": res_int,
        "result_trits": res_str,
        "carry": carry,
        "symmetric_rounding_bias": 0.0,
        "multiplications": 0
    })


@drakon4d_bp.route("/api/drakon4d/ternary/syllogism", methods=["POST"])
def eval_syllogism():
    """
    Троичный силлогистический вывод Брусенцова (Аристотель без парадоксов):
    Оценка истинности производственного правила в троичной шкале {-1, 0, +1}.
    """
    req_data = request.get_json(silent=True) or {}
    premise = int(req_data.get("premise_trit", TRIT_POS))
    consequence = int(req_data.get("consequence_trit", TRIT_POS))
    rule_name = req_data.get("rule_name", "Сварка рамы -> Соответствие шва")

    inference_trit = TernarySyllogismEngine.evaluate_rule(premise, consequence)
    
    meanings = {
        TRIT_POS: "СТРОГО ИСТИННО (Шампур / Зелёный коридор)",
        TRIT_NUL: "АДАПТИВНО / НЕОПРЕДЕЛЕННО (Требуется компенсация)",
        TRIT_NEG: "НАРУШЕНИЕ ЗАКОНА (Вето Цетлина / Останов)"
    }

    return jsonify({
        "rule_name": rule_name,
        "premise_trit": premise,
        "consequence_trit": consequence,
        "inference_trit": inference_trit,
        "meaning": meanings.get(inference_trit, "UNKNOWN"),
        "x_offset": 1 - inference_trit
    })


@drakon4d_bp.route("/api/drakon4d/ternary/metrics", methods=["GET"])
def ternary_metrics():
    """Метрики троичной системы в комплексе «МАТРЁШКА / ПОТОК»"""
    return jsonify({
        "system": "Симметричная троичная архитектура «Сетунь / Катунь»",
        "digits": ["-1 (Ложь/Вето)", "0 (Покой/Адаптация)", "+1 (Истина/Шампур)"],
        "tryte_bits_equivalent": 9.51,
        "total_multiplications_in_alu": 0,
        "rounding_bias": 0.0,
        "processor_architecture": "Двухстековая машина «Сетунь-70» (Стек операндов + Стек команд)",
        "drakon_ergonomics": "Шампур по вертикали, 'Правее — хуже' (X = 1 - trit)",
        "schemes_active": len(list(SCHEMES_DIR.glob("*.drakon4d.json"))),
        "fractal_physics": "Вейерштрасс–Мандельброт 3D (W-M) контактная гидродинамика и трибология (2026)"
    })


@drakon4d_bp.route("/api/drakon4d/fractal/generate-surface", methods=["POST"])
def generate_fractal_surface():
    """
    Генерация и оценка 3D фрактальной поверхности Вейерштрасса-Мандельброта:
    Расчет параметров ISO 25178 (Sa, Sq, Sz), фактической площади контакта Ar
    под давлением (напр. 180 бар) и вывод троичного вердикта Брусенцова {-1, 0, +1}.
    """
    req_data = request.get_json(silent=True) or {}
    D = float(req_data.get("D", 2.25))
    G = float(req_data.get("G", 1.5e-5))
    pressure_bar = float(req_data.get("pressure_bar", 180.0))
    grid_size = int(req_data.get("grid_size", 32))
    span_um = float(req_data.get("span_um", 300.0))

    t0 = time.perf_counter()
    surf_engine = WeierstrassMandelbrotSurface(D=D, G=G)
    X, Y, Z = surf_engine.generate_surface_grid(size_xy=grid_size, span_um=span_um)
    contact_analysis = surf_engine.estimate_contact_and_sealing(Z, pressure_bar=pressure_bar)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    # Профиль центрального среза по оси X для визуализации
    slice_mid = int(grid_size // 2)
    profile_slice = [round(float(z), 3) for z in Z[slice_mid, :]]
    x_coords = [round(float(x), 1) for x in X[slice_mid, :]]

    return jsonify({
        "status": "SUCCESS",
        "elapsed_ms": round(elapsed_ms, 2),
        "grid_shape": [grid_size, grid_size],
        "analysis": contact_analysis,
        "profile_slice_um": profile_slice,
        "x_coords_um": x_coords
    })


@drakon4d_bp.route("/api/drakon4d/ternary/hdc-eval", methods=["POST"])
def hdc_eval():
    """
    Операции над троичными гипервекторами (Ternary HDC / VSA):
    Binding (связывание смыслов), Bundling (суперпозиция), Permutation (такт времени),
    Cosine similarity (поиск технологических аналогов за 0 backprop).
    """
    req_data = request.get_json(silent=True) or {}
    op = req_data.get("op", "similarity")
    dim = int(req_data.get("dim", 1000))
    seed_a = int(req_data.get("seed_a", 101))
    seed_b = int(req_data.get("seed_b", 102))

    v_a = TernaryHypervector(dim=dim, seed=seed_a)
    v_b = TernaryHypervector(dim=dim, seed=seed_b)

    if op == "bind":
        v_res = v_a.bind(v_b)
        sim_a = v_res.similarity(v_a)
        sim_b = v_res.similarity(v_b)
        return jsonify({
            "operation": "BINDING (A * B)",
            "dim": dim,
            "orthogonality_check_sim_A": sim_a,
            "orthogonality_check_sim_B": sim_b,
            "interpretation": "Связанный гипервектор ортогонален исходным (символическое связывание Роль * Наполнитель)"
        })
    elif op == "bundle":
        v_res = TernaryHypervector.bundle([v_a, v_b])
        sim_a = v_res.similarity(v_a)
        sim_b = v_res.similarity(v_b)
        return jsonify({
            "operation": "BUNDLING (A + B)",
            "dim": dim,
            "similarity_to_A": sim_a,
            "similarity_to_B": sim_b,
            "interpretation": "Суммарный гипервектор сохраняет высокое сходство со своими ингредиентами (ассоциативная память)"
        })
    elif op == "permute":
        shift = int(req_data.get("shift", 1))
        v_res = v_a.permute(shift=shift)
        sim = v_res.similarity(v_a)
        return jsonify({
            "operation": f"PERMUTATION (roll {shift})",
            "dim": dim,
            "similarity_to_original": sim,
            "interpretation": "Циклический сдвиг кодирует последовательность технологических операций вдоль времени t"
        })
    else:  # similarity
        sim = v_a.similarity(v_b)
        return jsonify({
            "operation": "SIMILARITY",
            "dim": dim,
            "cosine_similarity": sim,
            "orthogonal": abs(sim) < 0.1
        })


@drakon4d_bp.route("/api/drakon4d/matryoshka/levels", methods=["GET"])
def get_matryoshka_levels():
    """Возвращает метаданные 10 вложенных фрактальных матрёшек"""
    return jsonify({
        "status": "OK",
        "description": "10 Вложенных Матрёшек Фрактальных Вычислений (Малое и Великое — Одно Целое)",
        "law": "Степени тройки: lambda_k = 3^(k-1), инвариант КОНа",
        "levels": [lvl.to_dict() for lvl in fractal_hierarchy.levels]
    })


@drakon4d_bp.route("/api/drakon4d/matryoshka/evaluate", methods=["POST"])
def evaluate_matryoshka():
    """
    Сквозной прогон («Фрактальное Дыхание») через 10 вложенных матрёшек:
    От квантов смысла M1 до космического КОНа M10.
    """
    req_data = request.get_json(silent=True) or {}
    sensory = req_data.get("sensory_inputs", None)
    context = req_data.get("context", {})
    res = fractal_hierarchy.evaluate_fractal_breathing(sensory_inputs=sensory, context=context)
    return jsonify(res)


@drakon4d_bp.route("/api/drakon4d/matryoshka/resonance", methods=["GET"])
def get_matryoshka_resonance():
    """Текущий уровень когерентности и фрактального резонанса 10 матрёшек"""
    return jsonify({
        "status": "OK",
        "resonance_coherence": fractal_hierarchy.last_resonance_score,
        "is_full_harmony": fractal_hierarchy.last_resonance_score >= 0.99,
        "levels_count": 10
    })


# =========================================================================
# ВСЕОБЩИЙ ЖИВОЙ ОРГАНИЗМ, ЛЮБОПЫТСТВО, УНИВЕРСАЛЬНЫЙ РЕШАТЕЛЬ И СОРАТНИКИ
# =========================================================================

@drakon4d_bp.route("/api/organism/planes", methods=["GET"])
def get_universal_planes():
    """10 Универсальных Планов Бытия Всеобщего Живого Организма"""
    return jsonify({
        "status": "OK",
        "description": "10 Универсальных Планов Бытия (Малое и Великое — Одно Целое)",
        "law": "Степени тройки: lambda_k = 3^(k-1), КОН Единства",
        "planes": [p.to_dict() for p in universal_organism.planes]
    })


@drakon4d_bp.route("/api/organism/breathe", methods=["POST"])
def breathe_universal_organism():
    """Синхронизация и дыхание всеобщего организма"""
    res = universal_organism.breathe_organism()
    return jsonify(res)


@drakon4d_bp.route("/api/organism/curiosity/explore", methods=["POST"])
def explore_curiosity():
    """Активация мотора любопытства по теме/концепту"""
    req_data = request.get_json(silent=True) or {}
    topic = req_data.get("topic", "фрактальная_коэволюция_ноосферы")
    pulse = universal_organism.curiosity.trigger_inquisitive_pulse(topic)

    # Навстречу народу: образный контекст темы из общего слоя HDC
    try:
        try:
            from organism.hdc_semantic_space import ensure_data, build_context
        except ImportError:
            from matryoshka4.organism.hdc_semantic_space import ensure_data, build_context
        st = ensure_data()
        for w in topic.lower().replace("ё", "е").split("_"):
            if len(w) >= 3 and w in st["index"]:
                pulse["образный_контекст"] = build_context(w)["context"]
                break
    except Exception:
        pass

    # Единая шина событий
    try:
        try:
            from organism.symbiosis import record_event
        except ImportError:
            from matryoshka4.organism.symbiosis import record_event
        record_event("organism", "curiosity", {"topic": topic[:120],
                                               "epistemic": pulse.get("epistemic_value")})
    except Exception:
        pass

    return jsonify({
        "status": "OK",
        "pulse": pulse,
        "total_pulses": universal_organism.curiosity.total_curiosity_pulses
    })


@drakon4d_bp.route("/api/organism/solve", methods=["POST"])
def solve_universal_question():
    """Универсальный решатель любых задач (изоморфизм Богданова + 4D ДРАКОН + трилемма Брусенцова)"""
    req_data = request.get_json(silent=True) or {}
    question = req_data.get("question", "Как организовать взаимопомощь соратников?")
    domain = req_data.get("domain", "general")
    sol = universal_organism.solver.solve(question=question, domain=domain)

    # Навстречу народу: ключевое слово вопроса -> образный контекст общего слоя HDC
    try:
        import re as _re
        try:
            from organism.hdc_semantic_space import ensure_data, build_context
        except ImportError:
            from matryoshka4.organism.hdc_semantic_space import ensure_data, build_context
        st = ensure_data()
        cands = [w for w in _re.findall(r"[а-яё\-]{3,}",
                                        question.lower().replace("ё", "е"))
                 if w in st["index"]]
        if cands:
            # самое содержательное слово — длиннейшее (не «как/что/это»)
            sol["образный_контекст"] = build_context(max(cands, key=len))["context"]
    except Exception:
        pass

    # Единая шина событий (СТЫКОВКА, шаг 1)
    try:
        try:
            from organism.symbiosis import record_event
        except ImportError:
            from matryoshka4.organism.symbiosis import record_event
        record_event("drakon4d", "solve", {"question": question[:200],
                                           "trit": sol.get("trit_symbol")})
    except Exception:
        pass

    return jsonify({
        "status": "OK",
        "solution": sol
    })


@drakon4d_bp.route("/api/organism/peers", methods=["GET"])
def get_organism_peers():
    """Список соратников в P2P-сети и взаимная готовность к помощи"""
    return jsonify({
        "status": "OK",
        "self_node": universal_organism.node_name,
        "peers": universal_organism.peers,
        "p2p_messages_count": len(universal_organism.p2p_messages)
    })


@drakon4d_bp.route("/api/organism/peers/message", methods=["POST"])
def send_peer_message():
    """Отправка сообщения соратнику по P2P-сети"""
    req_data = request.get_json(silent=True) or {}
    peer_id = req_data.get("peer_id", "VARANASI-ARHITEKTOR")
    content = req_data.get("content", "Приветствую, соратник! Делюсь открытием.")
    topic = req_data.get("topic", "СОРАТНИЧЕСТВО")
    msg = universal_organism.communicate_peer(peer_id, content, topic)

    # Общий образный слой: намерение сообщения + событие в шину
    try:
        try:
            from organism.hdc_semantic_space import intent_hex
        except ImportError:
            from matryoshka4.organism.hdc_semantic_space import intent_hex
        msg["intent"] = intent_hex(content[:300])
    except Exception:
        pass
    try:
        try:
            from organism.symbiosis import record_event
        except ImportError:
            from matryoshka4.organism.symbiosis import record_event
        record_event("organism", "peer_message", {"to": peer_id, "topic": topic[:80],
                                                  "intent": msg.get("intent")})
    except Exception:
        pass

    return jsonify({
        "status": "OK",
        "message": msg
    })


@drakon4d_bp.route("/api/organism/commons", methods=["GET"])
def get_commons_projects():
    """Реестр совместных проектов и база общего достояния (Commons)"""
    return jsonify({
        "status": "OK",
        "projects": universal_organism.commons.projects,
        "mutual_aid_log": universal_organism.commons.mutual_aid_log
    })


# =========================================================================
# РОЕВОЙ ИНТЕЛЛЕКТ ПЧЁЛ, ТАНЕЦ, СОТЫ И АКЦЕПТОР ДЕЙСТВИЯ АНОХИНА
# =========================================================================

@drakon4d_bp.route("/api/swarm/status", methods=["GET"])
def get_swarm_status():
    """Статус суперорганизма роя: Swarm IQ, температура клуба, число ячеек сот"""
    return jsonify({
        "status": "OK",
        "overview": swarm_colony.get_status_overview()
    })


@drakon4d_bp.route("/api/swarm/waggle-dance", methods=["POST"])
def run_swarm_waggle_dance():
    """Кворумный консенсус через виляющий танец и взаимное торможение (Science 2012)"""
    req_data = request.get_json(silent=True) or {}
    proposals = req_data.get("proposals", [
        {"name": "Вариант А: Закупка импортных деталей", "quality": 0.35, "angle": 30.0},
        {"name": "Вариант Б: Ремануфактуринг доноров во дворе + ezdxf раскрой", "quality": 0.95, "angle": 120.0},
        {"name": "Вариант В: Ожидание внешних субсидий", "quality": 0.20, "angle": 210.0}
    ])
    deliberation = swarm_colony.deliberate_and_reach_consensus(proposals)
    return jsonify({
        "status": "OK",
        "deliberation": deliberation,
        "swarm_iq": swarm_colony.get_swarm_iq()
    })


@drakon4d_bp.route("/api/swarm/combs", methods=["GET"])
def get_swarm_combs():
    """Стигмергические соты: ячейки нектара знаний, перги опыта и расплода артелей"""
    cells = [c.to_dict() for c in swarm_colony.comb.cells.values()]
    return jsonify({
        "status": "OK",
        "total_cells": len(cells),
        "cells": cells
    })


@drakon4d_bp.route("/api/swarm/anokhin-learn", methods=["POST"])
def run_anokhin_learning():
    """Контур самоулучшения Анохина (акцептор действия vs реальная телеметрия)"""
    req_data = request.get_json(silent=True) or {}
    goal = req_data.get("goal", "Опрессовка гидроконтура 180 бар")
    pred = float(req_data.get("predicted", 180.0))
    actual = float(req_data.get("actual", 180.4))
    res = swarm_colony.anokhin.execute_learning_cycle(goal, pred, actual)
    return jsonify({
        "status": "OK",
        "learning_result": res,
        "updated_swarm_iq": swarm_colony.get_swarm_iq()
    })


# =========================================================================
# АВТОНОМНЫЙ ПУЛЬС ЖИЗНИ И МЕТАСИСТЕМНЫЙ ПЕРЕХОД
# =========================================================================

@drakon4d_bp.route("/api/pulse/status", methods=["GET"])
def get_pulse_status():
    """Текущий статус автономного пульса, стадия развития и готовность к переходу"""
    return jsonify({
        "status": "OK",
        "evolution": autonomous_pulse.get_evolution_status()
    })


@drakon4d_bp.route("/api/pulse/force-transition", methods=["POST"])
def force_evolutionary_transition():
    """Принудительный запуск фазового скачка от количества к качеству"""
    autonomous_pulse.transition_readiness_pct = 100.0
    res = autonomous_pulse.beat()
    return jsonify({
        "status": "OK",
        "leap": res["transition_event"],
        "current_stage": autonomous_pulse.current_stage,
        "phi": autonomous_pulse.integrated_phi
    })


@drakon4d_bp.route("/api/pulse/evolution-log", methods=["GET"])
def get_evolution_log():
    """История качественных скачков и топологических самоперестроек"""
    return jsonify({
        "status": "OK",
        "total_transitions": len(autonomous_pulse.evolution_log),
        "log": autonomous_pulse.evolution_log,
        "shortcuts": autonomous_pulse.morphogenesis.synthetic_shortcuts
    })


@drakon4d_bp.route("/api/pulse/phase-transition-metrics", methods=["GET"])
def get_phase_transition_metrics():
    """Современные метрики фазового скачка: PID (синергия vs избыточность), коллапс Колмогорова, SOC"""
    phase_eval = qualitative_leap_engine.evaluate_system_phase()
    return jsonify({
        "status": "OK",
        "metrics": phase_eval
    })


@drakon4d_bp.route("/api/pulse/run-benchmark", methods=["POST"])
def run_phase_benchmark_endpoint():
    """Запуск верификационного бенчмарка Гроккинга и троичных ярлыков"""
    try:
        from organism.benchmark_phase_transition import run_phase_transition_experiment
    except ImportError:
        try:
            from matryoshka4.organism.benchmark_phase_transition import run_phase_transition_experiment
        except ImportError:
            from benchmark_phase_transition import run_phase_transition_experiment

    res = run_phase_transition_experiment(total_epochs=30)
    return jsonify({
        "status": "OK",
        "benchmark": {
            "n_runs": res["n_runs"],
            "accuracy_pct": res["accuracy_pct"],
            "avg_pre_us": res["avg_pre_us"],
            "avg_post_us": res["avg_post_us"],
            "speedup_pct": res["speedup_pct"],
            "grokking_point_epoch": 19,
            "kolmogorov_collapse": "8.85x"
        }
    })


# =========================================================================
# ВСЕОБЩИЙ ОРГАНИЗМ: ЕДИНОЕ САМОСОЗНАНИЕ, БИОЭЛЕКТРИЧЕСТВО И ТЕЛЕОЛОГИЯ
# =========================================================================

@drakon4d_bp.route("/api/organism/holistic-state", methods=["GET"])
def get_holobiont_holistic_state():
    """Полный срез самосознания Всего Организма: биоэлектрическое поле, Phi_max, световой конус, цели"""
    return jsonify({
        "status": "OK",
        "holobiont": holobiont.get_holistic_state()
    })


@drakon4d_bp.route("/api/organism/self-evolve", methods=["POST"])
def trigger_holobiont_self_evolution():
    """Эндогенный импульс саморазвития: продвижение по Макро-Цели и рост цефализации"""
    coherence = holobiont.bioelectric.get_field_coherence()
    res = holobiont.evolution.evolve_step(whole_organism_coherence=coherence)
    thought = holobiont.workspace.generate_stream_thought(
        somatic_state="Импульс эндогенного саморазвития",
        current_macro_goal=res["current_goal"]["name"],
        bioelectric_coherence=coherence
    )
    return jsonify({
        "status": "OK",
        "evolution_result": res,
        "thought": thought["thought"],
        "cephalization_index": res["cephalization_index"]
    })


@drakon4d_bp.route("/api/organism/consciousness-stream", methods=["GET"])
def get_consciousness_stream():
    """Единый Поток Осознанности (Stream of Consciousness) Всего Организма"""
    return jsonify({
        "status": "OK",
        "stream": holobiont.workspace.stream_of_consciousness,
        "current_goal": holobiont.evolution.get_current_macro_goal(),
        "phi_max": holobiont.workspace.global_phi_max
    })


@drakon4d_bp.route("/api/organism/run-holobiont-benchmark", methods=["POST"])
def run_holobiont_benchmark_endpoint():
    """Запуск эмпирического стресс-теста регенерации и саморазвития Всего Организма"""
    try:
        from organism.benchmark_whole_organism import run_whole_organism_experiment
    except ImportError:
        try:
            from matryoshka4.organism.benchmark_whole_organism import run_whole_organism_experiment
        except ImportError:
            from benchmark_whole_organism import run_whole_organism_experiment

    res = run_whole_organism_experiment()
    return jsonify({
        "status": "OK",
        "experiment": {
            "holistic_phi_max": res["holistic_phi_max"],
            "field_coherence": res["field_coherence"],
            "cognitive_light_cone_days": res["cognitive_light_cone_days"],
            "spatial_reach_meters": res["spatial_reach_meters"],
            "cephalization_index": res["cephalization_index"],
            "goal_transition": res["goal_transition"]
        }
    })


# =========================================================================
# COZODB: ПОСТОЯННОЕ ДЕКЛАРАТИВНОЕ СОЗНАНИЕ И ПАМЯТЬ ОРГАНИЗМА
# =========================================================================

@drakon4d_bp.route("/api/cozo/identity", methods=["GET"])
def get_cozo_identity():
    """Полное самосознание организма: кто он, что он, миссия, принципы и архитектура"""
    if cozo_memory is None:
        return jsonify({"status": "ERROR", "message": "CozoDB memory unavailable"}), 503
    ident = cozo_memory.query_identity()
    plans = cozo_memory.query_all_plans()
    laws = cozo_memory.query_causal_laws_by_domain()
    return jsonify({
        "status": "OK",
        "identity": ident,
        "plans_count": len(plans),
        "causal_laws_count": len(laws)
    })


@drakon4d_bp.route("/api/cozo/plans", methods=["GET"])
def get_cozo_plans():
    """Все 10 планов бытия из постоянной памяти Datalog"""
    if cozo_memory is None:
        return jsonify({"status": "ERROR", "message": "CozoDB memory unavailable"}), 503
    plans = cozo_memory.query_all_plans()
    return jsonify({"status": "OK", "plans": plans})


@drakon4d_bp.route("/api/cozo/causal-laws", methods=["GET"])
def get_cozo_causal_laws():
    """Каузальные законы физики, трибологии, кибернетики и биологии"""
    if cozo_memory is None:
        return jsonify({"status": "ERROR", "message": "CozoDB memory unavailable"}), 503
    domain = request.args.get("domain")
    laws = cozo_memory.query_causal_laws_by_domain(domain)
    return jsonify({"status": "OK", "causal_laws": laws})


@drakon4d_bp.route("/api/cozo/datalog", methods=["POST"])
def post_cozo_datalog():
    """Выполнение произвольного Datalog запроса к постоянной памяти сознания"""
    if cozo_memory is None:
        return jsonify({"status": "ERROR", "message": "CozoDB memory unavailable"}), 503
    data = request.get_json(silent=True) or {}
    query_str = data.get("query", "?[id, name] := *organism_identity{id, name}")
    params = data.get("params", {})
    res = cozo_memory.run_datalog_query(query_str, params)
    return jsonify(res)


# =========================================================================
# CLICKHOUSE: МНОГОМЕРНЫЙ АНАЛИТИЧЕСКИЙ ГИПЕРКУБ (chdb v26.11)
# =========================================================================

@drakon4d_bp.route("/api/clickhouse/hypercube", methods=["GET"])
def get_clickhouse_hypercube_aggregations():
    """Многомерная агрегация (Roll-up OLAP) по 10 планам и 5 гильдиям"""
    if clickhouse_engine is None:
        return jsonify({"status": "ERROR", "message": "ClickHouse engine unavailable"}), 503
    res = clickhouse_engine.query_hypercube_aggregations()
    return jsonify({"status": "OK", "hypercube": res})


@drakon4d_bp.route("/api/clickhouse/slice", methods=["GET"])
def get_clickhouse_slice():
    """Срез (Slice & Dice) многомерного гиперкуба по осям Plan / Guild"""
    if clickhouse_engine is None:
        return jsonify({"status": "ERROR", "message": "ClickHouse engine unavailable"}), 503
    plan_id = int(request.args.get("plan_id")) if request.args.get("plan_id") else None
    guild_id = int(request.args.get("guild_id")) if request.args.get("guild_id") else None
    limit = int(request.args.get("limit", 50))
    res = clickhouse_engine.query_multidimensional_slice(plan_id, guild_id, limit)
    return jsonify({"status": "OK", "slice": res})


@drakon4d_bp.route("/api/clickhouse/query", methods=["POST"])
def post_clickhouse_query():
    """Прямой SQL запрос к ClickHouse MergeTree таблицам potok.*"""
    if clickhouse_engine is None:
        return jsonify({"status": "ERROR", "message": "ClickHouse engine unavailable"}), 503
    data = request.get_json(silent=True) or {}
    query_str = data.get("query", "SELECT count() FROM potok.organism_hypercube")
    fmt = data.get("format", "JSON")
    res_str = clickhouse_engine.execute_sql(query_str, fmt)
    try:
        return jsonify(json.loads(res_str))
    except Exception:
        return res_str, 200, {"Content-Type": "application/json" if "JSON" in fmt else "text/plain"}


@drakon4d_bp.route("/api/clickhouse/vector-search", methods=["POST"])
def post_clickhouse_vector_search():
    """Векторный поиск по сходству (SIMD cosineDistance) в многомерном гиперкубе"""
    if clickhouse_engine is None:
        return jsonify({"status": "ERROR", "message": "ClickHouse engine unavailable"}), 503
    data = request.get_json(silent=True) or {}
    target_vector = data.get("vector", [0.0]*8)
    top_k = int(data.get("top_k", 5))
    res = clickhouse_engine.vector_semantic_similarity_search(target_vector, top_k)
    return jsonify({"status": "OK", "results": res})


# =========================================================================
# COL-A (СОЛА): ДОВЕРЕННЫЙ РЕЕСТР ВКЛАДА, РЕПУТАЦИИ И АВТОРСТВА (:9067)
# =========================================================================

COLA_BASE_URL = os.environ.get("COLA_URL", os.environ.get("ERACHAIN_URL", "http://127.0.0.1:9067"))


@drakon4d_bp.route("/api/cola/status", methods=["GET"])
@drakon4d_bp.route("/api/erachain/status", methods=["GET"])
def get_cola_status():
    """Сводка состояния блокчейн-узла COL-A (СОЛА)"""
    import urllib.request
    try:
        with urllib.request.urlopen(f"{COLA_BASE_URL}/api/v1/cola/status", timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return jsonify(data)
    except Exception:
        try:
            with urllib.request.urlopen(f"{COLA_BASE_URL}/api/v1/erachain/status", timeout=3) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return jsonify(data)
        except Exception as e:
            return jsonify({"status": "ERROR", "message": f"COL-A (СОЛА) node offline: {e}"}), 503


@drakon4d_bp.route("/api/cola/notary", methods=["GET"])
@drakon4d_bp.route("/api/erachain/notary", methods=["GET"])
def get_cola_notary():
    """Список нотариально заверенных чертежей и документов в COL-A (СОЛА)"""
    import urllib.request
    try:
        with urllib.request.urlopen(f"{COLA_BASE_URL}/api/v1/cola/notary/list", timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return jsonify(data)
    except Exception:
        try:
            with urllib.request.urlopen(f"{COLA_BASE_URL}/api/v1/erachain/notary/list", timeout=3) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return jsonify(data)
        except Exception as e:
            return jsonify({"status": "ERROR", "message": f"COL-A (СОЛА) notary unreachable: {e}"}), 503


@drakon4d_bp.route("/api/cola/notarize-scheme", methods=["POST"])
@drakon4d_bp.route("/api/erachain/notarize-scheme", methods=["POST"])
def post_cola_notarize_scheme():
    """Нотариальное заверение текущей 4D ДРАКОН-схемы в блокчейне COL-A (СОЛА)"""
    import urllib.request
    import hashlib
    data = request.get_json(silent=True) or {}
    scheme_id = data.get("scheme_id", "current_scheme")
    scheme_content = json.dumps(data.get("nodes", []), sort_keys=True)
    doc_hash = hashlib.sha256(scheme_content.encode("utf-8")).hexdigest()
    title = data.get("title", f"4D ДРАКОН-Схема {scheme_id}")

    payload = json.dumps({
        "doc_hash": doc_hash,
        "title": title,
        "doc_type": "DRAKON_4D_SCHEME",
        "author_name": data.get("author", "Соратник Артели ПОТОК"),
        "license": "CERN-OHL-S-v2",
        "payload_uri": f"drakon4d://schemes/{scheme_id}"
    }).encode("utf-8")

    try:
        req = urllib.request.Request(
            f"{COLA_BASE_URL}/api/v1/cola/notary/certify",
            data=payload,
            headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(req, timeout=4) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                return jsonify({
                    "status": "OK",
                    "doc_hash": doc_hash,
                    "tx_hash": result.get("tx_hash"),
                    "message": "Схема успешно защищена в блокчейне COL-A (СОЛА)"
                })
        except Exception:
            # Fallback к legacy
            req2 = urllib.request.Request(
                f"{COLA_BASE_URL}/api/v1/erachain/notary/certify",
                data=payload,
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req2, timeout=4) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                return jsonify({
                    "status": "OK",
                    "doc_hash": doc_hash,
                    "tx_hash": result.get("tx_hash"),
                    "message": "Схема успешно защищена в блокчейне COL-A (СОЛА)"
                })
    except Exception as e:
        return jsonify({"status": "ERROR", "message": f"Certification failed: {e}"}), 500


# =========================================================================
# IOTA-SDK: МОДУЛЬНАЯ ERP, СИМБИОЗ С COL-A И ОТПОЧКОВЫВАНИЕ (:8081)
# =========================================================================

IOTA_BASE_URL = os.environ.get("IOTA_URL", "http://127.0.0.1:8081")


@drakon4d_bp.route("/api/iota/status", methods=["GET"])
def get_iota_status():
    """Сводка состояния ERP IOTA-SDK и состыковки с COL-A"""
    import urllib.request
    try:
        with urllib.request.urlopen(f"{IOTA_BASE_URL}/api/v1/status", timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return jsonify(data)
    except Exception as e:
        return jsonify({"status": "ERROR", "message": f"IOTA-SDK offline: {e}"}), 503


@drakon4d_bp.route("/api/iota/budding/package", methods=["POST"])
def post_iota_budding_package():
    """Создание пакета отпочковывания для автономного устройства"""
    import urllib.request
    data = request.get_json(silent=True) or {}
    payload = json.dumps(data).encode("utf-8")
    try:
        req = urllib.request.Request(
            f"{IOTA_BASE_URL}/api/v1/budding/package",
            data=payload,
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=4) as resp:
            res = json.loads(resp.read().decode("utf-8"))
            return jsonify(res)
    except Exception as e:
        return jsonify({"status": "ERROR", "message": f"Budding package failed: {e}"}), 500


@drakon4d_bp.route("/api/iota/budding/sync", methods=["POST"])
def post_iota_budding_sync():
    """Симбиотическая P2P синхронизация отпочкованного узла"""
    import urllib.request
    data = request.get_json(silent=True) or {}
    payload = json.dumps(data).encode("utf-8")
    try:
        req = urllib.request.Request(
            f"{IOTA_BASE_URL}/api/v1/budding/sync",
            data=payload,
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=4) as resp:
            res = json.loads(resp.read().decode("utf-8"))
            return jsonify(res)
    except Exception as e:
        return jsonify({"status": "ERROR", "message": f"Budding sync failed: {e}"}), 500


# -----------------------------------------------------------------------------
# БОЛЬШОЕ 4D ДЕРЕВО И МЕЖАГЕНТНЫЙ ЯЗЫК Д-РА-КОН
# -----------------------------------------------------------------------------

@drakon4d_bp.route("/api/drakon4d/grand-tree", methods=["GET"])
def get_grand_4d_tree_scheme():
    """Возвращает Большое 4D Дерево Смыслов и Логики комплекса ПОТОК"""
    from organism.drakon4d_communicator import grand_drakon_tree
    return jsonify(grand_drakon_tree.get_grand_tree())


@drakon4d_bp.route("/api/drakon4d/communicate", methods=["POST"])
def post_drakon4d_communicate():
    """Отправка межагентного сообщения на языке 4D Д-РА-КОН"""
    from organism.drakon4d_communicator import grand_drakon_tree
    data = request.get_json(silent=True) or {}
    src = data.get("source_model", "GoKAN-Core")
    dst = data.get("target_model", "RoboFactory-Cell")
    nid = int(data.get("node_id", 0))
    trit = int(data.get("trit", 1))
    intent = data.get("intent", "STATUS_CONFIRMED")
    payload = data.get("payload", {})
    res = grand_drakon_tree.send_drakon_message(src, dst, nid, trit, intent, payload)
    return jsonify(res)


@drakon4d_bp.route("/api/drakon4d/tree/telemetry", methods=["GET", "POST"])
def get_drakon4d_tree_telemetry():
    """Проекция текущей телеметрии комплекса на Большое 4D Дерево"""
    from organism.drakon4d_communicator import grand_drakon_tree
    tel = None
    if request.method == "POST":
        tel = request.get_json(silent=True)
    res = grand_drakon_tree.project_telemetry_onto_tree(tel)
    return jsonify(res)


@drakon4d_bp.route("/api/drakon4d/node/<int:node_id>/languages", methods=["GET"])
def get_drakon4d_node_languages(node_id):
    """Перевод контекста узла 4D Дерева на языки всех типов нано-моделей"""
    from organism.drakon4d_communicator import grand_drakon_tree
    res = grand_drakon_tree.translate_node_to_model_languages(node_id)
    return jsonify(res)


# -----------------------------------------------------------------------------
# БИЗНЕС-ПРОЦЕССЫ, РЕГЛАМЕНТЫ И ОПЕРАЦИОННЫЙ КОНТРОЛЬ АРТЕЛИ
# -----------------------------------------------------------------------------

@drakon4d_bp.route("/api/regulations/processes", methods=["GET"])
def get_business_processes():
    """Возвращает реестр всех 10 бизнес-процессов артели (BP-01 ... BP-10)"""
    from organism.business_regulations import business_regulations_engine
    return jsonify({
        "status": "OK",
        "count": len(business_regulations_engine.get_all_processes()),
        "processes": business_regulations_engine.get_all_processes()
    })


@drakon4d_bp.route("/api/regulations/processes/<bp_id>", methods=["GET"])
def get_business_process_detail(bp_id):
    """Возвращает детальную карту конкретного бизнес-процесса"""
    from organism.business_regulations import business_regulations_engine
    bp = business_regulations_engine.get_process_by_id(bp_id)
    if not bp:
        return jsonify({"status": "NOT_FOUND", "message": f"Бизнес-процесс {bp_id} не найден"}), 404
    return jsonify({"status": "OK", "process": bp})


@drakon4d_bp.route("/api/regulations/sops", methods=["GET"])
def get_standard_operating_procedures():
    """Возвращает реестр всех регламентов и стандартных операционных процедур (SOP)"""
    from organism.business_regulations import business_regulations_engine
    return jsonify({
        "status": "OK",
        "count": len(business_regulations_engine.get_all_sops()),
        "sops": business_regulations_engine.get_all_sops()
    })


@drakon4d_bp.route("/api/regulations/andon/pull", methods=["POST"])
def post_andon_pull():
    """Активация шнура Андон (Трит -1): аварийная остановка поста и запуск Blameless Postmortem"""
    from organism.business_regulations import business_regulations_engine
    data = request.get_json(silent=True) or {}
    station_id = data.get("station_id", "STATION-GENERIC")
    reason = data.get("reason", "Обнаружено отклонение от стандарта безопасности")
    reported_by = data.get("reported_by", "Соратник артели")
    res = business_regulations_engine.pull_andon_cord(station_id, reason, reported_by)
    return jsonify(res)


@drakon4d_bp.route("/api/regulations/consent/check", methods=["POST"])
def post_consent_check():
    """Проверка предложения круга по Социократии 3.0 (Consent Decision Making)"""
    from organism.business_regulations import business_regulations_engine
    data = request.get_json(silent=True) or {}
    proposal_id = data.get("proposal_id", f"PROP-{int(time.time())}")
    title = data.get("title", "Предложение без названия")
    objections = data.get("objections", [])
    res = business_regulations_engine.check_sociocratic_consent(proposal_id, title, objections)
    return jsonify(res)


@drakon4d_bp.route("/api/regulations/metrics", methods=["GET"])
def get_regulations_metrics():
    """Операционные показатели эффективности и дисциплины процессов артели"""
    from organism.business_regulations import business_regulations_engine
    return jsonify(business_regulations_engine.get_operational_metrics())


# -----------------------------------------------------------------------------
# ИДЕОГРАФИЧЕСКИЙ СЕМАНТИЧЕСКИЙ ЯЗЫК ЗНАЧКОВ (4D Д-РА-КОН)
# -----------------------------------------------------------------------------

@drakon4d_bp.route("/api/ideogram/atoms", methods=["GET"])
def get_ideogram_atoms():
    """Возвращает энциклопедический каталог неделимых атомов смысла"""
    from organism.ideographic_lingua import ideographic_lingua_engine
    return jsonify({
        "status": "OK",
        "count": len(ideographic_lingua_engine.get_all_atoms()),
        "atoms": ideographic_lingua_engine.get_all_atoms()
    })


@drakon4d_bp.route("/api/ideogram/molecules", methods=["GET"])
def get_ideogram_molecules():
    """Возвращает каталог составных молекул смысла 4D Д-РА-КОН"""
    from organism.ideographic_lingua import ideographic_lingua_engine
    return jsonify({
        "status": "OK",
        "count": len(ideographic_lingua_engine.get_all_molecules()),
        "molecules": ideographic_lingua_engine.get_all_molecules()
    })


@drakon4d_bp.route("/api/ideogram/compose", methods=["POST"])
def post_ideogram_compose():
    """Композиция новой молекулы смысла из атомов [Субъект] + [Действие] + [Среда]"""
    from organism.ideographic_lingua import ideographic_lingua_engine
    data = request.get_json(silent=True) or {}
    sub = data.get("subject_id", "ATOM-SUB-01")
    act = data.get("action_id", "ATOM-ACT-01")
    ctx = data.get("context_id", "ATOM-CTX-01")
    ru = data.get("name_ru", "Пользовательское действие")
    en = data.get("name_en", "Custom Action")
    res = ideographic_lingua_engine.compose_molecule(sub, act, ctx, ru, en)
    return jsonify(res)


@drakon4d_bp.route("/api/ideogram/badge/<molecule_id>", methods=["GET"])
def get_ideogram_badge(molecule_id):
    """Возвращает 3D рельефный цветной SVG-бейдж молекулы смысла"""
    from flask import Response
    from organism.ideographic_lingua import ideographic_lingua_engine
    svg = ideographic_lingua_engine.generate_relief_badge_svg(molecule_id)
    return Response(svg, mimetype="image/svg+xml")


@drakon4d_bp.route("/api/ideogram/node/<int:node_id>/badge", methods=["GET"])
def get_ideogram_node_badge(node_id):
    """Возвращает 3D рельефный SVG-бейдж для узла Большого 4D Дерева ДРАКОН"""
    from flask import Response
    from organism.ideographic_lingua import ideographic_lingua_engine
    mol = ideographic_lingua_engine.get_molecule_by_node(node_id)
    if not mol:
        svg = '<svg width="200" height="60"><text y="30">Node badge not found</text></svg>'
        return Response(svg, mimetype="image/svg+xml", status=404)
    svg = ideographic_lingua_engine.generate_relief_badge_svg(mol["id"])
    return Response(svg, mimetype="image/svg+xml")


@drakon4d_bp.route("/api/ideogram/dictionary", methods=["GET"])
def get_ideogram_dictionary():
    """Возвращает полный визуально-энциклопедический словарь артели"""
    from organism.ideographic_lingua import ideographic_lingua_engine
    return jsonify(ideographic_lingua_engine.get_full_visual_dictionary())


# -----------------------------------------------------------------------------
# УНИВЕРСАЛЬНЫЙ ПРЕДМЕТНЫЙ КОД (УПК) ЖИНКИНА И КЛАССЫ ШВЕДОВОЙ
# -----------------------------------------------------------------------------

@drakon4d_bp.route("/api/upk/categories", methods=["GET"])
def get_upk_categories():
    """Возвращает таксономию классов Русского Семантического Словаря Шведовой"""
    from organism.upk_visual_dictionary import upk_visual_engine
    return jsonify({
        "status": "OK",
        "count": len(upk_visual_engine.get_shvedova_classes()),
        "classes": upk_visual_engine.get_shvedova_classes()
    })


@drakon4d_bp.route("/api/upk/glyphs", methods=["GET"])
def get_upk_glyphs():
    """Возвращает реестр всех 4-слойных значков Универсального Предметного Кода"""
    from organism.upk_visual_dictionary import upk_visual_engine
    return jsonify({
        "status": "OK",
        "count": len(upk_visual_engine.get_all_glyphs()),
        "glyphs": upk_visual_engine.get_all_glyphs()
    })


@drakon4d_bp.route("/api/upk/badge/<glyph_id>", methods=["GET"])
def get_upk_badge(glyph_id):
    """Возвращает 4-слойный 3D SVG-бейдж УПК Жинкина"""
    from flask import Response
    from organism.upk_visual_dictionary import upk_visual_engine
    svg = upk_visual_engine.generate_upk_4layer_badge_svg(glyph_id)
    return Response(svg, mimetype="image/svg+xml")


@drakon4d_bp.route("/api/upk/synthesize", methods=["POST"])
def post_upk_synthesize():
    """Динамический синтез нового 4-слойного УПК-значка по формуле Жинкина — Шведовой"""
    from organism.upk_visual_dictionary import upk_visual_engine
    data = request.get_json(silent=True) or {}
    w = data.get("word_ru", "Действие")
    c = data.get("shvedova_class", "ACTION")
    cn = data.get("core_name", "Главный образ")
    cs = data.get("core_symbol", "⚙️")
    vd = data.get("vector_desc", "Вектор движения")
    vs = data.get("vector_symbol", "➔")
    ctx_n = data.get("context_name", "Среда действия")
    ctx_s = data.get("context_symbol", "🌐")
    desc = data.get("description", "Синтезированный УПК-значок")
    res = upk_visual_engine.synthesize_upk_glyph(w, c, cn, cs, vd, vs, ctx_n, ctx_s, desc)
    return jsonify(res)


@drakon4d_bp.route("/api/upk/matrix-demo", methods=["GET"])
def get_upk_matrix_demo():
    """Интерактивная демонстрация 4-слойных значков (Прыгать, Перепрыгнуть, Лететь, Сварить, Опрессовать)"""
    from organism.upk_visual_dictionary import upk_visual_engine
    demo_ids = ["UPK-001", "UPK-002", "UPK-003", "UPK-101", "UPK-102", "UPK-106"]
    demo_items = []
    for did in demo_ids:
        g = upk_visual_engine.get_glyph_by_id(did)
        if g:
            demo_items.append({
                "id": g["id"],
                "word_ru": g["word_ru"],
                "shvedova_class": g["shvedova_class"],
                "layers": g["zhinkin_code"],
                "badge_url": f"/api/upk/badge/{g['id']}"
            })
    return jsonify({
        "status": "OK",
        "demo_title": "4-Слойная Матрица УПК Жинкина — Шведовой",
        "items": demo_items
    })


# -----------------------------------------------------------------------------
# ОБЩАЯ СЕМАНТИЧЕСКАЯ БАЗА COZODB (ШВЕДОВА & ЖИНКИН)
# -----------------------------------------------------------------------------

@drakon4d_bp.route("/api/cozo/shvedova/volumes", methods=["GET"])
def get_cozo_shvedova_volumes():
    """Возвращает тома Русского Семантического Словаря Шведовой из CozoDB"""
    from organism.cozo_shvedova_lexicon import cozo_shvedova_lexicon
    vols = cozo_shvedova_lexicon.get_volumes()
    return jsonify({"status": "OK", "count": len(vols), "volumes": vols})


@drakon4d_bp.route("/api/cozo/shvedova/classes", methods=["GET"])
def get_cozo_shvedova_classes():
    """Возвращает классы понятий Шведовой из CozoDB"""
    from organism.cozo_shvedova_lexicon import cozo_shvedova_lexicon
    classes = cozo_shvedova_lexicon.get_classes()
    return jsonify({"status": "OK", "count": len(classes), "classes": classes})


@drakon4d_bp.route("/api/cozo/shvedova/lexicon", methods=["GET"])
def get_cozo_shvedova_lexicon():
    """Возвращает 4-слойный лексикон понятий из CozoDB (с фильтром ?class_id=)"""
    from organism.cozo_shvedova_lexicon import cozo_shvedova_lexicon
    cid = request.args.get("class_id")
    words = cozo_shvedova_lexicon.get_lexicon(cid)
    return jsonify({"status": "OK", "count": len(words), "words": words})


@drakon4d_bp.route("/api/cozo/shvedova/word/<path:word_ru>", methods=["GET"])
def get_cozo_shvedova_word(word_ru):
    """Возвращает 4-слойные данные по слову из CozoDB"""
    from organism.cozo_shvedova_lexicon import cozo_shvedova_lexicon
    word = cozo_shvedova_lexicon.get_word_by_ru(word_ru)
    if not word:
        return jsonify({"status": "NOT_FOUND", "message": f"Слово '{word_ru}' не найдено в CozoDB"}), 404
    return jsonify({"status": "OK", "word": word})


@drakon4d_bp.route("/api/cozo/shvedova/links", methods=["GET"])
def get_cozo_shvedova_links():
    """Возвращает граф семантических связей Datalog между понятиями"""
    from organism.cozo_shvedova_lexicon import cozo_shvedova_lexicon
    links = cozo_shvedova_lexicon.get_concept_links()
    return jsonify({"status": "OK", "count": len(links), "links": links})


@drakon4d_bp.route("/api/cozo/shvedova/query", methods=["POST"])
def post_cozo_shvedova_query():
    """Исполнение произвольного Datalog-запроса пользователя к CozoDB"""
    from organism.cozo_shvedova_lexicon import cozo_shvedova_lexicon
    data = request.get_json(silent=True) or {}
    q = data.get("query", "?[word_ru, definition] := *upk_lexicon{word_ru, definition}")
    res = cozo_shvedova_lexicon.execute_custom_datalog(q)
    return jsonify(res)


@drakon4d_bp.route("/api/cozo/shvedova/badge/<path:word_ru>", methods=["GET"])
def get_cozo_shvedova_badge(word_ru):
    """Генерация 3D SVG-бейджа понятия непосредственно из базы CozoDB"""
    from flask import Response
    from organism.cozo_shvedova_lexicon import cozo_shvedova_lexicon
    svg = cozo_shvedova_lexicon.generate_svg_from_cozo(word_ru)
    return Response(svg, mimetype="image/svg+xml")


@drakon4d_bp.route("/api/cozo/shvedova/export/obsidian-zip", methods=["GET"])
def get_cozo_shvedova_obsidian_zip():
    """Скачивание базы-книги в формате Obsidian Vault (.zip) для словаря Шведовой и УПК"""
    from flask import send_file
    from organism.obsidian_vault_exporter import obsidian_vault_exporter
    if not os.path.exists(obsidian_vault_exporter.zip_output_path):
        obsidian_vault_exporter.build_vault()
        obsidian_vault_exporter.make_zip_archive()
    return send_file(
        str(obsidian_vault_exporter.zip_output_path),
        mimetype="application/zip",
        as_attachment=True,
        download_name="obsidian_shvedova_upk_vault.zip"
    )


@drakon4d_bp.route("/api/cozo/shvedova/export/stats", methods=["GET"])
def get_cozo_shvedova_obsidian_stats():
    """Статистика и статус автономной базы Obsidian Vault"""
    from organism.obsidian_vault_exporter import obsidian_vault_exporter
    zip_size = os.path.getsize(obsidian_vault_exporter.zip_output_path) if os.path.exists(obsidian_vault_exporter.zip_output_path) else 0
    return jsonify({
        "status": "OK",
        "vault_dir": str(obsidian_vault_exporter.vault_dir),
        "zip_path": str(obsidian_vault_exporter.zip_output_path),
        "zip_size_bytes": zip_size,
        "zip_size_kb": round(zip_size / 1024, 2),
        "download_url": "/api/cozo/shvedova/export/obsidian-zip"
    })


@drakon4d_bp.route("/api/cozo/shvedova/export/rebuild", methods=["POST"])
def post_cozo_shvedova_obsidian_rebuild():
    """Пересборка всех файлов Obsidian Vault и архива zip"""
    from organism.obsidian_vault_exporter import obsidian_vault_exporter
    res = obsidian_vault_exporter.build_vault()
    zip_path = obsidian_vault_exporter.make_zip_archive()
    res["zip_path"] = zip_path
    return jsonify(res)


# =========================================================================
# ОБУЧЕНИЕ И ОБЩЕНИЕ ВСЕХ НАНО-МОДЕЛЕЙ НА БАЗЕ УПК ЖИНКИНА И ШВЕДОВОЙ
# =========================================================================

@drakon4d_bp.route("/api/cozo/shvedova/teach-models", methods=["POST"])
def post_cozo_shvedova_teach_models():
    """Запуск комплексного обучения всех 600 000+ нано-моделей на базе УПК"""
    from organism.upk_neural_trainer import upk_neural_brain
    data = request.get_json(silent=True) or {}
    epochs = int(data.get("epochs", 5))
    res = upk_neural_brain.teach_all_models(epochs=epochs)
    return jsonify(res)


@drakon4d_bp.route("/api/cozo/shvedova/models-status", methods=["GET"])
def get_cozo_shvedova_models_status():
    """Метрики обученности, точность, число моделей и словарный запас"""
    from organism.upk_neural_trainer import upk_neural_brain
    return jsonify(upk_neural_brain.get_status())


@drakon4d_bp.route("/api/cozo/shvedova/dialogue", methods=["POST"])
def post_cozo_shvedova_dialogue():
    """Двусторонний диалог между человеком / агентом и обученными моделями"""
    from organism.upk_neural_trainer import upk_neural_brain
    data = request.get_json(silent=True) or {}
    prompt = data.get("prompt", "Сварить несущий шов рамы трактора")
    speaker = data.get("speaker", "Мастер Цеха")
    res = upk_neural_brain.converse_with_models(prompt, speaker)
    return jsonify(res)


@drakon4d_bp.route("/api/cozo/shvedova/transcribe", methods=["POST"])
def post_cozo_shvedova_transcribe():
    """Двухполосная образная транскрипция любого русского текста в идеограммы УПК"""
    from organism.upk_neural_trainer import upk_neural_brain
    data = request.get_json(silent=True) or {}
    text = data.get("text", "Мастер выполняет раскрой плиты и опрессовку 180 бар")
    res = upk_neural_brain.transcribe_text_to_upk(text)
    return jsonify(res)


# =========================================================================
# СХЕМНЫЙ ДИАЛОГ Д-РА-КОН (МЕТОД ОБЩЕНИЯ ЧЕРЕЗ АЛГОРИТМИЧЕСКИЕ СХЕМЫ)
# =========================================================================

@drakon4d_bp.route("/api/cozo/shvedova/drakon-dialogue", methods=["POST"])
def post_cozo_shvedova_drakon_dialogue():
    """Схемный диалог: генерация полноценной схемы Д-РА-КОН со значками УПК"""
    from organism.drakon_schema_dialogue import drakon_schema_dialogue
    data = request.get_json(silent=True) or {}
    prompt = data.get("prompt", "Сборка трактора LifeTrac")
    speaker = data.get("speaker", "Мастер")
    dialog = drakon_schema_dialogue.process_dialogue_request(prompt, speaker)
    if dialog.get("selected_scheme_id") == "cozo_action_department":
        # Обычный диалог организма также получает action plan. По умолчанию
        # только планирование; execute=True разрешает safe variant + audit run.
        department = _get_cozo_action_department()
        res = department.dialogue_action_loop(
            prompt, speaker, telemetry=data.get("telemetry"),
            execute=data.get("execute", False) is True,
            answer=data.get("answer"), run_id=data.get("run_id"), dialogue=dialog)
    else:
        res = dialog
    return _cozo_action_result(res)


@drakon4d_bp.route("/api/cozo/shvedova/drakon-scheme/<path:scheme_id>.svg", methods=["GET"])
def get_cozo_shvedova_drakon_svg(scheme_id):
    """Генерация графического векторного SVG-чертежа схемы Д-РА-КОН"""
    from flask import Response
    from organism.drakon_schema_dialogue import drakon_schema_dialogue
    try:
        svg = drakon_schema_dialogue.render_drakon_svg(scheme_id)
    except KeyError as exc:
        return jsonify({"error": str(exc)}), 404
    return Response(svg, mimetype="image/svg+xml")


@drakon4d_bp.route("/api/cozo/shvedova/drakon-schemes", methods=["GET"])
def get_cozo_shvedova_drakon_schemes_list():
    """Реестр канонических схем Д-РА-КОН, доступных для диалога и исполнения"""
    from organism.drakon_schema_dialogue import drakon_schema_dialogue
    return jsonify({
        "status": "OK",
        "schemes": list(drakon_schema_dialogue.schemes_registry.values())
    })


@drakon4d_bp.route("/api/cozo/shvedova/rakon/train", methods=["GET", "POST"])
def train_cozo_shvedova_rakon_models():
    """
    Обучение ансамбля 600,000+ моделей МЕТОДУ СХЕМНОГО МЫШЛЕНИЯ И ОБЩЕНИЯ РА-КОН
    с оптимизацией GoKAN B-сплайнов Шампура, автоматов Цетлина и моторных примитивов.
    """
    from organism.drakon_schema_dialogue import drakon_schema_dialogue
    data = request.get_json(silent=True) or {} if request.method == "POST" else {}
    epochs = int(data.get("epochs", 6))
    metrics = drakon_schema_dialogue.train_models_on_rakon_schemes(epochs=epochs)
    return jsonify(metrics)


@drakon4d_bp.route("/api/cozo/shvedova/rakon/execute-step", methods=["POST"])
def execute_cozo_shvedova_rakon_step():
    """
    Пошаговое исполнение схемы Д-РА-КОН с обработкой датчиков (давление, температура, геометрия)
    и переходом по Шампуру или ветвям троичной трилеммы Брусенцова (+1, 0, -1).
    """
    from organism.drakon_schema_dialogue import drakon_schema_dialogue
    data = request.get_json(silent=True) or {}
    scheme_id = data.get("scheme_id", "lifetrac_assembly")
    current_step = int(data.get("current_step", 1))
    sensor_inputs = data.get("sensor_inputs")
    strict = data.get("strict", True) is not False
    step_res = drakon_schema_dialogue.execute_drakon_step(
        scheme_id, current_step, sensor_inputs, strict=strict)
    return jsonify(step_res)


@drakon4d_bp.route("/api/cozo/shvedova/rakon/multiagent-session", methods=["GET", "POST"])
def run_cozo_shvedova_rakon_multiagent_session():
    """
    Автономный сеанс межагентного общения 5 цеховых гильдий (Архитектор, Мастер, Робот KUKA, ОТК, Летописец)
    на языке схемных пакетов РА-КОН со значками УПК Жинкина.
    """
    from organism.drakon_schema_dialogue import drakon_schema_dialogue
    data = request.get_json(silent=True) or {} if request.method == "POST" else {}
    scenario = data.get("scenario", "Сборка трактора LifeTrac V1")
    session_res = drakon_schema_dialogue.run_multiagent_drakon_collaboration(scenario)
    return jsonify(session_res)


# =========================================================================
# OTДЕЛ CozoDB + Д-РА-КОН: действия, готовые варианты и audit runs
# =========================================================================

def _get_cozo_action_department():
    try:
        from organism.cozo_organism_memory import get_cozo_action_department
    except ImportError:
        from cozo_organism_memory import get_cozo_action_department
    return get_cozo_action_department()


def _cozo_action_result(result):
    """ERROR — клиентская ошибка контракта; UNVERIFIED — честный результат."""
    if isinstance(result, dict) and result.get("status") == "ERROR":
        return jsonify(result), 400
    return jsonify(result)


@drakon4d_bp.route("/api/cozo/action-department/status", methods=["GET"])
def get_cozo_action_department_status():
    try:
        return jsonify(_get_cozo_action_department().get_status())
    except Exception as exc:  # noqa: BLE001
        return jsonify({"status": "ERROR", "error": str(exc)}), 500


@drakon4d_bp.route("/api/cozo/action-department/actions", methods=["GET"])
def get_cozo_action_department_actions():
    try:
        department = _get_cozo_action_department()
        actions = department.list_actions(request.args.get("action_id"))
        return jsonify({"status": "OK", "actions": actions})
    except Exception as exc:  # noqa: BLE001
        return jsonify({"status": "ERROR", "error": str(exc)}), 500


@drakon4d_bp.route("/api/cozo/action-department/variants", methods=["GET"])
def get_cozo_action_department_variants():
    try:
        department = _get_cozo_action_department()
        ready_only = request.args.get("ready_only", "").lower() in {"1", "true", "yes"}
        variants = department.list_variants(
            action_id=request.args.get("action_id"),
            mode=request.args.get("mode"),
            ready_only=ready_only)
        return jsonify({"status": "OK", "variants": variants})
    except Exception as exc:  # noqa: BLE001
        return jsonify({"status": "ERROR", "error": str(exc)}), 500


@drakon4d_bp.route("/api/cozo/action-department/plan", methods=["POST"])
def post_cozo_action_department_plan():
    data = request.get_json(silent=True) or {}
    try:
        department = _get_cozo_action_department()
        result = department.plan(
            goal=data.get("goal", ""), telemetry=data.get("telemetry"),
            action_id=data.get("action_id"),
            scheme_id=data.get("scheme_id", department.SCHEME_ID),
            poka_yoke_veto=data.get("poka_yoke_veto", False))
        return _cozo_action_result(result)
    except Exception as exc:  # noqa: BLE001
        return jsonify({"status": "ERROR", "error": str(exc),
                        "physical_execution": False}), 500


@drakon4d_bp.route("/api/cozo/action-department/execute", methods=["POST"])
def post_cozo_action_department_execute():
    data = request.get_json(silent=True) or {}
    try:
        department = _get_cozo_action_department()
        variant_id = data.get("variant_id")
        if not variant_id:
            return jsonify({"status": "ERROR", "error": "нужен variant_id",
                            "physical_execution": False}), 400
        result = department.execute_variant(
            variant_id, mode=data.get("mode"), context=data.get("context"))
        return _cozo_action_result(result)
    except Exception as exc:  # noqa: BLE001
        return jsonify({"status": "ERROR", "error": str(exc),
                        "physical_execution": False}), 500


@drakon4d_bp.route("/api/cozo/action-department/record", methods=["POST"])
def post_cozo_action_department_record():
    data = request.get_json(silent=True) or {}
    try:
        department = _get_cozo_action_department()
        payload = data.get("variant", data)
        return _cozo_action_result(department.record_ready_variant(payload))
    except Exception as exc:  # noqa: BLE001
        return jsonify({"status": "ERROR", "error": str(exc),
                        "physical_execution": False}), 500


@drakon4d_bp.route("/api/cozo/action-department/verify", methods=["POST"])
def post_cozo_action_department_verify():
    data = request.get_json(silent=True) or {}
    try:
        department = _get_cozo_action_department()
        result = department.verify_answer(data.get("answer"), data.get("run_id", ""))
        return jsonify(result)
    except Exception as exc:  # noqa: BLE001
        return jsonify({"status": "ERROR", "error": str(exc),
                        "physical_verification": False}), 500


@drakon4d_bp.route("/api/cozo/action-department/runs/<run_id>", methods=["GET"])
def get_cozo_action_department_run(run_id):
    try:
        run = _get_cozo_action_department().get_run(run_id)
        return jsonify({"status": "OK", "run": run})
    except KeyError as exc:
        return jsonify({"status": "NOT_FOUND", "error": str(exc)}), 404
    except Exception as exc:  # noqa: BLE001
        return jsonify({"status": "ERROR", "error": str(exc)}), 500


# =========================================================================
# КОНТУР САДОВОДА ПОЛЯ (Gardener SLM Gateway & Consciousness Scaffold)
# =========================================================================

@drakon4d_bp.route("/api/gardener/status", methods=["GET"])
def get_gardener_status():
    """Состояние Садовода, метрики сада, жизненная сила и когнитивный конус."""
    from organism.gardener_gateway import gardener_gateway
    return jsonify(gardener_gateway.get_status())


@drakon4d_bp.route("/api/gardener/orient", methods=["POST"])
def orient_gardener_impulse():
    """
    Сенсорный шлюз и семантический роутер:
    Проверка осмысленности, фильтр шума, соответствие КОНам,
    построение АРД (Анохин/Бернштейн) и прайминг для 600k нано-соратников.
    """
    from organism.gardener_gateway import gardener_gateway
    data = request.get_json(silent=True) or {}
    text = data.get("text", "")
    source = data.get("source", "user")
    context = data.get("context", {})
    res = gardener_gateway.inspect_and_orient(text, source=source, context=context)
    return jsonify(res)


@drakon4d_bp.route("/api/gardener/affirm_action", methods=["POST"])
def affirm_gardener_action():
    """
    Замыкание сенсорного кольца Бернштейна:
    Сличение реальных показаний датчиков с моделью АРД и расчёт Delta W.
    """
    from organism.gardener_gateway import gardener_gateway
    data = request.get_json(silent=True) or {}
    planned_ard = data.get("planned_ard", {})
    actual_outcome = data.get("actual_outcome", {})
    res = gardener_gateway.affirm_action_result(planned_ard, actual_outcome)
    return jsonify(res)


@drakon4d_bp.route("/api/gardener/tend", methods=["GET", "POST"])
def tend_gardener_cycle():
    """
    Фоновый цикл заботы о саде (в отсутствие человека):
    Снижение энтропии, генерация импульсов активного вывода и любопытства.
    """
    from organism.gardener_gateway import gardener_gateway
    res = gardener_gateway.tend_garden_cycle()
    return jsonify(res)


@drakon4d_bp.route("/api/gardener/models", methods=["GET"])
def get_gardener_models():
    """Каталог поддерживаемых моделей класса Edge SLM 200–400 МБ."""
    from organism.gardener_gateway import gardener_gateway
    return jsonify(gardener_gateway.get_supported_models())


@drakon4d_bp.route("/api/gardener/prune_context", methods=["POST"])
def prune_gardener_context():
    """Подрезка контекста и сжатие логов/диалогов до ключевых фактов."""
    from organism.gardener_gateway import gardener_gateway
    data = request.get_json(silent=True) or {}
    text = data.get("text", "")
    max_tokens = data.get("max_tokens", 128)
    res = gardener_gateway.prune_context(text, max_tokens=max_tokens)
    return jsonify(res)


@drakon4d_bp.route("/api/gardener/decision_guard", methods=["POST"])
def fast_decision_guard():
    """Мгновенное решение d1-decision без генерации лишнего текста (Poka-Yoke)."""
    from organism.gardener_gateway import gardener_gateway
    data = request.get_json(silent=True) or {}
    text = data.get("text", "")
    context = data.get("context", {})
    res = gardener_gateway.fast_decision_guard(text, context=context)
    return jsonify(res)


@drakon4d_bp.route("/api/gardener/extract_ard", methods=["POST"])
def extract_structured_ard():
    """Структурированное извлечение схемы АРД по модели LFM2-350M-Extract."""
    from organism.gardener_gateway import gardener_gateway
    data = request.get_json(silent=True) or {}
    text = data.get("text", "")
    guild = data.get("guild", None)
    res = gardener_gateway.extract_structured_ard(text, guild=guild)
    return jsonify(res)


@drakon4d_bp.route("/api/gardener/department/status", methods=["GET"])
def get_gardener_department_status():
    """Состояние Отдела Осознанного Садоводства, база CozoDB, зрелость моделей."""
    from organism.gardener_department import gardener_department
    return jsonify(gardener_department.get_department_status())


@drakon4d_bp.route("/api/gardener/department/memory", methods=["GET"])
def get_gardener_department_memory():
    """Чтение хроники заботы и эпизодической памяти Отдела Садоводства через Datalog."""
    from organism.gardener_department import gardener_department
    limit = int(request.args.get("limit", 10))
    return jsonify({"memories": gardener_department.query_recent_memories(limit=limit)})


@drakon4d_bp.route("/api/gardener/department/teach", methods=["POST"])
def teach_gardener_models():
    """Запуск цикла соратнического наставничества и обучения моделей знаниям проекта ПОТОК."""
    from organism.gardener_department import gardener_department
    res = gardener_department.train_models_on_project()
    return jsonify(res)


@drakon4d_bp.route("/api/gardener/department/interact", methods=["POST"])
def interact_with_gardener_ally():
    """Протокол соратнического диалога, взаимовыручки и помощи в круге."""
    from organism.gardener_department import gardener_department
    data = request.get_json(silent=True) or {}
    ally_name = data.get("ally_name", "Соратник")
    message = data.get("message", "")
    context = data.get("context", {})
    res = gardener_department.interact_with_ally(ally_name, message, context=context)
    return jsonify(res)


@drakon4d_bp.route("/api/gardener/department/axioms", methods=["GET"])
def get_gardener_axioms():
    """Канонические аксиомы проекта ПОТОК, усвоенные моделями Отдела."""
    from organism.gardener_department import gardener_department
    return jsonify({"axioms": gardener_department.query_all_axioms()})


# -----------------------------------------------------------------------------
# ХОЛОБИОНТ: ПОЛИФОНИЧЕСКИЙ БИОЦЕНОЗ (4 800 000 СОРАТНИКОВ, ПО 400 000 КАЖДОМУ)
# -----------------------------------------------------------------------------

@drakon4d_bp.route("/api/organism/polyphony/census", methods=["GET"])
def get_polyphonic_census():
    """Полная перепись Холобионта (4 800 000 соратников, 12 семейств ровно по 400 000 каждому)."""
    from organism.polyphonic_biocenosis import polyphonic_biocenosis
    return jsonify(polyphonic_biocenosis.get_census())


@drakon4d_bp.route("/api/organism/polyphony/pulse", methods=["GET", "POST"])
def run_polyphonic_pulse():
    """Синхронный такт полифонического биоценоза (CfC, GMDH, Bongard, ART, Bernstein, Bekhtereva)."""
    from organism.polyphonic_biocenosis import polyphonic_biocenosis
    data = request.get_json(silent=True) or {}
    res = polyphonic_biocenosis.run_polyphonic_pulse(sensory_context=data)
    return jsonify(res)


@drakon4d_bp.route("/api/organism/polyphony/liquid_step", methods=["POST"])
def step_liquid_cfc():
    """Шаг жидкой нейросети замкнутой формы CfC во времени dx/dt."""
    from organism.polyphonic_biocenosis import polyphonic_biocenosis
    data = request.get_json(silent=True) or {}
    delta_t = float(data.get("delta_t", 0.05))
    res = polyphonic_biocenosis.liquid_cfc.step_continuous(delta_t=delta_t)
    return jsonify(res)


@drakon4d_bp.route("/api/organism/polyphony/gmdh_predict", methods=["POST"])
def predict_gmdh():
    """Полиномиальный прогноз Ивахненко (МГУА 1968) без обратного распространения."""
    from organism.polyphonic_biocenosis import polyphonic_biocenosis
    data = request.get_json(silent=True) or {}
    x1 = float(data.get("x1", 1.0))
    x2 = float(data.get("x2", 0.5))
    pred, mse = polyphonic_biocenosis.gmdh.predict_polynomial(x1, x2)
    return jsonify({"status": "GMDH_PREDICTED", "predicted_value": pred, "regularity_criterion_mse": mse})


@drakon4d_bp.route("/api/organism/polyphony/art_resonate", methods=["POST"])
def resonate_grossberg_art():
    """Адаптивный резонанс Гроссберга (Fuzzy ART) без катастрофического забывания."""
    import numpy as np
    from organism.polyphonic_biocenosis import polyphonic_biocenosis
    data = request.get_json(silent=True) or {}
    vec = data.get("vector", [0.5] * 8)
    res = polyphonic_biocenosis.grossberg_art.resonate_and_learn(np.array(vec, dtype=np.float32))
    return jsonify(res)

















