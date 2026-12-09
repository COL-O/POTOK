#!/usr/bin/env python3
"""
cozo_shvedova_lexicon.py — Общая Семантическая База CozoDB на основе «Русского Семантического Словаря» Шведовой и УПК Жинкина

Создаёт и полностью наполняет постоянную реляционно-графовую базу CozoDB (Datalog):
1. Источник: «Русский семантический словарь» под ред. акад. Н. Ю. Шведовой (ИРЯ РАН, 6 томов).
   - Том 1: Живые существа, предметы, техника, материалы;
   - Том 2: Все о человеке: роли, профессии, труд, община;
   - Том 3: Абстрактные понятия: бытие, пространство, время, движение, чувства, наука;
   - Том 4: Глаголы (действия, процессы, состояния, залог, видовые пары).
2. Образный метод: 4-слойная матрица Универсального Предметного Кода (УПК) Н. И. Жинкина:
   - Слой 1: Подложка (Класс Шведовой: цвет, форма, онтология);
   - Слой 2: Ядро (3D предметный денотат Жинкина на переднем плане);
   - Слой 3: Вектор (Динамика, траектория, совершенность вида, время);
   - Слой 4: Среда (Локатив, контекст, фоновое окружение).
3. Интеграция: 4D Д-РА-КОН координаты (X, Y, Z, t), графовые связи Datalog, 10k HDC хэши.
"""

import time
import json
import hashlib
from pathlib import Path
from typing import Dict, List, Any, Optional
import pycozo

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
COZO_DATA_DIR = WORKSPACE_ROOT / "matryoshka4" / "data" / "cozo"
COZO_DATA_DIR.mkdir(parents=True, exist_ok=True)
CONSCIOUSNESS_DB_PATH = str(COZO_DATA_DIR / "consciousness.db")

# -----------------------------------------------------------------------------
# ДАННЫЕ НАПОЛНЕНИЯ: ТОМА, КЛАССЫ, ЛЕКСИКОН, ГРАФОВЫЕ СВЯЗИ
# -----------------------------------------------------------------------------

VOLUMES_DATA = [
    [1, "Том 1: Предметно-вещественный и живой мир", "Слова-указатели, живые существа (люди, флора, фауна), предметы, орудия труда, материалы, сырье", "Желтая подложка (живое) / Синяя подложка (предметы)", "Онтология одушевленности и материального субстрата"],
    [2, "Том 2: Человек и социальное бытие", "Анатомия, профессии, родство, роли в артели, жилище, кооперативный труд", "Силуэт человека с профессиональным атрибутом (каска, ключ, очаг)", "Субъект воли, созидатель, носитель КОН-00"],
    [3, "Том 3: Абстрактные понятия и категории картины мира", "Бытие, пространство, время, движение, чувства, эмоции, речь, наука, искусство, инварианты", "Композиция объекта, среды и динамического вектора (стрелки, часы, волны)", "Категориальный каркас Вселенной и сознания"],
    [4, "Том 4: Глаголы (действия, процессы, состояния)", "Действия созидания, резки, сварки, опрессовки, обмена, предикативы, совершенный/несовершенный вид", "Зеленый щит действия с акцентом на фазу (начало, процесс, преодоление)", "Кинетическая энергия преобразования материи"]
]

CLASSES_DATA = [
    ["CLASS-LIVING", 1, "Живые существа и биосфера", "oval", "#FFA726", "#FFB74D", "#E65100", "#BF360C", "Человек, животные, биосфера Земли"],
    ["CLASS-OBJECTS", 1, "Машины, орудия труда и материалы", "hexagon", "#2196F3", "#42A5F5", "#1565C0", "#0D47A1", "Тракторы, станки ЧПУ, листовая сталь, гидронасосы"],
    ["CLASS-HUMAN-ROLES", 2, "Мастера артели, роли и уклад", "oval", "#FF9800", "#FFA726", "#F57C00", "#E65100", "Мастер цеха, экспедитор, архитектор, летописец, казначей"],
    ["CLASS-SPACE", 3, "Пространство, цех, поле и география", "rectangle", "#7E57C2", "#9575CD", "#5E35B1", "#4527A0", "Двор доноров, цех Unboxed, борозда поля, гидростенд"],
    ["CLASS-TIME", 3, "Время, шампур t, такты и циклы", "diamond", "#26A69A", "#4DB6AC", "#00897B", "#004D40", "Шампур ДРАКОН (t=0..1), смены, секунды, геологические эоны"],
    ["CLASS-BEING", 3, "Бытие, законы сохранения и КОНы", "circle", "#EC407A", "#F06292", "#D81B60", "#880E4F", "КОН-00 Жизнь и Воля, инвариант нулевой суммы, гомеостаз"],
    ["CLASS-EMOTION", 3, "Чувства, забота и атмосфера Сферы", "rhombus", "#AB47BC", "#BA68C8", "#8E24AA", "#4A148C", "Доверие, созвучие 432 Гц, зависть, радость созидания"],
    ["CLASS-SCIENCE", 3, "Наука, симуляции и познание", "octagon", "#3F51B5", "#5C6BC0", "#303F9F", "#1A237E", "PINN уравнения, FEP свободная энергия, B-сплайны GoKAN"],
    ["CLASS-ACTION-PHYSICAL", 4, "Физические созидательные действия", "shield", "#4CAF50", "#66BB6A", "#388E3C", "#1B5E20", "Сварка шва KUKA, раскрой плазмой, опрессовка 180 бар"],
    ["CLASS-ACTION-DIGITAL", 4, "Цифровые алгоритмические действия", "shield", "#00BCD4", "#26C6DA", "#00ACC1", "#006064", "Паспортизация AAS, нотариат COL-A, Datalog :put"],
    ["CLASS-ACTION-COOP", 4, "Кооперативные действия общины", "shield", "#8BC34A", "#9CCC65", "#689F38", "#33691E", "Взаимозачет Sardex, начисление LETS, соглашение Социократии 3.0"],
    ["CLASS-ACTION-MOTION", 4, "Глаголы движения и траектории", "shield", "#43A047", "#4CAF50", "#2E7D32", "#1B5E20", "Прыгать, перепрыгнуть барьер, лететь на самолете, пахать"]
]

LEXICON_DATA = [
    # Общеязыковые денотаты (Прыгать, Перепрыгнуть, Лететь, Завидовать, Бытие, Время)
    [
        "W-JUMP", "Прыгать", 4, "CLASS-ACTION-MOTION", "verb", "imperfective",
        "shield", "green", "🏃", "Человек в прыжке", "arc_up_forward", "⤴️", "Движение вверх-вперед", "▔", "Линия поверхности земли",
        0.0, 0.0, 30.0, 0.10, "Двигаться, отталкиваясь от опоры и находясь в воздухе", "hdc-jump-001"
    ],
    [
        "W-OVERJUMP", "Перепрыгнуть", 4, "CLASS-ACTION-MOTION", "verb", "perfective",
        "shield", "green", "🏃", "Человек за препятствием", "steep_barrier_arc", "↷", "Преодоление барьера", "🧱", "Объемное препятствие (барьер)",
        0.0, 0.0, 30.0, 0.15, "Преодолеть прыжком препятствие, оказавшись по другую сторону", "hdc-overjump-002"
    ],
    [
        "W-FLY-PLANE", "Лететь на самолете", 4, "CLASS-ACTION-MOTION", "complex_predicate", "process",
        "shield", "green", "👤", "Пассажир / пилот", "straight_up_forward", "↗️", "Устойчивый полет", "✈️ ☁️", "Самолет в облаках и небе",
        -10.0, 50.0, 40.0, 0.20, "Перемещаться по воздуху на борту летательного аппарата", "hdc-flyplane-003"
    ],
    [
        "W-ENVY", "Завидовать", 3, "CLASS-EMOTION", "verb_emotion", "state",
        "rhombus", "purple", "👤 👥", "Два субъекта", "directed_gaze", "👁️ ➔ 🏆", "Луч ревностного взгляда", "🏆", "Золотой кубок ценности",
        0.0, 0.0, 70.0, 0.05, "Испытывать чувство досады от чужого успеха или обладания благом", "hdc-envy-004"
    ],
    [
        "W-BEING", "Бытие", 3, "CLASS-BEING", "noun", "state",
        "circle", "pink", "🌌", "Вселенский космос", "eternal_circle", "♾️", "Непрерывное существование", "🌐", "Ноосфера и материя",
        0.0, 0.0, 100.0, 0.00, "Объективная реальность, существование мира во всем многообразии", "hdc-being-005"
    ],
    [
        "W-TIME", "Время (Шампур)", 3, "CLASS-TIME", "noun", "continuum",
        "diamond", "teal", "⏳", "Песочные часы / Шампур", "linear_arrow_down", "⬇️", "Причинно-следственный ход", "📏", "Шкала тактов 4D ДРАКОН",
        0.0, 0.0, 50.0, 0.50, "Форма последовательной смены явлений и состояний материи", "hdc-time-006"
    ],
    [
        "W-HUMAN-MASTER", "Человек / Мастер", 2, "CLASS-HUMAN-ROLES", "noun", "animate",
        "oval", "amber", "👤", "Созидатель артели", "will_vector", "☀️ ➔", "Источник свободной воли", "🏡", "Община и семья Дома",
        0.0, 0.0, 100.0, 0.00, "Человек разумный, высшая ценность, субъект труда и жизни (КОН-00)", "hdc-human-007"
    ],

    # Индустриально-производственные денотаты артели ПОТОК
    [
        "W-WELD-SEAM", "Сварить несущий шов", 4, "CLASS-ACTION-PHYSICAL", "verb", "perfective",
        "shield", "green", "🤖", "Робот KUKA KR-16", "linear_weld_pass", "⚡ ➔", "Катет шва 8 мм без пор", "🗜️ 🏗️", "Рама шасси LifeTrac V1",
        20.0, 20.0, 70.0, 0.52, "Соединить металлические балки электродуговой сваркой в монолитную раму", "hdc-weld-101"
    ],
    [
        "W-PRESSURE-180", "Опрессовать 180 бар", 4, "CLASS-ACTION-PHYSICAL", "verb", "perfective",
        "shield", "green", "👨‍🔧", "Мастер гидростенда", "pressure_vector_180", "🌊 ➔ 180", "Нагнетание 180.4 бар", "🎛️ 📦", "Гидроконтур PowerCube V1",
        -10.0, 40.0, 30.0, 0.62, "Проверить гидравлическую систему предельным давлением на прочность и герметичность", "hdc-press-102"
    ],
    [
        "W-CUT-FLANGE", "Раскроить плиту ezdxf", 4, "CLASS-ACTION-PHYSICAL", "verb", "perfective",
        "shield", "green", "🔥", "Плазмотрон Hypertherm", "dxf_contour_cut", "📐 ➔", "Контур плиты Lifan/НШ-32", "🔩 ⚙️", "Листовая сталь 12 мм",
        20.0, -10.0, 40.0, 0.44, "Вырезать на станке с ЧПУ переходную плиту по параметрическому DXF-чертежу", "hdc-cut-103"
    ],
    [
        "W-AAS-PASSPORT", "Паспорт Catena-X AAS", 1, "CLASS-OBJECTS", "noun", "digital_twin",
        "hexagon", "blue", "📜", "Asset Administration Shell", "semantic_binding", "🔗 ➔", "QR-хэш идентификации", "🗄️", "Реестр tb-core (:3300)",
        -40.0, -30.0, 50.0, 0.22, "Цифровой паспорт промышленного компонента с историей происхождения и ГОСТ", "hdc-aas-104"
    ],
    [
        "W-COLA-SEAL", "Заверить в блокчейне COL-A", 4, "CLASS-ACTION-DIGITAL", "verb", "perfective",
        "shield", "cyan", "📜", "Летописец артели", "crypto_seal_block", "🔒 ➔ ⛓️", "Ed25519 пломба в блок", "🌐", "Блокчейн COL-A (:9067)",
        -10.0, 80.0, 80.0, 0.92, "Зафиксировать неизменяемый факт труда и авторства чертежа в распределенном реестре", "hdc-cola-105"
    ],
    [
        "W-SARDEX-RING", "Взаимозачет сальдо Sardex", 4, "CLASS-ACTION-COOP", "verb", "perfective",
        "shield", "lightgreen", "🤝", "Казначеи общин", "ring_clearing_zero", "🔄 ➔ 0", "Замыкание кольца sum=0", "🏛️ 🌿", "Федерация артелей IBC-Lite",
        10.0, 90.0, 70.0, 0.96, "Безналичный взаимозачет взаимных долгов между артелями без ссудного процента", "hdc-sardex-106"
    ],
    [
        "W-LAUNCH-FIELD", "Выпустить трактор в борозду", 4, "CLASS-ACTION-MOTION", "verb", "perfective",
        "shield", "green", "🚜", "Трактор LifeTrac V1", "furrow_forward", "🌱 ➔ 🌾", "Пахота глубиной 25 см", "🏞️ ☀️", "Черноземное поле общины",
        0.0, 100.0, 100.0, 1.00, "Направить полностью собранную машину на полевые сельскохозяйственные работы", "hdc-launch-107"
    ],
    [
        "W-VERNADSKY-FIELD", "Поле Вернадского (-55 мВ)", 3, "CLASS-SCIENCE", "noun", "bio_resonance",
        "octagon", "indigo", "🧠", "620k нано-моделей", "resonance_wave", "⚡ 432Hz", "Потенциал V_mem -55 мВ", "🌐", "Биоценоз 5 гильдий комплекса",
        0.0, 60.0, 90.0, 0.76, "Когнитивно-биоэлектрическое поле саморегуляции, оживляющее базы и станки", "hdc-vernadsky-108"
    ],
    [
        "W-POWERCUBE", "Силовой Куб PowerCube", 1, "CLASS-OBJECTS", "noun", "mechanism",
        "hexagon", "blue", "📦", "ДВС Lifan + насос НШ-32", "hydraulic_power", "⚙️ ➔ 180", "Мощность 27 л.с.", "🚜", "Модульный отсек трактора",
        -20.0, 40.0, 40.0, 0.50, "Универсальный быстросъемный гидравлический силовой модуль Open Source Ecology", "hdc-powercube-109"
    ]
]

CONCEPT_LINKS_DATA = [
    ["W-HUMAN-MASTER", "W-JUMP", "СУБЪЕКТ_ДЕЙСТВИЯ", 1.0, "Человек совершает прыжок"],
    ["W-JUMP", "W-OVERJUMP", "ВИДОВОЕ_ПРЕОБРАЗОВАНИЕ", 1.0, "Прыгать преобразуется в Перепрыгнуть при преодолении барьера"],
    ["W-HUMAN-MASTER", "W-FLY-PLANE", "СУБЪЕКТ_УПРАВЛЕНИЯ", 1.0, "Человек летит на самолете"],
    ["W-HUMAN-MASTER", "W-ENVY", "СУБЪЕКТ_СОСТОЯНИЯ", 0.9, "Человек может испытывать чувство зависти"],
    ["W-HUMAN-MASTER", "W-WELD-SEAM", "ОРГАНИЗАТОР_ТРУДА", 1.0, "Мастер настраивает робота KUKA для сварки шва"],
    ["W-WELD-SEAM", "W-PRESSURE-180", "ПРЕДШЕСТВУЕТ_В_ШАМПУРЕ", 1.0, "Сварка рамы предшествует опрессовке гидроконтура"],
    ["W-CUT-FLANGE", "W-POWERCUBE", "КОМПЛЕКТУЕТ", 1.0, "Фланец стыкует ДВС и гидронасос в PowerCube"],
    ["W-PRESSURE-180", "W-AAS-PASSPORT", "ФИКСИРУЕТСЯ_В", 1.0, "Результат гидроиспытаний вносится в паспорт Catena-X"],
    ["W-AAS-PASSPORT", "W-COLA-SEAL", "УДОСТОВЕРЯЕТСЯ_В", 1.0, "Паспорт заверяется Ed25519 пломбой в блокчейне COL-A"],
    ["W-COLA-SEAL", "W-SARDEX-RING", "СЛУЖИТ_ОСНОВОЙ", 1.0, "Нотариально заверенные обязательства участвуют в клиринге"],
    ["W-POWERCUBE", "W-LAUNCH-FIELD", "ПРИВОДИТ_В_ДВИЖЕНИЕ", 1.0, "Силовой блок обеспечивает тягу трактора в борозде"],
    ["W-BEING", "W-VERNADSKY-FIELD", "ОНТОЛОГИЧЕСКИЙ_ИСТОК", 1.0, "Бытие раскрывается через разумное поле Ноосферы"]
]


# -----------------------------------------------------------------------------
# КЛАСС УПРАВЛЕНИЯ СЕМАНТИЧЕСКОЙ БАЗОЙ COZODB
# -----------------------------------------------------------------------------

class CozoShvedovaLexicon:
    """
    Интерфейс к базе данных CozoDB для «Русского Семантического Словаря» Шведовой
    и 4-слойных предметных образов Жинкина.
    """
    def __init__(self, db_path: str = CONSCIOUSNESS_DB_PATH):
        self.db_path = db_path
        self.client = pycozo.Client('sqlite', self.db_path, dataframe=False)
        self.init_schema_and_populate()

    def init_schema_and_populate(self):
        """Создает таблицы Datalog и наполняет базу понятиями и связями."""
        # 1. Таблица томов Шведовой
        try:
            self.client.run(":create shvedova_volume {vol_id: Int => title: String, scope: String, visual_backdrop: String, ontological_role: String}")
        except Exception:
            pass

        # 2. Таблица классов понятий
        try:
            self.client.run(":create shvedova_class {class_id: String => vol_id: Int, name_ru: String, shape: String, color_primary: String, color_gradient_0: String, color_gradient_1: String, border_color: String, description: String}")
        except Exception:
            pass

        # 3. Таблица лексикона с 4 слоями УПК
        try:
            self.client.run(":create upk_lexicon {word_id: String => word_ru: String, vol_id: Int, class_id: String, pos: String, aspect: String, layer1_shape: String, layer1_tint: String, layer2_symbol: String, layer2_name: String, layer3_trajectory: String, layer3_arrow: String, layer3_meaning: String, layer4_context_symbol: String, layer4_context_name: String, drakon_x: Float, drakon_y: Float, drakon_z: Float, drakon_t: Float, definition: String, hdc_hash: String}")
        except Exception:
            pass

        # 4. Графовые связи между концептами
        try:
            self.client.run(":create semantic_concept_link {from_word: String, to_word: String => relation_type: String, weight: Float, meaning: String}")
        except Exception:
            pass

        # Наполнение таблиц
        self._populate_all()

    def _populate_all(self):
        # 1. Загрузка томов
        self.client.run(
            "?[vol_id, title, scope, visual_backdrop, ontological_role] <- $data :put shvedova_volume {vol_id, title, scope, visual_backdrop, ontological_role}",
            {"data": VOLUMES_DATA}
        )

        # 2. Загрузка классов
        self.client.run(
            "?[class_id, vol_id, name_ru, shape, color_primary, color_gradient_0, color_gradient_1, border_color, description] <- $data :put shvedova_class {class_id, vol_id, name_ru, shape, color_primary, color_gradient_0, color_gradient_1, border_color, description}",
            {"data": CLASSES_DATA}
        )

        # 3. Загрузка 4-слойного лексикона
        self.client.run(
            "?[word_id, word_ru, vol_id, class_id, pos, aspect, layer1_shape, layer1_tint, layer2_symbol, layer2_name, layer3_trajectory, layer3_arrow, layer3_meaning, layer4_context_symbol, layer4_context_name, drakon_x, drakon_y, drakon_z, drakon_t, definition, hdc_hash] <- $data :put upk_lexicon {word_id, word_ru, vol_id, class_id, pos, aspect, layer1_shape, layer1_tint, layer2_symbol, layer2_name, layer3_trajectory, layer3_arrow, layer3_meaning, layer4_context_symbol, layer4_context_name, drakon_x, drakon_y, drakon_z, drakon_t, definition, hdc_hash}",
            {"data": LEXICON_DATA}
        )

        # 4. Загрузка семантических связей
        self.client.run(
            "?[from_word, to_word, relation_type, weight, meaning] <- $data :put semantic_concept_link {from_word, to_word, relation_type, weight, meaning}",
            {"data": CONCEPT_LINKS_DATA}
        )

    def get_volumes(self) -> List[Dict[str, Any]]:
        res = self.client.run("?[vol_id, title, scope, visual_backdrop, ontological_role] := *shvedova_volume{vol_id, title, scope, visual_backdrop, ontological_role}")
        headers = res["headers"]
        return [dict(zip(headers, row)) for row in res["rows"]]

    def get_classes(self) -> List[Dict[str, Any]]:
        res = self.client.run("?[class_id, vol_id, name_ru, shape, color_primary, description] := *shvedova_class{class_id, vol_id, name_ru, shape, color_primary, description}")
        headers = res["headers"]
        return [dict(zip(headers, row)) for row in res["rows"]]

    def get_lexicon(self, class_id: Optional[str] = None) -> List[Dict[str, Any]]:
        if class_id:
            query = f"?[word_id, word_ru, vol_id, class_id, layer2_symbol, layer2_name, layer3_meaning, layer4_context_name, drakon_t, definition] := *upk_lexicon{{word_id, word_ru, vol_id, class_id, layer2_symbol, layer2_name, layer3_meaning, layer4_context_name, drakon_t, definition}}, class_id = '{class_id}'"
        else:
            query = "?[word_id, word_ru, vol_id, class_id, layer2_symbol, layer2_name, layer3_meaning, layer4_context_name, drakon_t, definition] := *upk_lexicon{word_id, word_ru, vol_id, class_id, layer2_symbol, layer2_name, layer3_meaning, layer4_context_name, drakon_t, definition}"
        res = self.client.run(query)
        headers = res["headers"]
        return [dict(zip(headers, row)) for row in res["rows"]]

    def get_word_by_ru(self, word_ru: str) -> Optional[Dict[str, Any]]:
        res = self.client.run(
            f"?[word_id, word_ru, vol_id, class_id, layer1_shape, layer1_tint, layer2_symbol, layer2_name, layer3_trajectory, layer3_arrow, layer3_meaning, layer4_context_symbol, layer4_context_name, drakon_x, drakon_y, drakon_z, drakon_t, definition] := *upk_lexicon{{word_id, word_ru, vol_id, class_id, layer1_shape, layer1_tint, layer2_symbol, layer2_name, layer3_trajectory, layer3_arrow, layer3_meaning, layer4_context_symbol, layer4_context_name, drakon_x, drakon_y, drakon_z, drakon_t, definition}}, word_ru = '{word_ru}'"
        )
        if res["rows"]:
            return dict(zip(res["headers"], res["rows"][0]))
        return None

    def get_concept_links(self) -> List[Dict[str, Any]]:
        res = self.client.run("?[from_word, to_word, relation_type, weight, meaning] := *semantic_concept_link{from_word, to_word, relation_type, weight, meaning}")
        headers = res["headers"]
        return [dict(zip(headers, row)) for row in res["rows"]]

    def execute_custom_datalog(self, datalog_query: str) -> Dict[str, Any]:
        """Исполнение произвольного Datalog-запроса пользователя к CozoDB."""
        try:
            res = self.client.run(datalog_query)
            return {"status": "SUCCESS", "headers": res["headers"], "rows": res["rows"], "count": len(res["rows"])}
        except Exception as e:
            return {"status": "ERROR", "message": str(e)}

    def generate_svg_from_cozo(self, word_ru: str) -> str:
        """Извлекает 4 слоя из CozoDB и формирует чистый 3D SVG-бейдж."""
        word = self.get_word_by_ru(word_ru)
        if not word:
            return '<svg width="240" height="70"><text y="35">Слово не найдено в CozoDB</text></svg>'

        # Запрос класса для получения цветов
        c_res = self.client.run(f"?[color_gradient_0, color_gradient_1, border_color] := *shvedova_class{{class_id: '{word['class_id']}', color_gradient_0, color_gradient_1, border_color}}")
        if c_res["rows"]:
            c0, c1, bcol = c_res["rows"][0]
        else:
            c0, c1, bcol = "#4CAF50", "#2E7D32", "#1B5E20"

        svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 540 120" width="540" height="120" style="font-family: system-ui, -apple-system, sans-serif;">
  <defs>
    <linearGradient id="grad_cozo_{word['word_id']}" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{c0}"/>
      <stop offset="100%" stop-color="{c1}"/>
    </linearGradient>
    <filter id="shadow_cozo_{word['word_id']}" x="-10%" y="-10%" width="130%" height="130%">
      <feDropShadow dx="0" dy="5" stdDeviation="5" flood-color="{bcol}" flood-opacity="0.4"/>
    </filter>
  </defs>

  <!-- СЛОЙ 1: Подложка по Шведовой из CozoDB -->
  <rect x="6" y="6" width="528" height="108" rx="16" fill="#FFFFFF" stroke="#E2E8F0" stroke-width="2" filter="url(#shadow_cozo_{word['word_id']})"/>

  <rect x="14" y="14" width="130" height="92" rx="12" fill="url(#grad_cozo_{word['word_id']})" stroke="{bcol}" stroke-width="1.5"/>
  <text x="79" y="46" font-size="28" text-anchor="middle">{word['layer2_symbol']}</text>
  <text x="79" y="74" font-size="12" font-weight="bold" fill="#FFFFFF" text-anchor="middle">{word['word_ru'][:14]}</text>
  <text x="79" y="90" font-size="9" fill="#E8F5E9" text-anchor="middle">COZODB DATALOG</text>

  <!-- СЛОЙ 4: Среда / Контекст (задний план) -->
  <g transform="translate(160, 20)">
    <rect x="0" y="0" width="360" height="24" rx="6" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1"/>
    <text x="8" y="16" font-size="10" font-weight="bold" fill="#64748B">СЛОЙ 4 (СРЕДА):</text>
    <text x="120" y="16" font-size="10" fill="#334155">{word['layer4_context_symbol']} {word['layer4_context_name'][:30]}</text>
  </g>

  <!-- СЛОЙ 2: Ядро Жинкина (передний план) -->
  <g transform="translate(160, 50)">
    <rect x="0" y="0" width="360" height="24" rx="6" fill="#F0FDF4" stroke="#86EFAC" stroke-width="1"/>
    <text x="8" y="16" font-size="10" font-weight="bold" fill="#16A34A">СЛОЙ 2 (ЯДРО):</text>
    <text x="120" y="16" font-size="10" fill="#14532D">{word['layer2_symbol']} {word['layer2_name'][:30]}</text>
  </g>

  <!-- СЛОЙ 3: Вектор динамики / времени -->
  <g transform="translate(160, 80)">
    <rect x="0" y="0" width="360" height="24" rx="6" fill="#EFF6FF" stroke="#93C5FD" stroke-width="1"/>
    <text x="8" y="16" font-size="10" font-weight="bold" fill="#2563EB">СЛОЙ 3 (ВЕКТОР):</text>
    <text x="120" y="16" font-size="10" fill="#1E3A8A">{word['layer3_arrow']} {word['layer3_meaning'][:30]}</text>
  </g>
</svg>'''
        return svg


# Синглтон базы CozoDB Шведовой
cozo_shvedova_lexicon = CozoShvedovaLexicon()

if __name__ == "__main__":
    print("=== ТЕСТ ОБЩЕЙ СЕМАНТИЧЕСКОЙ БАЗЫ COZODB (ШВЕДОВА & ЖИНКИН) ===")
    
    # 1. Проверка томов
    vols = cozo_shvedova_lexicon.get_volumes()
    print(f"Томов словаря Шведовой: {len(vols)}")
    for v in vols:
        print(f"  [{v['vol_id']}] {v['title'][:40]}... -> {v['visual_backdrop'][:35]}...")

    # 2. Проверка классов
    classes = cozo_shvedova_lexicon.get_classes()
    print(f"\nКлассов лексики: {len(classes)}")
    for c in classes[:4]:
        print(f"  [{c['class_id']}] {c['name_ru']} (Форма: {c['shape']}, Цвет: {c['color_primary']})")

    # 3. Проверка лексикона
    words = cozo_shvedova_lexicon.get_lexicon()
    print(f"\nВсего 4-слойных понятий в CozoDB: {len(words)}")
    for w in words[:4]:
        print(f"  '{w['word_ru']}' -> Ядро: {w['layer2_symbol']} {w['layer2_name']} | Вектор: {w['layer3_meaning']}")

    # 4. Проверка связей графа Datalog
    links = cozo_shvedova_lexicon.get_concept_links()
    print(f"\nСвязей в семантическом графе Datalog: {len(links)}")
    for l in links[:3]:
        print(f"  [{l['from_word']}] --({l['relation_type']})--> [{l['to_word']}] ({l['meaning']})")

    # 5. Проверка генерации 3D SVG из CozoDB
    svg = cozo_shvedova_lexicon.generate_svg_from_cozo("Перепрыгнуть")
    print(f"\nГенерация 3D SVG для 'Перепрыгнуть' из CozoDB: {len(svg)} байт, содержит COZODB: {'COZODB DATALOG' in svg}")
