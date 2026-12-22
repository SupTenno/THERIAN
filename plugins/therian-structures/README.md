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
4. Copy generated `.schem` files from `build/structures/`
   to `plugins/THERIANStructures/schematics/`.
5. Restart Paper and run `/therianstructures list`.

## Commands

- `/therianstructures list` — list available schematic IDs.
- `/therianstructures validate` — read every `.schem` through WorldEdit and check that its region is non-empty and within the configured volume limit.
- `/therianstructures paste <id> <x> <y> <z>` — controlled paste into the player's current world.
- `/therianstructures build <world> <plan-file>` — execute a canonical settlement plan from the plugin's `plans/` folder in bounded scheduled batches.

The commands are operator-only. `validate` checks the actual WorldEdit clipboard parser against every installed schematic. The paste command validates IDs and world height, and limits a
single operation to 8,000 clipboard blocks. It executes on the main server thread
because WorldEdit world mutations are not assumed to be thread-safe. Do not use it
for mass placement or while players are active. Use it for controlled admin QA and
small batches during offline/pre-generation. The settlement builder schedules bounded work, reuses each unique clipboard
once per build, verifies full Bukkit BlockData at every clipboard coordinate
(including air and block-state properties), disables schematic entity copying,
and stores a SHA-256/world-UUID-bound checkpoint in `settlement-progress.yml`.
An interrupted building is re-pasted and re-verified on resume; malformed or
foreign checkpoints fail closed.

Air is included in the paste: the selected volume is cleared so interior spaces do
not retain terrain blocks. Always test in a disposable world or take a backup.

## Canonical settlement runtime

The `build` command accepts only `schema_id=therian:settlement-plan`,
`schema_version=2`. It rejects plans whose terrain bundle SHA-256 differs from
the bundle loaded by THERIANWorldGen, malformed coordinates, invalid site radius,
overlapping/out-of-radius footprints, road/footprint intersections, discontinuous roads, routes that do not
start at the building entrance, cross the reserved plaza interior, or end on the public-square perimeter, and
bridge cells (bridge supports/decks are not implemented).

The builder rechecks actual world terrain and schematic dimensions, pastes and
verifies blocks, lays supported road cells, and persists progress. Schematic
files are limited to 32 MiB compressed and 8 MiB decompressed per file, with a
32 MiB cumulative decompressed limit across unique schematics in one build.
Compressed bytes are read through a no-follow bounded file handle; the same
validated bytes are used for format detection and clipboard parsing. Schematic,
plan and checkpoint files must be regular non-symlink files, and the schematic
and plans directory roots must not be symlinks. Checkpoint writes use exclusive
temporary-file creation and atomic replacement. It does not
terraform terrain or create bridge supports. Keep the matching WorldGen
`terrain.bundle`, sidecar and per-world bundle pin together.

Example:

```text
/therianstructures build therian riverside-village-plan.json
```

The first in-game acceptance pass must still check roof silhouettes, doors,
vertical circulation, interior collision, lighting, road appearance and terrain
fit. The CI workflow is designed to run the same plan on a disposable Paper
1.21.11 server, save the world, stop Paper and verify the checkpoint and region
files. Until a successful Actions run and human visual review exist, do not
approve the generated assets for mass use.
