# Fingerprint исходной heightmap для natural layers

**Статус:** SHA-256 исходной PNG-карты высот включён в артефакты природных слоёв и проверяется обоими downstream readers.

## Правило идентичности источника

Размер 1200×1200 и dtype uint16 подтверждают совместимость формы, но не происхождение данных. Два разных heightmap могут иметь одинаковый размер и формат. Поэтому writer вычисляет SHA-256 точных байтов входного файла до генерации слоёв.

Поле: `source_heightmap_sha256`.

Хеш записывается в JSON внутри NPZ member `raster_metadata`, metadata `derived-rivers.geojson`, `natural-layers-qa.json` и metadata `spatial-annotations.geojson`. Каноническая структура `raster_grid` не меняется: fingerprint хранится рядом с ней.

## Reader checks

- `build_spatial_annotations.py` вычисляет SHA-256 того же `--heightmap`, который использует для высотных расчётов, и сверяет с NPZ до чтения масок.
- `tools/ci/validate_spatial_annotations.py` проверяет наличие исходной heightmap и сверяет digest NPZ и output GeoJSON с текущим PNG.

## Helpers и тесты

В `raster_contract.py` добавлены `sha256_file(path)`, `validate_source_fingerprint(metadata, expected_sha256)` и `metadata_json(source_heightmap_sha256)`. В `test_raster_contract.py` добавлено 5 тестов: известный SHA-256, совпадение, несовпадение, отсутствующий/неверный digest и сериализация fingerprint. Всего 24 уникальных тестовых метода.

## Ограничения

Хешируется точный PNG-файл, поэтому изменение кодирования/метаданных PNG меняет fingerprint; это намеренно фиксирует конкретный source artifact. Hash не доказывает корректность алгоритма. Другие входы (outline, atlas, пороги) пока не входят в fingerprint; следующим уровнем должен стать generation manifest. Старые NPZ без fingerprint необходимо пересобрать. Геометрия, пороги и алгоритмы генерации не менялись; Minecraft origin/scale остаются unset.

## Проверка

Исходники writer, обоих readers, общего контракта и тестов повторно прочитаны из GitHub. Проверено наличие hash в NPZ/GeoJSON/QA, сверки в readers и 24 уникальных тестовых методов. Полный unittest, worldgen build и GitHub Actions не подтверждены.
