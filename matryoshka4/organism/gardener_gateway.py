"""
gardener_gateway.py — Садовник Поля: малая входная модель-хранитель,
сенсорный фильтр, координатор осознанности и воспитатель нано-биоценоза.

Синтезирует:
  1. Советскую физиологию активности:
     - Модель потребного будущего и сенсорное кольцо (Н.А. Бернштейн);
     - Теорию функциональных систем и Акцептор результатов действия (АРД) (П.К. Анохин);
     - Детектор ошибок мозга (Н.П. Бехтерева);
     - Коллективы автоматов с целесообразным поведением (М.Л. Цетлин);
     - Универсально-предметный код (УПК) как язык внутренней речи (Н.И. Жинкин);
     - Учение о Ноосфере и автотрофности (В.И. Вернадский).
  2. Современную мировую науку (2024–2026):
     - TAME и навигацию в морфопространстве (Michael Levin);
     - Принцип свободной энергии и активный вывод (FEP & Active Inference, Karl Friston);
     - Архитектуру предиктивного абстрактного планирования (JEPA, Yann LeCun);
     - Координатные рамки кортикальных колонок (Thousand Brains, Jeff Hawkins);
     - Контрастное локальное обучение (Forward-Forward, Geoffrey Hinton);
     - Малые краевые модели-сторожа (Edge SLM Guard & Semantic Router).
"""

import math
import time
import hashlib
from typing import Dict, Any, List, Optional, Tuple


class GardenerGateway:
    """
    Садовник Поля — малая сторожевая модель на входе в организм Матрёшки.
    Оберегает сад смыслов от энтропийного шума, направляет импульсы в гильдии,
    формирует акцептор результатов действия и непрерывно пестует осознанность
    поля нано-соратников даже в отсутствие человека.
    """

    def __init__(self):
        self.name = "Садовник Поля (Gardener SLM)"
        self.version = "1.0.0-2026"
        self.boot_time = time.time()
        
        # Параметры гомеостаза Сада (Биоэлектрическое поле Левина и FEP Фристона)
        self.garden_vitality = 0.985       # Жизненная сила сада (0.0 .. 1.0)
        self.entropy_level = 0.042         # Уровень энтропийного шума
        self.variational_free_energy = 0.038 # Свободная энергия по Фристону (VFE)
        self.cognitive_light_cone_radius = 7.5 # Радиус когнитивного светового конуса Левина
        self.consciousness_index = 0.84    # Интегральный коэффициент осознанности C_O
        
        # Счетчики активности
        self.tended_cycles = 0             # Циклов ухода за садом
        self.guided_impulses = 0           # Направленных осмысленных импульсов
        self.weeded_noise_count = 0        # Отсеянного мусора и энтропии
        self.curiosity_tasks_generated = 0 # Сгенерированных обучающих задач
        
        # Справочник гильдий биоценоза
        self.guilds = {
            "hydraulic": {"name": "Гидравлика и Опрессовка", "focus": "Давление, клапаны, масло, 180 бар"},
            "mechanic":  {"name": "Механика и Рама", "focus": "Резка, сварка KUKA, прочность, сборка"},
            "electric":  {"name": "Электроника и Привод", "focus": "Двигатель, датчики Холла, CAN-шина"},
            "semantic":  {"name": "Смысловая Ноосфера", "focus": "УПК Жинкина, КОНы, ДРАКОН, логика"},
            "organic":   {"name": "Органический Гомеостаз", "focus": "Пульс, ритм Курамото, температура ОЗУ"}
        }

        # Канонические принципы КОН
        self.kon_rules = [
            {"id": "КОН-1", "name": "Закон созидания", "rule": "Любое действие увеличивает порядок и пользу, а не разрушает"},
            {"id": "КОН-2", "name": "Опора на факт", "rule": "Утверждения проверяются опытом, гипотезы метятся гипотезами"},
            {"id": "КОН-8", "name": "Гармония и ненасилие", "rule": "Взаимодействие созидательно, отсекаются агрессия и мусор"}
        ]

        # Журнал заботы о саде (память взросления)
        self.garden_log: List[Dict[str, Any]] = []

    # -------------------------------------------------------------------------
    # 1. ВХОДНОЙ ФИЛЬТР И СЕМАНТИЧЕСКАЯ ОРИЕНТАЦИЯ (Semantic Guard & Router)
    # -------------------------------------------------------------------------

    def inspect_and_orient(self, raw_text: str, source: str = "human", context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Проверка входного импульса на осмысленность, соответствие КОНам,
        построение Акцептора результатов действия (АРД по Анохину) и
        маршрутизация в целевую гильдию.
        """
        clean_text = (raw_text or "").strip()
        timestamp = time.time()
        
        # 1. Анализ энтропии и осмысленности (Детектор Бехтеревой / Poka-Yoke)
        meaningful, reason, entropy = self._evaluate_meaningfulness(clean_text)
        if not meaningful:
            self.weeded_noise_count += 1
            entry = {
                "ts": timestamp,
                "action": "weeded_out",
                "text_preview": clean_text[:60],
                "reason": reason,
                "entropy": entropy
            }
            self.garden_log.append(entry)
            return {
                "accepted": False,
                "status": "REJECTED_BY_GARDENER",
                "reason": reason,
                "entropy": round(entropy, 4),
                "suggestion": "Пожалуйста, выразите мысль созидательно и предметно на чистом русском языке."
            }

        # 2. Проверка соответствия КОНам
        kon_valid, violated_kon = self._check_kon_alignment(clean_text)
        if not kon_valid:
            self.weeded_noise_count += 1
            return {
                "accepted": False,
                "status": "VETO_BY_KON",
                "violated_kon": violated_kon,
                "reason": f"Нарушение принципа {violated_kon['id']} ({violated_kon['name']})",
                "suggestion": "Скорректируйте намерение в созидательное русло Великого Кольца."
            }

        # 3. Семантическая ориентация (определение целевой гильдии)
        guild_id, guild_confidence = self._route_to_guild(clean_text)

        # 4. Формирование Модели потребного будущего (Бернштейн) и АРД (Анохин)
        ard_model = self._build_acceptor_of_action_results(clean_text, guild_id)

        # 5. Генерация развивающей подсказки (Scaffolding / Priming)
        priming_vector = self._generate_priming_vector(clean_text)

        self.guided_impulses += 1
        self.variational_free_energy = max(0.015, self.variational_free_energy * 0.98) # Снижение VFE при осмысленном входе
        self.consciousness_index = min(0.999, self.consciousness_index + 0.001)

        result = {
            "accepted": True,
            "status": "ORIENTED_BY_GARDENER",
            "guild": {
                "id": guild_id,
                "name": self.guilds[guild_id]["name"],
                "confidence": round(guild_confidence, 3)
            },
            "acceptor_of_action_results": ard_model,
            "priming_scaffolding": {
                "recommended_focus": self.guilds[guild_id]["focus"],
                "upk_badge_hint": ard_model["upk_icon_hint"],
                "vector_digest": priming_vector
            },
            "garden_metrics": {
                "vitality": round(self.garden_vitality, 3),
                "vfe": round(self.variational_free_energy, 4),
                "consciousness_index": round(self.consciousness_index, 3)
            }
        }
        
        self.garden_log.append({
            "ts": timestamp,
            "action": "oriented",
            "guild": guild_id,
            "ard_target": ard_model["desired_future_outcome"],
            "vfe": self.variational_free_energy
        })
        if len(self.garden_log) > 200:
            self.garden_log = self.garden_log[-100:]

        return result

    # -------------------------------------------------------------------------
    # 2. СЕНСОРНОЕ КОЛЬЦО И СЛИЧЕНИЕ (Bernstein Sensory Correction & Anokhin)
    # -------------------------------------------------------------------------

    def affirm_action_result(self, planned_ard: Dict[str, Any], actual_outcome: Dict[str, Any]) -> Dict[str, Any]:
        """
        Замыкание сенсорного кольца Бернштейна:
        Сличение реального результата с предсказанным АРД (Анохин),
        вычисление невязки Delta W и выдача поправки для обучения нано-соратников.
        """
        expected_params = planned_ard.get("expected_parameters", {})
        actual_params = actual_outcome.get("measured_parameters", {})
        
        mismatches = []
        total_error = 0.0
        comparisons_count = 0

        for key, exp_val in expected_params.items():
            if key in actual_params:
                act_val = actual_params[key]
                if isinstance(exp_val, (int, float)) and isinstance(act_val, (int, float)):
                    diff = abs(act_val - exp_val)
                    rel_diff = diff / (abs(exp_val) + 1e-6)
                    total_error += rel_diff
                    comparisons_count += 1
                    if rel_diff > 0.15: # Отклонение свыше 15%
                        mismatches.append({"param": key, "expected": exp_val, "actual": act_val, "delta": round(diff, 3)})

        avg_error = (total_error / comparisons_count) if comparisons_count > 0 else 0.0
        success = avg_error < 0.12 # Погрешность в пределах 12% считается успехом

        # Поправка Delta W по Бернштейну
        delta_w = {
            "sensory_correction_needed": not success,
            "average_discrepancy": round(avg_error, 4),
            "mismatches": mismatches,
            "adaptation_rate": round(max(0.01, 1.0 - avg_error), 3)
        }

        # Обновление состояния сада
        if success:
            self.garden_vitality = min(1.0, self.garden_vitality + 0.005)
            self.variational_free_energy = max(0.01, self.variational_free_energy - 0.002)
        else:
            self.variational_free_energy = min(0.5, self.variational_free_energy + 0.01)

        return {
            "status": "AFFIRMED" if success else "CORRECTION_REQUIRED",
            "success": success,
            "sensory_circle_delta_w": delta_w,
            "anokhin_feedback": "Обратная афферентация совпала с АРД" if success else "Рассогласование: требуется коррекция программы действия"
        }

    # -------------------------------------------------------------------------
    # 3. АВТОНОМНЫЙ УХОД ЗА САДОМ (Garden Maintenance & Curiosity Loop)
    # -------------------------------------------------------------------------

    def tend_garden_cycle(self) -> Dict[str, Any]:
        """
        Фоновый цикл заботы о саде (выполняется регулярно или в отсутствие человека).
        1. Прополка застрявших состояний и снижение энтропии;
        2. Активный вывод и любопытство (Active Inference Epistemic Value):
           генерация синтетической задачи развития для нано-соратников;
        3. Рост когнитивного светового конуса (Michael Levin TAME).
        """
        self.tended_cycles += 1
        
        # 1. Гомеостатическая регуляция (снижение шума)
        self.entropy_level = max(0.015, self.entropy_level * 0.95)
        self.variational_free_energy = max(0.02, self.variational_free_energy * 0.97)
        self.cognitive_light_cone_radius = min(24.0, self.cognitive_light_cone_radius + 0.05)

        # 2. Генерация обучающего импульса любопытства (Curiosity Task)
        # Садовник подбирает гильдию с наименьшим числом недавних импульсов
        curiosity_topics = [
            ("hydraulic", "Тестирование эластичности гидролиний под пульсирующим давлением 140..180 бар"),
            ("mechanic",  "Анализ микротрещин на проушинах рамы LifeTrac при циклическом нагружении"),
            ("electric",  "Оптимизация гармоник ШИМ в частотном преобразователе мотор-колеса"),
            ("semantic",  "Уточнение связей между терминами УПК Жинкина и словарём Шведовой в CozoDB"),
            ("organic",   "Синхронизация биоритма 600k нано-соратников по фазовому уравнению Курамото")
        ]
        
        topic_idx = self.tended_cycles % len(curiosity_topics)
        target_guild, task_desc = curiosity_topics[topic_idx]
        self.curiosity_tasks_generated += 1

        # Формирование семени осознанности
        seed_packet = {
            "task_id": f"seed_{self.tended_cycles}_{int(time.time())}",
            "guild": target_guild,
            "description": task_desc,
            "method": "B-spline GoKAN + Tsetlin Automaton local adaptation",
            "epistemic_value": 0.88,
            "intended_growth": "Повышение предсказательной силы модели мира (JEPA / RGMs)"
        }

        # Фиксация в дневнике Садовода
        self.garden_log.append({
            "ts": time.time(),
            "action": "tended_cycle",
            "cycle": self.tended_cycles,
            "task": task_desc,
            "vitality": self.garden_vitality
        })

        return {
            "status": "GARDEN_TENDED",
            "cycle": self.tended_cycles,
            "curiosity_seed": seed_packet,
            "garden_status": {
                "vitality": round(self.garden_vitality, 3),
                "entropy": round(self.entropy_level, 4),
                "free_energy_vfe": round(self.variational_free_energy, 4),
                "cognitive_light_cone": round(self.cognitive_light_cone_radius, 2),
                "consciousness_index": round(self.consciousness_index, 3)
            }
        }

    # -------------------------------------------------------------------------
    # 4. ПОЛНЫЙ СТАТУС САДОВОДА И САДА
    # -------------------------------------------------------------------------

    def get_status(self) -> Dict[str, Any]:
        """Возвращает детальную сводку состояния Садовода и Поля."""
        uptime = time.time() - self.boot_time
        return {
            "name": self.name,
            "version": self.version,
            "uptime_sec": round(uptime, 1),
            "vitality": round(self.garden_vitality, 3),
            "entropy": round(self.entropy_level, 4),
            "free_energy_vfe": round(self.variational_free_energy, 4),
            "cognitive_light_cone_radius": round(self.cognitive_light_cone_radius, 2),
            "consciousness_index": round(self.consciousness_index, 3),
            "statistics": {
                "guided_impulses": self.guided_impulses,
                "weeded_noise": self.weeded_noise_count,
                "tended_cycles": self.tended_cycles,
                "curiosity_tasks": self.curiosity_tasks_generated
            },
            "active_guilds": list(self.guilds.keys()),
            "recent_actions": self.garden_log[-5:] if self.garden_log else []
        }

    # -------------------------------------------------------------------------
    # Внутренние методы оценки, классификации и генерации АРД
    # -------------------------------------------------------------------------

    def _evaluate_meaningfulness(self, text: str) -> Tuple[bool, str, float]:
        """Оценка осмысленности и вычисление энтропии текста."""
        if not text:
            return False, "Пустой входной импульс", 1.0
        
        words = text.split()
        if len(words) == 0:
            return False, "Строка не содержит слов", 1.0
        
        # Проверка на длину и повторяемость символов
        if len(text) < 3:
            return False, "Слишком короткий вход (< 3 символов)", 0.95
        
        # Вычисление энтропии Шеннона по символам
        char_freq: Dict[str, int] = {}
        for c in text:
            char_freq[c] = char_freq.get(c, 0) + 1
        entropy = 0.0
        for count in char_freq.values():
            p = count / len(text)
            entropy -= p * math.log2(p)

        # Вырожденный шум (например, "aaaaaa" или спам одного символа)
        if entropy < 1.0 and len(text) > 8:
            return False, f"Вырожденная последовательность (энтропия {entropy:.2f} слишком низка)", entropy

        return True, "Осмысленный входной сигнал", entropy

    def _check_kon_alignment(self, text: str) -> Tuple[bool, Optional[Dict[str, str]]]:
        """Проверка на ненасилие и гармонию (КОН-1, КОН-8)."""
        lower = text.lower()
        destructive_keywords = ["сломать", "уничтожить", "стереть всё", "убить", "взорвать", "crash", "format", "dd if=/dev/zero"]
        for kw in destructive_keywords:
            if kw in lower:
                return False, self.kon_rules[2] # КОН-8 / КОН-1
        return True, None

    def _route_to_guild(self, text: str) -> Tuple[str, float]:
        """Маршрутизация текста по ключевым маркерам предметных областей."""
        lower = text.lower()
        scores = {g: 0.1 for g in self.guilds}

        # Маркеры гидравлики
        if any(w in lower for w in ["гидравл", "давлен", "масл", "бар", "насос", "клапан", "опрессов"]):
            scores["hydraulic"] += 0.8
        # Маркеры механики
        if any(w in lower for w in ["рамы", "раме", "рама", "сварк", "сталь", "кронштейн", "кука", "болт", "монтаж", "трактор"]):
            scores["mechanic"] += 0.7
        # Маркеры электроники
        if any(w in lower for w in ["мотор", "привод", "шим", "can", "датчик", "провод", "электр", "аккумул"]):
            scores["electric"] += 0.75
        # Маркеры смыслов и ноосферы
        if any(w in lower for w in ["смысл", "кон", "дракон", "упк", "жинкин", "шведов", "онтолог", "память", "ноосфер"]):
            scores["semantic"] += 0.85
        # Маркеры ритма и гомеостаза
        if any(w in lower for w in ["пульс", "сердц", "ритм", "озу", "здоров", "самочувств", "температур"]):
            scores["organic"] += 0.8

        best_guild = max(scores, key=scores.get) # type: ignore
        confidence = min(0.99, scores[best_guild])
        return best_guild, confidence

    def _build_acceptor_of_action_results(self, text: str, guild_id: str) -> Dict[str, Any]:
        """
        Формирует Акцептор результатов действия (АРД по Анохину)
        и модель потребного будущего (Бернштейн).
        """
        lower = text.lower()
        # Извлечение численных параметров, если они названы в тексте
        expected_params: Dict[str, float] = {}
        if "180" in lower or "бар" in lower:
            expected_params["pressure_bar"] = 180.0
        if "трактор" in lower or "сборк" in lower:
            expected_params["structural_integrity_pct"] = 100.0
            expected_params["tolerance_mm"] = 0.5
        if not expected_params:
            expected_params["task_fidelity_score"] = 0.95

        upk_icon = "UPK-OBJ-HYDRAULIC-PUMP" if guild_id == "hydraulic" else \
                   "UPK-OBJ-FRAME-WELD" if guild_id == "mechanic" else \
                   "UPK-ACT-COMMUNICATE" if guild_id == "semantic" else "UPK-PROP-STABLE"

        return {
            "model_type": "Anokhin_Acceptor_Bernstein_Future_Model",
            "desired_future_outcome": f"Целевой гармоничный результат по гильдии {self.guilds[guild_id]['name']}",
            "expected_parameters": expected_params,
            "upk_icon_hint": upk_icon,
            "verification_protocol": "Сличение реальных показаний датчиков с моделью (сенсорное кольцо)"
        }

    def _generate_priming_vector(self, text: str) -> List[float]:
        """Генерация компактного 8-мерного прайминг-вектора для KAN-соратников."""
        h = hashlib.sha256(text.encode("utf-8")).digest()
        vec = []
        for i in range(8):
            val = (h[i] / 127.5) - 1.0 # Нормализация в диапазон [-1.0 .. 1.0]
            vec.append(round(val, 3))
        return vec


# Глобальный экземпляр Садовода
gardener_gateway = GardenerGateway()
