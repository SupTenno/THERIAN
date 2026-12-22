# Аудит целостности входных данных heightmap → natural layers → world exporter

**Статус:** статический анализ трёх скриптов из ветки `world/surface-first-rebuild`. Никакие raster artifacts не пересоздавались.

## 1. Проверка контракта высот

В `tools/worldgen/generate_heightmap.py`:
- `MIN_HEIGHT=-150.0`;
- `MAX_HEIGHT=220.0`;
- encode: `(height - MIN_HEIGHT) / (MAX_HEIGHT - MIN_HEIGHT) * 65535`;
- metadata decode: `-150 + gray/65535*370`.

В `tools/worldgen/build_natural_layers.py` и `tools/worldgen/export_surface_to_java_world.py`:
- decode: `-100 + gray/65535*250`.

Для одного и того же uint16 pixel значения несовместимы. Например, encoded=0 означает -150 в producer и -100 в consumers; encoded=65535 означает 220 и 150 соответственно. Среднее значение 32768 даёт примерно 35 и 25. Это подтверждённый mismatch формул.

**Важное ограничение:** natural layers по умолчанию используют другой файл `build/surface-first/therian-surface-first-heightmap-16bit.png`, тогда как старый `generate_heightmap.py` пишет `build/therian-heightmap-16bit.png`. Поэтому доказано несовпадение контракта этого генератора с consumers, но не доказано, что именно этот legacy generator создаёт текущий surface-first input. До установления реального producer нельзя вслепую менять decoder.

## 2. Отсутствует криптографическая привязка источников

Exporter принимает heightmap и outline независимо:
- проверяет размер и dtype heightmap;
- проверяет только `outline.version == "0.3"`;
- заново растеризует outline для land mask;
- не сравнивает fingerprint outline, сохранённый при генерации heightmap, с переданным outline.

Natural layers проверяют форму массивов, но не содержат обязательного source fingerprint, который exporter сверяет с heightmap/outline. Поэтому файлы одинакового размера, но разных генераций, могут пройти структурную проверку и образовать несовместимую пару.

Версия v0.3 — не content identity. Два разных GeoJSON могут иметь одну и ту же version.

## 3. Проверка outline недостаточна

Legacy heightmap generator читает `geometry.coordinates[0]` без строгой проверки:
- Feature/FeatureCollection type;
- Polygon geometry;
- достаточного числа координат;
- замкнутости кольца;
- finite numeric values;
- диапазона координат 0..1199;
- отсутствия self-intersection.

Exporter также берёт первый ring напрямую. Неверный/пустой/самопересекающийся контур может дать некорректную маску без ясной диагностики.

## 4. Разные входные профили

- Legacy generator пишет `build/therian-heightmap-16bit.png`.
- Natural layers по умолчанию читают `build/surface-first/therian-surface-first-heightmap-16bit.png`.
- Exporter требует путь heightmap от CLI, поэтому может получить любой файл, прошедший только размер/dtype.

Это не обязательно ошибка — возможно, существуют два отдельных профиля генерации. Но они не описаны как разные versioned contracts, а их параметры декодирования различаются.

## 5. Что исправить в архитектуре

1. Ввести единый heightmap metadata contract: width/height, dtype, encoding min/max, units, sea level, generator ID/version, seed, outline content SHA-256.
2. Exporter и natural layers должны читать metadata и декодировать по её min/max, а не по собственным hardcoded constants.
3. Сохранять source outline SHA-256 и rasterization convention в natural NPZ metadata.
4. Перед экспортом сверять fingerprints heightmap, outline и natural layers; mismatch — hard fail до копирования template.
5. Валидировать GeoJSON geometry, ring closure, finite values, bounds и self-intersection.
6. Добавить synthetic tests для крайних pixel values, round-trip encode/decode, altered outline с той же version, heightmap от другого seed и natural NPZ от другой карты.
7. Сохранить явное разделение legacy prototype и surface-first pipeline до подтверждения, какой producer создаёт текущий exporter input.

## 6. Приёмочные сценарии

- min pixel декодируется точно в metadata min height;
- max pixel декодируется точно в metadata max height;
- encode→decode round-trip имеет ошибку не больше половины шага квантования;
- изменённый outline при неизменной version отклоняется по hash mismatch;
- heightmap другого seed не смешивается с natural layers;
- NPZ с другой картой не проходит preflight;
- неверный geometry type, незамкнутое кольцо, NaN/Inf, out-of-bounds и self-intersection дают понятный FAIL;
- mismatch не создаёт destination world и не копирует template.

## 7. Ограничения

Реальные surface-first producer artifacts и metadata не запускались и не проверялись. Поэтому mismatch legacy decoder vs consumer decoder доказан по коду, но фактическое искажение текущего surface-first pipeline остаётся неподтверждённым до обнаружения его producer. Источники и карты не менялись.
