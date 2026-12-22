# Аудит растительности: генерация кандидатов и экспорт деревьев

**Статус:** статический аудит producer/consumer; NPZ и Minecraft save не генерировались.  
**Ветки:** исходники `world/surface-first-rebuild`, исследование — `research/rpg-server-systems`.

## 1. Цепочка данных

`build_natural_layers.py`:
- создаёт tree candidate mask;
- задаёт вид дерева по region_id;
- ограничивает кандидаты внутренней частью 16×16 chunk grid;
- сохраняет `tree_mask` и `tree_species` в NPZ.

`export_surface_to_java_world.py`:
- загружает эти массивы;
- переносит их в локальные chunk arrays [x,z];
- ставит ствол и крону;
- ограничивает размещение листьев текущим чанком.

## 2. Что согласовано

- В producer safe cells имеют локальные координаты raster modulo 16 от 3 до 12 включительно. Exporter начинает chunk window на координатах, кратных 16, поэтому остатки по модулю совпадают с chunk-local координатами.
- Максимальный радиус кроны в exporter — 2 блока. Отступ минимум 3 блока от границы должен удерживать крону внутри своего чанка.
- Виды 1/2/3 согласованы между producer и exporter: spruce/oak/birch.
- Детерминированный seed генератора и формула высоты дерева по мировым координатам позволяют воспроизводить выбор кандидатов и высоту ствола при одинаковых входах.

## 3. Найденные пробелы

### 3.1. Exporter проверяет только shape, но не значения tree layers

Валидация NPZ проверяет наличие ключей и shape для `tree_mask` и `tree_species`, но не проверяет:
- бинарность `tree_mask`;
- целочисленный тип `tree_species`;
- допустимый диапазон кодов 0..3;
- отсутствие species=0 у кандидатов с tree_mask=true;
- отсутствие ненулевого species у tree_mask=false;
- принадлежность кандидатов суше;
- исключение рек и озёр;
- safe margin от границ чанка.

Поэтому повреждённый или сформированный другим producer NPZ может пройти preflight, а exporter затем молча пропустит кандидатов с неизвестным species code.

**Требуемое исправление:** добавить общий validate_natural_layers preflight до copytree; при tree_mask=true species должен быть 1..3, вне маски — species=0; маска должна быть subset land и не пересекаться с river/lake; кандидаты должны иметь отступ не менее 3 пикселей от chunk boundary.

### 3.2. Условие safe margin существует только в producer

Exporter ограничивает листья границами текущего чанка:
`0 <= tx,tz < 16`.
Producer обеспечивает безопасное размещение через modulo [3,12], но exporter не проверяет этот инвариант. Если NPZ был создан вручную или другим скриптом, крона будет обрезана. Это особенно опасно, потому что report всё равно считает `tree_candidates_written` по полной маске и не сообщает, сколько крон было усечено.

**Требуемое исправление:** либо проверять safe margin перед экспортом и отказывать при нарушении, либо писать canopy blocks в соседние чанки через явный multi-chunk buffer. Для текущей архитектуры проще fail-fast.

### 3.3. Внутренняя часть чанка защищает только X/Z, но не окружение дерева

Кандидатная маска не проверяет, что будущая крона не пересекает соседнее дерево, реку, озеро, склон/скалу или другой объект. Exporter ставит листья только в air, поэтому часть кроны может исчезнуть внутри плотного леса или у скалы. Это не ошибка геометрии чанка, но плотность деревьев и форма лесного полога не контролируются.

**Требуемое исправление:** отдельная пост-генерационная диагностика: число кандидатов, число реально поставленных стволов, число поставленных листьев, доля блокированных canopy positions. Не менять частоту посадки без требований к плотности биома.

### 3.4. Неподтверждённые единицы и вертикальные ограничения

Высота деревьев задаётся в Minecraft blocks, а surface raster — local map units. Exporter использует `HEIGHT_SCALE=0.55`, поэтому это разные масштабы. Tree species/candidate raster переносится 1:1, а высота ствола вычисляется уже в Minecraft blocks. Документировать это разделение.

Проверка `WORLD_MIN_Y <= ty < 320` ограничивает ствол и листья, но нет отдельной проверки, что поверхность/дерево находится в допустимой высоте dimension и не попадает в потолок шаблонного мира. Реальное соответствие target world version и диапазону высот пока не подтверждено, поскольку exporter целится в Java 26.3.

## 4. Synthetic tests

1. Candidate at raster x/z modulo 16 = 3 and 12 — valid safe margin.
2. Candidate at modulo 0, 1, 2, 13, 14, 15 — exporter rejects.
3. `tree_mask=true`, species=0 — rejects.
4. `tree_mask=false`, species>0 — rejects.
5. Species outside 0..3 or float species — rejects.
6. Tree mask intersecting ocean, river or lake — rejects.
7. Canopy radius 2 around safe-margin candidate stays within chunk.
8. Deterministic species and tree height for same world coordinates and seed.
9. Count candidate trees, written trunks, placed leaves and blocked canopy positions independently.

## 5. Ограничения

Исходные файлы `world/surface-first-rebuild` не менялись. Тесты не найдены в репозитории по поисковым запросам и не запускались. Экспорт и визуальная проверка леса в Minecraft не выполнялись. Текущая проверка подтверждает только статическое соответствие chunk alignment и радиуса кроны, но не фактическое размещение.
