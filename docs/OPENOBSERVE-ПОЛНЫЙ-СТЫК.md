# OpenObserve: полный стык с проектом — рабочие процессы применены

Применено по слову основателя (14.12.2026): «полноценно соедини всё в проекте…
примени все возможности в проекте, включая Рабочие процессы».

## Что это за «OpenObserve» у нас

В репозитории — свой совместимый сервер `matryoshka4/observe/server.py`
(Flask, sqlite, порт **:5080**), API-формат — по документации OpenObserve.
Присланный специалистом обзор возможностей проверен по живой документации
(сохранён дословно: `docs/notes/СООБЩЕНИЕ-15-OPENOBSERVE-СТЫК-С-84-МОДУЛЯМИ.md`).

Поправки проверкой фактов:

| Возможность OpenObserve | Статус |
|---|---|
| Real-time pipelines (Condition → Function VRL → Destination) | ✅ документация подтверждает, **применено у нас** |
| Scheduled pipelines (SQL по расписанию → поток) | ✅ подтверждено, **применено** |
| Enrichment Tables (CSV-справочники + обогащение) | ✅ подтверждено, **применено** |
| Alerts → webhook | ✅ подтверждено (community), **применено** |
| **Actions (Python-скрипты-рефлексы)** | ❌ **удалены из OpenObserve** (issue #6901, 28.10.2026; ранее Enterprise) → у нас заменены алертами-вебхуками |
| Remote-назначение в scheduled | ⚠️ Enterprise — у нас scheduled пишет в поток, webhook из алерта |
| VRL | ⚠️ настоящий VRL — Rust; у нас **честный диалект** (см. ниже) |

## Применённые возможности (живая конфигурация на :5080)

### 1. Справочник опроса84 → Enrichment Table `module_map`
`python3 -m matryoshka4.observe.export_module_map` выгружает `organ_docs`
(tech-база, rocksdb) в CSV и грузит в O2: **84 строки** — module_id, family,
priority, purpose, trigger_condition, has_test, has_probe.

### 2. VRL-функции (диалект) — `GET/POST /api/default/functions`
Именованные трансформации. Диалект подмножества VRL: присваивания полей,
`string/int/float/downcase/upcase/trim/round/len/coalesce/now`,
`extract(.text, r"regex")`, `enrich("table", key, field)`, `del(.field)`,
вложенные поля `.a.b`. Создание проверяет тело на прогоне тестовой записи.

Живая функция `mark_module`:
```
.module_family = enrich("module_map", .module, "family")
.module_purpose = enrich("module_map", .module, "purpose")
.module_trigger = enrich("module_map", .module, "trigger_condition")
```

### 3. Real-time конвейеры («Рабочие процессы»)
Узлы последовательно: `condition` (правила eq/ne/gt/gte/lt/lte/contains/in/
regex/exists/missing, and/or) → `function` (VRL-диалект) → `destination`
(поток | remote-URL). Запись проходит конвейер ОДИН раз (маркер `_wf`),
события источника хранятся всегда; записи назначения сами проходят
обработчики своего потока (как в настоящем O2, без зацикливания).

Живые конвейеры:
1. **«обогащение событий картой модулей»** — `organism_events` + `mark_module`
   → каждое событие модуля получает `module_family/module_purpose/module_trigger`
   из опроса84 (проверено: polyphonic_biocenosis → «холобионт», триггер
   «Холобионт: 4 800 000 соратников…»).
2. **«ошибки к диспетчеру»** — condition severity_lc ∈ {error, critical} →
   поток `module_alerts` + webhook на рефлекс-приёмник.

### 4. Scheduled конвейер — «ночной свод по модулям»
`SELECT module, kind, COUNT(*) AS cnt FROM organism_events GROUP BY module, kind`
→ каждые24 ч → поток `daily_module_facts`. Запуск вручную:
`POST /api/default/pipelines/pipe_1797265098/run` (в UI — кнопка «▶ сейчас»).

### 5. Алерты → webhook → модуль («рефлексы» вместо удалённых Actions)
`POST /api/default/alerts` {stream, rules, webhook_url, cooldown_s} —
правила проверяются на каждом входящем событии; срабатывание пишется в
`_triggered_alerts` и уходит POST на `http://127.0.0.1:8099/reflex/...`.

**Рефлекс-приёмник** `matryoshka4/observe/reflex.py` (:8099):
- `POST /reflex/dispatch` — маршрутизация по `alert_id` через карту `TARGETS`;
- `POST /reflex/<module>/<func>` — прямой вызов функции модуля
  (ищет в `matryoshka4.organism.*`, затем `matryoshka4.observe.*`);
- каждый рефлекс оставляет событие `module=reflex` в `organism_events`
  (петля замыкается: O2 → модуль → O2).

Живые алерты:
- `ALERT-SLEEP-DUE` (daily_module_facts, cnt>0) → `sleep_consolidator.sleep_run` —
  **проверено вживую**: ночной свод → алерт 16:26:58 → рефлекс → sleep_run ✓;
- `ALERT-PULSE-CHECK` (module=pulse) → `symbiosis.get_unified_pulse` — ✓;
- кулдауны работают (повтор события в пределах cooldown не будит повторно).

### 6. Пробы и suite → нервная система
- `probe_harness` после прогона шлёт `run_summary` + событие на каждую пробу
  (проверено: 22 события, «21/21, failed 0» в O2);
- `run_suite.sh` по завершении шлёт `module=suite, rc, tests`
  (проверено: `rc=0, tests=756`).

### 7. UI — вкладка «⚙️ Рабочие процессы»
Список конвейеров (с кнопкой «▶ сейчас» для плановых), справочников,
функций и рефлексов — `loadWorkflows()` в `observe/ui/openobserve.html`.

## Как это связано в одно целое (а не сборище модулей)

```
опрос84 (tech-база organ_docs)
        │ export_module_map
        ▼
Enrichment Table module_map ◄──────────────┐
        │ mark_module (VRL)                │
        ▼                                  │
живые события organism_events ──realtime──►│ обогащены картой модулей
        │                                  │
        ├─condition(ошибки)──► module_alerts
        │            └──webhook──► :8099 reflex ──► функция модуля
        │                                  │            │
        └─scheduled(24ч)──► daily_module_facts         │
                         └─alert──► webhook ───────────┘
                                                  reflex-события
                                                         │
                                                         ▼
                                              organism_events (петля)
пробы и suite ───────────────────────────────────────────►┘
```

## Проверки (14.12.2026)

- suite **756 OK** (143 с, heartbeat-страж);
- пробы **21/21**, события в O2;
- живые демо: обогащение по карте ✓, ошибки → module_alerts + webhook ✓,
  ночной свод → `ALERT-SLEEP-DUE` → `sleep_run` ✓, кулдауны ✓;
- тесты `test_observe_workflows` — **10/10** (временная база, живые данные
  не затрагиваются).

## Как расширять

- **новый рефлекс**: добавить `(alert_id → (module, func))` в `TARGETS`
  reflex.py или вызвать напрямую `POST /reflex/<module>/<func>`;
- **новый конвейер**: `POST /api/default/pipelines` (схема — в
  `workflows.py`, docstring) или через UI;
- **новый справочник**: CSV → `POST /api/default/enrichment_tables`
  (или `export_module_map.py` как образец);
- **ночной режим**: frequency=24, period=hours (уже так) — планировщик O2
  проверяет срок каждые30 с.

## Ограничения (честно)

1. VRL — диалект, не полный Vector Remap Language (тот — Rust-движок);
   хватает на присваивания, приведение типов, regex-извлечение, обогащение.
2. Actions/OpenObserve удалены из апстрима — рефлексы у нас на алертах.
3. Порт :5080 — только localhost; диск/retention — как в
   `docs/ruslo-lab/openobserve-feed.md`.
4. UI-редактирование конвейеров — только создание через API (вкладка
   показывает и запускает).
