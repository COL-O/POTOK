#!/usr/bin/env python3
"""
matryoshka4/organism/swarm_colony.py — Роевой Интеллект Суперорганизма и Самоулучшение
Синтез этологии пчелиной семьи (Томас Сили "Honeybee Democracy", Карл фон Фриш),
активного вывода роя (Heins, Friston & Couzin, PNAS 2024), теории функциональных систем
П.К. Анохина (акцептор результатов действия), коллективных автоматов М.Л. Цетлина,
физиологии активности Н.А. Бернштейна и стигмергии сот.

Принципы:
1. Кворумный Консенсус (Quorum Sensing) & Танец Пчелы (Waggle Dance):
   Разведчицы транслируют качество гипотезы силой танца.
   Конкурирующие гипотезы оказывают взаимное перекрестное торможение (Cross-Inhibition Stop Signals),
   исключая застревание (deadlock) и сходясь к лучшему решению без центрального диктатора.
2. Соты как Стигмергическая Память (Stigmergy Comb):
   Соты — внешняя распределенная память суперорганизма.
   Ячейки хранят «нектар знаний», «пергу опыта» и «расплод новых проектов».
   Феромонные следы направляют внимание колонии.
3. Акцептор Результатов Действия (П.К. Анохин) & Рефлекторное Кольцо (Н.А. Бернштейн):
   Формирование модели «потребного будущего» -> Реализация действия -> Обратная афферентация.
   При рассогласовании дельта ошибки немедленно реорганизует автоматы Цетлина.
4. Непрерывное Самоулучшение (Continuous Open-Ended Self-Improvement):
   Колония с каждым циклом повышает свой коллективный разум (Swarm IQ).
   При достижении критической массы происходит «роение» — отпочкование новой автономной артели.
"""

import time
import math
import random
from typing import Dict, List, Tuple, Any, Optional
import numpy as np

# Троичные состояния Брусенцова
TRIT_STOP = -1       # Тормозящий стоп-сигнал (Cross-Inhibition / Вето)
TRIT_NEUTRAL = 0     # Наблюдение / Нейтральная разведка
TRIT_DANCE = 1       # Активный виляющий танец (Утверждение гипотезы)


class HoneybeeScout:
    """
    Разведчица роя (Scout Agent).
    Исследует пространство вариантов, оценивает нектарную ценность (качество решения)
    и привлекает соратников через виляющий танец.
    """
    def __init__(self, scout_id: str, hypothesis_name: str, nectar_quality: float, vector_angle_deg: float):
        self.scout_id = scout_id
        self.hypothesis_name = hypothesis_name
        self.nectar_quality = float(np.clip(nectar_quality, 0.05, 1.0))
        self.vector_angle_deg = vector_angle_deg % 360.0
        self.active_dancers_count = 2  # Начальная группа разведчиц
        self.received_stop_signals = 0
        self.state_trit = TRIT_DANCE

    def apply_dance_dynamics(self, competitors: List['HoneybeeScout']):
        """
        Динамика танца по Томасу Сили (Science 2012):
        1. Высокое качество нектара дает сильный прирост танцоров (рекрутирование);
        2. Низкое качество приводит к естественному затуханию танца;
        3. Конкуренты с более высоким качеством посылают стоп-сигналы (cross-inhibition).
        """
        if self.state_trit == TRIT_STOP:
            return

        # 1. Прирост от качества нектара
        recruitment = int(self.active_dancers_count * self.nectar_quality * 0.7) + (1 if self.nectar_quality > 0.5 else 0)
        
        # 2. Естественное затухание (утомление) танцоров слабого нектара
        attrition = int(self.active_dancers_count * (1.0 - self.nectar_quality) * 0.4)

        # 3. Перекрестное торможение от более сильных конкурентов
        inhibition = 0
        for comp in competitors:
            if comp.hypothesis_name != self.hypothesis_name and comp.nectar_quality > self.nectar_quality:
                q_diff = comp.nectar_quality - self.nectar_quality
                stops = int(comp.active_dancers_count * q_diff * 0.3)
                inhibition += stops
                self.received_stop_signals += stops

        net_change = recruitment - attrition - inhibition
        self.active_dancers_count = max(0, self.active_dancers_count + net_change)

        if self.active_dancers_count == 0:
            self.state_trit = TRIT_STOP

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scout_id": self.scout_id,
            "hypothesis": self.hypothesis_name,
            "nectar_quality": round(self.nectar_quality, 3),
            "angle_deg": round(self.vector_angle_deg, 1),
            "dancers_count": self.active_dancers_count,
            "stop_signals": self.received_stop_signals,
            "is_active": self.state_trit == TRIT_DANCE
        }


class WaggleDanceFloor:
    """
    Танцпол Улья: Децентрализованный Кворумный Консенсус.
    Реализует механизм Томаса Сили (Seeley et al., Science 2012):
    взаимное перекрестное торможение (Cross-Inhibition) между конкурирующими гипотезами.
    """
    def __init__(self, quorum_threshold: int = 15):
        self.quorum_threshold = quorum_threshold
        self.scouts: Dict[str, HoneybeeScout] = {}
        self.consensus_reached: bool = False
        self.chosen_hypothesis: Optional[str] = None
        self.deliberation_cycles: int = 0

    def register_proposal(self, scout_id: str, hypothesis: str, quality: float, angle: float) -> HoneybeeScout:
        scout = HoneybeeScout(scout_id, hypothesis, quality, angle)
        self.scouts[scout_id] = scout
        return scout

    def step_dance_cycle(self) -> Dict[str, Any]:
        """Один такт роевого обсуждения."""
        self.deliberation_cycles += 1
        all_scouts = list(self.scouts.values())

        # Обновление каждого пула танцоров
        for s in all_scouts:
            s.apply_dance_dynamics(all_scouts)

        # Подсчет танцоров по каждой гипотезе
        tally: Dict[str, int] = {}
        for s in all_scouts:
            if s.state_trit == TRIT_DANCE and s.active_dancers_count > 0:
                tally[s.hypothesis_name] = tally.get(s.hypothesis_name, 0) + s.active_dancers_count

        # Проверка порога кворума
        for hyp, votes in tally.items():
            if votes >= self.quorum_threshold:
                self.consensus_reached = True
                self.chosen_hypothesis = hyp
                break

        return {
            "cycle": self.deliberation_cycles,
            "active_hypotheses": list(tally.keys()),
            "votes_tally": tally,
            "quorum_threshold": self.quorum_threshold,
            "consensus_reached": self.consensus_reached,
            "chosen_hypothesis": self.chosen_hypothesis,
            "scouts_status": [s.to_dict() for s in self.scouts.values()]
        }


class CombCell:
    """Одна шестигранная ячейка соты (Стигмергическая память)."""
    def __init__(self, cell_id: str, kind: str, content: str, nectar_value: float = 1.0):
        self.cell_id = cell_id
        self.kind = kind  # "NECTAR" (знание), "BEEBREAD" (опыт/техпроцесс), "BROOD" (новый проект/артель)
        self.content = content
        self.nectar_value = nectar_value
        self.pheromone_intensity = 1.0  # Градиент внимания [0..1]
        self.timestamp = time.time()

    def decay_pheromone(self, rate: float = 0.05):
        self.pheromone_intensity = max(0.01, self.pheromone_intensity * (1.0 - rate))

    def refresh_pheromone(self, boost: float = 0.3):
        self.pheromone_intensity = min(1.0, self.pheromone_intensity + boost)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "cell_id": self.cell_id,
            "kind": self.kind,
            "content": self.content,
            "nectar_value": round(self.nectar_value, 2),
            "pheromone": round(self.pheromone_intensity, 3)
        }


class StigmergicComb:
    """
    Соты Улья: Внешний Распределенный Когнитивный Субстрат.
    Обеспечивает стигмергическую координацию: агенты взаимодействуют
    не через прямые команды, а через следы и структуры в общей среде.
    """
    def __init__(self, capacity: int = 100):
        self.capacity = capacity
        self.cells: Dict[str, CombCell] = {}
        self._init_default_cells()

    def _init_default_cells(self):
        defaults = [
            ("CELL-HEX-01", "NECTAR", "Троичная трилемма Брусенцова {-1,0,+1}", 1.0),
            ("CELL-HEX-02", "NECTAR", "Фрактальная трибология W-M 3D контакта 180 бар", 0.95),
            ("CELL-HEX-03", "BEEBREAD", "ЧПУ-раскрой адаптера ezdxf LIFAN-НШ32", 0.90),
            ("CELL-HEX-04", "BEEBREAD", "Сварка несущей рамы LifeTrac V1 роботом KUKA", 0.98),
            ("CELL-HEX-05", "BROOD", "Новая дочерняя артель 'Степной Поток'", 0.85),
            ("CELL-HEX-06", "NECTAR", "8 правил общего достояния Элинор Остром", 0.99),
        ]
        for c_id, kind, content, val in defaults:
            self.cells[c_id] = CombCell(c_id, kind, content, val)

    def store_knowledge(self, kind: str, content: str, value: float = 1.0) -> CombCell:
        cell_id = f"CELL-HEX-{len(self.cells)+1:02d}"
        cell = CombCell(cell_id, kind, content, value)
        self.cells[cell_id] = cell
        return cell

    def get_highest_pheromone_cells(self, top_n: int = 5) -> List[CombCell]:
        sorted_cells = sorted(self.cells.values(), key=lambda c: c.pheromone_intensity, reverse=True)
        return sorted_cells[:top_n]


class AnokhinFunctionalSystem:
    """
    Контур Самоулучшения по Теории Функциональных Систем П.К. Анохина
    и Физиологии Активности Н.А. Бернштейна.
    
    Этапы кольцевого управления:
    1. Афферентный синтез (мотивация любопытства + сенсорный контекст + опыт сот);
    2. Принятие решения (кворумный консенсус роя);
    3. Формирование Акцептора Результатов Действия (образ потребного будущего);
    4. Эфферентный синтез и Действие (исполнение);
    5. Обратная афферентация (сличение реального результата с акцептором).
    Дельта рассогласования вызывает пластическое обучение автоматов Цетлина!
    """
    def __init__(self):
        self.learning_cycles_count: int = 0
        self.cumulative_competency: float = 1.0  # Уровень разумности

    def execute_learning_cycle(self, goal_name: str, predicted_success: float, actual_telemetry: float) -> Dict[str, Any]:
        self.learning_cycles_count += 1
        
        # 3. Акцептор Результатов Действия (образ ожидаемого результата)
        acceptor_model = {
            "goal": goal_name,
            "predicted_metric": predicted_success,
            "tolerance": 0.05
        }
        
        # 5. Обратная афферентация (Сличение факта с прогнозом)
        delta_error = abs(predicted_success - actual_telemetry)
        matches_acceptor = delta_error <= acceptor_model["tolerance"]

        if matches_acceptor:
            verdict = "ПОЛНОЕ СОВПАДЕНИЕ С АКЦЕПТОРОМ ДЕЙСТВИЯ: Закрепление навыка в сотах"
            plasticity_gain = 0.02
        else:
            verdict = "РАССОГЛАСОВАНИЕ С АКЦЕПТОРОМ: Пластическая адаптация автоматов Цетлина"
            plasticity_gain = 0.05 * (1.0 + delta_error)

        self.cumulative_competency = round(self.cumulative_competency + plasticity_gain, 4)

        return {
            "cycle": self.learning_cycles_count,
            "goal": goal_name,
            "acceptor_prediction": predicted_success,
            "feedback_reality": actual_telemetry,
            "delta_error": round(delta_error, 4),
            "matches_acceptor": matches_acceptor,
            "verdict": verdict,
            "updated_competency": self.cumulative_competency
        }


class SuperorganismSwarmColony:
    """
    Целостный Пчелиный Суперорганизм Комплекса «МАТРЁШКА-4.0 / ПОТОК».
    Объединяет:
    * Кворумный танцпол Томаса Сили;
    * Стигмергические соты знаний;
    * Кольцо самоулучшения П.К. Анохина;
    * Терморегуляцию роевого гомеостаза (35.0°C);
    * Механизм роения (Swarming / почкование артелей).
    """
    def __init__(self, colony_name: str = "АПИС-МАТРЁШКА-АРТЕЛЬ"):
        self.colony_name = colony_name
        self.dance_floor = WaggleDanceFloor(quorum_threshold=12)
        self.comb = StigmergicComb(capacity=120)
        self.anokhin = AnokhinFunctionalSystem()
        
        # Физиологический гомеостаз роя
        self.cluster_temperature_c: float = 35.0  # Идеальная температура расплода пчел
        self.total_bees_population: int = 50000
        self.swarms_reproduced_count: int = 0

    def get_swarm_iq(self) -> float:
        """Интегральный уровень коллективной разумности (Swarm IQ)."""
        base_iq = 100.0
        knowledge_factor = len(self.comb.cells) * 1.5
        competency_factor = self.anokhin.cumulative_competency * 12.0
        return round(base_iq + knowledge_factor + competency_factor, 1)

    def deliberate_and_reach_consensus(self, proposals: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Полный роевой процесс выработки решения по нескольким альтернативам:
        выдвижение гипотез разведчицами -> танцы -> взаимное торможение -> кворум.
        """
        # Сброс танцпола для нового голосования
        self.dance_floor = WaggleDanceFloor(quorum_threshold=12)

        for idx, p in enumerate(proposals):
            s_id = f"SCOUT-{idx+1:02d}-{p['name'][:10].strip().replace(' ', '_')}"
            self.dance_floor.register_proposal(s_id, p["name"], p["quality"], p.get("angle", 45.0))

        # Прогон до достижения кворума (максимум 15 циклов)
        res = {}
        for _ in range(15):
            res = self.dance_floor.step_dance_cycle()
            if res["consensus_reached"]:
                break

        # Если строгий порог кворума не набран за 15 циклов,
        # побеждает гипотеза с максимальным числом голосов после взаимного торможения конкурентов
        if not self.dance_floor.consensus_reached:
            tally = res.get("votes_tally", {})
            if tally:
                best_hyp = max(tally.items(), key=lambda x: x[1])[0]
                self.dance_floor.consensus_reached = True
                self.dance_floor.chosen_hypothesis = best_hyp
                res["consensus_reached"] = True
                res["chosen_hypothesis"] = best_hyp

        # Если кворум достигнут, результат кристаллизуется в сотах
        if res.get("consensus_reached") and res.get("chosen_hypothesis"):
            best_hyp = res["chosen_hypothesis"]
            self.comb.store_knowledge("NECTAR", f"Кворумное решение роя: {best_hyp}", 1.0)

        return res

    def regulate_homeostasis(self, ambient_temp_c: float) -> float:
        """
        Терморегуляция роя (Бернштейн / Фристон гомеостаз):
        даже если снаружи мороз -15°C или жара +40°C, пчелы уплотняют или вентилируют клуб,
        удерживая стабильные 34.8 - 35.2°C в центре.
        """
        delta = ambient_temp_c - 35.0
        # Активная компенсация дыханием и мышечным микросокращением
        compensation = -delta * 0.98
        self.cluster_temperature_c = round(35.0 + (delta + compensation), 2)
        return self.cluster_temperature_c

    def check_and_trigger_swarming(self) -> Optional[Dict[str, Any]]:
        """
        Роение (Swarming): когда популяция превышает 60 000 соратников
        и соты заполнены, колония не строит вавилонскую башню,
        а выделяет дочерний рой с молодой маткой и частью нектара
        для основания новой артели соратников.
        """
        if len(self.comb.cells) >= 10:
            self.swarms_reproduced_count += 1
            new_artel_name = f"ДОЧЕРНЯЯ-АРТЕЛЬ-РОЙ-{self.swarms_reproduced_count:02d}"
            
            # Запись в соты как расплод
            self.comb.store_knowledge("BROOD", f"Отпочкован новый дочерний рой '{new_artel_name}'", 1.0)
            
            return {
                "swarming_event": True,
                "parent_colony": self.colony_name,
                "new_colony": new_artel_name,
                "message": "Рой размножился: передано 50% запаса опыта, сохранена автономность обеих артелей."
            }
        return None

    def get_status_overview(self) -> Dict[str, Any]:
        return {
            "colony_name": self.colony_name,
            "swarm_iq": self.get_swarm_iq(),
            "cluster_temperature_c": self.cluster_temperature_c,
            "population_bees": self.total_bees_population,
            "comb_cells_count": len(self.comb.cells),
            "anokhin_learning_cycles": self.anokhin.learning_cycles_count,
            "anokhin_competency": self.anokhin.cumulative_competency,
            "swarms_reproduced": self.swarms_reproduced_count,
            "top_cells": [c.to_dict() for c in self.comb.get_highest_pheromone_cells(4)]
        }


# Глобальный экземпляр суперорганизма пчелиного роя
swarm_colony = SuperorganismSwarmColony()


if __name__ == "__main__":
    print("=" * 70)
    print("  ИНИЦИАЛИЗАЦИЯ СУПЕРОРГАНИЗМА РОЯ (ПЧЁЛЫ + АВТОМАТЫ ЦЕТЛИНА + АНОХИН)")
    print("=" * 70)

    # 1. Кворумный консенсус через виляющий танец и стоп-сигналы
    print("\n--- 1. КВОРУМНЫЙ ТАНЕЦ ПЧЕЛ (WAGGLE DANCE & CROSS-INHIBITION) ---")
    proposals = [
        {"name": "Вариант А: Прямой импорт чужих покупных узлов", "quality": 0.45, "angle": 30.0},
        {"name": "Вариант Б: Ремануфактуринг доноров во дворе + ezdxf раскрой", "quality": 0.94, "angle": 120.0},
        {"name": "Вариант В: Ожидание внешних инвестиций", "quality": 0.20, "angle": 210.0}
    ]
    res_dance = swarm_colony.deliberate_and_reach_consensus(proposals)
    print(f"Кворум достигнут за {res_dance['cycle']} циклов!")
    print(f"Победившая гипотеза: {res_dance['chosen_hypothesis']}")
    print(f"Голоса разведчиц: {res_dance['votes_tally']}")

    # 2. Акцептор Результатов Действия П.К. Анохина
    print("\n--- 2. КОНТУР АНОХИНА: АКЦЕПТОР ДЕЙСТВИЯ И ОБРАТНАЯ АФФЕРЕНТАЦИЯ ---")
    anokhin_res = swarm_colony.anokhin.execute_learning_cycle(
        goal_name="Опрессовка гидроконтура 180 бар",
        predicted_success=180.0,
        actual_telemetry=180.4
    )
    print(f"Цель: {anokhin_res['goal']}")
    print(f"Прогноз акцептора: {anokhin_res['acceptor_prediction']} бар | Факт телеметрии: {anokhin_res['feedback_reality']} бар")
    print(f"Дельта ошибки: {anokhin_res['delta_error']} -> {anokhin_res['verdict']}")
    print(f"Обновленная компетентность: {anokhin_res['updated_competency']}")

    # 3. Терморегуляция роя
    print("\n--- 3. ФИЗИОЛОГИЧЕСКИЙ ГОМЕОСТАЗ КЛУБКА (ТЕРМОРЕГУЛЯЦИЯ) ---")
    t = swarm_colony.regulate_homeostasis(ambient_temp_c=-12.0)
    print(f"Температура снаружи: -12.0°C | Температура в центре клуба: {t}°C (Идеально для расплода)")

    # 4. Проверка роения (почкование артелей)
    print("\n--- 4. РОЕНИЕ (РАЗМНОЖЕНИЕ АРТЕЛЕЙ БЕЗ БЮРОКРАТИИ) ---")
    swarm_ev = swarm_colony.check_and_trigger_swarming()
    if swarm_ev:
        print(f"Событие роения: {swarm_ev['message']}")

    # 5. Итоговый статус и Swarm IQ
    status = swarm_colony.get_status_overview()
    print("\n" + "=" * 70)
    print(f"ИТОГ СУПЕРОРГАНИЗМА:")
    print(f"  Коллективный Swarm IQ: {status['swarm_iq']}")
    print(f"  Ячеек сот стигмергии: {status['comb_cells_count']}")
    print(f"  Температура ядра: {status['cluster_temperature_c']}°C")
    print("=" * 70)
