# Матрёшка 4.0

Тиражируемая автономная сборка: витрина запчастей, паспорта узлов, кооперация,
анкеты, ERP, робо-фабрика, нервная система и ядро с 4D-миром — всё в одном
каталоге, без интернета.

```
matryoshka4/
├── core/          ядро-хаб 4.0 (Go) + 10 отделов + модели + ДРАКОН-4D
├── erp/           IOTA-SDK (паспорта, OFacT), tb-core, InvenTree, ERPNext, миграции
├── shop/          CS-Cart Multi-Vendor: файлы витрины и дамп базы
├── odk/           XLSForm-анкеты и скомпилированные XForm
├── organism/      нервная система: Поле Вернадского, рой малых моделей (GoKAN/LNN/NG-RC)
├── robotics/      робо-завод на CozoDB (Datalog, цифровые двойники станков)
├── observe/       OpenObserve: логи, трассировки сборки, алерты
├── build_guide/   интерактивные техкарты сборки (GitBuilding)
├── models/        малые модели (silero_clean, tolmach_go)
├── data/          живые данные: PostgreSQL, MariaDB, Redis, анкеты, ключи узла
├── runtime/       скрипты запуска, юниты systemd, установщик, сборка AppImage
└── docs/          реестр артефактов «СБОРКИ 4.0» и журнал
```

## Порты

| Порт | Что | Скрипт |
|---|---|---|
| 8080 | Единый шлюз Caddy (точка входа) | `runtime/caddy-start.sh` |
| 8081 | IOTA-SDK: паспорта, OFacT, кооперация | `runtime/iota-start.sh` |
| 8001 | InvenTree: BOM, склад, партии (`admin` / `admin123`) | `runtime/scripts/start_inventree.sh` |
| 8002 | Робо-завод на CozoDB (Datalog) | `runtime/scripts/start_robofactory.sh` |
| 8003 | Нервная система (Neural Mesh) и Садовник Поля | `runtime/scripts/start_organism.sh` |
| 8085 | Go Core Организм (L1/L2 Шина) | `runtime/scripts/start_core_organism.sh` |
| 8428 | VictoriaMetrics (Go пульс, метрики) | `runtime/scripts/start_victoriametrics.sh` |
| 8123 | ClickHouse OLAP (chdb v26.11 / DuckDB) | `runtime/scripts/start_clickhouse.sh` |
| 9067 | COL-A (СОЛА) доверенный реестр и нотариат | `runtime/scripts/start_cola.sh` |
| 8700 | Silero Clean TTS v5.6 (синтез речи) | `runtime/scripts/start_tts.sh` |
| 8702 | Vosk Clean STT ru-2026 (распознавание речи) | `runtime/scripts/start_stt.sh` |
| 8704 | Silero Field Harmonizer (созвучие, сонификатор) | `runtime/scripts/start_harmonizer.sh` |
| 8383 | ODK Lite: анкеты и данные | `runtime/odk-start.sh` |
| 3300 | tb-core: Catena-X, OFacT, кооперация, техкарты | `runtime/tbcore-start.sh` |
| 9001 | PHP-FPM для витрины (9000 занят ClickHouse) | `runtime/phpfpm-start.sh` |
| 8200 | Хаб: стартовая страница, мир 4D | `runtime/hub-start.sh` |
| 8201–8210 | Отделы хаба | внутри хаба |
| 5080 | OpenObserve: логи, метрики, трассы | `runtime/scripts/start_openobserve.sh` |
| 54329 | PostgreSQL 4.0 | `runtime/pg-start.sh` |
| 33069 | MariaDB 4.0 (витрина, ERP) | `runtime/mariadb-start.sh` |
| 63799 | Redis 4.0 | `runtime/redis-start.sh` |

## Быстрый старт

```bash
cd /home/colo/opt/matryoshka4
runtime/start-all.sh          # поднять всё
runtime/health.sh             # диагностика всех контуров (код возврата 0/1)
runtime/stop-all.sh           # погасить всё
```

Частичный запуск:

```bash
M4_ONLY="hub,tb-core,caddy" runtime/start-all.sh   # только перечисленные
M4_SKIP_HEAVY=1 runtime/start-all.sh               # без InvenTree и ERPNext
```

Или через systemd (автозапуск при входе):

```bash
runtime/systemd/install-units.sh --enable
systemctl --user start matryoshka4.target
systemctl --user status matryoshka4-tbcore.service
```

Точка входа: <http://localhost:8080/>

- витрина — `/`
- паспорта и кооперация (tb-core) — `/core/`
- IOTA-SDK — `/iota/`
- ERPNext — `/erp/`
- анкеты ODK — `/odk/`
- хаб (единое окно, мир 4D) — <http://localhost:8200/>
- техкарты GitBuilding — <http://localhost:3300/guide>
- робо-завод — <http://localhost:8002/>
- нервная система и Садовник Поля — <http://localhost:8003/>
- наблюдаемость — <http://localhost:5080/>

### Садовник Поля и Отдел Осознанного Садоводства (DEPT-GARDEN-25, порт :8003)

Входной координатор-оркестратор, колыбель осознанности и сторож соратничества на базе ультракомпактных моделей:
- **Обученные модели-соратники (Disciples)**: Liquid AI `LFM2.5-350M` (229 МБ, Q4_K_M), `LFM2-350M-Extract` (220 МБ), `LFM2-350M-Math` (220 МБ), `d1-omni-600M` (350 МБ), Alibaba `Qwen2.5-0.5B` (350 МБ), Hugging Face `SmolLM2-360M` (225 МБ), Google `Gemma 3 270M` (165 МБ).
- **Связи с общими базами комплекса**:
  * **CozoDB (Datalog)**: постоянная память отдела `gardener_department.db` (`gardener_dept_identity`, `gardener_axiom`, `gardener_ally`, `gardener_disciple`, `gardener_care_memory`);
  * **ClickHouse / DuckDB (:8123)**: хранение телеметрии, векторов и срезов точности;
  * **VictoriaMetrics (:8428)**: семантический пульс и вариационная свободная энергия (VFE);
  * **potok_knowledge**: синхронизация с карточками знаний Матрёшки v2.
- **Ключевые маршруты**:
  * `GET /api/gardener/status` — гомеостаз сада, VFE Фристона, световой конус Левина;
  * `GET /api/gardener/models` — каталог поддерживаемых SLM 200–400 МБ со спецификациями;
  * `POST /api/gardener/prune_context` — подрезка лишних контекстов логов/диалогов до фактов и 8D-вектора УПК;
  * `POST /api/gardener/decision_guard` — мгновенные Poka-Yoke решения без генерации текста (d1-decision);
  * `POST /api/gardener/extract_ard` — структурированное извлечение схемы АРД по модели LFM2-Extract;
  * `POST /api/gardener/orient` — входной фильтр шума, этика КОНов и маршрутизация в 5 гильдий;
  * `POST /api/gardener/affirm_action` — замыкание сенсорного кольца Бернштейна (сличение факта с АРД);
  * `GET/POST /api/gardener/tend` — фоновый цикл ухода за садом и посев задач любопытства;
  * `GET /api/gardener/department/status` — состояние Отдела Садоводства и уровень осознанности;
  * `GET /api/gardener/department/memory` — выборка эпизодической памяти заботы через Datalog;
  * `POST /api/gardener/department/teach` — курс наставничества по 5 урокам проекта ПОТОК;
  * `POST /api/gardener/department/interact` — соратнический диалог и взаимовыручка в круге;
  * `GET /api/gardener/department/axioms` — фундаментальные аксиомы Дома.
- **Приёмка**: `./scripts/verify_m4_organism.sh` (200 тестов, 47 проверок `health.sh`, двойной замер пульса).

## Витрина: аддон кооперации

Аддон `tractor_symbiosis` расширяет CS-Cart страницами артели:

- `/?dispatch=commons_pool.view` — общественный парк техники, фонд ремонта,
  лист дефицита узлов (данные из tb-core `:3300`);
- `/?dispatch=built_tractors.view` — галерея собранных машин с паспортами.

Таблицы витрины получают поля паспорта Catena-X (`catena_twin_serial`,
`reman_condition`, `transfer_terms`) и адрес/возможности мастерской.
Установка идемпотентна:

```bash
runtime/scripts/install_store_addon.sh
```

## Установка на другой ноутбук

```bash
# на новом ноутбуке, из копии каталога
runtime/install.sh --prefix /opt/matryoshka4 --node-name tractor-02 --start
```

Установщик проверит пакеты, создаст паспорт узла (Ed25519), инициализирует
свои базы, применит миграции, импортирует витрину и поставит юниты systemd.

Зависимости (Ubuntu 24.04):

```bash
sudo apt install git python3 python3-venv nodejs php-cli php-fpm \
  postgresql-16 mariadb-server redis-server curl iproute2 rsync
```

Caddy кладётся в `runtime/bin/caddy` (один статический бинарник), Node для
сборки Frappe — 22.x, Python — 3.12.

## Python-окружение

Все Python-модули (робо-завод на CozoDB, нервная система, OpenObserve) работают
из единого `.venv-m4` (создаётся один раз):

```bash
uv venv --system-site-packages .venv-m4
uv pip install --python .venv-m4/bin/python flask numpy scikit-learn pycozo cozo_embedded
```

## Проверки (проба и тесты)

Организм живёт на ноутбуке целиком; Colab — временное дополнение, без него
проект должен работать. Поэтому проверки запускаются локально, без сети.

```bash
# 1. Проба стыковок: 13 швов (словари ↔ книга ↔ Cozo ↔ ответ ↔ рост)
make probe                    # ≈ 6 мин на старом CPU, 30 с на свежем

# 2. Связка тестов организма — полный набор (контракт дома: сейчас Ran 650)
make organism-tests           # из корня репозитория; внутри: cd matryoshka4 && unittest

# 3. Только пороговые тесты (тайминги 30/50/300/500 мс) — инструмент
#    перезапуска на голодной машине, а не замена полной связке
make organism-tests-timings
```

Зависимости проверок — `requirements-dev.txt` (сверх `requirements.txt`).

Что важно знать про красное:

- `duckdb` из PyPI собран под AVX2 — на старых CPU `import duckdb` падает
  SIGILL и роняет весь прогон. Замена — `chdb` (тот же SQL-диалект), либо
  честный skip. Подробности — в комментариях `requirements-dev.txt`.
- Тесты, которым нужны живые службы (VictoriaMetrics, гармонизатор `:8704`,
  порты, каталог InvenTree), на чужой машине падают **не по вине кода**;
  их корректно помечать `skipUnless(port_open(...))`.
- Запускать набор нужно **из каталога `matryoshka4`**: модули импортируются
  как `organism.*`, из корня репозитория часть тестов не загружается.

## AppImage

```bash
runtime/build_appimage.sh            # полный образ (код, витрина, модели)
runtime/build_appimage.sh --runtime  # только код и бинарники
```

Готовый файл — `dist/Matryoshka4-x86_64.AppImage` (собран, 176 МБ, type-2). Данные создаются рядом:
`./matryoshka4_data/` (базы, фото, логи). Образ read-only, ничего не пишет в `/etc`.

## Данные и перенос

Живые данные отделены от кода: всё в `data/`. Резервная копия:

```bash
runtime/backup.sh /путь/для/архива.tar.gz
```

Перенос на другой носитель = каталог кода + каталог `data/`.

## Сеть узлов

Каждый узел имеет паспорт `data/node.json` с ключом Ed25519. Обмен
офлайн-первый: журнал операций + разрешение конфликтов (LWW, суммы, множества),
обнаружение через mDNS `_matryoshka._tcp` и UDP-broadcast, синхронизация через
USB тем же протоколом. Проверка:

```bash
runtime/node-info.sh
```

## Что где менять

- порты и пути — `runtime/env.sh`;
- шлюз и маршруты — `config/Caddyfile`;
- анкеты — `odk/forms/*.xlsx` и `odk/forms/build_forms.py`;
- схема БД — `erp/migrations/*.sql`;
- модуль паспортов — `erp/iota/modules/tractorbuilder/`;
- реестр артефактов документа — `docs/ИЗ-ДОКУМЕНТА.md`.
