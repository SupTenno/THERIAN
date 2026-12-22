# Аудит метаданных мира, spawn и reopen QA

**Статус:** статический аудит exporter, validator и workflow; Minecraft server/Amulet не запускались.  
**Исходная ветка:** `world/surface-first-rebuild`; документ в исследовательской ветке.

## 1. Цепочка создания мира

Workflow:
1. Запускает официальный Java 26.3 server jar с `level-name=template`.
2. Создаёт чистый шаблон и проверяет `template/level.dat`.
3. Экспортёр копирует шаблон в `build/THERIAN`, удаляет старые Overworld chunks и записывает новые.
4. Workflow меняет `level-name=THERIAN` и запускает сервер повторно.
5. Через команду `setworldspawn` устанавливает точку спавна.
6. Validator открывает сохранение через Amulet, проверяет платформу, число чанков и несколько блоков.
7. Папка упаковывается в ZIP.

## 2. Что подтверждено

- Шаблон создаётся официальным сервером Java 26.3; workflow проверяет наличие level.dat.
- Exporter проверяет Java platform и наличие Amulet translation для 26.3.
- Workflow переименовывает level-name в THERIAN и задаёт spawn через серверную команду после экспорта.
- Validator проверяет наличие level.dat и открывает мир повторно через Amulet.
- Проверка чанков использует порог >=9000, тогда как экспортный расчёт ожидает 10 000. Это smoke threshold, а не точное подтверждение полного покрытия.
- В отчёте validator честно указывает `first_person_verified=false`.

## 3. Замечания

### 3.1. Spawn не входит в readback assertions

Workflow устанавливает spawn командой `setworldspawn`, но `validate_java_world.py` не читает spawn из level.dat и не проверяет:
- координаты spawn совпадают с выбранным settlement opportunity;
- spawn block и блоки над ним безопасны;
- точка находится на суше, не в river/lake и не внутри дерева;
- позиция находится в экспортированном chunk и не попадает на край/воду.

Следовательно, факт успешного выполнения server command не равен подтверждению корректного spawn. Добавить readback spawn position и локальную проверку колонны блоков/безопасной площадки. Не выводить spawn из центра карты.

### 3.2. Validator проверяет только минимум 9000 чанков

Ожидаемое число чанков — 10 000. Условие `len(chunks) < 9000` допускает отсутствие до 1000 чанков (10%) и всё равно продолжает QA. При этом экспортёр создаёт полный прямоугольный диапазон чанков. Проверять точное множество ожидаемых координат, не только порог количества:
- cx, cz от -12 до 87 включительно;
- 100×100 = 10 000;
- отсутствие пропусков и неожиданных extra chunks, если они не разрешены.

### 3.3. Readback water/tree tests падают неинформативно при пустых масках

Validator сразу обращается к первому элементу:
- `np.argwhere(river_mask & ~lake_mask)[0]`;
- `np.argwhere(lake_mask)[0]`;
- `np.argwhere(tree_mask)[0]`.

Если маска пустая, будет IndexError. Workflow раньше проверяет минимальные пороги для river/lake/tree, но standalone validator должен сообщать, какой слой пуст и что это нарушение precondition. Также проверять, что формы всех natural arrays совпадают с heightmap.

### 3.4. Выбор контрольных точек недостаточно строгий

Land sample берётся из candidate list, если рядом нет деревьев, но нет проверки, что координата:
- всё ещё попадает в land mask;
- не является river/lake cell;
- не находится на steep slope;
- имеет безопасные два блока над поверхностью.

Если annotations отсутствуют или не содержат settlement opportunities, выбирается средний элемент np.argwhere(land), который не гарантирует ровную/безопасную точку. Ocean sample фиксирован на (10,600); по draft outline v0.3 эта точка находится вне полигона, но валидатор не проверяет это условие явно.

### 3.5. Не проверяется согласованность world metadata с целевой конфигурацией

Validator проверяет platform java и Amulet translation 26.3, но не читает/сверяет:
- DataVersion/Version в level.dat;
- имя мира и активный dimension;
- world min_y / height / sea level;
- spawn position и spawn angle;
- generator settings и seed;
- соответствие серверному JAR, который использовался в workflow.

Workflow создаёт Java 26.3 world, поэтому эти проверки могут подтвердить только 26.3 prototype. Они не подтверждают Paper 1.21.11 / Java 21.

### 3.6. Проверка чанков и блоков не проверяет полноту vertical sections

Проверяется число chunk coordinates и отдельные блоки. Не проверяется, что все ожидаемые секции от min_section до max_section присутствуют и сохранены; не проверяется отсутствие дыр по вертикали, water column или surface layers. Readback должен выбрать контрольные точки на разных Y, включая -64, -63, -1, 0, 1, surface-1, surface, sea level и верхние секции.

### 3.7. QA report может существовать отдельно от spawn update

Exporter записывает `therian-world-export-report.json` до workflow spawn update. Validator пишет другой QA report после spawn. Это нормально для разных стадий, но первый отчёт не отражает финальную spawn metadata. Нужно объединить отчёты или записывать отдельный `world-finalization-report` с координатами spawn, DataVersion, chunk coverage и readback status.

## 4. Геометрическая проверка hardcoded ocean point

Проверена точка `(x=10,z=600)` относительно draft outline v0.3 алгоритмом point-in-polygon: она находится вне контура, то есть ожидаемо относится к океанской части. Это подтверждает выбор точки для текущего draft outline, но не делает её универсальной при изменении карты.

## 5. Приёмочные тесты

1. Readback точного spawn XYZ и проверка safe column.
2. Exact expected chunk coordinate set (10 000 chunks).
3. Пустые river/lake/tree masks дают диагностический FAIL, не IndexError.
4. Все natural arrays имеют одинаковую shape/dtype и корректные значения.
5. Контрольные блоки на отрицательных Y, нулевой высоте, уровне моря и поверхности.
6. Сверка level.dat DataVersion, world name, dimension, seed и spawn с export report.
7. Отдельный финальный report после spawn update и повторного открытия мира.
8. Runtime проверка целевой платформы Paper 1.21.11 / Java 21 — отдельная приёмка, не вывод из Java 26.3.

## 6. Ограничения

Исходники не изменялись. Java server, Amulet, world save и Paper не запускались. Подтверждены только последовательность workflow, статические проверки validator и геометрия контрольной точки по GeoJSON.
