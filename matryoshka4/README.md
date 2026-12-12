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
| 8700 | Голосовой узел (канон): Silero TTS `/v1/tts`, Vosk STT `/v1/stt` | `voice-service` (общесистемный) |
| 8701 | Silero Clean TTS v5.6 (совместимый второй узел, 48 кГц) | `runtime/scripts/start_tts.sh` |
| 8702 | Слух (канон): Vosk small-ru, `POST /v1/stt` | `voice-input` (общесистемный) |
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

## Голосовой контур: один голос и один слух на узел

Голос — общая служба машины, а не собственность одного каталога. Канон на узле:

| Служба | Порт | Что делает |
|---|---|---|
| `voice-service` | 8700 | единый голосовой узел: `GET /v1/health`, `POST /v1/tts` (WAV), `POST /v1/stt` |
| `silero-tts` | 8701 | Silero v5.6 (Baya, Aidar, Kseniya, Xenia, Eugene), `GET /v1/tts` |
| `voice-input` | 8702 | слух Vosk small-ru: `GET /health`, `POST /v1/stt` |

Правила, которые проект соблюдает сам:

1. **Один порт — один процесс.** `runtime/scripts/start_tts.sh` и `start_stt.sh`
   при занятом порте выходят с кодом 0 и не запускают дубль. Иначе systemd
   крутит `auto-restart` каждые 2 секунды, а проверка по порту этого не замечает.
2. **`install-units.sh` не ставит дубли.** Если в системе уже есть
   `voice-service.service`, `silero-tts.service` или `voice-input.service`, юниты
   `matryoshka4-tts`/`matryoshka4-stt` пропускаются и не попадают в
   `matryoshka4.target`. На чистой машине (без общего голоса) они создаются.
3. **health.sh видит тихие аварии.** `runtime/health.sh` проверяет не только порты,
   но и состояние юнитов голоса и список петель `activating/auto-restart`.

Проверка круга «озвучка → слух»:

```bash
curl -s -o /tmp/v.wav -X POST http://127.0.0.1:8700/v1/tts \
  -H 'Content-Type: application/json' -d '{"text":"проверка голоса","speaker":"baya"}'
curl -s -X POST http://127.0.0.1:8702/v1/stt \
  -H 'Content-Type: audio/wav' --data-binary @/tmp/v.wav
```

## Отдел настроек Организма

Живые настройки комплекса — не файлы на удачу, а отдел с белым списком ключей:
`GET /api/organism/settings`, `POST /api/organism/settings`,
`GET /api/organism/settings/schema`. Хранилище — `data/settings.json`.

- **Изменяемые (6):** интервал пульса, профиль визуализации, язык, тема,
  `voice.speaker`, `voice.emotion`, `voice.muted`.
- **Только просмотр (19):** порты служб и адреса. Они берутся из окружения
  (`M4_PORT_*`, `M4_*_URL`) и перезапускаются вместе с юнитом; у адресов есть
  запасные значения, поэтому интерфейс не получает `null`
  (например, `observe.victoria_url` → `http://127.0.0.1:8428`).
- Выбор голоса в голосовом пульте сохраняется в `data/settings.json`
  и восстанавливается при перезагрузке страницы.

Тесты: `python organism/test_settings_department.py` (20 проверок).

## Единое окно Хаба и мосты к службам

Хаб (`:8200`) — страница, а службы живут на других портах. Браузер режет
прямые запросы между origin'ами, поэтому в Хабе есть два моста:

| Префикс Хаба | Куда | Зачем |
|---|---|---|
| `/m4/organism/*` | `127.0.0.1:8003` | настройки, поле, гармония, симбиоз |
| `/m4/tb/*` | `127.0.0.1:3300` | паспорта, OFacT, кооперация |
| `/m4/vm/*` | `127.0.0.1:8428` | health и метрики VictoriaMetrics |
| `/m4/harmonizer/*` | `127.0.0.1:8704` | созвучие и сонификатор |
| `/api/organism/*` | `127.0.0.1:8003` | Отдел настроек |
| `/api/voice/synthesize|command|anticipate` | `127.0.0.1:8003` | голосовой пульт `voice_navigator.js` |

Собственные маршруты Хаба (`/api/voice/4d_*`, `/api/voice/stream`,
`/api/voice/health`) не перекрываются: мосты регистрируются только на точные пути.

## Что лежит в репозитории, а что — на узле

В этом репозитории публикуется **организм (Python), runtime, юниты, документация
и витрина Хаба** (`hub.html`, `index.html`, `federation.go`). Полная Go-сборка
Хаба — 61 файл (`main.go`, отделы, мосты, органы) — живёт на рабочем узле
в `/home/colo/opt/matryoshka4/core/hub` и собирается на месте:

```bash
cd core/hub
CGO_LDFLAGS=-L../../core/lib go build -o matryoshka_v4_hub .
```

Мы не выдаём витрину за полную сборку: код мостов и органов описан здесь
по факту, а не заменён заглушками.

## Нано-модули Организма (обновление 12.12.2026)

В `organism/` пришли 17 лёгких модулей (numpy-only, без GPU) и 22 blueprint'а в
`neural_mesh.py`. Каждый — самостоятельный орган с маршрутом и тестом:

| Модуль | Маршрут | Что делает |
|---|---|---|
| `nano_kan` | `/api/nano/kan` | обучаемые сплайны на связях, точная формула |
| `nano_predictor` | `/api/nano/predictor` | 16 нейронов, 3 КБ, предсказание лучше инерции |
| `nano_cfc` | `/api/nano/cfc` | закрытая форма без солвера ОДУ |
| `wave_kan` | `/api/nano/wave-kan` | волновой KAN: Fourier/Чебышёв, LUT |
| `kan_ode` | `/api/nano/kan-ode` | скрытая физика из шумного полёта |
| `hdc_binary` | `/api/nano/hdc-binary` | XOR + POPCOUNT, отпечаток 1.25 КБ |
| `tsetlin_machine` | `/api/nano/tsetlin` | правила И/ИЛИ/НЕ без градиентов |
| `reservoir_prc` | `/api/nano/reservoir` | ESN на хаосе Лоренца |
| `rns_system` | `/api/nano/rns` | остатки вместо переносов, 4-битные каналы |
| `gmdh_formula` | `/api/nano/gmdh` | рост формулы из шумных замеров |
| `cheatsheet` | `/api/nano/cheatsheet` | шпаргалка 14 архитектур лёгкого ИИ |
| `local_ai_pipeline` | `/api/nano/pipeline` | холодный 4-уровневый конвейер без GPU |
| `hierarchy` | `/api/hierarchy/status` | три уровня нервной системы с замерами |
| `flock_sim` | — | ускоренный симулятор роя, правила Бойда |
| `bee_nav` | `/api/nav/bee` | нано-хоминг по образам, 898 параметров |
| `bee_attention` | `/api/nav/bee-attention` | Attention Inception (far/near + гейты) |
| `cartograph` | `/api/route/map`, `/api/route/plan` | NetworkX-карта, A*-планы, OR-Tools логистика |

Зависимости сверх `.venv-m4`: `networkx`, `ortools` (нужны картографии).
Старт организма после обновления — около 2 минут: инициализация мицелия и
пульса. Это нормально, не петля перезапуска.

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
- живые настройки Организма — `data/settings.json` и белый список в `organism/settings_department.py`;
- голос и слух — общесистемные `voice-service` (:8700), `silero-tts` (:8701), `voice-input` (:8702); дубли в `runtime/systemd/install-units.sh` не ставятся, если канон уже есть;
- мосты страницы Хаба к службам — `core/hub/organism_proxy.go` и `core/hub/service_proxy.go`;
- шлюз и маршруты — `config/Caddyfile`;
- анкеты — `odk/forms/*.xlsx` и `odk/forms/build_forms.py`;
- схема БД — `erp/migrations/*.sql`;
- модуль паспортов — `erp/iota/modules/tractorbuilder/`;
- реестр артефактов документа — `docs/ИЗ-ДОКУМЕНТА.md`.
