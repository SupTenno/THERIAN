# Проверка контракта biome layers между генератором и Amulet exporter

**Статус:** статическое сопоставление producer/consumer; export runtime не запускался.  
**Ветки:** producer `world/surface-first-rebuild`, исследование — `research/rpg-server-systems`.

## 1. Фактическая цепочка

1. `build_natural_layers.py` формирует `region_id`, `region_weights` и `biome_code`.
2. `region_weights` сохраняются в NPZ, но exporter их не загружает.
3. `export_surface_to_java_world.py` загружает только `biome_code` для biome placement.
4. Для каждого 4×4 участка local chunk exporter выбирает один код через `np.bincount(...).argmax()`.
5. Выбранный код записывается во все вертикальные quart layers данной X/Z позиции.

## 2. Подтверждённое расхождение

В producer комментарий говорит о feathered region borders и Gaussian weights. Однако фактический biome assignment строится по жёсткому `region_ids == rid`, а exporter не читает `region_weights`. На этапе экспорта дополнительно применяется majority vote на 4×4 raster patch.

Следовательно, никакого весового смешивания регионов в Minecraft biome output сейчас нет. На границах возможен ступенчатый переход по majority vote; weights — сохранённый вспомогательный массив, не часть runtime/export contract.

Это не обязательно ошибка: категориальные Minecraft biome IDs нельзя интерполировать численно. Но описание producer должно не обещать сглаживание готовой biome map, а контракт должен прямо указывать, что exporter использует hard biome codes с 4×4 majority aggregation.

## 3. Риск majority vote на границе суши

Exporter сначала выбирает majority biome code по всем 16 значениям patch, а затем отдельно проверяет, есть ли в patch хоть одна land cell. Если хотя бы одна land cell есть, выбранный код применяется ко всем вертикальным quart samples данного 4×4 блока, включая quart позиции, которые могут находиться над океаном в смешанном land/sea patch.

Это может назначить наземный biome ocean-adjacent quart cells в пограничном patch. Обратный случай также возможен, если код 0 (ocean) победит в patch, где суша занимает меньшинство, но есть land pixels: тогда наземная часть может получить ocean biome.

**Исправление:** выполнять majority vote только по land cells внутри каждого 4×4 patch; для patch без land оставлять ocean. Если один quart sample покрывает смешанную сушу/воду, решение должно быть явным: majority среди land, shoreline biome по distance mask или отдельная coarse shoreline mask. Не использовать majority по всем 16 пикселям без маски суши.

## 4. Проверка кодов и версий

- Producer создаёт коды 1..8 для региональных/высотных/прибрежных/водных зон, 0 оставляет для ocean.
- Exporter mapping содержит коды 0..8, что по диапазону согласовано.
- Producer base region IDs — пять категорий; высокогорья, пляжи, реки/озёра перезаписывают базовый код в порядке приоритетов.
- Exporter в текущем исходнике жёстко указывает Java Edition 26.3. Это не подтверждает Paper 1.21.11.
- Runtime соответствие biome registry и Amulet translation не проверено исполнением.

## 5. Обязательные synthetic tests

1. 4×4 patch полностью суша — majority среди land codes.
2. 4×4 patch полностью океан — code 0.
3. Смешанный береговой patch: 1 land cell и 15 ocean — решение соответствует утверждённому правилу, не получает случайный ocean code из общей majority.
4. Смешанный patch: 15 land и 1 ocean — ocean sample не меняет наземный majority.
5. Точный tie между двумя land biome codes — deterministic tie-break документирован.
6. Проверка producer codes 0..8 против exporter mapping.
7. Отдельная проверка, что region_weights не объявляются применёнными в exporter, пока exporter их не использует.

## 6. Вывод

Сейчас biome contract — это hard `biome_code` raster → majority vote на 4×4 → одинаковый код по вертикали. `region_weights` не входят в экспорт. На береговых mixed patches есть конкретный риск неверного выбора biome, поскольку ocean cells участвуют в majority, а затем код применяется ко всему quart column.

Код producer/exporter не менялся. Для исправления нужно изменить существующий exporter в ветке-владельце и добавить тесты; отдельный экспортёр не создавался.
