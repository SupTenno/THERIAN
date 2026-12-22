# Аудит целостности входных данных heightmap → natural layers → world exporter

**Статус:** статический анализ трёх скриптов из ветки `world/surface-first-rebuild`. Никакие raster artifacts не пересоздавались.

## 1. Проверка контрактов высот

Фактический producer surface-first найден: `tools/worldgen/generate_surface_first_heightmap.py`. Он задаёт `MIN_HEIGHT=-100.0`, `MAX_HEIGHT=150.0`; consumer decoders в natural layers/exporter используют тот же диапазон. Это корректное соответствие.

Отдельный legacy generator `tools/worldgen/generate_heightmap.py`:
- `MIN_HEIGHT=-150.0`;
- `MAX_HEIGHT=220.0`;
- encode: `(height - MIN_HEIGHT) / (MAX_HEIGHT - MIN_HEIGHT) * 65535`;
- metadata decode: `-150 + gray/65535*370`.

Его диапазон `[-150,220]` не совместим с consumer decoder `-100 + gray/65535*250`, но этот legacy output path не используется в surface-first workflow. Поэтому mismatch существует только между двумя разными генераторами/профилями; это не дефект фактической surface-first цепочки.

В фактическом surface-first producer `generate_surface_first_heightmap.py` encode использует `[-100,150]`, metadata записывает те же границы и формулу, а consumers decode тем же диапазоном. Формулы согласованы.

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

- Legacy generator пишет `build/therian-heightmap-16bit.png` с encoding `[-150,220]`.
- Surface-first generator пишет `build/surface-first/therian-surface-first-heightmap-16bit.png` с encoding `[-100,150]`.
- Natural layers default path указывает на surface-first artifact; exporter принимает explicit CLI path.

Это два разных versioned profiles. Не передавать legacy PNG в surface-first consumers: shape/dtype совпадут, но декодирование даст неправильные высоты.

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

Реальные surface-first producer artifacts и metadata не запускались и не проверялись. Поэтому surface-first producer найден, его encode/decode contract согласован. Риск остаётся на границе CLI: exporter не сверяет metadata профиля и может принять legacy PNG той же формы/dtype. Источники и карты не менялись.
