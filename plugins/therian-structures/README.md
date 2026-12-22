# THERIAN Structures

Optional Paper plugin for controlled placement of THERIAN Sponge schematic files.
It uses the public WorldEdit API; it does not use NMS or require client-side mods.

## Compatibility

- Minecraft Java 1.21.11 / Paper 1.21.11
- Java 21
- WorldEdit Bukkit 7.3.19 compatible with 1.21.11

WorldEdit is a required server-plugin dependency for THERIANStructures. Install a
WorldEdit Bukkit build compatible with Minecraft 1.21.11 before enabling this plugin.
THERIAN never downloads or installs third-party plugins itself.

## Build

```bash
gradle --no-daemon -p plugins/therian-structures clean test build
```

## Install

1. Install WorldEdit Bukkit 7.3.19 for Minecraft 1.21.11 (Java 21).
2. Copy the built plugin JAR to the server plugins folder.
3. Generate assets with `python tools/worldgen/structures/build_library.py`.
4. By default, generated `.schem` files and `manifest.json` are written to
   `world-generation/structures/schematics/`. Copy the `.schem` files from that
   directory to `plugins/THERIANStructures/schematics/`.
5. Restart Paper and run `/therianstructures list`.

## Commands

- `/therianstructures list` — list available schematic IDs.
- `/therianstructures validate` — read every `.schem` through WorldEdit and check that its region is non-empty and within the configured volume limit.
- `/therianstructures paste <id> <x> <y> <z>` — paste into the player's current world.

The commands are operator-only. `validate` checks the actual WorldEdit clipboard parser against every installed schematic. The paste command validates IDs and world height, and limits a
single operation to 40,000 clipboard blocks. It executes on the main server thread
because WorldEdit world mutations are not assumed to be thread-safe. Do not use it
for mass placement or while players are active. Use it for controlled admin QA and
small batches during offline/pre-generation. A production-scale settlement builder
must schedule bounded work and persist progress separately.

Air is included in the paste: the selected volume is cleared so interior spaces do
not retain terrain blocks. Always test in a disposable world or take a backup.

Clipboard entities are deliberately excluded from both the manual paste command and the settlement placement runtime; only block states are placed. Mobs, item frames and armor stands in a `.schem` file are not spawned.

Plan and schematic paths are checked component-by-component before resolution and again around bounded file reads: symbolic links in parent directories and final components are rejected. The byte limit is enforced during the read, and file identity and size are checked before and after. Earlier file-length checks are only fast preflight filters.

## Размещение плана поселения

Первый runtime-проход поддерживает JSON-план schema_version 1, который создаёт
tools.worldgen.settlements.planner. Скопируйте готовый JSON в
plugins/THERIANStructures/plans/<plan-id>.json, а схемы — в
plugins/THERIANStructures/schematics/. Затем выполните в нужном мире:

```text
/therianstructures place-plan <plan-id>
```

Перед изменением мира сервис проверяет JSON, QA-флаги плана, IDs схем, размеры
footprint, пересечения, WorldBorder и ограничения объёма. Затем в отдельном
server task он предварительно читает все схемы и проверяет их размеры. Если
preflight не пройден, блоки мира не меняются. После успешной проверки здания
вставляются по одному за тик. WorldBorder и высотные границы повторно проверяются непосредственно перед каждой вставкой. Одновременно разрешён только один план на сервер.

Перед первой вставкой сервис сохраняет в `plugins/THERIANStructures/placement-ledger/`
идентификатор мира, `site_id` и SHA-256 точных байтов JSON-плана. Уже запущенный
или завершённый `site_id` в этом мире повторно не принимается, даже если файл плана
изменился. После последней успешной вставки запись атомарно переводится в
`COMPLETED`. Если сервер остановился или вставка оборвалась, запись остаётся
`IN_PROGRESS` и блокирует повторный запуск: автоматический resume/rollback
не выполняется, поскольку WorldEdit мог изменить только часть построек.

Для ручного восстановления остановите Paper, сделайте backup и осмотрите весь
участок. Сначала вручную устраните частично поставленные блоки или восстановите
мир из backup; только после этого удаляйте соответствующий файл журнала
`<world-uuid>-<site_id>.ledger`. Не удаляйте запись только ради повторного запуска
плана поверх уже размещённых зданий.

На этом этапе принимаются только ровные площадки (min_height == max_height),
до 12 построек, до 20 000 блоков на одну схему и до 80 000 блоков суммарно.
Повороты 0/90/180/270 поддерживаются через ClipboardHolder и origin в центре
footprint. Принимаются только схемы с началом region в `(0, 0, 0)` — это необходимо для однозначного центрирования и проверки высоты. Воздух схемы вставляется и очищает объём здания.

Это административный тестовый механизм, а не безопасный production worldgen:
одна вставка здания выполняется синхронно на основном потоке, частичный rollback
после ошибки вставки не реализован. Используйте отдельный тестовый мир/backup.
Дороги и мосты пока не размещаются блоками; планировщик выдаёт только их
координатные пути и bridge markers. Террасирование и фундаменты на склонах
пока не поддерживаются.

## Detailed design and limitations

See [PLACEMENT_RUNTIME.md](../../world-generation/settlements/PLACEMENT_RUNTIME.md) for the plan contract, runtime limits, validation stages and remaining work.

This is an initial controlled settlement-plan placement slice, not the final
automatic settlement runtime.
The Python planner emits coordinates and road connection paths; it does not yet
invoke this command automatically. The first in-game acceptance pass must check
block states, roof silhouettes, doors, vertical circulation, interior collision,
lighting and terrain fit before these assets are approved for mass use.
