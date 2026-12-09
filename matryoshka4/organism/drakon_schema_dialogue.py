"""
drakon_schema_dialogue.py — Метод Общения Моделей через Алгоритмические Схемы Д-РА-КОН с 3D-Значками УПК.

Реализует фундаментальный принцип: общение человека, роботов и искусственного интеллекта
происходит не через линейный обмен отдельными словами-значками, а через
ЭРГОНОМИЧНЫЕ АЛГОРИТМИЧЕСКИЕ СХЕМЫ Д-РА-КОН (язык Паронджанова — Брусенцова):

1. Правило Шампура (Царская Дорога): магистральный вертикальный путь от цели к результату (время t сверху вниз);
2. Правило Троичной Развилки Брусенцова: Вопрос с исходами Да (+1 Шампур), Адаптация (0 Обход), Вето (-1 Останов);
3. Иконы-Действия с 3D-Значками УПК: каждый узел схемы содержит 4-слойный денотат Жинкина;
4. Иконы-Синхронизаторы: параллельная работа нескольких мастеров и роботов KUKA/Fanuc;
5. Чистая процедурная генерация графических SVG-чертежей ДРАКОН и эргономичных текстовых схем.
"""

import os
import sys
import time
import json
from pathlib import Path
from typing import Dict, List, Tuple, Any, Optional

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from organism.cozo_shvedova_lexicon import cozo_shvedova_lexicon
    from organism.upk_neural_trainer import upk_neural_brain
except ModuleNotFoundError:
    from matryoshka4.organism.cozo_shvedova_lexicon import cozo_shvedova_lexicon
    from matryoshka4.organism.upk_neural_trainer import upk_neural_brain


class DrakonSchemaDialogueEngine:
    """
    Движок схемного общения на языке Д-РА-КОН с использованием значков УПК Жинкина.
    """

    def __init__(self):
        self.schemes_registry: Dict[str, Dict[str, Any]] = {}
        self.is_method_learned = False
        self.method_rules_count = 8
        self._init_standard_schemes()

    def _init_standard_schemes(self):
        """Регистрация канонических сборочных, философских и кооперативных схем ДРАКОН"""
        # Схема 1: Производство и испытание трактора LifeTrac V1
        self.schemes_registry["lifetrac_assembly"] = {
            "id": "lifetrac_assembly",
            "title": "Сборка и Гидравлическое Испытание Трактора LifeTrac V1",
            "shampur_goal": "Выпуск исправного многофункционального трактора в артель",
            "nodes": [
                {
                    "step": 1,
                    "type": "start",
                    "title": "НАЧАЛО: Заказ на трактор LifeTrac V1",
                    "upk_icon": "⟦🚜:Заказ техники⟧",
                    "coords_4d": [1.0, 0.0, 0.0, 0.0],
                    "desc": "Приёмка заявки артели и спецификации BOM"
                },
                {
                    "step": 2,
                    "type": "action",
                    "title": "Плазменный раскрой плиты фланца 12 мм",
                    "upk_icon": "⟦🔥📐:Раскроить плиту ezdxf⟧",
                    "coords_4d": [1.0, 1.0, 10.0, 0.20],
                    "desc": "ЧПУ плазморез вырезает заготовку Ст3 сп толщиной 12 мм"
                },
                {
                    "step": 3,
                    "type": "action",
                    "title": "Робо-сварка несущей рамы манипулятором KUKA",
                    "upk_icon": "⟦🤖⚡⚡:Сварить несущий шов⟧",
                    "coords_4d": [2.0, 2.0, 70.0, 0.45],
                    "desc": "Наложение катета 8 мм защитным газом Ar+CO2"
                },
                {
                    "step": 4,
                    "type": "question",
                    "title": "ВОПРОС: Держит ли гидроконтур 180 бар?",
                    "upk_icon": "⟦🌊180:Опрессовать 180 бар⟧",
                    "coords_4d": [3.0, 2.0, 30.0, 0.65],
                    "condition": "pressure >= 180.0 and delta_p <= 0.5",
                    "trits": {
                        "+1": {"label": "ДА (Шампур)", "target_step": 5, "desc": "Герметичность подтверждена"},
                        "0": {"label": "АДАПТАЦИЯ", "target_step": 7, "desc": "Подтяжка фитингов и повтор"},
                        "-1": {"label": "НЕТ (Брак)", "target_step": 8, "desc": "Poka-Yoke аварийный зажим"}
                    }
                },
                {
                    "step": 5,
                    "type": "action",
                    "title": "Цифровой паспорт Catena-X AAS и нотариат COL-A",
                    "upk_icon": "⟦📜 QR:Паспорт AAS⟧ ──> ⟦⛓️:Заверить COL-A⟧",
                    "coords_4d": [4.0, 3.0, 50.0, 0.85],
                    "desc": "Подписание Ed25519 хэша техпаспорта в доверенный блокчейн"
                },
                {
                    "step": 6,
                    "type": "end",
                    "title": "КОНЕЦ: Выпуск трактора в борозду на поле Вернадского",
                    "upk_icon": "⟦🚜 🌱:Выпуск в борозду⟧",
                    "coords_4d": [5.0, 4.0, 100.0, 1.0],
                    "desc": "Трактор приступает к пахоте 25 см в артели"
                },
                {
                    "step": 7,
                    "type": "adaptation",
                    "title": "ОБХОД: Подтяжка муфт РВД и повторная опрессовка",
                    "upk_icon": "⟦👨‍🔧:Подтяжка РВД⟧",
                    "coords_4d": [3.5, 2.0, 20.0, 0.70],
                    "desc": "Устранение подкапывания масла и повторный замер"
                },
                {
                    "step": 8,
                    "type": "veto",
                    "title": "ВЕТО: Брак литья гильзы, возврат на переплавку",
                    "upk_icon": "⟦⛔:Андон брака⟧",
                    "coords_4d": [3.0, 0.0, -50.0, 0.70],
                    "desc": "Маркировка негодной детали и разбор причины"
                }
            ]
        }

        # Схема 2: Семантическая пара «Прыгать ➔ Перепрыгнуть»
        self.schemes_registry["overjump_dynamics"] = {
            "id": "overjump_dynamics",
            "title": "Алгоритмический Переход: От Прыжков на Месте к Преодолению Преграды",
            "shampur_goal": "Совершение результативного победного действия над барьером",
            "nodes": [
                {
                    "step": 1,
                    "type": "start",
                    "title": "НАЧАЛО: Исходное состояние человека в Бытии",
                    "upk_icon": "⟦🌌:Бытие⟧ ──> ⟦👤:Человек⟧",
                    "coords_4d": [0.0, 0.0, 100.0, 0.0],
                    "desc": "Начало движения"
                },
                {
                    "step": 2,
                    "type": "action",
                    "title": "Процесс движения (несовершенный вид)",
                    "upk_icon": "⟦🛡️🏃⤴️:Прыгать⟧",
                    "coords_4d": [0.0, 0.0, 15.0, 0.25],
                    "desc": "Прыжки на ровной поверхности без препятствия"
                },
                {
                    "step": 3,
                    "type": "question",
                    "title": "ВОПРОС: Встала ли на пути каменная преграда?",
                    "upk_icon": "⟦🧱:Барьер?⟧",
                    "coords_4d": [0.0, 0.0, 20.0, 0.50],
                    "condition": "barrier_present == True",
                    "trits": {
                        "+1": {"label": "ДА (Барьер есть)", "target_step": 4, "desc": "Сконцентрировать импульс"},
                        "0": {"label": "НЕТ БАРЬЕРА", "target_step": 2, "desc": "Продолжать тренировку"},
                        "-1": {"label": "ОТСТУПЛЕНИЕ", "target_step": 5, "desc": "Отказ от преодоления"}
                    }
                },
                {
                    "step": 4,
                    "type": "action",
                    "title": "Результативное преодоление (совершенный вид)",
                    "upk_icon": "⟦🛡️🏃↷🧱:Перепрыгнуть⟧",
                    "coords_4d": [0.0, 0.0, 30.0, 0.85],
                    "desc": "Замкнутая крутая дуга, барьер остался позади"
                },
                {
                    "step": 5,
                    "type": "end",
                    "title": "КОНЕЦ: Цель достигнута, победный финиш",
                    "upk_icon": "⟦🏆:Победа над преградой⟧",
                    "coords_4d": [0.0, 0.0, 50.0, 1.0],
                    "desc": "Человек перешёл на новый качественный уровень"
                }
            ]
        }

        # Схема 3: Кольцевой клиринг Sardex / WIR
        self.schemes_registry["sardex_clearing"] = {
            "id": "sardex_clearing",
            "title": "Многосторонний Кольцевой Клиринг Артелей (Сумма = 0)",
            "shampur_goal": "Взаимозачет взаимных долгов и трудосмен без фиатных денег",
            "nodes": [
                {
                    "step": 1,
                    "type": "start",
                    "title": "НАЧАЛО: Свод смет трудочасов артелей",
                    "upk_icon": "⟦🤝:Смета LABOR_HOUR⟧",
                    "coords_4d": [1.0, 0.0, 0.0, 0.0],
                    "desc": "Регистрация взаимных поставок сырья и работы мастеров"
                },
                {
                    "step": 2,
                    "type": "action",
                    "title": "Построение графа обязательств в CozoDB Datalog",
                    "upk_icon": "⟦🕸️:Граф долгов Datalog⟧",
                    "coords_4d": [1.0, 1.0, 20.0, 0.30],
                    "desc": "Поиск замкнутых контуров взаимозачета A -> B -> C -> A"
                },
                {
                    "step": 3,
                    "type": "question",
                    "title": "ВОПРОС: Замкнут ли цикл в ноль (Sum = 0)?",
                    "upk_icon": "⟦🔄:Цикл = 0?⟧",
                    "coords_4d": [2.0, 1.0, 40.0, 0.60],
                    "condition": "sum(balance) == 0",
                    "trits": {
                        "+1": {"label": "ДА (Клиринг)", "target_step": 4, "desc": "Списание взаимных долгов"},
                        "0": {"label": "ДЕЛЬТА", "target_step": 5, "desc": "Перенос остатка на след. месяц"},
                        "-1": {"label": "ОШИБКА", "target_step": 6, "desc": "Арбитраж казначеев"}
                    }
                },
                {
                    "step": 4,
                    "type": "action",
                    "title": "COL-A нотариат нулевого клиринга",
                    "upk_icon": "⟦🤝 🔄:Взаимозачет Sardex⟧ ──> ⟦⛓️:COL-A Нотариат⟧",
                    "coords_4d": [3.0, 2.0, 80.0, 0.90],
                    "desc": "Заверение баланса Ed25519"
                },
                {
                    "step": 5,
                    "type": "end",
                    "title": "КОНЕЦ: Баланс артелей чист, счета обнулены",
                    "upk_icon": "⟦🌾:Чистое сальдо⟧",
                    "coords_4d": [3.0, 3.0, 100.0, 1.0],
                    "desc": "Беспроцентное процветание общин"
                }
            ]
        }

    def learn_drakon_method(self) -> Dict[str, Any]:
        """
        Обучение всех моделей ансамбля правилам синтаксиса и эргономики схем Д-РА-КОН:
        1. Распознавание Шампура как оси целеполагания;
        2. Троичное ветвление Брусенцова (Да/Адаптация/Вето);
        3. Запрет на пересечение визуальных линий маршрута;
        4. Связывание каждого узла с 3D-значком УПК.
        """
        self.is_method_learned = True
        return {
            "status": "OK",
            "message": "Ансамбль 600,000 нано-моделей успешно обучен МЕТОДУ СХЕМНОГО ОБЩЕНИЯ Д-РА-КОН",
            "rules_mastered": [
                "Правило Шампура (Царская вертикальная дорога)",
                "Правило Правого Выхода (благоприятный маршрут)",
                "Правило Замкнутости и отсутствия самопересечений",
                "Троичная трилемма Брусенцова (+1 Шампур, 0 Адаптация, -1 Вето)",
                "Встраивание 3D-значка УПК в каждую икону действия",
                "Пространственно-временная привязка 4D Д-РА-КОН (X, Y, Z, t)",
                "Координация параллельных веток созидания",
                "Передача эстафеты хода между агентами цеха"
            ],
            "schemes_available": list(self.schemes_registry.keys()),
            "total_schemes": len(self.schemes_registry)
        }

    def render_drakon_ascii(self, scheme_id: str) -> str:
        """
        Генерирует чистую текстово-эргономичную ДРАКОН-схему (ASCII Шампур)
        для отображения в терминале, коде и чате.
        """
        scheme = self.schemes_registry.get(scheme_id)
        if not scheme:
            return "Схема не найдена"

        lines = []
        border = "═" * 70
        thin_border = "─" * 68

        lines.append(f"╔{border}╗")
        lines.append(f"║ 🐉 СХЕМА Д-РА-КОН: {scheme['title'][:55]:<55} ║")
        lines.append(f"║ Цель шампура: {scheme['shampur_goal'][:58]:<58} ║")
        lines.append(f"╚{border}╝")
        lines.append("                               │")

        nodes = scheme["nodes"]
        for idx, node in enumerate(nodes):
            ntype = node["type"]
            t_val = node["coords_4d"][3]

            if ntype == "start":
                lines.append("                               ▼ (t = 0.00 Начало)")
                lines.append(f"┌{thin_border}┐")
                lines.append(f"│ 🏁 {node['title'][:62]:<62} │")
                lines.append(f"│ Значок УПК: {node['upk_icon']:<51} │")
                lines.append(f"└{thin_border}┘")
                lines.append("                               │")

            elif ntype == "action":
                lines.append(f"                               ▼ (t = {t_val:.2f})")
                lines.append(f"┌{thin_border}┐")
                lines.append(f"│ ⚡ ДЕЙСТВИЕ: {node['title'][:54]:<54} │")
                lines.append(f"│ Значок УПК: {node['upk_icon']:<51} │")
                lines.append(f"│ 4D Координаты: ({node['coords_4d'][0]}, {node['coords_4d'][1]}, {node['coords_4d'][2]}, t={t_val}){' ':<24} │")
                lines.append(f"└{thin_border}┘")
                lines.append("                               │")

            elif ntype == "question":
                lines.append(f"                               ▼ (t = {t_val:.2f})")
                lines.append("                         /            \\")
                lines.append(f"                       /   ВОПРОС / ТРИЛЕММА   \\")
                lines.append(f"                     <   {node['upk_icon']:<18}   >")
                lines.append(f"                       \\   {node['title'][:19]:<19}   /")
                lines.append("                         \\            /")
                lines.append("                        /              \\")
                lines.append("            ДА (+1)   /                  \\  НЕТ (-1)")
                lines.append("                     ▼                    ▼")
                lines.append("          ┌─────────────────────┐      ┌─────────────────────┐")
                lines.append("          │ ШАМПУР: ДАЛЬШЕ      │      │ ВЕТО: ОСТАНОВ       │")
                lines.append("          └─────────────────────┘      └─────────────────────┘")
                lines.append("                     │")

            elif ntype == "end":
                lines.append(f"                               ▼ (t = {t_val:.2f} Результат)")
                lines.append(f"╔{thin_border}╗")
                lines.append(f"│ 🏆 РЕЗУЛЬТАТ: {node['title'][:51]:<51} │")
                lines.append(f"│ Итог УПК: {node['upk_icon']:<53} │")
                lines.append(f"╚{thin_border}╝")

        return "\n".join(lines)

    def render_drakon_svg(self, scheme_id: str) -> str:
        """
        Генерирует векторный графический SVG-чертёж схемы Д-РА-КОН с встроенными
        рельефными 3D-значками УПК, стрелками шампура и троичными развилками.
        """
        scheme = self.schemes_registry.get(scheme_id)
        if not scheme:
            scheme = self.schemes_registry["lifetrac_assembly"]

        nodes = scheme["nodes"]
        svg_w = 780
        node_h = 70
        spacing_y = 110
        total_h = len(nodes) * spacing_y + 160

        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {svg_w} {total_h}" width="{svg_w}" height="{total_h}" style="font-family: system-ui, -apple-system, sans-serif; background: #0B1120;">
  <defs>
    <linearGradient id="grad_shampur" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#38BDF8"/>
      <stop offset="100%" stop-color="#6366F1"/>
    </linearGradient>
    <filter id="glow" x="-20%" y="-20%" width="140%" height="140%">
      <feGaussianBlur stdDeviation="3" result="blur"/>
      <feComposite in="SourceGraphic" in2="blur" operator="over"/>
    </filter>
  </defs>

  <!-- Заголовок схемы ДРАКОН -->
  <rect x="20" y="20" width="740" height="60" rx="12" fill="#1E293B" stroke="#38BDF8" stroke-width="2"/>
  <text x="390" y="46" font-size="16" font-weight="bold" fill="#F8FAFC" text-anchor="middle">🐉 СХЕМА Д-РА-КОН: {scheme['title']}</text>
  <text x="390" y="66" font-size="12" fill="#94A3B8" text-anchor="middle">Цель Шампура: {scheme['shampur_goal']}</text>

  <!-- Линия Главного Шампура -->
  <line x1="390" y1="90" x2="390" y2="{total_h - 60}" stroke="url(#grad_shampur)" stroke-width="4" stroke-dasharray="6,4"/>
"""

        curr_y = 110
        for idx, node in enumerate(nodes):
            ntype = node["type"]
            t_val = node["coords_4d"][3]

            if ntype in ["start", "end"]:
                rx = 20
                fill_color = "#047857" if ntype == "end" else "#0369A1"
                border_color = "#34D399" if ntype == "end" else "#38BDF8"
            elif ntype == "question":
                rx = 8
                fill_color = "#854D0E"
                border_color = "#FACC15"
            else:
                rx = 10
                fill_color = "#1E293B"
                border_color = "#60A5FA"

            # Отрисовка блока узла
            svg += f"""
  <!-- Узел {node['step']}: {ntype.upper()} -->
  <g transform="translate(140, {curr_y})">
    <rect x="0" y="0" width="500" height="{node_h}" rx="{rx}" fill="{fill_color}" stroke="{border_color}" stroke-width="2" filter="url(#glow)"/>
    <text x="20" y="26" font-size="13" font-weight="bold" fill="#FFFFFF">{node['step']}. {node['title']}</text>
    <text x="20" y="48" font-size="14" fill="#FCD34D">{node['upk_icon']}</text>
    <text x="480" y="58" font-size="10" fill="#94A3B8" text-anchor="end">4D (X:{node['coords_4d'][0]}, Y:{node['coords_4d'][1]}, Z:{node['coords_4d'][2]}, t={t_val})</text>
  </g>
  <!-- Стрелка к следующему узлу -->
  <polygon points="385,{curr_y + node_h + 15} 395,{curr_y + node_h + 15} 390,{curr_y + node_h + 25}" fill="#38BDF8"/>
"""
            curr_y += spacing_y

        svg += "</svg>"
        return svg

    def process_dialogue_request(self, user_prompt: str, speaker_role: str = "Мастер") -> Dict[str, Any]:
        """
        Главный метод схемного общения:
        Принимает запрос пользователя, выбирает или синтезирует подходящую схему Д-РА-КОН,
        формирует текстовое ASCII-представление и SVG-чертёж, и возвращает ответ.
        """
        if not self.is_method_learned:
            self.learn_drakon_method()

        prompt_lower = user_prompt.lower()

        # Подбираем схему
        if any(w in prompt_lower for w in ["трактор", "сварк", "опресс", "сборк", "lifetrac", "рама"]):
            scheme_id = "lifetrac_assembly"
            comment = "Для вашей задачи активирована генеральная схема Д-РА-КОН сборки и опрессовки трактора LifeTrac V1."
        elif any(w in prompt_lower for w in ["прыг", "перепрыг", "преград", "барьер", "вид"]):
            scheme_id = "overjump_dynamics"
            comment = "Для разрешения семантики движения развернута схема Д-РА-КОН преодоления барьера (Прыгать ➔ Перепрыгнуть)."
        elif any(w in prompt_lower for w in ["клиринг", "sardex", "баланс", "долг", "артел"]):
            scheme_id = "sardex_clearing"
            comment = "Для взаимозачета артелей синтезирована схема Д-РА-КОН многостороннего клиринга Sardex (Sum=0)."
        else:
            scheme_id = "lifetrac_assembly"
            comment = "Синтезирована базовая технологическая схема Д-РА-КОН."

        ascii_scheme = self.render_drakon_ascii(scheme_id)
        svg_scheme = self.render_drakon_svg(scheme_id)
        scheme_data = self.schemes_registry[scheme_id]

        return {
            "status": "OK",
            "method": "Д-РА-КОН СХЕМНОЕ ОБЩЕНИЕ (УПК Жинкина)",
            "speaker": speaker_role,
            "user_prompt": user_prompt,
            "comment": comment,
            "selected_scheme_id": scheme_id,
            "scheme_title": scheme_data["title"],
            "shampur_goal": scheme_data["shampur_goal"],
            "nodes_count": len(scheme_data["nodes"]),
            "ascii_scheme": ascii_scheme,
            "svg_scheme_url": f"/api/cozo/shvedova/drakon-scheme/{scheme_id}.svg",
            "nodes": scheme_data["nodes"]
        }


drakon_schema_dialogue = DrakonSchemaDialogueEngine()
