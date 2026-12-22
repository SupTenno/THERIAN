# THERIAN Structures

Optional Paper plugin for controlled placement of THERIAN Sponge schematic files.
It uses the public WorldEdit API; it does not use NMS or require client-side mods.

## Compatibility

- Minecraft Java 1.21.11 / Paper 1.21.11
- Java 21
- WorldEdit Bukkit 7.3.19 (pinned for Java 21 and Paper 1.21.11)

WorldEdit is an explicit server-plugin dependency for the paste command. The plugin
can list local schematics without it, but refuses placement when WorldEdit is absent.
It never downloads or installs third-party plugins itself.

## Build

```bash
gradle --no-daemon -p plugins/therian-structures clean test build
```

## Install

1. Install WorldEdit Bukkit 7.3.19 (the version pinned by the shared Gradle catalog).
2. Copy the built plugin JAR to the server plugins folder.
3. Generate assets with `python tools/worldgen/structures/build_library.py`.
4. Copy generated `.schem` files from `world-generation/structures/schematics/`
   to `plugins/THERIANStructures/schematics/`.
5. Restart Paper and run `/therianstructures list`.

## Commands

- `/therianstructures list` — list available schematic IDs.
- `/therianstructures paste <id> <x> <y> <z>` — paste into the player's current world.

The paste command is operator-only, validates IDs and world height, and limits a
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
