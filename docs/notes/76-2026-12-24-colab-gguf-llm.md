# Note76 — сообщение №158 (24.12.2026)

## Дословно

> посмотри что в проекте уже есть , и на основе этого , и ещё на colab добавить (  Чтобы запустить нейросеть в **CPU-режиме [++Google Colab++](https://colab.research.google.com/)** (где на бесплатном тарифе доступно около **12.7 ГБ оперативной памяти** и обычно 2 виртуальных ядра процессора), **нужно использовать квантованные модели формата GGUF через библиотеку** `llama-cpp-python`. [[1](https://fastero.com/blog/colab-ram), [2](https://cleancodestack.com/llama-cpp-setup-google-collab-gguf-models/)]

> Из свежих моделей конца 2026 года на CPU лучше всего пойдет MiniCPM5-15B-A2.5B (или **Nemotron 3.5 Decision 8B**). Поскольку у MiniCPM5 активны всего 2.5 млрд параметров на токен, процессор будет генерировать текст заметно быстрее )

## Разбор

Слово на реализацию: посмотреть LLM-связное в проекте и добавить:
1) запуск LLM в Colab CPU через llama-cpp-python + GGUF (по тексту);
2) подключение к нашему LLM-фолбэку (только hypothesis, статус llm,
без провенанса «из книг» — условия из письма Русло №156).

## Что в проекте уже было (инвентарь LLM-связного, 24.12)

1. **`gardener_gateway.SLMAdapter`** (715 строк) — клиент llama-server:
   `/health` + `/completion` (llama.cpp API), env `M4_GARDENER_SLM_URL`
   (:18091/:8004), таймаут2с, детерминированный фолбэк. Подключён к
   gardener-роутам (`/api/gardener/*` в drakon4d_runtime), **но НЕ к чат-пути**.
2. **Go-карусель GGUF** (`model_carousel.go`): 6 ролей с готовыми путями
   `/opt/society/models/*.gguf` (LFM2.5-350M → LFM2.5-1.2B, RamEstMB260–1010);
   `col_model.go` — запрос «идёт прямо в её llama-server» (грамматика JSON).
3. **Colab-ноутбуки** уже есть: `notebooks/potok-colab`, `pritok-shtab`
   (llama), `pritok-colab`, `odk-colab-proba` и др. — туннельного паттерна нет.

## Что добавлено (№158, по слову «добавить»)

1. **`matryoshka4/organism/llm_fallback.py`** — LLM-фолбэк чата строго по
   канону (правила → словари → книги → честный ноль → LLM):
   - **только `status=="hypothesis"`** → иначе не вызывается (quote/inventory/
     cortex/dict/law не подменяются — условие1 письма Русло №156);
   - при ответе модели: `status="llm"`, текст `[LLM <model>, не корпус] …`
     (условие2), **провенанса «из книг» нет** (условие3);
   - по умолчанию **ВЫКЛЮЧЕН** (нет env `M4_LLM_HYP_URL` — поведение не
     меняется; батарея89/15/0/0 стабильна);
   - env: `M4_LLM_HYP_URL` (OpenAI-совместимый REST, `/v1/chat/completions`),
     `M4_LLM_HYP_MODEL`, `M4_LLM_HYP_TIMEOUT` (8с — Colab CPU медленный);
   - любая ошибка сети/формата → честный `hypothesis` остаётся.
2. **Врезка в `synthesize_answer`** (после гейтов, перед `return out`):
   llm-шаг + синхронизация `contract.status/answer` при переходе в llm.
3. **`notebooks/colab-llm-gguf.ipynb`** (6 ячеек, валидный JSON):
   Colab CPU (~12.7 ГБ, 2 vCPU) → `llama-cpp-python[server]` → GGUF с HF
   (по тексту №158: **MiniCPM5-15B-A2.5B** — активных2.5B на токен, быстрее;
   **Nemotron 3.5 Decision 8B**; запас из карусели: LFM2.5-1.2B) → сервер
   :8004 → туннель **cloudflared** (без токена) → URL → `M4_LLM_HYP_URL`
   на сервере проекта. Проверка живого ответа в ноутбуке.
4. **Тесты `test_llm_fallback.py` (7)**: выключен без env; не-hypothesis не
   трогаются даже с живым эндпоинтом; hypothesis→llm с маркировкой и без
   «из книг»; мёртвый эндпоинт → честный ноль; prompt честности; хук моста.

## Прогоны

- `test_llm_fallback` 7/7, ядро моста+реестр 44/44, `test_book_pipeline`
  36/36, ядро чата/моста/смежные 103/103 — **190 OK**;
- батарея104: **89/15/0/0 стабильно** (env пуст → фолбэк молчит).
