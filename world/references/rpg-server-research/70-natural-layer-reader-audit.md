# Полный аудит читателей natural-layer NPZ и усиление raster contract

**Статус:** найдены два production/QA reader-а архива `therian-natural-layers.npz`; оба теперь используют общий контракт. Тестовый reader в regression suite также использует allow_pickle=False.

## Инвентаризация потребителей

1. `tools/worldgen/build_spatial_annotations.py` — основной reader для построения пространственных аннотаций.
2. `tools/ci/validate_spatial_annotations.py` — CI/QA reader, ранее загружал NPZ напрямую и обходил метаданные.
3. `tools/worldgen/tests/test_raster_contract.py` — синтетический round-trip test.

Других вызовов `np.load`/ссылок на `therian-natural-layers.npz` в Python worldgen scripts не найдено при просмотре исходников ветки.

## Исправления

### CI reader
- Переведён на `np.load(..., allow_pickle=False)` в контекстном менеджере.
- Проверяет embedded metadata и формы `land` и `region_id` через `validate_npz_archive`.
- Проверяет, что output GeoJSON содержит точный `raster_grid` metadata из `canonical_metadata()`.
- При несовместимом NPZ возвращает ошибку до индексации массивов.

### Source heightmap
- В `raster_contract.py` добавлен `validate_heightmap_array()`: требует shape 1200×1200 и dtype uint16.
- `build_spatial_annotations.py` вызывает проверку до преобразования высоты и градиентных вычислений.
- Это предотвращает неясные broadcasting/index errors при несовпадении исходной heightmap и natural layers.

### Regression tests
Добавлен тест на shape/dtype исходной heightmap. Теперь `test_raster_contract.py` содержит 19 уникальных методов, включая реальный compressed NPZ round-trip.

## Что проверено повторным чтением GitHub

- CI reader использует общий NPZ validator и `allow_pickle=False`;
- CI требует `land` и `region_id`;
- CI проверяет output raster_grid;
- основной reader проверяет heightmap, NPZ metadata и три обязательные маски;
- в test file есть 19 уникальных методов;
- новые файлы и отчёт доступны в research branch.

Полный unittest suite и GitHub Actions не подтверждены: запусков для последнего HEAD нет. Полный worldgen build не запускался из-за отсутствия исходных build artifacts в текущем рабочем runtime.

## Миграция

Все ранее созданные natural-layer NPZ без `raster_metadata` несовместимы с обоими reader-ами. Их необходимо пересобрать `build_natural_layers.py`. CI больше не сможет молча проверить старый архив по одному только наличию массивов.

## Ограничения

- Raster contract фиксирует локальную сетку, но не Minecraft world origin/scale.
- Shape/dtype не доказывают, что высотная карта и маски происходят из одного и того же исходного heightmap. Для этого нужен source fingerprint/hash в metadata.
- PNG review images не несут sidecar metadata; сейчас они только визуальные QA-артефакты.
- Не изменялись исходная геометрия, atlas, пороги генерации, алгоритмы drainage и биомов.

## Следующий шаг

Добавить в metadata fingerprint исходного heightmap и параметры построения, а в NPZ/derived GeoJSON/QA report записывать одинаковый идентификатор генерации. Затем reader должен отклонять слои, построенные от другого heightmap, даже если размер сетки совпадает.
