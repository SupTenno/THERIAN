# Аудит CI surface-first: реальные гарантии и ложноположительные проверки

**Статус:** статический аудит workflow и вызываемых скриптов; GitHub Actions не запускался в рамках этого аудита.  
**Исходники:** .github/workflows/surface-first-validation.yml, ветка world/surface-first-rebuild.

## 1. Критические несоответствия целевой платформе

Workflow экспортирует мир для Java Edition 26.3 и запускает Java 25. Это отдельный экспериментальный артефакт, не проверка целевой серверной платформы проекта THERIAN — Paper 1.21.11 / Java 21.

Успешное прохождение такого workflow не доказывает совместимость с Paper 1.21.11, biome registry, DataVersion или Java 21. Pipeline должен маркировать результат как Java 26.3 prototype. Проверка целевой платформы должна быть отдельным job на Paper 1.21.11 и Java 21. Нельзя просто заменить версию в текущем workflow: Amulet translation, registry и metadata могут отличаться.

## 2. Ложноположительная проверка drainage coverage

Workflow проверяет land_cells == drained_cells. Но drained_cells вычисляется как count(parent >= 0) + outlet_cells, где outlet_cells = count(land & (parent < 0)). Это повторный подсчёт двух классов значений parent, а не независимая проверка корректности стока.

В producer уже есть более содержательные признаки: uphill_flow_violations, all_land_cells_have_drainage, outlet count и visited count внутри Priority-Flood. CI должен проверять каждый land cell: либо outlet seed, либо parent — соседняя land cell, parent входит в drainage tree и filled elevation удовлетворяет условию стока.

## 3. QA validator heightmap может упасть до отчёта

validate_surface_first_heightmap.py:
- проверяет shape, но при неверном dtype лишь добавляет error и продолжает;
- не проверяет, что land и ocean masks непустые;
- не валидирует Feature/Polygon, кольцо и координаты outline;
- при пустом land/ocean array вызывает min/max/percentile на пустом массиве;
- slope только печатает и не участвует в acceptance.

Пустые маски должны давать понятный FAIL до статистики. Неверный dtype должен прекращать расчёты. Контур должен валидироваться до rasterization. Slope пока оставить diagnostic, пока не согласованы gameplay thresholds.

## 4. Недостаточная проверка natural layers

Workflow проверяет только aggregate values: river_cells >= 5000, river_segments > 0, tree_candidates >= 1000, accepted_lakes > 0, пять регионов и сумму land_share.

Не проверяется:
- shape/dtype/range всех NPZ arrays;
- отсутствие river/lake overlap;
- river/lake masks subset land;
- tree mask subset land и исключение water;
- species code согласован с tree mask;
- region_weights нормированы и finite;
- parent pointers локальны и ведут в drainage tree;
- biome_code принадлежит mapping exporter;
- маски и heightmap относятся к одной версии/seed.

Aggregate thresholds могут пропустить повреждённые массивы, если итоговые количества достаточно велики.

## 5. Workflow не вызывает отдельные unit tests

Pipeline компилирует шесть скриптов и выполняет полный generation run. Это integration smoke test, но нет отдельного набора unit tests на synthetic arrays: Priority-Flood edge cases, empty masks, NPZ schema invariants, chunk indexing/negative Y, mixed land/sea biome patch, tree safe margin, malformed route geometry.

Compile success не проверяет runtime semantics. Полный 1200×1200 run не заменяет узкие тесты алгоритмов.

## 6. Exporter job: ограничения проверки

- Amulet API smoke проверяет создание Chunk, 3D biome section и palette, но не write/readback block indexing на отрицательных Y.
- Workflow проверяет server jar через SHA-1 из официального manifest, но Java 25 не соответствует целевому Java 21.
- Validator допускает 9000 chunks вместо точных 10 000.
- Не проверяется spawn metadata после команды setworldspawn.
- Отчёт exporter создаётся до spawn update, а финальный QA report не объединяется с ним.
- Нет fault-injection проверки staging/recovery.

## 7. Рекомендуемый порядок исправления

1. Развести prototype Java 26.3 и целевой Paper 1.21.11 / Java 21 в документации и статусах.
2. Исправить ложноположительную drainage coverage assertion.
3. Добавить строгий preflight outline/heightmap и empty-mask checks.
4. Добавить отдельный NPZ invariant validator с synthetic fixtures.
5. Добавить unit tests через unittest/pytest для Priority-Flood, raster validation и chunk/biome mapping.
6. Ужесточить world readback: точное множество 10 000 chunk coords, spawn metadata, negative Y samples.
7. Добавить failure recovery test для staging export.
8. Только после этого считать CI полноценным acceptance gate.

## 8. Вывод

Текущий workflow полезен как prototype integration pipeline: генерирует данные, строит природные слои, экспортирует Java 26.3 save и выполняет ограниченный Amulet readback. Но он не является доказательством готовности THERIAN под Paper 1.21.11 / Java 21. Часть assertions слаба или избыточна, unit tests отсутствуют, а NPZ invariants проверяются недостаточно глубоко.

Исходный workflow и чужие скрипты не изменялись. Это аудит; реальный запуск CI не выполнялся.
