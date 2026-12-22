# Generation manifest для природных слоёв THERIAN

**Статус:** natural-layer writer формирует детерминированный manifest входных файлов и параметров; downstream reader и CI сверяют его с актуальными исходниками.

## Состав manifest

NPZ member `generation_manifest` хранит JSON со следующими полями:

- `schema_version` — версия формата manifest;
- `grid` — канонический контракт LOCAL_XZ_1200;
- `sources` — SHA-256 точных байтов каждого входного файла;
- `parameters` — параметры генерации;
- `manifest_sha256` — SHA-256 канонического JSON предыдущих четырёх полей.

В текущем natural-layer writer в sources входят:
- `heightmap`;
- `outline`;
- `atlas`.

В parameters входят:
- `river_threshold`;
- `major_threshold`;
- `drainage_algorithm = priority_flood_D8`;
- `rasterization = python_round_nearest_integer`.

Manifest записывается в NPZ, `derived-rivers.geojson` и `natural-layers-qa.json`. Spatial annotations GeoJSON копирует тот же manifest.

## Проверка происхождения

`build_spatial_annotations.py` теперь принимает `--outline` и проверяет:
1. self-hash manifest;
2. текущие SHA-256 heightmap, outline и atlas;
3. соответствие отдельного source-heightmap fingerprint;
4. raster grid contract.

`tools/ci/validate_spatial_annotations.py` выполняет те же проверки относительно файлов проекта и дополнительно требует, чтобы manifest в spatial annotations совпадал с manifest natural-layer NPZ.

## Реализация

В `tools/worldgen/raster_contract.py` добавлены:
- `build_generation_manifest()`;
- `validate_generation_manifest()`;
- `generation_manifest_from_archive()`.

В writer/readers добавлены package и direct-script import paths. Manifest не меняет алгоритмы генерации, пороги, геометрию карт или Minecraft origin/scale.

## Тесты

Добавлено 6 regression tests:
- детерминированность manifest;
- изменение исходного файла;
- изменение параметров;
- tampering manifest;
- NPZ round-trip;
- отсутствие NPZ member.

`test_raster_contract.py` теперь содержит 30 уникальных тестовых методов. Полный suite не запускался в runtime; наличие тестов не означает их прохождения.

## Ограничения и миграция

Старые NPZ без `generation_manifest` несовместимы с обновлённым reader и CI. Natural layers необходимо пересобрать.

Manifest фиксирует байтовое содержимое источников и записанные параметры, но не гарантирует корректность самих исходников или алгоритмов. Изменение PNG metadata/encoding меняет hash даже при идентичных декодированных пикселях — это осознанная фиксация конкретного artifact. Все будущие параметры, влияющие на output, должны добавляться в manifest при изменении writer.

## Проверка

После изменений повторно прочитаны writer, оба readers, contract и tests из GitHub. Исправлены два найденных дефекта direct-script fallback imports (manifest helpers отсутствовали в fallback ветках). Проверено наличие трёх source hashes, self-hash, передачи manifest в outputs и сравнений в readers/CI. GitHub Actions для текущего HEAD не вернул запусков; full worldgen build и unittest не подтверждены.
