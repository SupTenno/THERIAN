# THERIAN Structures

Paper plugin for controlled placement of THERIAN Sponge schematic files and generated settlement plans. It uses the public WorldEdit API, does not use NMS, and does not require client-side mods.

## Compatibility

- Minecraft Java 1.21.11 / Paper 1.21.11
- Java 21
- WorldEdit Bukkit 7.3.19 compatible with 1.21.11

WorldEdit is a required server-plugin dependency. Install a compatible WorldEdit Bukkit build before enabling THERIANStructures.

## Build

```bash
gradle --no-daemon -p plugins/therian-structures clean test build
```

Gson is bundled into the plugin JAR for settlement-plan JSON parsing. Every schematic is limited to 8,000 block positions per synchronous WorldEdit paste; the current 15-asset library tops out at 5,814 positions.

## Install

1. Install WorldEdit Bukkit 7.3.19 for Minecraft 1.21.11.
2. Copy the built plugin JAR into the server plugins folder.
3. Generate original schematics with `python tools/worldgen/structures/build_library.py --output build/structures`.
4. Copy generated `.schem` files into `plugins/THERIANStructures/schematics/`.
5. Restart Paper and run `/therianstructures validate`.

The list, validator and both paste paths accept only regular `.schem` files located directly in the schematics directory. `/therianstructures list` omits symlinks, directories, empty files and files over the compressed-size limit. Symbolic links are rejected, reads do not follow links, the opened channel is checked against the 1-byte–32-MiB limit, and the stream refuses growth beyond that limit. Before WorldEdit parses a Sponge schematic, its GZIP stream is counted without buffering; decompressed NBT is limited to 8 MiB per file.

## Generate and place a settlement

Generate the canonical terrain-aware settlement plan after the natural-layer pipeline has produced its NPZ file:

```bash
python -m tools.worldgen.settlements.planner \
  --input world-generation/settlements/examples/riverside-village-site.json \
  --layers build/natural-layers/therian-natural-layers.npz \
  --output build/settlements/riverside-village-plan.json
```

The current runtime accepts settlement plan schema version 3, including the required integer `site_radius` (at least 12 blocks) and a terrain Y value for every road point. The runtime independently checks every road point and the farthest footprint corner against that radius; QA booleans alone are not treated as proof of containment. Copy the newly generated JSON into `plugins/THERIANStructures/plans/`, then run from the server console or as an operator:

```text
therianstructures build therian riverside-village-plan.json
```

The runtime validates the plan QA flags, rejects overlapping footprints and non-flat building foundations, reads each unique referenced schematic once per build request (reusing its clipboard for repeated placements), limits total decompressed schematic data across the build to 32 MiB, checks dimensions and clipboard-origin offsets for every placement, and checks the complete paste bounds against world height and WorldBorder, verifies the target world's surface Y and solid ground under every unstarted footprint cell, and validates every road cell's live surface, support and obstruction state before changing blocks. JSON plans are limited to 2 MiB and the deduplicated road network to 25,000 cells; fractional or out-of-range road coordinates are rejected. It pastes one building per tick. After each paste it compares the complete Bukkit block state at every clipboard coordinate with the expected WorldEdit state, including air and block properties such as facing, axis, stair shape, door hinge and waterlogging; it also checks the non-air count. Block-entity payloads (for example, container contents) are not part of this comparison. WorldEdit entity records (such as mobs, item frames and armor stands) are deliberately not pasted by either the settlement builder or the manual paste command; entity placement is outside this plugin's current contract. Roads are placed in batches of 128 blocks per tick at planner-exported ground elevations. The runtime verifies the actual surface and solid support, and uses coarse dirt. Plans containing bridge cells are rejected before any world changes because bridge decks, supports and railings are not implemented; the planner disables water crossings by default.

Progress is saved to `settlement-progress.yml` before and after each building and after each road batch. Checkpoint writes use a unique exclusive temporary file and atomic replacement; symbolic-link targets and unsafe temporary files are rejected. The in-progress marker is retained across preflight and only cleared after the building has been pasted and verified. A building marked in-progress is re-pasted and block-verified after a restart; already completed buildings are not mistaken for untouched terrain. Re-running the same plan in the same world resumes from the last saved checkpoint. A different plan cannot replace an incomplete build until the existing world has been inspected and the progress file deliberately cleared. Repeated road batches are safe to replay.

## Commands

- `/therianstructures list` — list installed schematic IDs.
- `/therianstructures validate` — parse every installed schematic through WorldEdit and check its volume.
- `/therianstructures paste <id> <x> <y> <z>` — paste one schematic into the player's current world; coordinates identify the clipboard origin.
- `/therianstructures build <world> <plan.json>` — place a generated settlement plan in a loaded world; console is supported.

## Current limits

This is the first real placement runtime, not the final settlement simulation. It does not terraform uneven footprints (the planner and runtime reject them), rotate schematics, create bridges, or roll back a partially pasted building. Verification compares block types and block-state properties at every clipboard coordinate, including air, and checks the non-air count. It does not yet compare block-entity payloads such as container inventories or custom data. Generated assets still need visual review of roofs, doors, vertical circulation, interiors, lighting, terrain fit and navigation.

Test in a disposable world and back up production worlds before use. Do not run mass placement while players are active.

See [the settlement runtime acceptance record](../../docs/SETTLEMENT_RUNTIME_ACCEPTANCE.md) for the contract, CI path and remaining in-game checks.
