# THERIAN — единые контракты данных

**Статус:** реестр текущих форматов и обязательных требований к интеграции. Поля, помеченные как «требуется», нельзя считать уже реализованными.

## 1. Общие правила

- Все постоянные идентификаторы — namespaced IDs вида `namespace:path`; отображаемое имя не является ключом.
- Каждый persisted format имеет версию схемы/формата.
- Числовые координаты всегда сопровождаются явным пространством координат и origin.
- Producer и consumer должны иметь совместные тестовые fixtures.
- Неизвестная версия, несовпадающий fingerprint, неверный размер или координатное переполнение приводят к отказу, а не к молчаливой подстановке значения.
- Не добавлять дублирующий формат, если существующий может быть расширен с явной версией.

## 2. Terrain bundle — THERIAN1 v1

**Владелец:** `tools/worldgen/export_terrain_bundle.py` (producer), `plugins/therian-worldgen` (consumer).

Бинарный формат big-endian:

| Часть | Размер | Поля |
|---|---:|---|
| Header | 44 bytes | magic `THERIAN1`, width, height, seaLevel, minY, maxY, originX, originZ, spawnX, spawnZ |
| Cell | 8 bytes | ground:int16, water:int16, biome:uint8, flags:uint8, tree_species:uint8, reserved:uint8 |

Header struct: `>8sIIiiiiiii`. Cell layout: `>i2, >i2, u1, u1, u1, u1`.

Flags v1:
- `1` — land;
- `2` — water;
- `4` — river;
- `8` — lake;
- `16` — tree.

No-water sentinel: `-32768`. Biome code domain: 0–8. Tree species: 0 означает отсутствие species; кандидату с `FLAG_TREE` требуется ненулевой код.

Порядок ячеек — строки Z, внутри строки X; каждая ячейка соответствует одной блоковой колонке. Размер тела файла должен равняться `width * height * 8`. Не добавлять поля в header/cell без новой версии формата и обновления обоих сторон.

## 3. Bundle manifest и integrity sidecar

Exporter создаёт JSON manifest с форматом/версией, SHA-256, resolution, `coordinate_system=LOCAL_XZ`, `world_origin`, статусом origin, sea level, вертикальным диапазоном, spawn candidate и feature counts.

Рядом создаётся sidecar `terrain.bundle.sha256` с одной строкой:

```text
<64 lowercase hex SHA-256><two spaces>terrain.bundle
```

Java runtime проверяет sidecar и сверяет digest с содержимым bundle на том же открытом file descriptor. JSON manifest — build/QA metadata; не предполагать, что Java loader читает его как runtime source of truth, пока consumer не реализован и не покрыт тестом.

## 4. Координаты

Канонические пространства:

- `LOCAL_XZ`: целочисленные индексы ячеек raster, X вправо/на восток, Z вниз/на юг. Допустимы `0 <= x < width`, `0 <= z < height`.
- `MINECRAFT_BLOCK_XZ`: целочисленные координаты блоковых колонок Minecraft.
- Преобразование: `world_x = origin_x + local_x`, `world_z = origin_z + local_z`; обратное — вычитание origin.
- Для центра ячейки прибавить 0.5 к X и Z только на этапе перевода в позицию/Location.
- Все сложения и вычитания должны проверяться на signed 32-bit overflow.
- Bundle origin — offset для размещения, не глобальная координата континента или лора.

Существующий exporter manifest уже маркирует `LOCAL_XZ` и local-only origin. Более полный coordinate contract находится в отдельной интеграционной ветке PR #113; до его принятия это обязательное направление, но не основание менять бинарный THERIAN1 v1.

## 5. Natural-layer NPZ

**Владелец:** `tools/worldgen/build_natural_layers.py`; downstream consumer — exporter и settlement adapter.

Exporter требует массивы одинаковой двумерной формы:

- `land`, `height`, `filled_height`;
- `river_mask`, `lake_mask`, `biome_code`;
- `tree_mask`, `tree_species`;
- `river_centerline`, `flow_accumulation`.

Spatial annotations дополнительно используют `region_id`. Числовые массивы должны быть конечными и иметь проверяемые dtype/range. NPZ читается с `allow_pickle=False`; pickle objects запрещены.

Settlement adapter импортирует `build_cells()` из exporter, поэтому семантика terrain cells не дублируется.

## 6. Spatial annotations

**Владелец:** `tools/worldgen/build_spatial_annotations.py`.

Текущий output — GeoJSON FeatureCollection с типами аннотаций, stable IDs, region references, scores и координатами raster. Аннотации описывают кандидатов/границы/маршруты, а не размещённые Minecraft blocks.

Для downstream интеграции требуется:
- `coordinate_system=LOCAL_XZ`;
- версия coordinate contract;
- raster dimensions и origin;
- fingerprint точного source terrain/layers;
- явный status объекта (`candidate_only`, `proposed`, `approved` и т.п.).

Не повышать `candidate_only` или `proposed` до утверждённого игрового объекта автоматически.

## 7. Settlement plan

**Владельцы:** `tools/worldgen/settlements/` для выбора площадки/маршрута; `tools/worldgen/structures/plan_settlement.py` для раскладки схем внутри выбранной площадки.

Текущий planner output использует `schema_version=3` и включает `site_id`, `type`, `center`, `center_world`, `public_square`, `placements`, `rejected_candidates`, `roads`, `flood_risk_assessment`, `source_terrain`, `coordinate_contract_version`, `coordinate_system`, `target_world_key` и `qa`. Версия 2 добавила tri-state оценку затопления (`unknown`, `screened`, `at_risk`); версия 3 добавила fingerprint и однозначное разделение LOCAL_XZ/MINECRAFT_BLOCK_XZ.

Это не один и тот же этап:
- site planner отвечает за terrain suitability, footprint, water/road routing;
- structure planner отвечает за размещение конкретных building archetypes и дорожных соединений внутри участка.

Вход site JSON обязан объявлять `coordinate_contract_version=1` и `coordinate_system=MINECRAFT_BLOCK_XZ`. Выходной план хранит локальные координаты в `x/z`, а исходные мировые значения — отдельно в `world_x/world_z`; то же правило действует для центра, дорог и мостов. Источник содержит SHA-256 точного NPZ, resolution, origin, coordinate contract и requested bounds. План остаётся `candidate_only`; runtime placement выключен до появления проверенного Paper consumer и target-world binding.

Bundle v1 не содержит flood-risk field. Поэтому settlement adapter выставляет `unknown`, а не `false`. По умолчанию неизвестная оценка блокирует размещение; явный override разрешает только provisional candidate и сохраняет `requires_flood_review=true`. Это не заменяет гидрологическую оценку.

Входной JSON CLI объявляет `coordinate_contract_version=1` и `coordinate_system=MINECRAFT_BLOCK_XZ`; центр и bounds интерпретируются в Minecraft block coordinates. Выход переводит все координаты в `LOCAL_XZ` и сохраняет соответствующие world values рядом. Все rejected candidate coordinates также имеют обе формы. Fingerprint берётся с NPZ потоковым SHA-256; requested bounds должны целиком помещаться в raster, а центр — находиться внутри окна. План остаётся `candidate_only`, runtime placement явно выключен. Перед передачей другому модулю его проверяет `tools/worldgen/settlements/validate_settlement_plan.py`; validator сверяет coordinate pairs, bounds, placement IDs, flood review gates и при передаче `--layers` — SHA-256 исходного NPZ.

До реализации Paper placement consumer план не может запускаться на вставку. Будущий consumer обязан дополнительно проверить target-world UUID/identity, совпадение source fingerprint с загруженным terrain bundle, schema/contract version, полные X/Y/Z bounds и повторное выполнение по placement ledger..

Текущий plan JSON не следует подавать в Paper Structures как готовую команду вставки: такого consumer пока нет. Не выдавать QA флаги планировщика за доказательство физической вставки.

## 8. Structure assets

**Владелец:** `world-generation/structures/catalog/` и `tools/worldgen/structures/build_library.py`.

- Формат runtime schematics: Sponge `.schem` (v2).
- Build manifest индексирует IDs, размеры и происхождение ассетов.
- Каталог schematics является единственным источником доступных строительных archetypes.
- Python planner ссылается на стабильные IDs, а не на отображаемые имена файлов.
- WorldEdit 7.3.19 читает schematics на Paper 1.21.11; это опциональная серверная зависимость.

## 9. Player profile

**Владелец:** THERIAN Core.

- Ключ записи — UUID игрока, имя не является ключом.
- Текущая расширенная модель содержит level, experience, strength, vitality, agility, intelligence, learnedSkills и weaponMastery.
- Skill/weapon IDs — namespaced IDs.
- Текущая ProfileStorage schema version — 2; v1 загружается с пустыми skill/mastery коллекциями, следующая успешная запись сохраняет v2.
- Хранилище — properties-файл на UUID с backup и атомарной публикацией; файловый I/O выполняется вне Paper main thread.

Любое добавление полей требует новой schema version, теста миграции vN → vN+1 и проверки восстановления из backup.

## 10. Запреты на скрытые контракты

- Не передавать большие terrain arrays через Bukkit plugin messaging.
- Не читать чужие файлы конфигурации как неформальный API.
- Не хранить вторую копию level/experience/skills в GUI или боевом сервисе.
- Не считать resource pack источником авторитетного ID предмета.
- Не считать JSON manifest runtime источником истины, если consumer читает бинарный bundle.
- Не запускать settlement paste, пока fingerprint/origin/target-world gate не реализован.
