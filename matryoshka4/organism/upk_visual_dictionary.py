#!/usr/bin/env python3
"""
upk_visual_dictionary.py — Универсальный Предметный Код (УПК) Жинкина & Русский Семантический Словарь Шведовой

Реализует генератор 4-слойных объемных рельефных значков-смыслов:
1. Теоретический базис:
   - Н. И. Жинкин («Механизмы речи», «Язык — Речь — Творчество»): УПК (Универсальный предметный код) —
     доказательство того, что внутреннее глубинное мышление человека оперирует не словами естественного языка,
     а динамическим кодом наглядных предметных образов, схем действий и денотатов.
   - Н. Ю. Шведова («Русский семантический словарь», 6 томов): системная классификация всей русской лексики
     на фундаментальные смысловые классы (Бытие, Человек, Действие, Предмет/Материя, Пространство, Свойство).
   - Язык «Память слона» (Elephant's Memory / Элефант) и Blissymbolics: многослойная суперпозиция знаков.
   - Duden & DK Visual Dictionary: визуальная энциклопедическая предметность.

2. Четырёхслойная архитектура синтеза 3D-значка:
   - Слой 1: Подложка (Категория по Шведовой / Тинт и Геометрическая форма):
     * Зеленый круг / щит ➔ Действие / Процесс (глагол)
     * Синий квадрат / шестиугольник ➔ Предмет / Инструмент / Материя
     * Желтый / Оранжевый овал ➔ Живое существо / Человек / Роль (КОН-00)
     * Фиолетовый ромб ➔ Признак / Состояние / Эмоция
   - Слой 2: Ядро (Главный 3D-образ в центре / Предметный денотат Жинкина)
   - Слой 3: Вектор (Динамика, Траектория, Стрелка, Совершенность действия, Время)
   - Слой 4: Среда (Контекст, Локатив, Фоновое окружение)
"""

import time
import json
import hashlib
from typing import Dict, List, Any, Optional

# -----------------------------------------------------------------------------
# КЛАССЫ СЕМАНТИЧЕСКОГО СЛОВАРЯ ШВЕДОВОЙ
# -----------------------------------------------------------------------------

SHVEDOVA_CLASSES = {
    "ACTION": {
        "class_id": "CLASS-ACTION",
        "name_ru": "Класс Действия и Процесса (Глагол)",
        "shape": "shield",  # щит / круг
        "color_primary": "#4CAF50",
        "color_gradient": ("#66BB6A", "#2E7D32"),
        "border_color": "#1B5E20",
        "shadow": "rgba(46, 125, 50, 0.45)",
        "shvedova_vol": "Том 3: Действие, движение, преобразование"
    },
    "OBJECT": {
        "class_id": "CLASS-OBJECT",
        "name_ru": "Класс Предмета, Материи и Инструмента (Существительное)",
        "shape": "hexagon",  # шестиугольник / квадрат
        "color_primary": "#2196F3",
        "color_gradient": ("#42A5F5", "#1565C0"),
        "border_color": "#0D47A1",
        "shadow": "rgba(21, 101, 192, 0.45)",
        "shvedova_vol": "Том 2: Материальный мир, вещи, орудия"
    },
    "HUMAN": {
        "class_id": "CLASS-HUMAN",
        "name_ru": "Класс Человека, Личности и Роли (Одушевленность)",
        "shape": "oval",  # овал / круг
        "color_primary": "#FFA726",
        "color_gradient": ("#FFB74D", "#E65100"),
        "border_color": "#BF360C",
        "shadow": "rgba(230, 81, 0, 0.45)",
        "shvedova_vol": "Том 1: Человек, социальные связи, община"
    },
    "STATE": {
        "class_id": "CLASS-STATE",
        "name_ru": "Класс Свойства, Состояния и Эмоции (Признак)",
        "shape": "rhombus",  # ромб
        "color_primary": "#AB47BC",
        "color_gradient": ("#BA68C8", "#6A1B9A"),
        "border_color": "#4A148C",
        "shadow": "rgba(106, 27, 154, 0.45)",
        "shvedova_vol": "Том 4: Качество, чувства, внутреннее состояние"
    }
}

# -----------------------------------------------------------------------------
# БАЗА 4-СЛОЙНЫХ ЗНАЧКОВ УНИВЕРСАЛЬНОГО ПРЕДМЕТНОГО КОДА (УПК)
# -----------------------------------------------------------------------------

UPK_GLYPHS_REGISTRY: List[Dict[str, Any]] = [
    # 1. Хрестоматийные примеры общей лексики (Прыгать / Перепрыгнуть / Лететь / Завидовать)
    {
        "id": "UPK-001",
        "word_ru": "Прыгать",
        "pos": "verb",
        "aspect": "imperfective",
        "shvedova_class": "ACTION",
        "zhinkin_code": {
            "layer1_backdrop": {"shape": "shield", "category": "ACTION", "tint": "green"},
            "layer2_core": {"name": "Человек в фазе отрыва ног", "symbol": "🏃", "elevation": "front"},
            "layer3_vector": {"trajectory": "arc_up_forward", "arrow_symbol": "⤴️", "meaning": "Движение вверх-вперед"},
            "layer4_context": {"name": "Линия поверхности земли", "symbol": "▔", "elevation": "back"}
        },
        "description": "Несовершенный вид движения: фигурка человека в воздухе над линией опоры с параболической стрелкой вверх."
    },
    {
        "id": "UPK-002",
        "word_ru": "Перепрыгнуть",
        "pos": "verb",
        "aspect": "perfective",
        "shvedova_class": "ACTION",
        "zhinkin_code": {
            "layer1_backdrop": {"shape": "shield", "category": "ACTION", "tint": "green"},
            "layer2_core": {"name": "Человек в фазе приземления за препятствием", "symbol": "🏃", "elevation": "front"},
            "layer3_vector": {"trajectory": "steep_barrier_arc", "arrow_symbol": "↷", "meaning": "Преодоление барьера"},
            "layer4_context": {"name": "Объемное препятствие (камень/барьер)", "symbol": "🧱", "elevation": "mid"}
        },
        "description": "Совершенное результативное действие: траектория переброшена через объемный барьер с точкой фиксации."
    },
    {
        "id": "UPK-003",
        "word_ru": "Лететь на самолете",
        "pos": "complex_predicate",
        "aspect": "process",
        "shvedova_class": "ACTION",
        "zhinkin_code": {
            "layer1_backdrop": {"shape": "shield", "category": "ACTION", "tint": "green"},
            "layer2_core": {"name": "Силуэт пассажира / пилота", "symbol": "👤", "elevation": "front"},
            "layer3_vector": {"trajectory": "straight_forward_up", "arrow_symbol": "↗️", "meaning": "Устойчивый полет"},
            "layer4_context": {"name": "Объемный самолет в облаках и синем небе", "symbol": "✈️ ☁️", "elevation": "back"}
        },
        "description": "Сложный предметный образ: человек на переднем плане + самолет в качестве инструмента + облака как среда полета."
    },
    {
        "id": "UPK-004",
        "word_ru": "Завидовать",
        "pos": "verb_emotion",
        "aspect": "state",
        "shvedova_class": "STATE",
        "zhinkin_code": {
            "layer1_backdrop": {"shape": "rhombus", "category": "STATE", "tint": "purple"},
            "layer2_core": {"name": "Два субъекта: обладатель и наблюдатель", "symbol": "👤 👥", "elevation": "front"},
            "layer3_vector": {"trajectory": "directed_gaze_arrow", "arrow_symbol": "👁️ ➔ 🏆", "meaning": "Вектор ревностного взгляда"},
            "layer4_context": {"name": "Золотой кубок ценности на заднем плане", "symbol": "🏆", "elevation": "back"}
        },
        "description": "Абстрактное психоэмоциональное состояние: один держит кубок, второй смотрит на него направленным лучом."
    },

    # 2. Инженерные и производственные денотаты комплекса ПОТОК
    {
        "id": "UPK-101",
        "word_ru": "Сварить несущий шов",
        "pos": "verb",
        "aspect": "perfective",
        "shvedova_class": "ACTION",
        "zhinkin_code": {
            "layer1_backdrop": {"shape": "shield", "category": "ACTION", "tint": "green"},
            "layer2_core": {"name": "Сварочный манипулятор KUKA KR-16", "symbol": "🤖", "elevation": "front"},
            "layer3_vector": {"trajectory": "linear_weld_pass", "arrow_symbol": "⚡ ➔", "meaning": "Шов с катетом 8 мм"},
            "layer4_context": {"name": "Сопряжение профильных труб рамы шасси", "symbol": "🗜️ 🏗️", "elevation": "back"}
        },
        "description": "Производственное действие: робот формирует неразъемное монолитное соединение рамы шасси LifeTrac V1."
    },
    {
        "id": "UPK-102",
        "word_ru": "Опрессовать гидроконтур 180 бар",
        "pos": "verb",
        "aspect": "perfective",
        "shvedova_class": "ACTION",
        "zhinkin_code": {
            "layer1_backdrop": {"shape": "shield", "category": "ACTION", "tint": "green"},
            "layer2_core": {"name": "Мастер испытательного стенда", "symbol": "👨‍🔧", "elevation": "front"},
            "layer3_vector": {"trajectory": "pressure_pulse_180", "arrow_symbol": "🌊 ➔ 180", "meaning": "Нагнетание давления 180 бар"},
            "layer4_context": {"name": "Гидростанция PowerCube с манометром OTLP", "symbol": "🎛️ 📦", "elevation": "back"}
        },
        "description": "Контрольно-испытательное действие: нагнетание 180.4 бар без кавитации с запасом прочности PINN n=2.17."
    },
    {
        "id": "UPK-103",
        "word_ru": "Раскроить плиту фланца ezdxf",
        "pos": "verb",
        "aspect": "perfective",
        "shvedova_class": "ACTION",
        "zhinkin_code": {
            "layer1_backdrop": {"shape": "shield", "category": "ACTION", "tint": "green"},
            "layer2_core": {"name": "Плазмотрон Hypertherm ЧПУ", "symbol": "🔥", "elevation": "front"},
            "layer3_vector": {"trajectory": "contour_dxf_cut", "arrow_symbol": "📐 ➔", "meaning": "Контур R2018 за 0.05 с"},
            "layer4_context": {"name": "Лист горячекатаной стали 12 мм", "symbol": "🔩 ⚙️", "elevation": "back"}
        },
        "description": "Адаптивное механическое действие: параметрический раскрой переходной пластины валов ДВС Lifan и насоса НШ-32."
    },
    {
        "id": "UPK-104",
        "word_ru": "Заверить паспорт в блокчейне COL-A",
        "pos": "verb",
        "aspect": "perfective",
        "shvedova_class": "ACTION",
        "zhinkin_code": {
            "layer1_backdrop": {"shape": "shield", "category": "ACTION", "tint": "green"},
            "layer2_core": {"name": "Летописец артели с Ed25519 ключом", "symbol": "📜", "elevation": "front"},
            "layer3_vector": {"trajectory": "cryptographic_seal", "arrow_symbol": "🔒 ➔ ⛓️", "meaning": "SHA-256 пломба в блок"},
            "layer4_context": {"name": "Распределённый реестр нотариата COL-A", "symbol": "🌐 🔗", "elevation": "back"}
        },
        "description": "Цифровой нотариальный акт: неизменяемая фиксация происхождения агрегата и начисление паев LETS."
    },
    {
        "id": "UPK-105",
        "word_ru": "Взаимозачет сальдо Sardex",
        "pos": "verb",
        "aspect": "perfective",
        "shvedova_class": "ACTION",
        "zhinkin_code": {
            "layer1_backdrop": {"shape": "shield", "category": "ACTION", "tint": "green"},
            "layer2_core": {"name": "Казначеи трех смежных артелей", "symbol": "🤝", "elevation": "front"},
            "layer3_vector": {"trajectory": "closed_ring_clearing", "arrow_symbol": "🔄 ➔ 0", "meaning": "Замыкание кольца sum=0"},
            "layer4_context": {"name": "Федерация общин IBC-Lite", "symbol": "🏛️ 🌿", "elevation": "back"}
        },
        "description": "Кооперативный финансовый акт: безналичный взаимный расчет между артелями без банковского ссудного процента."
    },
    {
        "id": "UPK-106",
        "word_ru": "Выпустить трактор в борозду",
        "pos": "verb",
        "aspect": "perfective",
        "shvedova_class": "ACTION",
        "zhinkin_code": {
            "layer1_backdrop": {"shape": "shield", "category": "ACTION", "tint": "green"},
            "layer2_core": {"name": "Тракторист за рулем LifeTrac V1", "symbol": "🚜", "elevation": "front"},
            "layer3_vector": {"trajectory": "furrow_forward_flow", "arrow_symbol": "🌱 ➔ 🌾", "meaning": "Пахота глубиной 25 см"},
            "layer4_context": {"name": "Черноземная пашня общины на рассвете", "symbol": "☀️ 🏞️", "elevation": "back"}
        },
        "description": "Венец производственного цикла: собранная и опрессованная машина приступает к живому труду на земле."
    }
]

# -----------------------------------------------------------------------------
# ДВИЖОК 4-СЛОЙНОГО СИНТЕЗА УПК
# -----------------------------------------------------------------------------

class UPKVisualEngine:
    """
    Движок синтеза и каталогизации Универсального Предметного Кода Жинкина.
    Собирает 4-слойные объемные карточки и связывает русские слова со схемами ДРАКОН.
    """
    def __init__(self):
        self.glyphs = {g["id"]: g for g in UPK_GLYPHS_REGISTRY}
        self.classes = SHVEDOVA_CLASSES

    def get_all_glyphs(self) -> List[Dict[str, Any]]:
        return list(self.glyphs.values())

    def get_glyph_by_id(self, glyph_id: str) -> Optional[Dict[str, Any]]:
        return self.glyphs.get(glyph_id)

    def get_shvedova_classes(self) -> Dict[str, Any]:
        return self.classes

    def synthesize_upk_glyph(
        self,
        word_ru: str,
        shvedova_class: str,
        core_name: str,
        core_symbol: str,
        vector_desc: str,
        vector_symbol: str,
        context_name: str,
        context_symbol: str,
        description: str
    ) -> Dict[str, Any]:
        """
        Динамический синтез нового 4-слойного УПК-значка по формуле Жинкина — Шведовой.
        """
        if shvedova_class not in self.classes:
            return {"status": "ERROR", "message": f"Неизвестный класс Шведовой: {shvedova_class}"}

        glyph_id = f"UPK-CUSTOM-{int(time.time()*1000)}"
        new_glyph = {
            "id": glyph_id,
            "word_ru": word_ru,
            "pos": "verb" if shvedova_class == "ACTION" else "noun",
            "aspect": "custom",
            "shvedova_class": shvedova_class,
            "zhinkin_code": {
                "layer1_backdrop": {"shape": self.classes[shvedova_class]["shape"], "category": shvedova_class},
                "layer2_core": {"name": core_name, "symbol": core_symbol, "elevation": "front"},
                "layer3_vector": {"trajectory": vector_desc, "arrow_symbol": vector_symbol, "meaning": vector_desc},
                "layer4_context": {"name": context_name, "symbol": context_symbol, "elevation": "back"}
            },
            "description": description
        }
        self.glyphs[glyph_id] = new_glyph
        return {"status": "SYNTHESIZED", "glyph": new_glyph}

    def generate_upk_4layer_badge_svg(self, glyph_id: str) -> str:
        """
        Генерирует чистый 4-слойный 3D SVG-бейдж с объемными тенями, ядром Жинкина,
        вектором динамики и фоновой средой контекста.
        """
        g = self.glyphs.get(glyph_id)
        if not g:
            return '<svg width="200" height="60"><text y="30">UPK Glyph not found</text></svg>'

        s_class = g["shvedova_class"]
        col = self.classes.get(s_class, self.classes["ACTION"])
        code = g["zhinkin_code"]

        core = code.get("layer2_core", {})
        vec = code.get("layer3_vector", {})
        ctx = code.get("layer4_context", {})

        svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 520 120" width="520" height="120" style="font-family: system-ui, -apple-system, sans-serif;">
  <defs>
    <!-- Градиент подложки класса Шведовой (Слой 1) -->
    <linearGradient id="upkGrad_{glyph_id}" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{col['color_gradient'][0]}"/>
      <stop offset="100%" stop-color="{col['color_gradient'][1]}"/>
    </linearGradient>

    <!-- Объемная тень значка -->
    <filter id="upkShadow_{glyph_id}" x="-10%" y="-10%" width="130%" height="130%">
      <feDropShadow dx="0" dy="5" stdDeviation="5" flood-color="{col['border_color']}" flood-opacity="0.35"/>
    </filter>

    <!-- 3D Тиснение ядра Жинкина (Слой 2) -->
    <filter id="upkEmboss_{glyph_id}">
      <feGaussianBlur in="SourceAlpha" stdDeviation="1" result="blur"/>
      <feSpecularLighting in="blur" surfaceScale="2" specularConstant="1" specularExponent="20" lighting-color="#ffffff" result="spec">
        <fePointLight x="40" y="20" z="60"/>
      </feSpecularLighting>
      <feComposite in="spec" in2="SourceAlpha" operator="in" result="specOut"/>
      <feComposite in="SourceGraphic" in2="specOut" operator="arithmetic" k1="0" k2="1" k3="1" k4="0"/>
    </filter>
  </defs>

  <!-- СЛОЙ 1: БАЗОВАЯ РЕЛЬЕФНАЯ ПОДЛОЖКА (КАТЕГОРИЯ ПО ШВЕДОВОЙ) -->
  <rect x="6" y="6" width="508" height="108" rx="18" fill="#FFFFFF" stroke="#E2E8F0" stroke-width="2" filter="url(#upkShadow_{glyph_id})"/>

  <!-- Левая колонка: Категория и русское слово -->
  <rect x="14" y="14" width="130" height="92" rx="14" fill="url(#upkGrad_{glyph_id})" stroke="{col['border_color']}" stroke-width="1.5"/>
  <text x="79" y="44" font-size="28" text-anchor="middle" filter="url(#upkEmboss_{glyph_id})">{core.get('symbol', '⚙️')}</text>
  <text x="79" y="74" font-size="12" font-weight="bold" fill="#FFFFFF" text-anchor="middle">{g['word_ru'][:14]}</text>
  <text x="79" y="92" font-size="9" fill="#E8F5E9" text-anchor="middle">УПК ЖИНКИНА</text>

  <!-- Правая часть: 3 слоя декомпозиции смысла -->
  
  <!-- СЛОЙ 4: СРЕДА / КОНТЕКСТ (ЗАДНИЙ ПЛАН) -->
  <g transform="translate(160, 20)">
    <rect x="0" y="0" width="340" height="24" rx="6" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1"/>
    <text x="8" y="16" font-size="11" font-weight="600" fill="#64748B">СЛОЙ 4 (СРЕДА):</text>
    <text x="120" y="16" font-size="11" fill="#334155">{ctx.get('symbol', '')} {ctx.get('name', '')[:28]}</text>
  </g>

  <!-- СЛОЙ 2: ЯДРО / ПРЕДМЕТНЫЙ ДЕНОТАТ (ПЕРЕДНИЙ ПЛАН) -->
  <g transform="translate(160, 50)">
    <rect x="0" y="0" width="340" height="24" rx="6" fill="#F0FDF4" stroke="#86EFAC" stroke-width="1"/>
    <text x="8" y="16" font-size="11" font-weight="600" fill="#16A34A">СЛОЙ 2 (ЯДРО):</text>
    <text x="120" y="16" font-size="11" fill="#14532D">{core.get('symbol', '')} {core.get('name', '')[:28]}</text>
  </g>

  <!-- СЛОЙ 3: ВЕКТОР / ДИНАМИКА И ТРАЕКТОРИЯ -->
  <g transform="translate(160, 80)">
    <rect x="0" y="0" width="340" height="24" rx="6" fill="#EFF6FF" stroke="#93C5FD" stroke-width="1"/>
    <text x="8" y="16" font-size="11" font-weight="600" fill="#2563EB">СЛОЙ 3 (ВЕКТОР):</text>
    <text x="120" y="16" font-size="11" fill="#1E3A8A">{vec.get('arrow_symbol', '➔')} {vec.get('meaning', '')[:28]}</text>
  </g>
</svg>'''
        return svg


# Синглтон движка УПК
upk_visual_engine = UPKVisualEngine()

if __name__ == "__main__":
    print("=== ТЕСТ ДВИЖКА УНИВЕРСАЛЬНОГО ПРЕДМЕТНОГО КОДА ЖИНКИНА ===")
    
    # 1. Проверка классов Шведовой
    classes = upk_visual_engine.get_shvedova_classes()
    print(f"Классов семантического словаря Шведовой: {len(classes)}")
    for k, v in classes.items():
        print(f"  [{k}] {v['name_ru']} -> {v['shvedova_vol'][:25]}...")

    # 2. Проверка зарегистрированных значков
    glyphs = upk_visual_engine.get_all_glyphs()
    print(f"\nВсего зарегистрировано УПК-значков: {len(glyphs)}")
    for g in glyphs[:4]:
        print(f"  [{g['id']}] '{g['word_ru']}' -> {g['zhinkin_code']['layer3_vector']['meaning']}")

    # 3. Генерация 4-слойного 3D SVG бейджа
    svg = upk_visual_engine.generate_upk_4layer_badge_svg("UPK-001")
    print(f"\nГенерация 3D SVG для слова 'Прыгать' (UPK-001): {len(svg)} байт, содержит УПК: {'УПК ЖИНКИНА' in svg}")

    # 4. Проверка генерации для производственного действия
    svg_weld = upk_visual_engine.generate_upk_4layer_badge_svg("UPK-101")
    print(f"Генерация 3D SVG для 'Сварить шов' (UPK-101): {len(svg_weld)} байт, содержит KUKA: {'KUKA' in svg_weld}")
