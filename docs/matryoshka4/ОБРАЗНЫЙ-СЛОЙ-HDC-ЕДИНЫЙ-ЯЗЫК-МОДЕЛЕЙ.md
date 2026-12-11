# ОБРАЗНЫЙ СЛОЙ HDC — ЕДИНЫЙ ЯЗЫК МОДЕЛЕЙ

**Дата**: 11.12.2026 · **Слито**: PR #83 → `main` (merge `687f2c9`) · **Живой**: `organism :8003`

**Коротко**: в проекте есть **один образ и одно понимание образа — для всех моделей**.
Русское слово превращается в гипервектор из 10 000 элементов (±1), и любая сеть
проекта может этот образ понять, сравнить, передать и измерить.

---

## 1. Зачем это появилось

До этого у сетей проекта были **разные языки образов** (вавилон): `nano_allies`
свои битовые ячейки, `ternary_engine` свои троичные, `drakon4d_communicator`
считал md5, `nano_lingua` показывал цифру без вектора. Общаться напрямую они
не могли — каждый «мыслел» в своей геометрии.

Теперь общий слой стоит в коде проекта и служит **основой**:

1. **для понимания** — слово → образ → смысл → предметный символ;
2. **для общения** — короткие пакеты-намерения (`intent`) вместо текста;
3. **для движения** (дальше) — образ станет содержанием координат
   4D Д-РА-КОН (X, Y, Z, t), когда начнём осваивать пространство и объём.

---

## 2. Полный контур живого понимания

```
  ЧЕЛОВЕК          ОБЩИЙ ОБРАЗНЫЙ СЛОЙ (HDC 10 000)           ПРЕДМЕТНОЕ ЯДРО
 ─────────        ─────────────────────────────────           ──────────────
  слово   ──►  hv / encode   ──►  meaning  ──►  толкование
               (±1, 10 000)      similar   ──►  соседи
                                 link      ──►  связи
               bridge   ──────────────────────►  символ TernaryHDC (cortex)
               symbol   ◄──────────────────────  символ ──► слова (обратный мост)
               context  ──►  готовый блок для языковой модели (LLM)
               project  ──►  проекция 10 000 → 64 бита (нано-код)

  ВНИМАНИЕ И ВРЕМЯ (живая мысль)
  stimulus ──► внимание ──► растекание по 528 979 связям ──► затухание 0.72
                                   │
                                   ▼  (только при изменении — принцип импульсных сетей)
                     шина OpenObserve: поток semantic_pulse
                     {heartbeat, energy, top[], intent}
```

**Смысл**: мысль не стоит — она течёт по связям в такте сердца (20 bpm),
затухает как жидкость и кидает в шину короткий пакет `intent` (64 бита),
который другая сеть может сравнить без единого слова текста.

---

## 3. Маршруты (все живые на :8003)

| Маршрут | Что делает | Живой пример |
|---|---|---|
| `GET /api/hdc/status` | здоровье слоя | lemmas 180 481, edges 527 979, missing_files [] |
| `GET /api/hdc/meaning?word=` | толкование + синсеты + связи | «вода» → ВОДА (ЖИДКОСТЬ), связи: лечебный, жидкость, курорт |
| `GET /api/hdc/similar?word=` | соседи по ауре связей | «река» → ручей, речной, кулик |
| `GET /api/hdc/nearest?text=` | фраза → ближайшие леммы | «домашний очаг» → огнище, тягло, курень |
| `GET /api/hdc/link?from=&to=` | связаны ли два слова | вода↔река → косинус, тип связи |
| `GET /api/hdc/bridge?word=` | **слово → символ предметного ядра** | «сварка» → `ACT_WELD_SEAM`; «автоген» → `ACT_CUT_PLASMA` через соседа |
| `GET /api/hdc/symbol?sym=` | **обратный мост**: символ → слова | `ACT_WELD_SEAM` → сварка, сварить, сварочный, шов |
| `GET /api/hdc/context?word=` | готовый блок для LLM | СЛОВО / ТОЛКОВАНИЕ / СИНСЕТЫ / ОБРАЗ (fingerprint + intent) |
| `GET /api/hdc/project?word=&bits=` | проекция 10 000 → k-бит нано-код | «река» → `827aaaf75b7f8e19` (64 бита) |
| `GET /api/hdc/project?words=a,b` | сравнение в двух геометриях | река–ручей **0.53/0.18** > река–яблоко **0.39/0.04** |
| `POST /api/hdc/stimulus` | возбудить мысль (внимание) | `{"word":"река"}` |
| `POST /api/hdc/pulse` | шаг мысли: растекание + затухание | топ: поток, водный, речной; energy 1.17 → 1.43 |
| `GET /api/hdc/pulse` | текущее состояние мысли | ticks, energy, top, hot, changed |

---

## 4. Кто подключён к общему языку

| Орган | Как говорит общим языком | Статус |
|---|---|---|
| **Пульс** (`autonomous_lifelong_pulse`) | такт №11: `semantic_tick()` + событие `semantic_pulse` с `intent` в O2 | ✅ живёт |
| **Предметное ядро** (`cortex`, TernaryHDC 10k) | мост `bridge` (слово→символ) и `symbol` (символ→слово) — в обе стороны | ✅ |
| **4D ДРАКОН** (`drakon4d_communicator`) | `semantic_hash` узла дерева = общий 64-битный intent (вместо md5) | ✅ |
| **nano_lingua** | `semantic_intent` текста из общего слоя (вместо случайного вектора) | ✅ |
| **Языковые модели (Садовник, :18091)** | `/api/hdc/context` — готовый образный контекст | ⏳ ждёт старта SLM |
| nano_allies, vernadsky, mycelium | свои форматы | следующие подъезды |

---

## 5. Как проверить самому

```bash
# здоровье (ожидается: проблем = 0)
matryoshka4/runtime/health.sh

# живой контур
curl -s 'localhost:8003/api/hdc/status'
curl -s 'localhost:8003/api/hdc/meaning?word=вода'
curl -s 'localhost:8003/api/hdc/bridge?word=сварка'
curl -s 'localhost:8003/api/hdc/symbol?sym=ACT_WELD_SEAM'
curl -sG 'localhost:8003/api/hdc/context' --data-urlencode 'word=сварка'
curl -s 'localhost:8003/api/hdc/project?words=река,ручей,яблоко'

# живая мысль
curl -s -X POST localhost:8003/api/hdc/stimulus -H 'Content-Type: application/json' -d '{"word":"река"}'
curl -s -X POST localhost:8003/api/hdc/pulse
# → energy > 0, топ: поток/водный/речной, intent: 16 hex

# события в шине (OpenObserve)
curl -s -X POST localhost:5080/api/default/_search -H 'Content-Type: application/json' \
  -d '{"query":{"sql":"SELECT heartbeat, energy, intent FROM semantic_pulse ORDER BY _timestamp DESC LIMIT 3"}}'
```

**Тесты**: `python3 matryoshka4/organism/test_hdc_semantic_space.py` → **28/28 OK** (~2 с).

---

## 6. Данные и цифры

| Что | Значение |
|---|---|
| Размерность | **10 000** (±1, float32/int8), побитово совместимо с Colab-ноутбуком |
| Леммы | 180 481 |
| Ассоциативные связи | 527 979 |
| Синсеты RuWordNet | 59 905 (гиперонимы 149 448) |
| Толкования | 87 710 |
| Проекция по умолчанию | 64 бита (16 hex), блочный sign-mean пулинг по ауре |
| Затухание мысли | 0.72 за такт, внимание держится ~60 с (exp-спад) |
| Данные | `matryoshka4/data/dict/hdc/` — 115 МБ (в .gitignore) |

---

## 7. Где лежит код

| Файл | Что внутри |
|---|---|
| `matryoshka4/organism/hdc_semantic_space.py` | слой: hv/encode, данные, мосты, живая мысль, проекция, все маршруты |
| `matryoshka4/organism/test_hdc_semantic_space.py` | 28 тестов |
| `matryoshka4/organism/neural_mesh.py` | регистрация `hdc_bp` |
| `matryoshka4/organism/autonomous_lifelong_pulse.py` | шаг 11 такта: semantic_tick → O2 |
| `matryoshka4/organism/drakon4d_communicator.py` | `_node_intent()` — общий intent узлов 4D |
| `matryoshka4/organism/nano_lingua.py` | `_common_intent()` — semantic_intent текстов |
| `matryoshka4/notebooks/dict_pipeline.ipynb` | Colab: словарь 300k → HDC, hit@1 150/150 |

**Коммиты**: `ec872c6` слой · `bc3107d` fix nearest/similar · `dfacdb8` мост ·
`4905e6f` живой слой · `7f9bc7e` проекция+намерения · `d232480` закрепление ·
`687f2c9` слияние PR #83 в `main`.

---

## 8. Связи с другими документами

- **4D Д-РА-КОН** (`docs/library/4D-ДРАКОН-ОБЩИЙ-ЯЗЫК-ОБЩЕНИЯ-И-БОЛЬШОЕ-ДЕРЕВО-ПРОЕКТА.md`) —
  координаты (X, Y, Z, t) для пространства и движения; документ Д-РА-КОН прямо называет
  «HDC 10k» разумным языком («РА»). Следующий шаг: образ получает координату в объёме.
- **СТЫКОВКА-МОДУЛЕЙ-ОБЩЕЕ-ДОСТОЯНИЕ.md** — план шини событий; `semantic_pulse` стал
  первым живым потоком в O2.
- **Ноутбук `dict_pipeline.ipynb`** — источник данных и эталон побитового соответствия.
