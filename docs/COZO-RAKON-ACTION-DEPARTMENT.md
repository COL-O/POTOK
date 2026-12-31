# Отдел CozoDB + Д-РА-КОН: действия и готовые варианты

## Статус и граница

Отдел реализован как `CozoActionDepartment` в
`matryoshka4/organism/cozo_organism_memory.py`. Он использует существующий
`CozoOrganismMemory`, `action_cortex` и `DrakonSchemaDialogueEngine`.

По умолчанию отдел использует отдельную БД
`matryoshka4/data/cozo/action_department.db`, а не живую
`consciousness.db`. Импорт модуля теперь ленивый: временные тесты не открывают
и не записывают живую память. Явный `db_path` по-прежнему позволяет изолированный
temporary CozoDB.

Поддерживаются только три режима:

- `READ` — локальное чтение Cozo или проверка структуры Д-РА-КОН;
- `SIMULATION` — Micro-JEPA rollout через `action_cortex`, без моторного
  dispatcher;
- `DRY_RUN` — подготовка команды без вызова внешнего адаптера.

Физическое исполнение не реализовано. `physical_execution=false` обязателен
во всех audit runs. Старые legacy-имитации также помечены как simulation;
их ключи сохранены только для совместимости.

## Порядок работы

1. `origin/main` синхронизирован с текущей веткой локально; PR #272 не
   мерджился.
2. В Cozo созданы relations `cozo_action_department`, `cozo_action`,
   `cozo_action_variant`, `cozo_action_run`.
3. В реестр Д-РА-КОН загружена JSON-схема
   `matryoshka4/core/drakon4d/schemes/cozo_action_department.drakon4d.json`.
   Неизвестная схема или недостаточно данных для вопроса дают `ERROR`, а не
   фолбэк к `lifetrac_assembly` и не автоматический `+1`.
4. Готовые варианты записываются только с `ready=true`, зарегистрированным
   action, допустимым режимом, trit `-1/0/+1` и provenance.
5. Обычный `POST /api/cozo/shvedova/drakon-dialogue` для Cozo-запроса также
   возвращает `action_plan`; `execute=true` разрешает только safe variant и
   создаёт audit run. По умолчанию диалог ограничивается планированием.
6. Ответ проверяется не по словам: нужны structured claim
   (`action_id`, `variant_id`, `expected_observation`) и `run_id` сохранённого
   action run. Результат `CONSISTENT_WITH_ACTION_RUN` не означает физическую
   верность; текст без этих данных получает `UNVERIFIED`.
7. Неизвестный текст не подменяется другой схемой: диалог получает
   `HONEST_ZERO`, а неизвестный SVG scheme — HTTP 404.

## API organism blueprint

Маршруты зарегистрированы через существующий `drakon4d_bp` в
`matryoshka4/organism/drakon4d_runtime.py`:

| Метод и путь | Назначение |
|---|---|
| `GET /api/cozo/action-department/status` | счётчики, режимы, safety policy |
| `GET /api/cozo/action-department/actions` | действия; optional `action_id` |
| `GET /api/cozo/action-department/variants` | варианты; optional `action_id`, `mode`, `ready_only` |
| `POST /api/cozo/action-department/plan` | планирование через `plan_only` |
| `POST /api/cozo/action-department/execute` | `READ`/`SIMULATION`/`DRY_RUN` + audit run |
| `POST /api/cozo/action-department/record` | запись готового variant |
| `POST /api/cozo/action-department/verify` | structured claim + `run_id` |
| `GET /api/cozo/action-department/runs/<run_id>` | чтение audit run |

### Обычный диалог с проверкой действия

`POST /api/cozo/shvedova/drakon-dialogue` сохраняет прежний схемный ответ,
но для Cozo-маршрута добавляет `action_plan`. Поля запроса:

```json
{
  "prompt": "Нужен отдел Cozo и готовый вариант выполнения",
  "execute": true,
  "telemetry": {"vibration_rms": 1.2}
}
```

При `execute=true` ответ содержит `action_run` со `run_id` и статусом
`SIMULATED`/`DRY_RUN`/`EXECUTED` в зависимости от variant. Для проверки ответа
повторно вызовите тот же маршрут с `answer` и `run_id`:

```json
{
  "prompt": "Нужен отдел Cozo и готовый вариант выполнения",
  "run_id": "RUN-...",
  "answer": {
    "action_id": "PRIMITIVE_IDLE_OBSERVE",
    "variant_id": "VAR-PRIMITIVE_IDLE_OBSERVE-SIMULATION",
    "expected_observation": {"mode": "SIMULATION"}
  }
}
```

`execute` по умолчанию `false`; физическое исполнение недоступно.

Пример планирования к организму (адрес подставляет оператор):

```bash
curl -X POST "http://<organism-host>:8003/api/cozo/action-department/plan" \
  -H 'Content-Type: application/json' \
  -d '{"goal":"проверить действие","telemetry":{"vibration_rms":1.2}}'
```

Пример structured claim для `/verify`:

```json
{
  "run_id": "RUN-...",
  "answer": {
    "action_id": "PRIMITIVE_IDLE_OBSERVE",
    "variant_id": "VAR-PRIMITIVE_IDLE_OBSERVE-SIMULATION",
    "expected_observation": {
      "mode": "SIMULATION",
      "prediction": {"action": "PRIMITIVE_IDLE_OBSERVE"}
    }
  }
}
```

## Проверка

```bash
PYTHONPATH=matryoshka4 python3 -m unittest \
  matryoshka4.organism.test_cozo_action_department -v
```

Тесты создают temporary CozoDB и не запускают live server. Они проверяют
persistence, zero trit, отказ physical mode, strict RA-KON, audit runs,
structured verification, обычный dialogue API и absence of motor dispatcher
call in `plan_only`. Сейчас в department suite 9 тестов. Открытый ClickHouse
процесс может выводить предупреждение о lock, но не останавливает эти тесты.
OpenObserve pipelines/webhooks не изменялись.

Дополнительно `AutonomousOrganismPulse` принимает `memory=None` для
изолированных тестов: эволюционный скачок не записывает в живую
`consciousness.db`. Финальный расширенный прогон (department, Cozo memory,
RA-KON, action cortex, cortex, ternary, autonomous pulse, gardener,
preflight, project memory) дал **83/83 OK**; контроль mtime/size всех Cozo
DB-файлов во время прогона не изменился.

Фокусный регрессионный прогон:

```bash
PYTHONPATH=matryoshka4:matryoshka4/organism python3 -m unittest \
  matryoshka4.organism.test_cozo_action_department \
  matryoshka4.organism.test_cozo_organism_memory \
  matryoshka4.organism.test_drakon_schema_dialogue \
  matryoshka4.organism.test_action_cortex \
  matryoshka4.organism.test_cortex \
  matryoshka4.organism.test_ternary_drakon4d -v
```
