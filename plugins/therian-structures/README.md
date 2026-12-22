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

## Settlement plan runtime

1. Generate original schematics with `python tools/worldgen/structures/build_library.py --output build/structures`.
2. Copy the generated `.schem` files into `plugins/THERIANStructures/schematics/`.
3. Generate the terrain-aware plan with `python -m tools.worldgen.settlements.planner --input world-generation/settlements/examples/riverside-village-site.json --layers build/natural-layers/therian-natural-layers.npz --output build/settlements/riverside-village-plan.json`.
4. Copy the JSON plan into `plugins/THERIANStructures/plans/`.
5. Run `/therianstructures build therian riverside-village-plan.json` from console or as an operator.

The runtime validates the plan and all schematics before changing the world, checks actual clipboard dimensions and origin offsets, and checks world height and WorldBorder. It pastes one building per tick. After each building it counts non-air blocks in the pasted region and compares that count with the source clipboard. Roads are placed in batches of 128 blocks per tick; bridge cells use oak planks and dry paths use coarse dirt.

Progress is written to `settlement-progress.yml` after each building and road batch. Re-running the same plan in the same world resumes from the last saved checkpoint. A different plan cannot replace an incomplete build until the existing world is inspected and the progress file is deliberately cleared.

This is an initial placement runtime, not yet a complete settlement simulation. It does not terraform uneven footprints, rotate schematics, create bridge supports/railings, or roll back a partially pasted building. Test plans in a disposable world and back up production worlds before use.

## Commands

- `/therianstructures list` — list available schematic IDs.
- `/therianstructures validate` — read every `.schem` through WorldEdit and check that its region is non-empty and within the configured volume limit.
- `/therianstructures paste <id> <x> <y> <z>` — paste into the player's current world.
- `/therianstructures build <world> <plan.json>` — build a generated settlement plan in a loaded world.

The commands are operator-only. `validate` checks the actual WorldEdit clipboard parser against every installed schematic. The paste command validates IDs and world height, and limits a
single operation to 40,000 clipboard blocks. It executes on the main server thread
because WorldEdit world mutations are not assumed to be thread-safe. Do not use it
for mass placement or while players are active. Use it for controlled admin QA and
small batches during offline/pre-generation. A production-scale settlement builder
must schedule bounded work and persist progress separately.

Air is included in the paste: the selected volume is cleared so interior spaces do
not retain terrain blocks. Always test in a disposable world or take a backup.

## Limitations

This is a controlled schematic loader, not the final automatic settlement runtime.
The Python planner emits coordinates and road connection paths; it does not yet
invoke this command automatically. The first in-game acceptance pass must check
block states, roof silhouettes, doors, vertical circulation, interior collision,
lighting and terrain fit before these assets are approved for mass use.
