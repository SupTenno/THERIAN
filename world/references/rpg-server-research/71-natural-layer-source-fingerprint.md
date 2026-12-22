# Fingerprint исходной heightmap для natural layers

**Статус:** SHA-256 исходной PNG-карты высот включён в артефакты природных слоёв и проверяется обоими downstream readers.

## Правило идентичности источника

Размер 1200×1200 и dtype uint16 подтверждают совместимость формы, но не происхождение данных. Два разных heightmap могут иметь одинаковый размер и формат. Поэтому writer вычисляет SHA-256 точных байтов входного файла до генерации слоёв.

Поле:
`source_heightmap_sha256`

Хеш записывается:
- в JSON внутри NPZ member `raster_metadata`;
- в metadata `derived-rivers.geojson`;
- в `natural-layers-qa.json`;
- в metadata `spatial-annotations.geojson`.

Сама каноническая структура `raster_grid` не меняется: fingerprint источника хранится рядом с ней, а не смешивается с описанием осей и индексации.

## Reader checks

### `build_spatial_annotations.py`
Вычисляет SHA-256 того же `--heightmap`, который использует для высотных расчётов. Сверяет его с NPZ metadata до чтения рабочих масок. Несовпадение приводит к понятной ошибке.

### `tools/ci/validate_spatial_annotations.py`
Проверяет существование исходной heightmap, вычисляет её SHA-256, сверяет с NPZ и output GeoJSON. CI не примет spatial annotations, рассчитанные на другом heightmap, даже если размеры всех массивов одинаковы.

## Helpers и тесты

В `raster_contract.py` добавлены:
- `sha256_file(path)` — потоковое хеширование файла блоками 1 MiB;
- `validate_source_fingerprint(metadata, expected_sha256)` — проверка наличия, формата и совпадения digest;
- `metadata_json(source_heightmap_sha256)` — сериализация fingerprint в NPZ metadata.

В `test_raster_contract.py` добавлено 5 тестов: известный SHA-256, совпадение, несовпадение, отсутствующий/неверный digest и сериализация fingerprint. Теперь файл содержит 24 уникальных тестовых метода.

## Проверенные ограничения

- Хешируется точный файл PNG, а не декодированный массив. Поэтому даже изменение метаданных/кодирования PNG даст новый fingerprint; это намеренно фиксирует конкретный source artifact.
- Хеш не доказывает корректность алгоритма генерации и не удостоверяет качество высотной модели.
- Другие входы генератора (outline, atlas, параметры порогов) пока не входят в fingerprint. Следующий уровень provenance должен включить их в generation manifest.
- Существующие старые NPZ без fingerprint теперь несовместимы с reader-ами и должны быть пересобраны.
- Геометрия, пороги и алгоритмы генерации не менялись; Minecraft origin/scale остаются unset.

## Проверка

Исходники writer, обоих readers, общего контракта и тестов повторно прочитаны из GitHub. Проверено наличие hash в NPZ/GeoJSON/QA, сверки в readers и 24 уникальных тестовых методов. Полный unittest, worldgen build и GitHub Actions не подтверждены.
