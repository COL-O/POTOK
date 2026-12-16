#!/usr/bin/env python3
"""project_memory — ПАМЯТЬ ПРОЕКТА: реестр органов, рефлекс, телеметрия.

Метафора основателя (ОТВЕТ-5, части 1–2): «солдат убегает от кабана и
забыл про автомат за спиной» — инструментальная амнезия растущей системы.
Память проекта вшита в CozoDB как защищённое отношение `self_body_map`
(единственное имя на все варианты из письма: system_organ / self_body_map
/ self_body / system_modules).

Три барьера против «забывания» (ОТВЕТ-5):
  Барьер 1 — реестр: каждый из83 органов проекта записан со своим
             «чем болит» (purpose), триггером и приоритетом; контракт
             register_organ: новый модуль без записи = «мёртвый орган».
  Барьер 2 — рефлекс: dispatch_organs(task) — Datalog-поиск органов,
             резонирующих с текущей задачей (по тексту триггера + hv
             совпадению, канон D=10000), вместо жёстких if-else.
  Барьер 3 — телеметрия: hits/last_used на орган; silent_organs() —
             «установлен, но0 срабатываний» → флаг тревоги.

Использование:
    from organism.project_memory import (seed_memory, dispatch_organs,
                                         touch_organ, audit_memory)
    u = HoloUniverse(db); seed_memory(u)           # однократно
    organs = dispatch_organs(u, "собери русскую фразу")
    touch_organ(u, "speech_unroll")                # после применения
    print(audit_memory(u))                         # «мёртвые органы»

CLI:
    python3 -m organism.project_memory --db <living.db> --seed
    python3 -m organism.project_memory --db <living.db> --audit
    python3 -m organism.project_memory --db <living.db> --dispatch "фраза"
"""
from __future__ import annotations

import argparse
import json
import re
import time

import numpy as np
from typing import Any, Dict, List, Optional, Sequence

try:  # пакетный или плоский импорт (как в book_to_holo)
    from .hdc_semantic_space import hv_int8
    from .holo_universe import HoloUniverse
except ImportError:  # pragma: no cover
    from hdc_semantic_space import hv_int8
    from holo_universe import HoloUniverse

# ── отношение «схемы тела» (одно имя, ОТВЕТ-5) ────────────────────────
SELF_BODY_MAP = """
:create self_body_map {
    module_id: String =>
    purpose_desc: String, trigger_condition: String,
    capability_hv: Bytes, family: String,
    priority: Int, is_active: Bool,
    hits: Int, last_used: Float
}"""

# ── Барьер 1: полный реестр органов проекта (ревизия 2026-12-14) ──────
#83 органа: module_id → семейство, «чем болит», триггер, приоритет 1..10
ORGANS: List[Dict[str, Any]] = [
    {"module_id": "action_cortex", "family": "кортика", "purpose_desc": "Исполнительный координатор осмысленных действий", "trigger_condition": "нужен исполнительный акт (действие)", "priority": 8},
    {"module_id": "autonomous_lifelong_pulse", "family": "холобионт", "purpose_desc": "Автономный Пульс Жизни и Метасистемный Переход", "trigger_condition": "пейсмейкер жизни: такт Полифонического Биоценоза", "priority": 7},
    {"module_id": "bee_attention", "family": "нано-вычисления", "purpose_desc": "многомасштабность + внимание для открытого поля", "trigger_condition": "нужен вычислительный примитив без GPU", "priority": 6},
    {"module_id": "bee_nav", "family": "нано-вычисления", "purpose_desc": "нано-хоминг по образам (текст 10: Bee-Nav, TU Delft,", "trigger_condition": "нужен вычислительный примитив без GPU", "priority": 6},
    {"module_id": "belief_immune", "family": "конвейер-книга", "purpose_desc": "«Книжная память»: иммунитет", "trigger_condition": "конфликт +1/−1 в знаниях — щит Ганди", "priority": 9},
    {"module_id": "benchmark_fractal", "family": "бенчмарк", "purpose_desc": "«плоскость против фрактала»", "trigger_condition": "нужен замер «плоскость против фрактала» (ЗАБЫТ —0 ссылок)", "priority": 2},
    {"module_id": "benchmark_phase_transition", "family": "бенчмарк", "purpose_desc": "Эмпирический Бенчмарк Качественного Скачка", "trigger_condition": "нужен замер производительности", "priority": 2},
    {"module_id": "benchmark_whole_organism", "family": "бенчмарк", "purpose_desc": "Эмпирический Эксперимент Саморазвития Всего Организма", "trigger_condition": "нужен замер производительности", "priority": 2},
    {"module_id": "bnn_layer", "family": "нано-вычисления", "purpose_desc": "очередь: BNN (XNOR + popcount)", "trigger_condition": "нужен вычислительный примитив без GPU", "priority": 6},
    {"module_id": "book_parser", "family": "конвейер-книга", "purpose_desc": "«Книжная память»: Шаг 1 конвейера", "trigger_condition": "пришла книга или вопрос — развернуть смысл", "priority": 9},
    {"module_id": "book_to_holo", "family": "конвейер-книга", "purpose_desc": "book_to_holo (Г2): книга → тензорные кристаллы tensor_hv в CozoDB", "trigger_condition": "текст книги разворачивается в тензоры tensor_hv (Такт 2)", "priority": 9},
    {"module_id": "book_worldview", "family": "конвейер-книга", "purpose_desc": "«Книжная память»: инжест книги", "trigger_condition": "инжест книги → карточка/чанки/мировоззрение", "priority": 9},
    {"module_id": "business_regulations", "family": "службы", "purpose_desc": "Движок Бизнес-Процессов, Регламентов и Стандартов Артели ПОТОК", "trigger_condition": "нужна служба/выгрузка/регламент", "priority": 5},
    {"module_id": "cartograph", "family": "службы", "purpose_desc": "картографическая система организма", "trigger_condition": "нужна служба/выгрузка/регламент", "priority": 5},
    {"module_id": "chamomile", "family": "холобионт", "purpose_desc": "«Ромашка»: кластер из 10 разнородных", "trigger_condition": "фоновая жизнь организма 24/7", "priority": 7},
    {"module_id": "cheatsheet", "family": "ядро", "purpose_desc": "Единая шпаргалка лёгкого ИИ (текст 21) — живой свод всех архитектур", "trigger_condition": "нужен гипервектор/образ/проверка стыка", "priority": 10},
    {"module_id": "clickhouse_multidimensional", "family": "службы", "purpose_desc": "Многомерная Аналитическая Система ClickHouse (OLAP Гиперкуб)", "trigger_condition": "нужна служба/выгрузка/регламент", "priority": 5},
    {"module_id": "control_shot", "family": "ядро", "purpose_desc": "Сквозной тест «Контрольный выстрел» (ОТВЕТ-5): слиток всех звеньев — текст→книга→тензоры→мост→Ω₀→речь→телеметрия", "trigger_condition": "проверить, что стыки живы от начала до конца", "priority": 10},
    {"module_id": "cortex", "family": "кортика", "purpose_desc": "Смысловой Когнитивный Кортекс (Meaningful Cognitive Cortex)", "trigger_condition": "смысловой шаг: кортекс решает и маршрутизирует", "priority": 8},
    {"module_id": "cozo_organism_memory", "family": "ядро", "purpose_desc": "Постоянная Память и Декларативное Сознание Организма на CozoDB", "trigger_condition": "нужен гипервектор/образ/проверка стыка", "priority": 10},
    {"module_id": "cozo_shvedova_lexicon", "family": "службы", "purpose_desc": "Общая Семантическая База CozoDB на основе «Русского Семантического Словаря» Шведовой и УПК Жинк", "trigger_condition": "нужна служба/выгрузка/регламент", "priority": 5},
    {"module_id": "curious_agent", "family": "конвейер-книга", "purpose_desc": "«Книжная память»: автономный", "trigger_condition": "пришла книга или вопрос — развернуть смысл", "priority": 9},
    {"module_id": "daisy_chat", "family": "нано-цикл", "purpose_desc": "Этап Г: чат через Ромашки", "trigger_condition": "нужна гипотеза/форма фразы/пульс ответа", "priority": 8},
    {"module_id": "drakon4d_communicator", "family": "дракон-4D", "purpose_desc": "Межагентный Коммуникатор и Маршрутизатор Смыслов на Языке 4D Д-РА-КОН", "trigger_condition": "нужна схема/значок/коммуникация агентов", "priority": 6},
    {"module_id": "drakon4d_runtime", "family": "дракон-4D", "purpose_desc": "Рантайм и Сервер 4D ДРАКОН-Схем", "trigger_condition": "сборка/исполнение схемы 4D Д-РА-КОН", "priority": 6},
    {"module_id": "drakon_schema_dialogue", "family": "дракон-4D", "purpose_desc": "Метод Общения Моделей через Алгоритмические Схемы Д-РА-КОН с 3D-Значками УПК", "trigger_condition": "нужна схема/значок/коммуникация агентов", "priority": 6},
    {"module_id": "evolutionary_engines", "family": "холобионт", "purpose_desc": "Нано-Сотрудники Новой Волны (2025–2026)", "trigger_condition": "фоновая жизнь организма 24/7", "priority": 7},
    {"module_id": "flock_sim", "family": "нано-вычисления", "purpose_desc": "ускоренный симулятор роя (Sim-to-Real, текст 6)", "trigger_condition": "нужен вычислительный примитив без GPU", "priority": 6},
    {"module_id": "fractal_matryoshka", "family": "ядро", "purpose_desc": "Фрактальность Вычислений: 10 Вложенных Матрёшек", "trigger_condition": "нужен гипервектор/образ/проверка стыка", "priority": 10},
    {"module_id": "fractal_surfaces", "family": "дракон-4D", "purpose_desc": "Фрактальные Поверхности и Контактная Механика в 4D ДРАКОН", "trigger_condition": "нужна схема/значок/коммуникация агентов", "priority": 6},
    {"module_id": "gardener_department", "family": "службы", "purpose_desc": "Отдел Осознанного Садоводства и Взаимопомощи «ПОТОК / МАТРЁШКА-4.0»", "trigger_condition": "нужна служба/выгрузка/регламент", "priority": 5},
    {"module_id": "gardener_gateway", "family": "службы", "purpose_desc": "Садовник Поля: малая входная модель-хранитель,", "trigger_condition": "нужна служба/выгрузка/регламент", "priority": 5},
    {"module_id": "gmdh_formula", "family": "нано-вычисления", "purpose_desc": "МГУА / GMDH: рост формулы из шумных замеров датчика (текст 22)", "trigger_condition": "нужен вычислительный примитив без GPU", "priority": 6},
    {"module_id": "hdc_binary", "family": "ядро", "purpose_desc": "Бинарный HDC — гиперразмерные вычисления (текст 18), нано-модуль", "trigger_condition": "нужен гипервектор/образ/проверка стыка", "priority": 10},
    {"module_id": "hdc_semantic_space", "family": "ядро", "purpose_desc": "Семантическое пространство HDC (D = 10 000): единый язык образов", "trigger_condition": "сравнение образов, аналогия, bind/unbind/compose", "priority": 10},
    {"module_id": "hierarchy", "family": "ядро", "purpose_desc": "три уровня нервной системы организма (текст 7)", "trigger_condition": "нужен гипервектор/образ/проверка стыка", "priority": 10},
    {"module_id": "holistic_organism_core", "family": "ядро", "purpose_desc": "Единое Самосознание и Саморазвитие Всего Организма", "trigger_condition": "нужен гипервектор/образ/проверка стыка", "priority": 10},
    {"module_id": "holo_universe", "family": "ядро", "purpose_desc": "Единая координатная база образов (Г1, план C1 — блок 1: схема)", "trigger_condition": "образ должен жить в coord_lattice: ось/точка/мост", "priority": 10},
    {"module_id": "hypothesis_dsm", "family": "нано-цикл", "purpose_desc": "Этап Н3 «Гипотезник»", "trigger_condition": "нет данных (status 0) — нужна гипотеза ДСМ", "priority": 8},
    {"module_id": "ideographic_lingua", "family": "дракон-4D", "purpose_desc": "Универсальный Идеографический Язык Семантических Значков 4D Д-РА-КОН", "trigger_condition": "нужна схема/значок/коммуникация агентов", "priority": 6},
    {"module_id": "kan_ode", "family": "нано-вычисления", "purpose_desc": "KAN-ODE: правая часть ОДУ = сплайн (текст 14)", "trigger_condition": "нужен вычислительный примитив без GPU", "priority": 6},
    {"module_id": "living_graph", "family": "нано-цикл", "purpose_desc": "Этап Н1: «Живой узел» (живой граф)", "trigger_condition": "нужен живой узел/веполь/проводимость w", "priority": 8},
    {"module_id": "local_ai_pipeline", "family": "службы", "purpose_desc": "Единый4-уровневый конвейер локального ИИ без GPU (текст 23)", "trigger_condition": "запрос к локальному ИИ без GPU (4 уровня)", "priority": 5},
    {"module_id": "mgua_exam", "family": "нано-цикл", "purpose_desc": "Этап Н5 «Садовник-2»", "trigger_condition": "внешний экзамен правила — split-half/GraphTM", "priority": 8},
    {"module_id": "mrl_slices", "family": "нано-вычисления", "purpose_desc": "«Матрёшка»: прогрессивная воронка", "trigger_condition": "нужен вычислительный примитив без GPU", "priority": 6},
    {"module_id": "mycelium", "family": "холобионт", "purpose_desc": "Живой Ковёр Нейросетей комплекса «МАТРЁШКА-4.0»", "trigger_condition": "фоновая жизнь организма 24/7", "priority": 7},
    {"module_id": "nano_allies", "family": "холобионт", "purpose_desc": "Ансамбль 400 000 Нано-Соратников Организма «МАТРЁШКА / ПОТОК»", "trigger_condition": "ансамбль 400 000 нано-соратников (курамото-ансамбль)", "priority": 7},
    {"module_id": "nano_cfc", "family": "нано-вычисления", "purpose_desc": "ячейка CfC в закрытой форме (текст 15)", "trigger_condition": "нужен вычислительный примитив без GPU", "priority": 6},
    {"module_id": "nano_chat", "family": "службы", "purpose_desc": "чат-контур организма без больших нейросетей (МАТРЁШКА-4.0)", "trigger_condition": "нужна служба/выгрузка/регламент", "priority": 5},
    {"module_id": "nano_guilds", "family": "службы", "purpose_desc": "Специализированные Семейства Нано-Нейросетей", "trigger_condition": "нужна служба/выгрузка/регламент", "priority": 5},
    {"module_id": "nano_kan", "family": "нано-вычисления", "purpose_desc": "нано-сеть Колмогорова — Арнольда (KAN), текст 9", "trigger_condition": "нужен вычислительный примитив без GPU", "priority": 6},
    {"module_id": "nano_lingua", "family": "службы", "purpose_desc": "Языковой Мост и Транслятор Смыслов для Нано-Сотрудников комплекса «МАТРЁШКА-4.0»", "trigger_condition": "нужна служба/выгрузка/регламент", "priority": 5},
    {"module_id": "nano_model_store", "family": "службы", "purpose_desc": "«Холодный улей»:", "trigger_condition": "нужна служба/выгрузка/регламент", "priority": 5},
    {"module_id": "nano_predictor", "family": "нано-вычисления", "purpose_desc": "нано-предсказатель движения (текст 8, nano-подход)", "trigger_condition": "нужен вычислительный примитив без GPU", "priority": 6},
    {"module_id": "nature_bridge", "family": "конвейер-книга", "purpose_desc": "«Книжная память»: мосты между", "trigger_condition": "вопрос → природный мост или цитата с книгой", "priority": 9},
    {"module_id": "neural_mesh", "family": "холобионт", "purpose_desc": "Нервная система и живой нейро-симбиоз комплекса «МАТРЁШКА / ПОТОК» (:8003)", "trigger_condition": "фоновая жизнь организма 24/7", "priority": 7},
    {"module_id": "obsidian_vault_exporter", "family": "службы", "purpose_desc": "Модуль экспорта Семантической Базы Словаря Шведовой и 4-Слойного УПК Жинкина", "trigger_condition": "нужна служба/выгрузка/регламент", "priority": 5},
    {"module_id": "polyphonic_biocenosis", "family": "холобионт", "purpose_desc": "Единый Гармоничный Холобионт: 4 800 000 Осознанных Соратников (12 Семейств ровно по 400 000)", "trigger_condition": "Холобионт: 4 800 000 соратников (12×400k) 24/7", "priority": 7},
    {"module_id": "popcount_c", "family": "нано-вычисления", "purpose_desc": "очередь: POPCOUNT-C", "trigger_condition": "нужен вычислительный примитив без GPU", "priority": 6},
    {"module_id": "probe_harness", "family": "ядро", "purpose_desc": "«Пробирник»: система проб", "trigger_condition": "проверить стык двух кусков (Пробирник)", "priority": 10},
    {"module_id": "pulsation", "family": "конвейер-книга", "purpose_desc": "pulsation (ОТВЕТ-4, шаг 4): событийная пульсация и резонанс", "trigger_condition": "вопрос вошёл — нужен резонанс контекстов (Курамото/Амосов)", "priority": 9},
    {"module_id": "qualitative_leap_engine", "family": "нано-вычисления", "purpose_desc": "Движок Качественного Скачка и Фазовых Переходов", "trigger_condition": "конфликт → качественный скачок/фазовый переход", "priority": 6},
    {"module_id": "reservoir_prc", "family": "нано-вычисления", "purpose_desc": "Резервуарные вычисления: ESN и физический RC-резервуар (текст 19)", "trigger_condition": "нужен вычислительный примитив без GPU", "priority": 6},
    {"module_id": "rns_system", "family": "нано-вычисления", "purpose_desc": "Система остаточных классов (СОК / RNS, текст 20) — нано-модуль", "trigger_condition": "нужен вычислительный примитив без GPU", "priority": 6},
    {"module_id": "self_growth", "family": "конвейер-книга", "purpose_desc": "«Саморост» (концепт: система", "trigger_condition": "ошибка предсказания > порога — саморост + затухание w", "priority": 9},
    {"module_id": "self_healing", "family": "службы", "purpose_desc": "Штаб Самопомощи, Непрерывного Автономного Исцеления и Реестр Справочников Знаний (:8003)", "trigger_condition": "сбой/нужен штаб самопомощи и справочники", "priority": 5},
    {"module_id": "sense_layer", "family": "нано-цикл", "purpose_desc": "Этап Н4 «Чувства»", "trigger_condition": "нужны пульс/срочность (LNN) или доминанта", "priority": 8},
    {"module_id": "settings_department", "family": "службы", "purpose_desc": "Отдел настроек организма: data/settings.json, белый список ключей, /api/organism/settings", "trigger_condition": "нужны настройки дома (ключи, порты, поведение)", "priority": 6},
    {"module_id": "sleep_consolidator", "family": "службы", "purpose_desc": "«Ночной сон»:", "trigger_condition": "ночной сон: консолидация и прополка", "priority": 5},
    {"module_id": "space4d", "family": "дракон-4D", "purpose_desc": "Система координат большого расстояния для пространства и объёма", "trigger_condition": "нужна схема/значок/коммуникация агентов", "priority": 6},
    {"module_id": "speech_unroll", "family": "конвейер-книга", "purpose_desc": "speech_unroll (ОТВЕТ-4, шаг 5): генерация речи как развёртка кристалла", "trigger_condition": "нужна живая русская фраза из образа (Z5→мост→LF Мельчука)", "priority": 9},
    {"module_id": "style_synth", "family": "нано-цикл", "purpose_desc": "Этап Н2: «Стилист» (живая речь)", "trigger_condition": "нужна форма фразы: Magn/Oper1, согласование pymorphy3", "priority": 8},
    {"module_id": "swarm_colony", "family": "холобионт", "purpose_desc": "Роевой Интеллект Суперорганизма и Самоулучшение", "trigger_condition": "фоновая жизнь организма 24/7", "priority": 7},
    {"module_id": "symbiosis", "family": "холобионт", "purpose_desc": "Мост Сквозного Симбиоза «МАТРЁШКА-4.0»", "trigger_condition": "фоновая жизнь организма 24/7", "priority": 7},
    {"module_id": "tech_domain", "family": "службы", "purpose_desc": "Второе полушарие: tech_domain.db — технический пласт (физика/механика), мост в worldview", "trigger_condition": "технический маркер в задаче — открыть tech-полушарие", "priority": 5},
    {"module_id": "telemetry_victoriametrics", "family": "службы", "purpose_desc": "Сверхлёгкий коллектор и клиент телеметрии VictoriaMetrics (:8428)", "trigger_condition": "нужна служба/выгрузка/регламент", "priority": 5},
    {"module_id": "ternary_engine", "family": "ядро", "purpose_desc": "Троичные Вычисления, Процессор «Катунь / Сетунь-70»", "trigger_condition": "троичная логика +1/0/−1 (Катунь/Сетунь)", "priority": 10},
    {"module_id": "tsetlin_machine", "family": "нано-вычисления", "purpose_desc": "Машина Цетлина (Tsetlin Machine, text 17) — нано-правило, без градиентов", "trigger_condition": "нужен вычислительный примитив без GPU", "priority": 6},
    {"module_id": "universal_organism", "family": "прочее", "purpose_desc": "Всеобщий Живой Организм", "trigger_condition": "вспомогательный инструмент", "priority": 4},
    {"module_id": "upk_neural_trainer", "family": "холобионт", "purpose_desc": "Обучение и Когнитивная Интеграция Всех Моделей Организма «ПОТОК»", "trigger_condition": "фоновая жизнь организма 24/7", "priority": 7},
    {"module_id": "upk_visual_dictionary", "family": "службы", "purpose_desc": "Универсальный Предметный Код (УПК) Жинкина & Русский Семантический Словарь Шведовой", "trigger_condition": "нужна служба/выгрузка/регламент", "priority": 5},
    {"module_id": "vernadsky", "family": "холобионт", "purpose_desc": "Единое Живое Поле Энергии и Информации (Поле Вернадского)", "trigger_condition": "фоновая жизнь организма 24/7", "priority": 7},
    {"module_id": "voice_backend", "family": "службы", "purpose_desc": "настоящие речевые службы дома вместо имитаций", "trigger_condition": "нужна настоящая речевая служба (не имитация)", "priority": 5},
    {"module_id": "wann_ff_symbiosis", "family": "нано-вычисления", "purpose_desc": "Двухступенчатая Схема «WANN (Инстинкт) + Forward-Forward (Опыт)»", "trigger_condition": "нужен вычислительный примитив без GPU", "priority": 6},
    {"module_id": "wave_kan", "family": "нано-вычисления", "purpose_desc": "волновой KAN: Fourier-KAN и LUT-KAN (текст 16)", "trigger_condition": "нужен вычислительный примитив без GPU", "priority": 6},
    {"module_id": "wisard_registry", "family": "нано-цикл", "purpose_desc": "модуль очереди 13: WiSARD/BTHOWeN", "trigger_condition": "быстрая запись нового слова за 1 такт (WiSARD)", "priority": 8},
]

_TOKEN = re.compile(r"[а-яёa-z0-9]+")


# ── служебное ──────────────────────────────────────────────────────────
def ensure_memory_schema(u: HoloUniverse) -> None:
    """Создаёт self_body_map, если ещё нет (безопасно при каждом старте)."""
    u._try(SELF_BODY_MAP)


def _row(module_id: str, purpose_desc: str, trigger_condition: str,
         family: str, priority: int, is_active: bool = True,
         hits: int = 0, last_used: float = 0.0) -> List[Any]:
    cap = hv_int8(f"{module_id} {purpose_desc} {trigger_condition}")
    return [module_id, purpose_desc, trigger_condition, cap.tobytes(),
            family, int(priority), bool(is_active), int(hits),
            float(last_used)]


_COLS = ("module_id, purpose_desc, trigger_condition, capability_hv, "
         "family, priority, is_active, hits, last_used")


# ── Барьер 1: контракт обязательной стыковки ───────────────────────────
def register_organ(u: HoloUniverse, module_id: str, purpose_desc: str,
                   trigger_condition: str, family: str = "прочее",
                   priority: int = 5, is_active: bool = True) -> None:
    """Регистрация органа (идемпотентна: hits/last_used сохраняются)."""
    ensure_memory_schema(u)
    got = u.client.run(
        "?[hits, last_used] := *self_body_map{module_id: $m, hits, "
        "last_used}", {"m": module_id})["rows"]
    hits, last_used = (int(got[0][0]), float(got[0][1])) if got else (0, 0.0)
    u.client.run(
        f"?[{_COLS}] <- $d :put self_body_map {{{_COLS}}}",
        {"d": [_row(module_id, purpose_desc, trigger_condition, family,
                    priority, is_active, hits, last_used)]})


def seed_memory(u: HoloUniverse,
                organs: Optional[Sequence[Dict[str, Any]]] = None
                ) -> Dict[str, Any]:
    """Закладка памяти: регистрирует все органы реестра (не затирает hits)."""
    organs = list(organs if organs is not None else ORGANS)
    ensure_memory_schema(u)
    for o in organs:
        register_organ(u, o["module_id"], o["purpose_desc"],
                       o["trigger_condition"], o["family"], o["priority"])
    have = {r[0] for r in u.client.run(
        "?[module_id] := *self_body_map{module_id}")["rows"]}
    missing = [o["module_id"] for o in organs if o["module_id"] not in have]
    return {"registered": len(organs), "in_db": len(have),
            "missing": missing}


# ── Барьер 3: телеметрия срабатываний ──────────────────────────────────
def touch_organ(u: HoloUniverse, module_id: str) -> None:
    """Орган применил работу: hits+1, last_used=now («не забыт»)."""
    ensure_memory_schema(u)
    got = u.client.run(
        "?[purpose_desc, trigger_condition, capability_hv, family, "
        "priority, is_active, hits] := *self_body_map{module_id: $m, "
        "purpose_desc, trigger_condition, capability_hv, family, priority, "
        "is_active, hits}", {"m": module_id})["rows"]
    if not got:
        raise KeyError(f"орган {module_id} не зарегистрирован "
                       f"(контракт register_organ нарушён)")
    (purpose, trigger, cap, family, prio, active, hits) = got[0]
    u.client.run(
        f"?[{_COLS}] <- $d :put self_body_map {{{_COLS}}}",
        {"d": [[module_id, purpose, trigger, cap, family, int(prio),
                bool(active), int(hits) + 1, time.time()]]})


def silent_organs(u: HoloUniverse) -> List[str]:
    """Активные органы с hits=0 — «установлен, но выключен из контура»."""
    ensure_memory_schema(u)
    return [r[0] for r in u.client.run(
        "?[module_id] := *self_body_map{module_id, is_active: true, "
        "hits: 0} :order module_id")["rows"]]


def audit_memory(u: HoloUniverse) -> Dict[str, Any]:
    """Сверка реестра с реальностью: рассинхрон манифеста + «мёртвые»."""
    ensure_memory_schema(u)
    db = {r[0]: (int(r[1]), float(r[2])) for r in u.client.run(
        "?[module_id, hits, last_used] := *self_body_map{module_id, "
        "hits, last_used}")["rows"]}
    manifest = {o["module_id"] for o in ORGANS}
    return {
        "in_manifest": len(manifest),
        "in_db": len(db),
        "missing_in_db": sorted(manifest - set(db)),
        "extra_in_db": sorted(set(db) - manifest),
        "silent": sorted(m for m, (h, _t) in db.items() if h == 0),
        "touched": sorted(m for m, (h, _t) in db.items() if h > 0),
    }


# ── Барьер 2: рефлекс выбора органа ────────────────────────────────────
def dispatch_organs(u: HoloUniverse, task: str,
                    top: int = 5) -> List[Dict[str, Any]]:
    """«Автомат за спиной»: какие органы резонируют с текущей задачей.

    Скоринг: совпадение слов задачи с purpose+trigger (текстовый рефлекс)
    + приоритет; hv-якорь совпадения — канон D=10000, косинус в Python.
    """
    ensure_memory_schema(u)
    task_tokens = set(_TOKEN.findall((task or "").lower()))
    if not task_tokens:
        return []
    q_hv = hv_int8(task.lower())
    out = []
    for (mid, purpose, trigger, cap, family, prio, active,
         _hits, _last) in u.client.run(
            f"?[{_COLS}] := *self_body_map{{{_COLS}}} :order -priority"
    )["rows"]:
        if not active:
            continue
        hay = set(_TOKEN.findall(
            f"{mid} {purpose} {trigger}".replace("_", " ").lower()))
        overlap = len(task_tokens & hay)
        if not overlap:
            continue
        cap_arr = np.frombuffer(cap, dtype=np.int8)
        cos = float(np.dot(cap_arr.astype(np.int64),
                           q_hv.astype(np.int64))) / len(cap_arr)
        score = overlap + 0.1 * int(prio) + max(0.0, cos)
        out.append({"module_id": mid, "family": family, "purpose": purpose,
                    "priority": int(prio), "score": round(score, 3),
                    "matched": sorted(task_tokens & hay)})
    out.sort(key=lambda r: -r["score"])
    return out[:top]


# ── CLI ────────────────────────────────────────────────────────────────
if __name__ == "__main__":  # pragma: no cover
    ap = argparse.ArgumentParser(description="память проекта (ОТВЕТ-5)")
    ap.add_argument("--db", required=True)
    ap.add_argument("--seed", action="store_true")
    ap.add_argument("--audit", action="store_true")
    ap.add_argument("--dispatch", default=None)
    args = ap.parse_args()
    u = HoloUniverse(args.db)
    u.ensure_schema()
    if args.seed:
        print(json.dumps(seed_memory(u), ensure_ascii=False, indent=1))
    if args.audit:
        print(json.dumps(audit_memory(u), ensure_ascii=False, indent=1))
    if args.dispatch:
        print(json.dumps(dispatch_organs(u, args.dispatch),
                         ensure_ascii=False, indent=1))
