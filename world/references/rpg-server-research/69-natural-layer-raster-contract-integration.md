# Подключение raster grid contract к природным слоям

**Статус:** контракт LOCAL_XZ_1200 подключён к writer природных слоёв и reader пространственных аннотаций. Существующие карты и пороги генерации не менялись.

## Изменения

### Writer: `build_natural_layers.py`
- Перед сохранением NPZ проверяется форма всех 16 raster arrays: строго `(1200, 1200)`, порядок индексов `[z, x]`.
- В `therian-natural-layers.npz` добавляется scalar string `raster_metadata` с JSON metadata из общего контракта.
- Metadata добавлены также в `derived-rivers.geojson` и `natural-layers-qa.json`.
- Существующие массивы, алгоритмы, пороги и визуальные PNG не изменялись.

### Reader: `build_spatial_annotations.py`
- NPZ открывается с `allow_pickle=False`.
- Обязательны `raster_metadata`, `land`, `river_mask`, `lake_mask`.
- Metadata и формы трёх читаемых массивов проверяются до дальнейших вычислений.
- Отсутствующий metadata block теперь вызывает понятную ошибку с указанием пересобрать natural layers.
- Metadata raster grid записываются и в output GeoJSON пространственных аннотаций.
- Импорт контракта поддерживает запуск как через package, так и прямым вызовом скрипта из каталога worldgen.

## Централизованный validator

В `raster_contract.py` добавлены:
- `metadata_json()` — сериализация канонического metadata;
- `validate_raster_array()` — проверка формы отдельного массива;
- `validate_npz_archive()` — проверка metadata, обязательных NPZ members и форм массивов.

## Тесты

В `test_raster_contract.py` добавлено 7 сценариев:
1. JSON metadata round-trip;
2. правильная и неправильная форма raster;
3. корректный NPZ archive;
4. отсутствие metadata;
5. неверная форма массива внутри NPZ;
6. отсутствие обязательного массива;
7. реальная запись и повторное чтение NPZ с raster metadata.

Теперь файл содержит 18 уникальных тестовых методов. Один тест выполняет реальный временный compressed NPZ round-trip с `np.savez_compressed` и `np.load(..., allow_pickle=False)`, а не только имитирует NPZ-объект. Проверки writer/reader реализованы через общий validator; генерация полного мира не выполнялась, потому что входной heightmap и реальный output build artifact в текущем рабочем окружении не доступны. GitHub Actions для текущего HEAD не подтверждён, поэтому тесты не объявляются пройденными.

## Совместимость и миграция

Старые NPZ без `raster_metadata` намеренно не принимаются новым reader. Их нужно пересобрать новым `build_natural_layers.py`; metadata не добавляется задним числом без проверки происхождения массива. Это контролируемое ужесточение контракта.

Файлы atlas, coastline, heightmap source, параметры drainage/lakes/biomes и game origin/scale не менялись. Контракт описывает local raster grid и не задаёт Minecraft block coordinates.

## Следующий шаг

Проверить остальные читатели `therian-natural-layers.npz` в репозитории и подключить к ним тот же validator. Затем добавить CLI smoke test на временном синтетическом NPZ и проверить прямой и module invocation обоих скриптов.
