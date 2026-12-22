# Аудит согласованности индексов natural regions между producer и annotations

**Статус:** статическая проверка контрактов двух скриптов; исходники не менялись.

## 1. Два независимых источника порядка

В `build_natural_layers.py` кортеж `REGIONS` задаёт индексы `region_id`:
0. REG-NORTH-FORESTS
1. REG-EAST-HIGHLANDS
2. REG-WEST-VALLEYS
3. REG-CENTRAL-PLAINS
4. REG-SOUTH-COAST

В `build_spatial_annotations.py` список `regions` строится из порядка features в GeoJSON atlas, затем индекс берётся через `region_ids.index(rid)`.

В текущем atlas v0.2 порядок совпадает с REGIONS. Поэтому на текущем файле индексы согласованы.

## 2. Скрытая зависимость

Annotations не читает таблицу соответствия из NPZ/metadata и не сверяет фактический порядок producer. Если редактор переставит natural_region features в GeoJSON, код продолжит выполняться, но маска каждого ID будет сопоставлена не тому индексу `region_id`.

Пример: если поменять местами REG-WEST-VALLEYS и REG-EAST-HIGHLANDS в atlas, `mask=data["region_id"]==region_ids.index(rid)` начнёт выбирать не те raster cells. В результате:
- кандидаты поселений получат неправильный region_id;
- settlement options будут опубликованы под неверными ID;
- dungeon/exploration candidates могут быть привязаны к неверному региону;
- ошибки не обязательно вызовут исключение.

Это ложноположительный сценарий: скрипт успешно завершится, но пространственная семантика будет неверной.

## 3. Второй риск: дубли и пропущенные IDs

Producer ищет каждый ожидаемый ID через `next(...)`, но не проверяет дублирующиеся features с одинаковым ID и неверный тип geometry. Annotations формирует список всех features типа natural_region без строгой проверки точного набора пяти ID.

Нужны preconditions:
- точный набор пяти уникальных IDs;
- geometry Polygon и валидное замкнутое кольцо;
- явный `region_id_by_feature_id` из общей константы/metadata;
- экспорт producer metadata с таблицей code→region ID;
- consumer сверяет mapping и отклоняет несовпадение до любых annotations.

## 4. Приёмочные тесты

1. Текущий atlas order: пять IDs совпадают с producer mapping.
2. Перестановка features в atlas не меняет spatial annotations.
3. Дубликат natural_region ID даёт понятный FAIL.
4. Неизвестный/отсутствующий ID даёт FAIL до raster read.
5. Неверный geometry type или незамкнутое кольцо отклоняется.
6. NPZ mapping metadata не совпадает с consumer mapping — pipeline останавливается, не создавая candidate output.

## 5. Ограничения

Сейчас порядок atlas v0.2 совпадает с REGIONS, поэтому активного mismatch не обнаружено. Риск — хрупкая связь двух независимых списков. Никакие данные и скрипты не менялись; тест с перестановкой выполняется только как описанный acceptance case, не как запущенный unit test.
