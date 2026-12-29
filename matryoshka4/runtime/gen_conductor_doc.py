# -*- coding: utf-8 -*-
"""Генератор `docs/ДИРИЖЁР-СБОРКИ.md` из кода (слово 25.12, №160).

Зачем: карта судеб методов жила в памяти и в двух документах, которые
разошлись. Здесь документ собирается из `method_registry.METHOD_STATUS`,
а режим `--check` говорит, устарел ли лежащий в git файл. Тест
`test_assembly_joints.py::TestConductor::test_committed_doc_matches_code`
не даёт карте разойтись с кодом молча.

    python3 matryoshka4/runtime/gen_conductor_doc.py           # перезаписать
    python3 matryoshka4/runtime/gen_conductor_doc.py --check   # сверить
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
for _p in (str(ROOT), str(ROOT / "matryoshka4"),
           str(ROOT / "matryoshka4" / "organism")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from organism import method_registry as mr  # noqa: E402

DOC = ROOT / "docs" / "ДИРИЖЁР-СБОРКИ.md"

MARK_A = "<!-- ДИРИЖЁР:НАЧАЛО (генерируется gen_conductor_doc.py) -->"
MARK_B = "<!-- ДИРИЖЁР:КОНЕЦ -->"

STATIC_HEAD = """# ДИРИЖЁР СБОРКИ — судьба каждого метода и порядок стыковки

_Слово основателя 25.12.2026 (№160): «Помоги Руслу (сборщику) собрать проект
в полноценный осмысленый организьм, он сейчас собирает всё что есть
в полноценный комплекс»._

**Таблица между маркерами ниже — вывод `method_registry.conductor_report()`.
Она генерируется скриптом `matryoshka4/runtime/gen_conductor_doc.py`
(режим `--check` сверяет файл с кодом), поэтому не может разойтись с
реальными импортами молча. Строки живут в коде
(`matryoshka4/organism/method_registry.py`, `METHOD_STATUS`) и проверяются
тестом `TestConductor::test_vacuum_modules_really_are_unimported` и пробой
Полёт.5. Правятся без пересборки организма.**

## Как читать статус

| Статус | Значение | Что с этим делать сборщику |
|---|---|---|
| **в-ответе** | метод участвует в тексте ответа чата | не трогать, беречь от регресса |
| **фон** | живёт в рантайме (neural_mesh, drakon4d, e2e-циклы), в ответ не выходит | стыковать вторым кругом |
| **этап** | место в сборке зарезервировано, вызова ещё нет | ставить в план |
| **вакуум** | не импортирован никем, кроме своих тестов | решать: стыковать или признать складом |

Владелец строки: **сборщик** — стыковать или нет решает Русло;
**основатель** — нужен выбор направления (дорого/чужое);
**агент** — работа готовая, ждёт прогона.

## Сводка и таблица судеб методов (27)

"""

STATIC_TAIL = """

Расхождение с пробой Полёт.4 («в сборке 15/27»): Полёт.4 считает методы по
живым меткам в трассе ответа, таблица — по адресам вызова. Разница одна:
**#24 «Стиль-синтез и разворачивание речи»** — `speech_unroll` вызывается из
`nature_bridge._unroll_phrase` (3 места), а `style_synth` — нет. Таблица
считает метод подключённым частично, проба — нет. Строка зафиксирована,
чтобы карта не расходилась молча.

Теперь #16/#17 дополнительно вызываются в `reasoning_vertical` только при
явном `data` в bridge/chat. Полёт.4 по обычным пяти чатам по-прежнему даёт
15/27: он не присылает замеры/примеры, поэтому это разные выборки, а не
скрытое обещание «все методы в каждого ответа».

## Порядок стыковки: что склеить первым

Ниже — оставшиеся места, где метод ещё ждёт вызова. Data-срез Tsetlin/GMDH
уже работает, но это не означает, что cortex/hypothesis_dsm тоже подключены.
Порядок по цене/полезности для осмысленности ответа, не по красоте.

| Очередь | Стык | Куда врезать | Что это даёт ответу | Цена |
|---:|---|---|---|---|
| 1 | **CFC (непрерывное время)** — `nano_cfc.py`, импортеров нет | ветка `kt == "time"` в `nature_bridge.synthesize_answer` (сейчас `operator: cfc, called=False`) | «когда / во сколько / до или после» получают сравнение дат моделью времени вместо поиска слова «дата» в чанках | низкая: модуль готов, нужен вызов + кэш |
| 2 | **Машина Тетслина** — `tsetlin_machine.py` | `cortex.py:551` (рой/кворум): сегодня там **слово** «Цетлин» в шаблоне, вызова нет; data-срез уже вызывает TM | ответ про рой станет рассуждением автоматов, а не пересказом | средняя: живой, но медленный |
| 3 | **ГМДХ/МГУА** — `gmdh_formula.py`, `mgua_exam.py` | отбор гипотез в `hypothesis_dsm.py` (смысловой ноль → формула по аналогии); GMDH уже работает в data-срезе, `mgua_exam` ещё нет | «как получается» вместо «не знаю»: формула по признакам проекта | средняя |
| 4 | **Сон-консолидация** — `sleep_consolidator.py` | цикл `autonomous_lifelong_pulse.py` или отдельный таймер | память перерабатывается между ответами; сейчас живёт только сессия | низкая для кода, средняя для риска |
| 5 | **Пчелиная пара** — `bee_nav.py` ↔ `bee_attention.py` | навигация нано-сеток в `drakon4d_runtime.py` | выбор темы вместо перебора 400 000 моделек | средняя |
| 6 | **Резервуар / WANN / BNN** | пре-фильтр потока вопросов (не ответ) | дешёвое «стоит ли идти в тяжёлый поиск» | высокая: нужны обучение и данные — владелец основатель |
| 7 | **Лексикон Шведовой–Жинкина** в словарь ответа | `nature_bridge._load_dict` (третий источник лемм) | определения с семантическими классами; сейчас в словаре 87 710 записей, многословных терминов всего 111 | средняя |

### Что НЕ надо стыковать без слова основателя

- **Порог HDC-близости как гейт честного нуля.** Замер 24.12 (note74, письмо
  сборщику 8030984279): медианы классов 0.108 против 0.010, перекрытие
  полное; при пороге 0.05 теряем 18 правильных ответов из 89.
- **Согласие модулей по шкале Ромашек (Ж ≥ 0.40).** Шкала 16Б меряет поле
  лепестков; на разнородных сигналах она даёт ноль почти всегда. Теперь это
  честно называется в `contract.verification.вердикт`, а не прячется в нуле.
- **LLM в ответ.** `llm_fallback` (№158) включается только env
  `M4_LLM_HYP_URL`, работает только после честного нуля и помечает
  «не корпус». По умолчанию выключен.

## Уже склеено сегодня (№160)

| Стык | Было | Стало | Проверка |
|---|---|---|---|
| Часы (`clock`) | «Который час?» → цитаты Ганди со словом «часов» | показание системных часов + честная пометка «не корпус» | Полёт.5, 5 тестов `TestClockJoint` |
| Точность термина | «Чёрная дыра» → дальская «дыра» в заборе | префикс «термина нет в словарях… это НЕ определение термина», поле `dict_fidelity` | 2 теста `TestTermFidelity` |
| Контракт выхода | `provenance` пустой у всех 12 ответов; уверенность читала ключ `quote_confidence`, который никто не выставляет | провенанс по факту, уверенность с названием источника числа, блок `verification` | 4 теста `TestOutputContract` |
| Дирижёр | судьбы методов жили в памяти и в двух разошедшихся документах | `METHOD_STATUS` в коде + `conductor_report()` + генератор этого документа | 5 тестов `TestConductor`, Полёт.4/Полёт.5 |
| Data-срез рассуждения | Tsetlin/GMDH были только демо и числились вакуумом | `reasoning_vertical.py`: явные observations/examples → holdout → формула/клависулы с провенансом; `explain=true` — read-only трасса | 14 тестов `test_reasoning_vertical`, батарея 89/15/0/0 |

## Как проверить самому

```bash
cd /home/user/POTOK
PYTHONPATH=/home/user/POTOK:/home/user/POTOK/matryoshka4:/home/user/POTOK/matryoshka4/organism \\
  python3 matryoshka4/runtime/preflight.py --groups flight   # ждём ✓ 5 / ✗ 0
PYTHONPATH=/home/user/POTOK:/home/user/POTOK/matryoshka4 \\
  python3 -m unittest organism.test_assembly_joints organism.test_method_registry \\
  organism.test_quote_verifier organism.test_llm_fallback organism.test_book_pipeline
python3 matryoshka4/runtime/gen_conductor_doc.py --check      # карта vs код
```

Проба Полёт.4 держит честный ноль по методам: «в сборке 15/27, стоят мимо
чата 12» — это видимая неполнота, а не ошибка теста.
"""


def generated_block() -> str:
    """Таблица + сводка, всегда из кода."""
    cnt = mr.status_counts()
    tally = "**" + ", ".join("%s — %d" % (k, v)
                             for k, v in sorted(cnt.items())) + "** из 27."
    return (MARK_A + "\n\n" + tally + "\n\n" + mr.conductor_report()
            + "\n\n" + MARK_B)


def render() -> str:
    return STATIC_HEAD + generated_block() + STATIC_TAIL


def main(argv: list) -> int:
    if "--check" in argv:
        if not DOC.exists():
            print("DOCTYPE: %s отсутствует" % DOC)
            return 1
        cur = DOC.read_text(encoding="utf-8")
        a = cur.find(MARK_A)
        b = cur.find(MARK_B)
        if a < 0 or b < 0:
            print("CHECK: в документе нет маркеров генератора")
            return 1
        old = cur[a:b + len(MARK_B)].strip()
        new = generated_block().strip()
        if old == new:
            print("CHECK ✓ карта дирижёра совпадает с кодом "
                  "(%d методов)" % len(mr.METHOD_STATUS))
            return 0
        print("CHECK ✗ карта устарела: перезапусти "
              "gen_conductor_doc.py")
        return 1
    DOC.write_text(render(), encoding="utf-8")
    print("записано: %s (%d строк)" % (DOC, len(render().split("\n"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
