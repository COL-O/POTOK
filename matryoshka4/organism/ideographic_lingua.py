#!/usr/bin/env python3
"""
ideographic_lingua.py — Универсальный Идеографический Язык Семантических Значков 4D Д-РА-КОН

Реализует концепцию универсального визуально-семантического языка с энциклопедической базой значков:
- Опора на мировые и отечественные системы:
  * Лейбниц (Characteristica Universalis, 1679);
  * Отто Нейрат и Герд Арнц (ISOTYPE, 1925-1936, Венский метод);
  * Чарльз Блисс (Blissymbolics / Семантография, 1949);
  * Советская семиотика и кибернетика: В.В. Налимов («Вероятностная модель языка»), Ю.В. Кнорозов
    (дешифровка майя, детерминативы), А.А. Ляпунов и И.А. Мельчук («Смысл <=> Текст»),
    космический ЛИНКОС и межзвездные пиктограммы METI РТ-70 (А.Л. Зайцев),
    эргономический язык ДРАКОН (В.Д. Паронджанов, орбитальный корабль «Буран»);
  * Современные системы: ARASAAC, Mulberry Symbols, Fluent 3D Emoji, Visual Language Theory Нила Кона.

Архитектура:
1. Атомы смысла (Semantic Atoms): неделимые понятия с цветовым и рельефным кодированием:
   - СУБЪЕКТ / ЧЕЛОВЕК / РОЛЬ (Оранжевый / Золотой)
   - ДЕЙСТВИЕ / ГЛАГОЛ / ПРОЦЕСС (Зеленый / Изумрудный)
   - ОБЪЕКТ / ИНСТРУМЕНТ / ДЕТАЛЬ (Синий / Сапфировый)
   - СРЕДА / КОНТЕКСТ / СОСТОЯНИЕ (Фиолетовый / Аметистовый)
2. Молекулы смысла (Semantic Molecules): композиция [Субъект] + [Действие/Инструмент] + [Среда/Объект].
3. Рельефный 3D SVG/HTML-генератор плашек с разделением планов и интерактивной связью с энциклопедией.
"""

import time
import json
import hashlib
from typing import Dict, List, Any, Optional

# -----------------------------------------------------------------------------
# ЦВЕТОВАЯ ПАЛИТРА И СТИЛИ РЕЛЬЕФА (3D TACTILITY FOR EYE)
# -----------------------------------------------------------------------------

COLOR_SCHEMES = {
    "SUBJECT": {
        "name": "Субъект / Человек / Роль",
        "bg_gradient": ("#FFA726", "#F57C00"),
        "border": "#E65100",
        "shadow": "rgba(230, 81, 0, 0.4)",
        "badge_color": "#FFF3E0",
        "text_color": "#3E2723"
    },
    "ACTION": {
        "name": "Действие / Глагол / Процесс",
        "bg_gradient": ("#66BB6A", "#388E3C"),
        "border": "#1B5E20",
        "shadow": "rgba(27, 94, 32, 0.4)",
        "badge_color": "#E8F5E9",
        "text_color": "#1B5E20"
    },
    "OBJECT": {
        "name": "Объект / Инструмент / Материал",
        "bg_gradient": ("#42A5F5", "#1976D2"),
        "border": "#0D47A1",
        "shadow": "rgba(13, 71, 161, 0.4)",
        "badge_color": "#E3F2FD",
        "text_color": "#0D47A1"
    },
    "CONTEXT": {
        "name": "Среда / Контекст / Состояние",
        "bg_gradient": ("#AB47BC", "#7B1FA2"),
        "border": "#4A148C",
        "shadow": "rgba(74, 20, 140, 0.4)",
        "badge_color": "#F3E5F5",
        "text_color": "#4A148C"
    }
}

# -----------------------------------------------------------------------------
# БАЗОВЫЕ АТОМЫ СМЫСЛА (SEMANTIC ATOMS)
# -----------------------------------------------------------------------------

SEMANTIC_ATOMS: List[Dict[str, Any]] = [
    # 1. СУБЪЕКТЫ (Желтый / Оранжевый)
    {
        "id": "ATOM-SUB-01",
        "category": "SUBJECT",
        "symbol": "👤",
        "name_ru": "Мастер / Человек",
        "name_en": "Human / Master",
        "description": "Человек разумный, соратник артели, субъект воли и созидательного труда (КОН-00).",
        "glyph_svg": '<circle cx="24" cy="16" r="8" fill="#FFF3E0"/><path d="M12 36 C12 26 36 26 36 36 Z" fill="#FFF3E0"/>'
    },
    {
        "id": "ATOM-SUB-02",
        "category": "SUBJECT",
        "symbol": "🤖",
        "name_ru": "Робот / ЧПУ Ячейка",
        "name_en": "Robot / Autonomous Cell",
        "description": "Автономный промышленный манипулятор (KUKA, Fanuc) или ЧПУ станок.",
        "glyph_svg": '<rect x="14" y="14" width="20" height="18" rx="3" fill="#FFF3E0"/><circle cx="19" cy="21" r="2" fill="#F57C00"/><circle cx="29" cy="21" r="2" fill="#F57C00"/><line x1="24" y1="8" x2="24" y2="14" stroke="#FFF3E0" stroke-width="2"/>'
    },
    {
        "id": "ATOM-SUB-03",
        "category": "SUBJECT",
        "symbol": "🧠",
        "name_ru": "Нано-Сеть / Модель",
        "name_en": "Nano-Model / Neural Hive",
        "description": "Микро-нейросеть биоценоза (GoKAN, Tsetlin, HDC, SNN, CfC).",
        "glyph_svg": '<path d="M16 18 C14 12 24 10 24 16 C24 10 34 12 32 18 C36 22 34 30 28 32 C26 34 22 34 20 32 C14 30 12 22 16 18 Z" fill="#FFF3E0"/>'
    },
    {
        "id": "ATOM-SUB-04",
        "category": "SUBJECT",
        "symbol": "🤝",
        "name_ru": "Артель / Совет",
        "name_en": "Guild / Round Table",
        "description": "Товарищеский коллектив соратников, самоуправление по Остром и Социократии 3.0.",
        "glyph_svg": '<circle cx="16" cy="18" r="5" fill="#FFF3E0"/><circle cx="32" cy="18" r="5" fill="#FFF3E0"/><path d="M10 34 C10 26 22 26 22 34 Z" fill="#FFF3E0"/><path d="M26 34 C26 26 38 26 38 34 Z" fill="#FFF3E0"/>'
    },

    # 2. ДЕЙСТВИЯ (Зеленый / Изумрудный)
    {
        "id": "ATOM-ACT-01",
        "category": "ACTION",
        "symbol": "⚡",
        "name_ru": "Плазменный Раскрой",
        "name_en": "Plasma Cutting",
        "description": "Термический раскрой листовой стали на ЧПУ плазморезе по DXF траектории.",
        "glyph_svg": '<polygon points="26,6 12,24 22,24 20,42 34,20 24,20" fill="#E8F5E9"/>'
    },
    {
        "id": "ATOM-ACT-02",
        "category": "ACTION",
        "symbol": "🔥",
        "name_ru": "Сварка Шва",
        "name_en": "Arc Welding",
        "description": "Дуговая роботизированная сварка KUKA с формированием катета >= 8 мм.",
        "glyph_svg": '<path d="M24 10 C20 18 14 24 14 30 A10 10 0 0 0 34 30 C34 24 28 18 24 10 Z" fill="#E8F5E9"/>'
    },
    {
        "id": "ATOM-ACT-03",
        "category": "ACTION",
        "symbol": "🌊",
        "name_ru": "Опрессовка 180 бар",
        "name_en": "Hydro Pressure Test",
        "description": "Стендовые гидроиспытания с подачей рабочего давления 180.4 бар без кавитации.",
        "glyph_svg": '<circle cx="24" cy="24" r="14" fill="none" stroke="#E8F5E9" stroke-width="3"/><line x1="24" y1="24" x2="32" y2="16" stroke="#E8F5E9" stroke-width="3"/>'
    },
    {
        "id": "ATOM-ACT-04",
        "category": "ACTION",
        "symbol": "📐",
        "name_ru": "САПР Моделирование",
        "name_en": "CAD Synthesis",
        "description": "Параметрическая генерация геометрии ezdxf и B-сплайнов GoKAN.",
        "glyph_svg": '<polygon points="12,12 36,36 12,36" fill="none" stroke="#E8F5E9" stroke-width="3"/><path d="M16 28 L20 28 L20 32" stroke="#E8F5E9" stroke-width="2"/>'
    },
    {
        "id": "ATOM-ACT-05",
        "category": "ACTION",
        "symbol": "🔒",
        "name_ru": "Крипто-Нотариат",
        "name_en": "Crypto Notarization",
        "description": "Заверка цифрового паспорта машины Ed25519 в Go-блокчейне COL-A.",
        "glyph_svg": '<rect x="14" y="20" width="20" height="16" rx="2" fill="#E8F5E9"/><path d="M18 20 V14 A6 6 0 0 1 30 14 V20" fill="none" stroke="#E8F5E9" stroke-width="3"/>'
    },
    {
        "id": "ATOM-ACT-06",
        "category": "ACTION",
        "symbol": "🌱",
        "name_ru": "Выпуск в Борозду",
        "name_en": "Field Commissioning",
        "description": "Торжественный запуск трактора LifeTrac V1 в реальный полевой труд.",
        "glyph_svg": '<path d="M12 36 Q24 20 24 10 Q24 20 36 36 Z" fill="#E8F5E9"/><line x1="10" y1="38" x2="38" y2="38" stroke="#E8F5E9" stroke-width="3"/>'
    },

    # 3. ОБЪЕКТЫ И ИНСТРУМЕНТЫ (Синий / Сапфировый)
    {
        "id": "ATOM-OBJ-01",
        "category": "OBJECT",
        "symbol": "🚜",
        "name_ru": "Трактор LifeTrac V1",
        "name_en": "Tractor LifeTrac V1",
        "description": "Модульный открытый сельскохозяйственный трактор Open Source Ecology.",
        "glyph_svg": '<circle cx="16" cy="32" r="6" fill="#E3F2FD"/><circle cx="34" cy="30" r="8" fill="#E3F2FD"/><path d="M16 26 L26 26 L30 18 L36 18 L36 24" stroke="#E3F2FD" stroke-width="2" fill="none"/>'
    },
    {
        "id": "ATOM-OBJ-02",
        "category": "OBJECT",
        "symbol": "📦",
        "name_ru": "Силовой Блок PowerCube",
        "name_en": "PowerCube V1",
        "description": "Универсальный быстросъёмный силовой куб (ДВС Lifan + насос НШ-32).",
        "glyph_svg": '<rect x="12" y="12" width="24" height="24" rx="2" fill="none" stroke="#E3F2FD" stroke-width="3"/><circle cx="24" cy="24" r="5" fill="#E3F2FD"/>'
    },
    {
        "id": "ATOM-OBJ-03",
        "category": "OBJECT",
        "symbol": "📜",
        "name_ru": "Паспорт Catena-X AAS",
        "name_en": "Catena-X AAS Passport",
        "description": "Цифровой паспорт актива Asset Administration Shell v3.0 с QR-хэшем.",
        "glyph_svg": '<rect x="14" y="10" width="20" height="28" rx="2" fill="#E3F2FD"/><line x1="18" y1="16" x2="30" y2="16" stroke="#1976D2" stroke-width="2"/><line x1="18" y1="22" x2="30" y2="22" stroke="#1976D2" stroke-width="2"/><line x1="18" y1="28" x2="26" y2="28" stroke="#1976D2" stroke-width="2"/>'
    },
    {
        "id": "ATOM-OBJ-04",
        "category": "OBJECT",
        "symbol": "🔩",
        "name_ru": "Фланец / Переходная Плита",
        "name_en": "Adapter Flange Plate",
        "description": "Параметрическая стальная плита 12 мм раскроя ezdxf под ДВС и НШ-32.",
        "glyph_svg": '<circle cx="24" cy="24" r="14" fill="none" stroke="#E3F2FD" stroke-width="3"/><circle cx="24" cy="24" r="5" fill="#E3F2FD"/><circle cx="16" cy="16" r="2" fill="#E3F2FD"/><circle cx="32" cy="16" r="2" fill="#E3F2FD"/><circle cx="16" cy="32" r="2" fill="#E3F2FD"/><circle cx="32" cy="32" r="2" fill="#E3F2FD"/>'
    },
    {
        "id": "ATOM-OBJ-05",
        "category": "OBJECT",
        "symbol": "⏱️",
        "name_ru": "Трудочас LABOR_HOUR",
        "name_en": "LETS Labor Hour",
        "description": "Безденежная мера трудового вклада соратника в экономике взаимного кредита.",
        "glyph_svg": '<circle cx="24" cy="24" r="13" fill="none" stroke="#E3F2FD" stroke-width="2.5"/><polyline points="24,15 24,24 30,24" stroke="#E3F2FD" stroke-width="2.5" fill="none"/>'
    },

    # 4. СРЕДА И КОНТЕКСТ (Фиолетовый / Аметистовый)
    {
        "id": "ATOM-CTX-01",
        "category": "CONTEXT",
        "symbol": "🏭",
        "name_ru": "Цех / Робо-Завод",
        "name_en": "Shop Floor / Robo-Factory",
        "description": "Производственное пространство артели с ЧПУ станками и CozoDB ячейками.",
        "glyph_svg": '<path d="M10 36 V24 L18 28 V24 L26 28 V16 L38 24 V36 Z" fill="#F3E5F5"/>'
    },
    {
        "id": "ATOM-CTX-02",
        "category": "CONTEXT",
        "symbol": "🌾",
        "name_ru": "Поле / Борозда",
        "name_en": "Field / Soil",
        "description": "Земля-кормилица, открытый грунт для полевых испытаний и агропроизводства.",
        "glyph_svg": '<path d="M8 34 Q24 24 40 34 M10 26 Q24 16 38 26 M14 18 Q24 10 34 18" stroke="#F3E5F5" stroke-width="2.5" fill="none"/>'
    },
    {
        "id": "ATOM-CTX-03",
        "category": "CONTEXT",
        "symbol": "🌐",
        "name_ru": "Поле Вернадского (-55 мВ)",
        "name_en": "Vernadsky Bio-Field",
        "description": "Когнитивное биоэлектрическое пространство 620 000 нано-моделей артели.",
        "glyph_svg": '<circle cx="24" cy="24" r="14" fill="none" stroke="#F3E5F5" stroke-width="2"/><ellipse cx="24" cy="24" rx="7" ry="14" fill="none" stroke="#F3E5F5" stroke-width="1.5"/><line x1="10" y1="24" x2="38" y2="24" stroke="#F3E5F5" stroke-width="1.5"/>'
    },
    {
        "id": "ATOM-CTX-04",
        "category": "CONTEXT",
        "symbol": "⚖️",
        "name_ru": "КОН-00 Инвариант",
        "name_en": "KON Invariant Balance",
        "description": "Закон сохранения жизни, воли, нулевой суммы LETS и нерушимости шампура.",
        "glyph_svg": '<line x1="12" y1="16" x2="36" y2="16" stroke="#F3E5F5" stroke-width="2.5"/><line x1="24" y1="12" x2="24" y2="36" stroke="#F3E5F5" stroke-width="2.5"/><line x1="16" y1="36" x2="32" y2="36" stroke="#F3E5F5" stroke-width="2.5"/>'
    }
]

# -----------------------------------------------------------------------------
# СОСТАВНЫЕ МОЛЕКУЛЫ СМЫСЛА (SEMANTIC MOLECULES ДЛЯ 4D ДРАКОН)
# -----------------------------------------------------------------------------

SEMANTIC_MOLECULES: List[Dict[str, Any]] = [
    {
        "id": "MOL-01",
        "tree_node_id": 1,
        "name_ru": "Полевой сбор и оцифровка доноров в ODK",
        "name_en": "Field Sourcing & ODK Digitization",
        "subject_atom": "ATOM-SUB-01",   # Человек / Экспедитор
        "action_atom": "ATOM-ACT-04",    # САПР / Фото
        "context_atom": "ATOM-CTX-02",   # Поле / Двор
        "formula": "[Экспедитор двора] + [ODK Фотофиксация] + [Двор доноров]",
        "meaning": "Экспедитор находит донорский агрегат в гараже, фиксирует износ в анкете ODK Collect и ставит геометку GPS.",
        "shampur_step": "t=0.08 (Ветвь 1: Полевой сбор ODK)"
    },
    {
        "id": "MOL-02",
        "tree_node_id": 3,
        "name_ru": "Выпуск цифрового паспорта Catena-X AAS",
        "name_en": "Catena-X AAS Passport Emission",
        "subject_atom": "ATOM-SUB-03",   # Нано-модель / Извлекатель
        "action_atom": "ATOM-ACT-05",    # Крипто-нотариат
        "context_atom": "ATOM-OBJ-03",   # Паспорт AAS
        "formula": "[Извлекатель знаний] + [Паспортизация AAS v3.0] + [Реестр tb-core]",
        "meaning": "Семантическая нейросеть очищает полевые данные и формирует стандартный паспорт детали по спецификации Catena-X.",
        "shampur_step": "t=0.22 (Ветвь 2: Паспорта Catena-X)"
    },
    {
        "id": "MOL-03",
        "tree_node_id": 6,
        "name_ru": "Параметрический раскрой переходной плиты ezdxf",
        "name_en": "Parametric Flange Plate Cutting",
        "subject_atom": "ATOM-SUB-01",   # Архитектор
        "action_atom": "ATOM-ACT-01",    # Плазменный раскрой
        "context_atom": "ATOM-OBJ-04",   # Фланец / Плита 12 мм
        "formula": "[Архитектор САПР] + [Плазморез Hypertherm] + [Плита Lifan/НШ-32]",
        "meaning": "Скрипт ezdxf за 0.05 с строит чертёж переходной пластины под реальные валы, а плазморез вырезает её из стали 12 мм.",
        "shampur_step": "t=0.44 (Контур адаптации САПР ezdxf)"
    },
    {
        "id": "MOL-04",
        "tree_node_id": 7,
        "name_ru": "Роботизированная сборка шасси роботом KUKA",
        "name_en": "Robotic Chassis Welding KUKA",
        "subject_atom": "ATOM-SUB-02",   # Робот KUKA
        "action_atom": "ATOM-ACT-02",    # Сварка шва
        "context_atom": "ATOM-CTX-01",   # Цех / Сборка Unboxed
        "formula": "[Робот KUKA KR-16] + [Сварка несущего шва] + [Цех Unboxed CozoDB]",
        "meaning": "Сварочный робот проваривает раму шасси с непрерывным контролем геометрии и катета шва >= 8 мм.",
        "shampur_step": "t=0.52 (Ветвь 4: Робо-сборка Unboxed)"
    },
    {
        "id": "MOL-05",
        "tree_node_id": 8,
        "name_ru": "Стендовые гидроиспытания 180 бар",
        "name_en": "Hydraulic Pressure Bench Test 180 bar",
        "subject_atom": "ATOM-SUB-01",   # Мастер цеха
        "action_atom": "ATOM-ACT-03",    # Опрессовка 180 бар
        "context_atom": "ATOM-OBJ-02",   # Силовой блок PowerCube
        "formula": "[Мастер цеха] + [Опрессовка 180.4 бар] + [Гидроконтур PowerCube]",
        "meaning": "Гидроконтур опрессовывается под рабочим давлением 180 бар, датчики OTLP передают логи в VictoriaMetrics и OpenObserve.",
        "shampur_step": "t=0.62 (Ветвь 5: Испытательный гидростенд)"
    },
    {
        "id": "MOL-06",
        "tree_node_id": 10,
        "name_ru": "Резонанс Нейро-Поля Вернадского (-55 мВ)",
        "name_en": "Vernadsky Bio-Field Neural Resonance",
        "subject_atom": "ATOM-SUB-03",   # 620k моделей
        "action_atom": "ATOM-ACT-04",    # B-сплайн гармония
        "context_atom": "ATOM-CTX-03",   # Поле Вернадского
        "formula": "[620 000 нано-моделей] + [PINN запас n=2.17] + [Мембрана Левина -55 мВ]",
        "meaning": "Ковёр нейросетей GoKAN и автоматов Цетлина подтверждает физический запас прочности конструкции $n \ge 2.0$.",
        "shampur_step": "t=0.76 (Ветвь 6: Поле Вернадского)"
    },
    {
        "id": "MOL-07",
        "tree_node_id": 11,
        "name_ru": "Голосовой доклад у Очага Сферы (432 Гц)",
        "name_en": "Sfera Voice Hearth Report (432 Hz)",
        "subject_atom": "ATOM-SUB-04",   # Круг соратников
        "action_atom": "ATOM-ACT-04",    # Толмач речь
        "context_atom": "ATOM-CTX-04",   # Уклад Дома
        "formula": "[Сфера / Толмач] + [Синтез речи Silero TTS] + [Очаг артели 432 Гц]",
        "meaning": "Голос соратницы Баи у семейного очага озвучивает статус готовности трактора соратникам Дома.",
        "shampur_step": "t=0.84 (Ветвь 7: Голосовой Очаг)"
    },
    {
        "id": "MOL-08",
        "tree_node_id": 12,
        "name_ru": "Блокчейн-нотариат COL-A и паи LETS",
        "name_en": "COL-A Blockchain Seal & LETS Clearing",
        "subject_atom": "ATOM-SUB-01",   # Летописец
        "action_atom": "ATOM-ACT-05",    # Ed25519 пломба
        "context_atom": "ATOM-OBJ-05",   # Трудочасы LABOR_HOUR
        "formula": "[Летописец артели] + [Заверка блока COL-A] + [Трудочасы LETS sum=0]",
        "meaning": "В блокчейне COL-A фиксируется криптографическая пломба паспорта и начисляются 40 трудочасов участникам смены.",
        "shampur_step": "t=0.92 (Ветвь 8: Блокчейн COL-A)"
    },
    {
        "id": "MOL-09",
        "tree_node_id": 13,
        "name_ru": "Межобщинный клиринг Sardex / WIR",
        "name_en": "Inter-Community Ring Clearing Sardex",
        "subject_atom": "ATOM-SUB-04",   # Федерация артелей
        "action_atom": "ATOM-ACT-05",    # Кольцевой взаимозачет
        "context_atom": "ATOM-CTX-04",   # Нулевой баланс sum=0
        "formula": "[Казначеи общин] + [Кольцевой клиринг Sardex] + [IBC-Lite Мост]",
        "meaning": "Взаимозачет обязательств между смежными артелями без привлечения банковских кредитов и ссудного процента.",
        "shampur_step": "t=0.96 (Ветвь 9: Федерация IBC-Lite)"
    },
    {
        "id": "MOL-10",
        "tree_node_id": 14,
        "name_ru": "Выпуск трактора LifeTrac V1 в борозду!",
        "name_en": "LifeTrac V1 Tractor Field Launch",
        "subject_atom": "ATOM-SUB-01",   # Мастер-тракторист
        "action_atom": "ATOM-ACT-06",    # Выпуск в борозду
        "context_atom": "ATOM-CTX-02",   # Родная земля / поле
        "formula": "[Соратник-хлебороб] + [Выпуск машины в поле] + [Борозда жизни]",
        "meaning": "Полностью собранный, опрессованный и паспортизованный трактор выходит на весеннюю пахоту во благо народа.",
        "shampur_step": "t=1.00 (Вершина Шампура 4D Д-РА-КОН)"
    }
]

# -----------------------------------------------------------------------------
# ДВИЖОК СЕМАНТИЧЕСКОГО ИДЕОГРАФИЧЕСКОГО ЯЗЫКА
# -----------------------------------------------------------------------------

class IdeographicLinguaEngine:
    """
    Генератор и валидатор универсальных рельефных значков-смыслов (Д-РА-КОН Идеограммы).
    Обеспечивает визуальный словарь, сборку молекул и генерацию тактильных SVG-плашек.
    """
    def __init__(self):
        self.atoms_by_id = {a["id"]: a for a in SEMANTIC_ATOMS}
        self.molecules_by_id = {m["id"]: m for m in SEMANTIC_MOLECULES}
        self.molecules_by_node = {m["tree_node_id"]: m for m in SEMANTIC_MOLECULES}

    def get_all_atoms(self) -> List[Dict[str, Any]]:
        return SEMANTIC_ATOMS

    def get_all_molecules(self) -> List[Dict[str, Any]]:
        return SEMANTIC_MOLECULES

    def get_molecule_by_node(self, node_id: int) -> Optional[Dict[str, Any]]:
        return self.molecules_by_node.get(node_id)

    def compose_molecule(
        self,
        subject_id: str,
        action_id: str,
        context_id: str,
        name_ru: str,
        name_en: str
    ) -> Dict[str, Any]:
        """
        Сборка новой молекулы смысла по строгой грамматике Блисса и Мельчука:
        [Субъект] + [Действие] + [Среда/Контекст]
        """
        sub = self.atoms_by_id.get(subject_id)
        act = self.atoms_by_id.get(action_id)
        ctx = self.atoms_by_id.get(context_id)

        if not sub or not act or not ctx:
            return {"status": "ERROR", "message": "Один или несколько атомов не найдены"}

        mol_id = f"MOL-CUSTOM-{int(time.time()*1000)}"
        formula = f"[{sub['name_ru']}] + [{act['name_ru']}] + [{ctx['name_ru']}]"

        mol = {
            "id": mol_id,
            "tree_node_id": None,
            "name_ru": name_ru,
            "name_en": name_en,
            "subject_atom": subject_id,
            "action_atom": action_id,
            "context_atom": context_id,
            "formula": formula,
            "meaning": f"{sub['name_ru']} производит действие '{act['name_ru']}' в контексте '{ctx['name_ru']}'."
        }
        self.molecules_by_id[mol_id] = mol
        return {"status": "COMPOSED", "molecule": mol}

    def generate_relief_badge_svg(self, molecule_id: str) -> str:
        """
        Генерирует объёмный цветной рельефный SVG-значок (3D Тактильность для глаза)
        с тремя визуальными плашками: Субъект (желтый), Действие (зеленый), Контекст (синий/фиолетовый).
        """
        mol = self.molecules_by_id.get(molecule_id)
        if not mol:
            return '<svg width="200" height="60"><text y="30">Badge not found</text></svg>'

        sub = self.atoms_by_id.get(mol["subject_atom"], SEMANTIC_ATOMS[0])
        act = self.atoms_by_id.get(mol["action_atom"], SEMANTIC_ATOMS[4])
        ctx = self.atoms_by_id.get(mol["context_atom"], SEMANTIC_ATOMS[10])

        sub_col = COLOR_SCHEMES[sub["category"]]
        act_col = COLOR_SCHEMES[act["category"]]
        ctx_col = COLOR_SCHEMES[ctx["category"]]

        svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 460 110" width="460" height="110" style="font-family: system-ui, -apple-system, sans-serif;">
  <defs>
    <!-- Градиенты для 3D рельефа -->
    <linearGradient id="gradSub" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{sub_col['bg_gradient'][0]}"/>
      <stop offset="100%" stop-color="{sub_col['bg_gradient'][1]}"/>
    </linearGradient>
    <linearGradient id="gradAct" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{act_col['bg_gradient'][0]}"/>
      <stop offset="100%" stop-color="{act_col['bg_gradient'][1]}"/>
    </linearGradient>
    <linearGradient id="gradCtx" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{ctx_col['bg_gradient'][0]}"/>
      <stop offset="100%" stop-color="{ctx_col['bg_gradient'][1]}"/>
    </linearGradient>
    <!-- Мягкие объемные тени -->
    <filter id="dropShadow" x="-10%" y="-10%" width="130%" height="130%">
      <feDropShadow dx="0" dy="4" stdDeviation="4" flood-opacity="0.3"/>
    </filter>
    <filter id="emboss" x="-10%" y="-10%" width="120%" height="120%">
      <feGaussianBlur in="SourceAlpha" stdDeviation="1.5" result="blur"/>
      <feSpecularLighting in="blur" surfaceScale="2" specularConstant="1" specularExponent="20" lighting-color="#ffffff" result="spec">
        <fePointLight x="20" y="10" z="50"/>
      </feSpecularLighting>
      <feComposite in="spec" in2="SourceAlpha" operator="in" result="specOut"/>
      <feComposite in="SourceGraphic" in2="specOut" operator="arithmetic" k1="0" k2="1" k3="1" k4="0"/>
    </filter>
  </defs>

  <!-- Базовая подложка карточки смысла -->
  <rect x="4" y="4" width="452" height="102" rx="16" fill="#FFFFFF" stroke="#E0E0E0" stroke-width="2" filter="url(#dropShadow)"/>

  <!-- Заголовок молекулы смысла -->
  <text x="16" y="24" font-size="13" font-weight="bold" fill="#212121">{mol['name_ru']}</text>
  <text x="360" y="24" font-size="11" font-weight="600" fill="#757575">{mol.get('shampur_step', '')[:10]}</text>

  <!-- 1. ПЛАШКА СУБЪЕКТА (Желтый/Оранжевый) -->
  <g transform="translate(16, 34)" filter="url(#emboss)">
    <rect x="0" y="0" width="130" height="58" rx="10" fill="url(#gradSub)" stroke="{sub_col['border']}" stroke-width="1.5"/>
    <text x="10" y="36" font-size="24">{sub['symbol']}</text>
    <text x="42" y="26" font-size="11" font-weight="bold" fill="#FFFFFF">{sub['name_ru'][:12]}</text>
    <text x="42" y="42" font-size="9" fill="#FFF3E0">СУБЪЕКТ</text>
  </g>

  <!-- Символ связи '+' -->
  <text x="156" y="70" font-size="18" font-weight="bold" fill="#9E9E9E">+</text>

  <!-- 2. ПЛАШКА ДЕЙСТВИЯ (Зеленый/Изумрудный) -->
  <g transform="translate(172, 34)" filter="url(#emboss)">
    <rect x="0" y="0" width="130" height="58" rx="10" fill="url(#gradAct)" stroke="{act_col['border']}" stroke-width="1.5"/>
    <text x="10" y="36" font-size="24">{act['symbol']}</text>
    <text x="42" y="26" font-size="11" font-weight="bold" fill="#FFFFFF">{act['name_ru'][:12]}</text>
    <text x="42" y="42" font-size="9" fill="#E8F5E9">ДЕЙСТВИЕ</text>
  </g>

  <!-- Символ связи '+' -->
  <text x="312" y="70" font-size="18" font-weight="bold" fill="#9E9E9E">+</text>

  <!-- 3. ПЛАШКА СРЕДЫ / ОБЪЕКТА (Фиолетовый/Синий) -->
  <g transform="translate(326, 34)" filter="url(#emboss)">
    <rect x="0" y="0" width="120" height="58" rx="10" fill="url(#gradCtx)" stroke="{ctx_col['border']}" stroke-width="1.5"/>
    <text x="10" y="36" font-size="24">{ctx['symbol']}</text>
    <text x="42" y="26" font-size="11" font-weight="bold" fill="#FFFFFF">{ctx['name_ru'][:11]}</text>
    <text x="42" y="42" font-size="9" fill="#F3E5F5">КОНТЕКСТ</text>
  </g>
</svg>'''
        return svg

    def get_full_visual_dictionary(self) -> Dict[str, Any]:
        """
        Возвращает полную энциклопедическую базу значков и грамматику визуального языка.
        """
        return {
            "title": "Универсальный Идеографический Семантический Язык 4D Д-РА-КОН",
            "principles": [
                "1 смысл = 1 рельефный цветной знак с однозначным толкованием",
                "Грамматика композиции: [Субъект] + [Действие / Инструмент] + [Среда / Контекст]",
                "Цветовой кодекс: Оранжевый = Роль, Зеленый = Действие, Синий = Объект, Фиолетовый = Среда",
                "Опора на наследие: Нейрат (ISOTYPE), Блисс (Blissymbolics), Налимов, Кнорозов, Паронджанов (ДРАКОН)"
            ],
            "categories": COLOR_SCHEMES,
            "atoms_count": len(SEMANTIC_ATOMS),
            "molecules_count": len(SEMANTIC_MOLECULES),
            "atoms": SEMANTIC_ATOMS,
            "molecules": SEMANTIC_MOLECULES
        }


# Синглтон движка идеографического языка
ideographic_lingua_engine = IdeographicLinguaEngine()

if __name__ == "__main__":
    print("=== ТЕСТ ИДЕОГРАФИЧЕСКОГО СЕМАНТИЧЕСКОГО ЯЗЫКА Д-РА-КОН ===")
    
    # 1. Проверка словаря
    dic = ideographic_lingua_engine.get_full_visual_dictionary()
    print(f"Словарь инициализирован: {dic['title']}")
    print(f"Атомов смысла: {dic['atoms_count']}, Молекул смысла: {dic['molecules_count']}")

    # 2. Проверка генерации SVG-плашки для узла сборки рамы
    badge_svg = ideographic_lingua_engine.generate_relief_badge_svg("MOL-04")
    print(f"\nГенерация 3D рельефного бейджа для MOL-04 (Робо-сборка KUKA):")
    print(f"Длина SVG: {len(badge_svg)} байт, содержит градиенты: {'gradSub' in badge_svg}")

    # 3. Тест сборки произвольной молекулы
    res = ideographic_lingua_engine.compose_molecule(
        subject_id="ATOM-SUB-01",
        action_id="ATOM-ACT-06",
        context_id="ATOM-CTX-02",
        name_ru="Трудовой подвиг в борозде",
        name_en="Labor Feat in Field"
    )
    print(f"\nТест композиции молекулы: {res['status']}")
    print(f"Формула: {res['molecule']['formula']}")
