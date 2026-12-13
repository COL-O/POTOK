# Хаб Матрёшки-4 — исходники

Это полный исходный код светлого Хаба (`matryoshka_v4_hub`, порт **:8200**): страницы,
прокси к службам, 4D-поле, Дракон-схема, цеха, книжный мост, наблю­даемость.

## Что здесь есть

| Путь | Что это |
|---|---|
| `*.go` | 61 модуль Хаба (`package main`) |
| `configs/` | схемы интерфейса: `col_ui.*`, `observe_ui.*`, `col_canon.json`, `ui_hints.json` |
| `neuro_carpet/` | нейро-ковёр (CfC/HDC), отдельный пакет |
| `workshops/` | контент цехов и мастерских (Дракон-схемы, CAD/SCAD, BOM) |
| `hub.html`, `index.html`, `drakon_4d.html`, `assembly_guide.html` | страницы Хаба |

## Чего здесь нет (и не должно быть)

- `native_db/` (~939 МБ) — рабочая база CozoDB;
- `lib/` (~113 МБ) — собранные C-библиотеки (libcozo);
- собранные бинарники `matryoshka_v4_hub*`;
- `observe_data/`, `bin/` — данные и артефакты.

Это данные/артефакты машины, а не исходники.

## Сборка

Хаб — отдельный Go-модуль (`module matryoshka_v3_hub`), ему нужны CGO и `libcozo`
из `github.com/cozodb/cozo-lib-go` (0.7.5).

```bash
cd matryoshka4/core/hub
# путь к собранной libcozo (на машине сборщика — ../lib)
export CGO_LDFLAGS="-L$(pwd)/../lib"
go mod download
go build -o matryoshka_v4_hub .
./matryoshka_v4_hub        # http://127.0.0.1:8200
```

Если `libcozo` ещё не собрана — возьмите её из релиза `cozo-lib-go` или соберите
из исходников CozoDB той же версии (0.7.5), затем положите `libcozo.so` в `../lib`.

## От чего зависит во время работы

Хаб — оркестрант; страницы оживают, когда подняты службы (все на `127.0.0.1`):

| Порт | Служба |
|---|---|
| 8003 | организм (Flask, пульс/кортекс/нано) |
| 8002 | Робо-завод (CozoDB) |
| 8001 | InvenTree |
| 3300 | tb-core |
| 5080 | OpenObserve |
| 8428 | VictoriaMetrics |
| 8700 / 8702 | Silero TTS / Vosk STT |
| 8704 | гармонизатор поля |

Прокси Хаба `/m4/{tb,vm,harmonizer,organism,stt,tts}` избавляет браузер от CORS:
страница с `:8200` не ходит напрямую на другие порты.

## Проверка после сборки

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8200/hub.html   # 200
curl -s http://127.0.0.1:8200/m4/organism/api/organism/settings | head -c 200
```

Живой чек-лист всего дома — `runtime/health.sh` (62 проверки).
