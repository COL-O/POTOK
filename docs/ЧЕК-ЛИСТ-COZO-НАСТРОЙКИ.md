# ЧЕК-ЛИСТ: настройки и вторичные индексы CozoDB (ОТВЕТ-5, часть 6, вариант «а»)

_Итоговый чек-лист для оппонента по советам специалиста (сообщение:
`docs/notes/ОТВЕТ-5-ПРОПРИОЦЕПЦИЯ-СХЕМА-ТЕЛА-ЧАСТЬ-6.md`, PR #186).
Все пункты проверены live в этом репозитории2026-12-14._

## Статус-таблица (совет → что сделано)

| # | Совет специалиста | Проверка live | Статус в проекте |
|---|---|---|---|
|1| Порядок ключей `=>` решает всё; обратный поиск — покрывающий индекс `::index create coord_lattice:by_axis { axis_id, parent_id, node_id }` | Синтаксис принят live; повторное создание падает «уже есть»; **нюанс**: запрос обязан биндингить все проецируемые поля (`?[parent_id, node_id] := *coord_lattice{axis_id: $a, parent_id, node_id}`), иначе «unbound» | ✅ **ВСТАВЛЕН** в `ensure_schema` обеих баз (`_BY_AXIS_INDEX`); тест `test_by_axis_index_created` |
|2| HNSW: m=16–24, ef_construction=64–100 (m=64/ef=200 раздувают) | У нас уже был `coord_lattice:macro_idx` — dim3, **m=32, ef_construction=100**, filter=ROOT | ✅ в допустимой зоне (ef на границе нормы, m чуть выше24); при следующем пересоздании индекса выровнять до m=24/ef=80 — сейчас пересоздавать без выгоды не будем |
|3| Батчи `:put` 1000–5000 строк (по1 строке = ACID на каждый) | `BATCH_SIZE = 1000` | ✅ уже в диапазоне |
|4| Validity (Time Travel) не ставить на часто обновляемые таблицы (`living_edge`, `system_modules`) | Validity **только в coord_lattice** (правило A5); `living_edge`, `self_body_map` — без | ✅ уже исполнено (A5) |
|5| Ограничитель глубины в рекурсивных правилах (`depth < 6`) | `belief_immune` — max_depth=6 ✓; **`world_positions` был БЕЗ ограничителя и БЕЗ склейки `parent_id == node_id`** (произведение множеств — на depth-1 данных не всплывало) | ✅ **ПОЧИНЕНО**: `depth ≤ 10` + явная склейка; координаты цепочки теперь точные (node_k.x = k+1); тест `test_world_positions_depth_guard` |
|6| sqlite — worldview (копирование одним файлом), rocksdb — tech (объёмы, HNSW) | rocksdb-бэкенд **доступен в окружении** (live: создал/записал/прочитал) | ✅ `tech_universe(backend="rocksdb")` по умолчанию + тихий fallback на sqlite (`HoloUniverse.backend`); worldview остаётся sqlite; путь `data/cozo/tech_domain` (папка LSM, в git не входит) |
|7| Datalog: Semi-Naive + Magic Sets, HNSW в Rust поверх KV, big-endian-ключи | Консистентно с документацией Cozo 0.7.x | ℹ️ принято к сведению (не требовало правок) |

## Как это выглядит в коде

```python
# holo_universe.py
_BY_AXIS_INDEX = "::index create coord_lattice:by_axis { axis_id, parent_id, node_id }"
# в конце ensure_schema: self._try(_BY_AXIS_INDEX)

# поиск «все узлы со свойством» (поля биндим явно — иначе unbound):
"?[parent_id, node_id] := *coord_lattice{axis_id: $a, parent_id, node_id}"

# tech_domain.py
tech_universe()  # backend="rocksdb" по умолчанию, fallback → sqlite
```

## Решения, принятые вместе с чек-листом

- **m=32/ef=100 не трогаем**: индекс фильтрованный (только ROOT-узлы, десятки строк) — выгода от m=24 измерима нулём; пересоздание = миграция без причины. Зафиксировано в таблице.
- **rocksdb только для tech**: worldview на sqlite (бэкап одним файлом — как советуют создатели).
- **Что НЕ входит в чек-лист** (ждёт отдельного слова): Datalog-диспетчер system_modules (наш NCP — по оценке), парсер техдоков в tech-полушарие, переименование living.db → worldview_core.db.

## Проверки

- Suite: `test_holo_universe` (22), `test_tech_domain` (11) — в общей сумме suite OK.
- Пробирник: `tech-hemispheres` на новом бэкенде.
