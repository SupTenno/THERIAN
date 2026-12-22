# 53 — Spatial annotations output freshness gate

## Исправление

Ранее CI проверял геометрию annotations относительно текущих raster layers и atlas, но GeoJSON не был привязан к конкретным версиям входов. Старый output мог пройти часть QA после изменения источников.

- Генератор читает heightmap, atlas и NPZ как byte snapshots; NPZ разбирается из тех же bytes через BytesIO.
- Metadata GeoJSON содержит SHA-256 точных snapshots: source_heightmap_sha256, source_atlas_sha256 и source_layers_sha256.
- CI validator читает те же входы в snapshots, загружает NPZ с allow_pickle=False, сверяет embedded provenance NPZ и три fingerprints результата.
- Atlas разбирается из проверенных bytes, а не повторно открывается по пути.
- Добавлены тесты на актуальные snapshots, изменение каждого источника и отсутствие provenance.

## Границы

Проверка связывает результат с байтами входных файлов на момент чтения. Это не multi-file transaction и не гарантия неизменности файлов после завершения валидатора. Полный worldgen pipeline и GitHub Actions не запускались.
