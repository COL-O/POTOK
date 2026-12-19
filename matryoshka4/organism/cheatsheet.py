"""Единая шпаргалка лёгкого ИИ (текст 21) — живой свод всех архитектур.

Сводный модуль: все разобранные нано-архитектуры (блоки А–Х программы),
их главная операция, наши измеренные числа, статус в2026 (по тексту21:
«готово / внедряется / лаборатория») и живой эндпоинт.

Часть констант берётся из самих модулей — шпаргалка сверяет себя с кодом.
Внешние инструменты (bitnet.cpp, tmu, pykan) — только ссылки, не ставим
(фильтр nano-подхода: вес в КБ, numpy, без torch-стека).
"""

import numpy as np
from flask import Blueprint, jsonify, request

# -- живая сверка констант с модулями ---------------------------------------
def _verified_constants() -> dict:
    from hdc_binary import D as HDC_D
    from rns_system import MODULI, M as RNS_M, REG_BITS
    from tsetlin_machine import TRUE_TERMS
    return {
        "hdc_dim": int(HDC_D),
        "hdc_packed_bytes": int(HDC_D // 8),
        "rns_moduli": list(MODULI),
        "rns_M": int(RNS_M),
        "rns_register_bits": int(REG_BITS),
        "tsetlin_true_terms": len(TRUE_TERMS),
    }


# -- словарные ресурсы проекта (данные Colab — «чтобы не забывали») -------
_DICT_ASSETS: dict = {}


def _dict_assets() -> dict:
    """Живой инвентарь словарных данных: считается один раз на процесс."""
    global _DICT_ASSETS
    if _DICT_ASSETS:
        return _DICT_ASSETS
    from pathlib import Path
    base = Path(__file__).resolve().parent.parent / "data" / "dict"

    def _rows(p: Path) -> int:
        try:
            with open(p, "rb") as fh:
                return max(0, sum(1 for _ in fh) - 1)
        except Exception:  # noqa: BLE001
            return 0

    rd = base / "russian-dictionary"
    _DICT_ASSETS = {
        "notebook": "matryoshka4/notebooks/dict_pipeline.ipynb "
                    "(сборка ~300 000 статей с толкованиями)",
        "merged_dictionary_rows": _rows(base / "hdc" / "merged_dictionary.csv"),
        "wiktionary_rows": _rows(base / "wiktionary_ru.csv"),
        "russian_dictionary_rows": (
            sum(_rows(f) for f in sorted(rd.glob("*.csv")))
            if rd.exists() else 0),
        "wired_into_answers": "nature_bridge.dict_meaning → блок [Словарь] "
                              "в ответе + звено «словарь толкований» в трассе",
        "wired_into_vectors": "hdc_semantic_space.ensure_data "
                              "(рёбра/синсеты/толкования для HDC)",
        "probes": "probe_harness: _p_dict_hdc, _p_dict_book (make probe)",
        "handover": "docs/ПЕРЕДАЧА-СБОРЩИКУ.md — Release «Данные проб», "
                    "scripts/fetch-probe-data.sh; в git НЕ входят",
    }
    return _DICT_ASSETS


# -- реестр архитектур ------------------------------------------------------
# status2026 — по тексту 21: готово (продакшен) / внедряется / лаборатория
ARCHITECTURES = [
    {"id": "bee_nav", "name": "Bee-Nav: нано-хоминг по образам",
     "block": "Л", "module": "bee_nav.py", "status2026": "готово",
     "main_op": "образные векторы + int8-матрица",
     "key_numbers": "898 параметров, int8 1046 Б, diff 0.0057",
     "endpoint": "/api/nav/bee"},
    {"id": "bee_attention", "name": "Attention Inception: far/near",
     "block": "Н", "module": "bee_attention.py", "status2026": "готово",
     "main_op": "внимание far/near по двум источникам",
     "key_numbers": "1362 параметра, wind0–3: 15/15",
     "endpoint": "/api/nav/bee-attention"},
    {"id": "nano_kan", "name": "KAN → формула (авто-символизация)",
     "block": "О", "module": "nano_kan.py", "status2026": "внедряется",
     "main_op": "сплайны/полиномы на ребрах → замкнутая формула",
     "key_numbers": "квантильная сетка, near = mse ≤ 1.10·best",
     "endpoint": "/api/nano/kan"},
    {"id": "kan_ode", "name": "KAN-ODE: скрытая физика из шума",
     "block": "П", "module": "kan_ode.py", "status2026": "внедряется",
     "main_op": "PEM: два коэффициента из траектории",
     "key_numbers": "c1 2.7%, c2 0.51%, MAE 0.0043, params=2",
     "endpoint": "/api/nano/kan-ode"},
    {"id": "nano_cfc", "name": "CfC: закрытая форма Δt без солвера",
     "block": "Р", "module": "nano_cfc.py", "status2026": "внедряется",
     "main_op": "h(t+Δt) = α·h + (1−α)·f, α = e^(−Δt/τ)",
     "key_numbers": "mse 9.0e-5, 18–166×, вес 10496 Б",
     "endpoint": "/api/nano/cfc"},
    {"id": "wave_kan", "name": "Wave-KAN: Fourier-Чебышев + LUT",
     "block": "С", "module": "wave_kan.py", "status2026": "готово",
     "main_op": "ряд Фурье (lstsq) / таблица int8[256]",
     "key_numbers": "104 Б, MAE 0.0096 (×64.8), LUT 512 Б, 14×",
     "endpoint": "/api/nano/wave-kan"},
    {"id": "tsetlin", "name": "Машина Цетлина: правила из битов",
     "block": "Т", "module": "tsetlin_machine.py", "status2026": "готово",
     "main_op": "бинарный AND + голоса клауз, Type I/II",
     "key_numbers": "512 Б, таблица 2^16: 0.9922, Jaccard 1.0",
     "endpoint": "/api/nano/tsetlin"},
    {"id": "hdc_binary", "name": "HDC: голография на битах",
     "block": "У", "module": "hdc_binary.py", "status2026": "готово",
     "main_op": "XOR + POPCOUNT, bundle, перестановка ρ",
     "key_numbers": "отпечаток 1250 Б, one-shot 1.0 на 30–40% шума",
     "endpoint": "/api/nano/hdc-binary"},
    {"id": "reservoir", "name": "ESN + физический RC-резервуар",
     "block": "Ф", "module": "reservoir_prc.py", "status2026": "готово",
     "main_op": "замороженный резервуар ρ<1 + lstsq",
     "key_numbers": "Лоренц 0.045 (×11), KAN-readout ×2.04, 2887 Б",
     "endpoint": "/api/nano/reservoir"},
    {"id": "rns", "name": "СОК/RNS: остатки без переносов",
     "block": "Х", "module": "rns_system.py", "status2026": "лаборатория",
     "main_op": "остатки по взаимно простым модулям, CRT",
     "key_numbers": "M=2520, каналы 4 бита, 12→16 бит, 0 переносов",
     "endpoint": "/api/nano/rns"},
    {"id": "ternary", "name": "Троичный слой «Сетуни» (BitNet-стиль)",
     "block": "доп. (ternary_engine)", "module": "ternary_engine.py",
     "status2026": "готово",
     "main_op": "веса {-1,0,+1}: сложение/вычитание/пропуск",
     "key_numbers": "0 умножений в инференсе, ALU «Катунь», T-HDC",
     "endpoint": "/api/drakon4d/ternary/hdc-eval"},
    {"id": "gmdh", "name": "МГУА (Ивахненко,1968) → NAS",
     "block": "доп. (polyphonic)", "module": "polyphonic_biocenosis.py",
     "status2026": "готово",
     "main_op": "рост полиномов + внешний критерий отсева",
     "key_numbers": "400 000 узлов самоорганизации, без backprop",
     "endpoint": "/api/organism/polyphony/gmdh_predict"},
    {"id": "nano_predictor", "name": "Нано-предсказатель (резервуар+lstsq)",
     "block": "доп. (текст 8)", "module": "nano_predictor.py",
     "status2026": "готово",
     "main_op": "16 CfC-состояний → замкнутое lstsq",
     "key_numbers": "предсказание траектории лучше инерции, µs-задержка",
     "endpoint": "/api/nano/predictor"},
    {"id": "hdc_semantic", "name": "HDC-семантика: поиск по смыслу",
     "block": "доп. (текст 18-вариант)", "module": "hdc_semantic_space.py",
     "status2026": "готово",
     "main_op": "гипервекторы слов, сканирование близости",
     "key_numbers": "D=10000, соседи/мосты/контекст за µs",
     "endpoint": "/api/hdc/status"},
]

# внешние инструменты из текста 21 — ТОЛЬКО ссылки (не ставим)
EXTERNAL_TOOLS = [
    {"name": "microsoft/bitnet (bitnet.cpp)", "role": "троичные LLM на CPU",
     "note": "TL1/TL2, ускорение до×6.17 — не ставим (нет задачи LLM)"},
    {"name": "tmu (Tsetlin Machine Unified)", "role": "C-код AND/OR/NOT",
     "note": "компиляция правил на MCU — наш tsetlin.py даёт те же правила"},
    {"name": "pykan / LUT-KAN", "role": "сплайны KAN",
     "note": "torch-стек → не ставим; LUT-идея уже в wave_kan.py"},
]

# «советский стек» — раздел3 текста 20, где живёт каждый пункт
SOVIET_STACK = [
    "кодирование образов: HDC (Блок У) + СОК (Блок Х)",
    "внутренний разум на тритах: ternary_engine «Катунь/Сетунь-70»",
    "логический контроль: Tsetlin (Блок Т)",
    "физика и формулы: KAN/KAN-ODE/CfC/Wave-KAN (Блоки О–С, Ф)",
    "рост формул из данных: МГУА (polyphonic_biocenosis)",
    "навигация и рой: Bee-Nav/attention (Блоки Л, Н)",
]

UNIFIED = ("HDC-память (1250 Б) → Tsetlin-правила (512 Б) → "
           "KAN/CfC-сигналы (104 Б–10 КБ) → Bee-Nav-навигация — "
           "один образный контур без матриц и видеокарт")

NANO_RULE = ("только нано-нейросети (вес в КБ, numpy); координаторы "
             "≤200–400 МБ; без torch/mujoco/больших моделей")


def run_all(seed=0):
    consts = _verified_constants()
    return {
        "count": len(ARCHITECTURES),
        "architectures": ARCHITECTURES,
        "status_counts": {
            s: sum(1 for a in ARCHITECTURES if a["status2026"] == s)
            for s in ("готово", "внедряется", "лаборатория")},
        "external_tools": EXTERNAL_TOOLS,
        "soviet_stack": SOVIET_STACK,
        "unified": UNIFIED,
        "nano_rule": NANO_RULE,
        "verified_constants": consts,
        "dictionaries": _dict_assets(),
        "blocks": "А–Х (20 текстов, блоки А–Х в программе)",
    }


# -- маршруты ---------------------------------------------------------------
cheatsheet_bp = Blueprint("cheatsheet", __name__)


@cheatsheet_bp.route("/api/nano/cheatsheet", methods=["GET", "POST"])
def cheatsheet_route():
    """Единая шпаргалка лёгкого ИИ: все архитектуры, статусы, числа."""
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        _ = data.get("seed", 0)
    res = run_all()
    return jsonify({"ok": True,
                    "architecture": "Шпаргалка лёгкого ИИ (свод)",
                    "framework": "numpy only", **res})


if __name__ == "__main__":
    import json
    print(json.dumps(run_all(), ensure_ascii=False, indent=1))
