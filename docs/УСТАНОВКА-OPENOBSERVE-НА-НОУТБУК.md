# Установка настоящего OpenObserve на ноутбук — гайд для сборщика

> **ПЕРЕД УСТАНОВКОЙ:** прочитай `docs/БРИФИНГ-ДЛЯ-СБОРЩИКА-14-12-2026.md` —
> что сделано сегодня, что ставишь, как устроена новая система координат и
> какие решения намеренные (чтобы не считать их ошибкой и не переделывать
> под своё понимание проекта).

Готово к установке по слову основателя (14.12.2026). Делает **сборщик**,
вопросы и тексты ошибок — мне (консультации). Все мои наработки уже слиты в
`main` (PR #187–#191).

## Что и зачем

Сейчас в репозитории есть **совместимый сервер O2** (`matryoshka4/observe/
server.py`) — он работает в рабочей среде разработки. На ноутбуке ставим
**настоящий OpenObserve** (Rust-движок, настоящий VRL, Parquet, все
«Рабочие процессы» из документации). Задача — переключить проект на него,
сохранив всю уже собранную связку:

```
опрос84 модулей → справочник module_map → конвейеры обогащения
живые события → алерт → webhook → рефлекс-приёмник (:8099) → модуль → O2
пробы и suite → события в O2 (видно здоровье проекта)
```

## Шаг 0. Перед стартом

- [ ] Порт **5080 свободен**: клон (`observe/server.py`) на ноутбуке **не
      запускать** — иначе конфликт. Если запущен: `pkill -f observe/server.py`.
- [ ] Есть `python3` и этот репозиторий.
- [ ] Два варианта постановки O2: **бинарь** (как уже ставил Русло в
      `~/openobserve`) или **Docker**. Выбрать один.

## Шаг 1. Поставить настоящий OpenObserve

### Вариант A — бинарь (проще всего, как у Русло)

1. Скачать с официальной страницы: <https://openobserve.ai/downloads/>
   (Linux x86_64). Если ошибка `GLIBC_2.27 not found` — взять вариант
   `musl` (`*-linux-musl.tar.gz`).
2. Распаковать, например в `~/openobserve`:
   ```bash
   chmod +x openobserve
   ```
3. Запустить (пароль — **свой**, правила: 8–128 символов, есть
   строчная, заглавная, цифра и спецсимвол — иначе O2 не стартует):
   ```bash
   ZO_ROOT_USER_EMAIL="root@example.com" \
   ZO_ROOT_USER_PASSWORD="<ПАРОЛЬ>" \
   ZO_DATA_DIR="$HOME/openobserve/data" \
   ./openobserve
   ```
   Логин в вебе: `http://localhost:5080`.

### Вариант B — Docker (из официальной документации)

```bash
docker run -d --name openobserve \
  -v $PWD/o2-data:/data -e ZO_DATA_DIR="/data" \
  -p 5080:5080 \
  -e ZO_ROOT_USER_EMAIL="root@example.com" \
  -e ZO_ROOT_USER_PASSWORD="<ПАРОЛЬ>" \
  gallery.ecr.aws/zinclabs/openobserve:latest
```

(В официальных доках для примера используется образ Enterprise на
`o2cr.ai` — для проекта берём **OSS** `gallery.ecr.aws/zinclabs/openobserve`;
при проблемах логина ECR — раздел Troubleshooting на
<https://openobserve.ai/docs/getting-started/>.)

### Проверка

- [ ] `http://localhost:5080` открывается, логин проходит.
- [ ] `curl -s http://localhost:5080/healthz` → `{"status":"ok"}`.

## Шаг 2. Ключи для проекта (авторизация)

Настоящий O2 требует авторизацию API. Наш проект уже это умеет — все
клиенты (`symbiosis`, `feed`, `export_module_map`, `run_suite.sh`, `okno`)
читают **один и тот же секрет**:

1. Файл `~/.config/domovoy/secrets/openobserve-root.txt` (уже положен
   Русло, chmod 600) — **первая строка: email, вторая: пароль**.
   Или переменные окружения `O2_EMAIL` / `O2_PASSWORD` (имеют приоритет).
2. Файл `matryoshka4/observe/install/o2.env.example` — образец окружения
   для systemd/автозапуска.

- [ ] Проверка: `curl -u "$(head -1 ~/.config/domovoy/secrets/openobserve-root.txt):$(sed -n 2p ~/.config/domovoy/secrets/openobserve-root.txt)" http://localhost:5080/api/default/streams` → список потоков.

## Шаг 3. Перенос конфигурации (всё, что уже собрано в рабочей среде)

### 3.1 Справочник опроса84 → Enrichment Table `module_map`

```bash
cd <репозиторий>
python3 -m matryoshka4.observe.export_module_map          # сразу в O2
# или вручную:
python3 -m matryoshka4.observe.export_module_map --dry > /tmp/module_map.csv
```

Если API загрузки настоящего O2 отвечает ошибкой (у него допустим
multipart-формат — отличие от нашего) — загрузить CSV руками в вебе:
**Data → Enrichment Tables → Upload → `module_map.csv`** (имя таблицы
ровно `module_map`).

- [ ] В вебе видна таблица `module_map` на **84 строки**.

### 3.2 Функция обогащения `mark_module` (настоящий VRL)

Цель: каждое событие `organism_events` получает `module_family`,
`module_purpose`, `module_trigger` из `module_map`.

**Важно:** тело, которое работает на совместимом сервере, — наш VRL-диалект,
в настоящем O2 оно может не разобраться. Собирать в
**Pipelines → Functions → Create function**, тело (настоящий VRL,
проверить на машине; при ошибке разбора — прислать текст ошибки мне,
дам точный синтаксис `enrich` для вашей версии):

```vrl
.module_family = enrich("module_map", .module, "family")
.module_purpose = enrich("module_map", .module, "purpose")
.module_trigger = enrich("module_map", .module, "trigger_condition")
```

Запасной путь (если `enrich` в Function недоступен): обогащение на
запросе — в SQL/поиске через enrichment, либо узлом Enrichment в
конвейере (см. <https://openobserve.ai/docs/user-guide/data-processing/enrichment-tables/enrichment/>).

### 3.3 Три конвейера (Pipelines → Create pipeline)

Собрать в **визуальном редакторе** (надёжнее, чем curl — API-форматы
версий различаются). Рецепты:

| # | Имя | Тип | Источник | Узлы |
|---|---|---|---|---|
| 1 | обогащение событий картой модулей | Real-time | stream `organism_events` | Function `mark_module` → Destination: тот же `organism_events` (оставить маршрут «назад в источник», иначе события отсеются!) |
| 2 | ошибки к диспетчеру | Real-time | stream `organism_events` | Condition: `severity_lc` in `error`,`critical` → Destination stream: `module_alerts` → Destination remote: `http://127.0.0.1:8099/reflex/dispatch` (Remote в real-time доступен; в Enterprise — и в scheduled) |
| 3 | ночной свод по модулям | Scheduled | Query: `SELECT module, kind, COUNT(*) AS cnt FROM organism_events GROUP BY module, kind` | расписание 24 часа → Destination stream: `daily_module_facts` |

Особенности настоящего O2 (из документации):
- Condition требует **схему потока** — убедиться, что в `organism_events`
  поля определены (создать поток с полями или дать схему образцом);
- у real-time **по умолчанию маршрут обратно в источник** — не удалять,
  иначе несовпавшие события теряются;
- Enrichment Tables как назначение — только у scheduled.

- [ ] Конвейер 1: тестовое событие с `module=polyphonic_biocenosis`
      → в поиске видны `module_family=холобионт` и триггер.
- [ ] Конвейер 3: «Run» вручную → в `daily_module_facts` строки.

### 3.4 Алерты → webhook (рефлексы; «Actions» в O2 удалены — это нормально)

**Alerts → Create alert** (или Destination):

| Код | Поток | Условие | Назначение (webhook) | Кулдаун |
|---|---|---|---|---|
| `ALERT-SLEEP-DUE` | `daily_module_facts` | `cnt > 0` | `http://127.0.0.1:8099/reflex/dispatch` | 3600 с |
| `ALERT-PULSE-CHECK` | `organism_events` | `module = pulse` | `http://127.0.0.1:8099/reflex/dispatch` | 600 с |

- [ ] Прогнать конвейер 3 → алерт `ALERT-SLEEP-DUE` сработал (журнал
      срабатываний), приёмник ответил 200.

### 3.5 Рефлекс-приёмник (Python, :8099)

```bash
# одноразово:
python3 matryoshka4/observe/reflex.py

# постоянно (systemd --user) — файл install/reflex.service:
cp matryoshka4/observe/install/reflex.service ~/.config/systemd/user/
# поправить WorkingDirectory под путь репозитория на ноутбуке
systemctl --user daemon-reload
systemctl --user enable --now reflex
```

- [ ] `curl -s http://127.0.0.1:8099/healthz` → `{"service":"o2-reflex",...}`.
- [ ] `curl -s -X POST http://127.0.0.1:8099/reflex/symbiosis/get_unified_pulse`
      → `"ok": true` (вызов реального модуля).

## Шаг 4. Фиды и регулярные события

- [ ] `o2_feed.timer` (события Домового, метрики) — как ставил Русло:
      `systemctl --user status o2-feed.timer`.
- [ ] Пробы: `cd matryoshka4 && python3 -m organism.probe_harness`
      → в O2 события `module=probe` (итог21/21).
- [ ] Suite: `cd matryoshka4 && ./run_suite.sh 600`
      → в O2 событие `module=suite, rc=0`.
- [ ] История клон-сервера (`matryoshka4/data/openobserve/openobserve.db`)
      в новый O2 **не переносится** — это логи прошлых дней; при желании
      перенести — скажите, дам скрипт.

## Шаг 5. Итоговый чек-лист (можно одним скриптом)

```bash
bash matryoshka4/observe/install/check_install.sh
```

Скрипт проверит: healthz, авторизацию, потоки, `module_map`, конвейеры,
алерты, приёмник, последние события проб/suite — и напечатает ✓/✗ по
каждому пункту.

## Известные отличия и ловушки (честно)

1. **Actions (Python-скрипты в O2) удалены** из апстрима (окт. 2026) —
   рефлексы делаем алертами→webhook, это работает в OSS.
2. **Наш VRL-диалект не переносится as-is** — настоящий VRL другой;
   функции пересобираются в UI, при ошибках разбора — консультация.
3. **Remote-назачение в Scheduled — Enterprise**; в нашем рецепте scheduled
   пишет в поток, webhook уходит из алерта (это OSS-путь).
4. **API поиска** требует `start_time`/`end_time` — `okno.py` уже шлёт.
5. **Пароль** — по правилам иначе O2 не стартует (см. Шаг 1).
6. Версии API между релизами различаются — если curl-команда из гайда
   отвечает 404/400, собирайте тем же действием в UI и присылайте ответ —
   поправлю гайд.

## Порядок работы с консультациями

1. Сборщик проходит шаги 0–5, всё «✓».
2. Что не пошло — присылает мне: текст ошибки, ответ API (curl -i),
   скриншот формы. Я отвечаету точным действием (команда/узел/синтаксис).
3. После зелёного чек-листа — отчёт основателю.
