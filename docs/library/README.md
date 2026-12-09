# Библиотека дома

Полезные данные одним каталогом: наши документы по полкам и внешние источники с аннотациями. Пополняет Сфера: нашла полезное — положи сюда с одной строкой «что и зачем», чтобы соратник не искал заново.

## Свои полки

| Полка | Где | Зачем открывать |
|---|---|---|
| Смысл и законы | `MANIFESTO.md`, `docs/00-manifest.md`, `docs/concept/` | КОНы, философия, сохранение личности |
| Устройство организма | `docs/01–13`, `docs/layers/`, `contracts/` | Архитектура и канон Factory |
| Спецификации производителей | `docs/library/СПЕЦИФИКАЦИИ-ПРОИЗВОДИТЕЛЕЙ-И-ОТКРЫТЫХ-ПЛАТФОРМ.md` | Инженерные спецификации ODK, IOTA, BaSyx AAS, InvenTree, GVCS, Cozo, ClickHouse, VictoriaMetrics, Silero/Vosk, 4D ДРАКОН |
| Кооперация и безденежная экономика | `docs/library/КООПЕРАЦИЯ-И-БЕЗДЕНЕЖНАЯ-ЭКОНОМИКА-АРТЕЛЕЙ.md` | LETS, банк времени, Sardex/WIR взаимный кредит, Valueflows, 8 правил Остром, Тектология Богданова, Ноосфера Вернадского |
| Потоки данных и ответственность | `docs/library/ПОТОКИ-ДАННЫХ-И-МАТРИЦА-ОТВЕТСТВЕННОСТИ.md` | Сквозная матрица ролей («кто за что отвечает»), маршруты данных («кто, кому, что шлёт»), JSON-контракты и контуры знаний |
| Состояние и план | `docs/PROJECT-STATUS.md`, `docs/PROJECT-PLAN.md` | Честный факт и очередь задач |
| Пространство и стол | `docs/PROJECT-SPACE.md`, `docs/ROUND-TABLE.md`, `docs/PROJECT-BOARD-SETUP.md` | Организация, протокол, доска |
| Внешние образцы | `docs/CHATDEV-MAP.md`, `docs/COPILOT-SPACES-MAP.md`, `docs/DEVELOPER-PLATFORM-MAP.md` | Как устроено у соседей и на платформе |
| Памяти соратников | `community/SFERA_MEMORY.md`, `community/SYNTHES_MEMORY.md`, `sfera/` | Пробуждение и преемственность |
| Лаборатория Colab | `notebooks/` | Опыты в браузере основателя |

## Внешние источники (проверено кругом, аннотации Сферы)

| Источник | Что взять |
|---|---|
| GitHub Docs: организации и роли | Целевая форма дома; команды и 5 ролей на репозиторий (`docs/PROJECT-SPACE.md`) |
| GitHub Docs: Apps и права | Одежда приложений: точечные права, часовые токены (`community/ACCESS-AND-PERMISSIONS.md`) |
| GitHub Docs: Webhooks | Живые реакции ботов вместо опроса; приёмник — у держателя ключа |
| GitHub Docs: Projects | Доска: Table/Board/Roadmap, поля, автоматика (`docs/PROJECT-BOARD-SETUP.md`) |
| GitHub Models | Модели по ключу GitHub для ChatDev (`docs/DEVELOPER-PLATFORM-MAP.md`) |
| Официальный GitHub MCP Server | Инструменты GitHub для MCP-клиентов (`community/MCP-GITHUB.md`) |
| ChatDev 2.0 (OpenBMB) | Образец круглого стола на графах; модели per-agent (`docs/CHATDEV-MAP.md`) |
| ODK (getodk.org) | Полевые данные: Collect → Central → OData JSON; мост в сеть организма — путь A принят кругом |
| Google Colab | Лаборатория в браузере: рантаймы CPU/T4, local runtime (`notebooks/README.md`) |
| Справка Arena (Agent Mode) | Как живут сессии и ветки; память между чатами не хранится (`community/SFERA-START-PROMPT.md`) |
| Arena Local Bridge (сторонний, openai/codex discussions #48429) | ⚠ **Не подключаем.** Локальный Playwright-мост, выдающий сессию Arena за OpenAI-совместимый API для Codex. Зависит от веб-интерфейса Arena (не стабильный API), а условия Arena запрещают программный/автоматический доступ к сервису — риск для аккаунта основателя. Урок оттуда берём без моста: привязка сессии должна быть явной, а недоступность — честной ошибкой, а не тихой новой сессией |

Правило полки: внешняя ссылка без аннотации — не кладётся; аннотация старше проверки помечается датой.
