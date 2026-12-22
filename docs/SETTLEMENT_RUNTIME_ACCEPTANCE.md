# THERIAN settlement runtime — acceptance record

**Implementation branch:** `integration/repository-stabilization` (cross-subsystem integration candidate; not merged)  
**Runtime lineage ported:** #40 → #61 → #62 → #64 → #65 → #67 → #70 → #73 → #79 → #81 → #84 → #87 → #90 → #94. WorldGen integrity additions #77/#86/#88 are also ported. Source branches remain unchanged; see [integration dependency map](INTEGRATION_DEPENDENCY_MAP.md).  
**Acceptance:** Draft; automated and in-game checks remain pending.  
**Plan contract:** `schema_id=therian:settlement-plan`, `schema_version=2`  
**Target runtime:** Paper 1.21.11, Java 21, WorldEdit Bukkit 7.3.19

## Runtime path

1. The canonical terrain pipeline exports the natural-layer NPZ.
2. `tools.worldgen.settlements.planner` is the sole canonical plan producer for this runtime; it evaluates footprints and roads against canonical terrain cells. The older `tools/worldgen/structures/plan_settlement.py` is retained for compatibility tests and supplies shared archetype/footprint constants only.
3. The planner writes schema version 2 JSON. Every building contains a schematic ID, center coordinates, base Y, footprint dimensions, a road path, road surface elevations and bridge cells.
4. `build_library.py` creates the Sponge v2 `.schem` files referenced by building IDs.
5. The operator places the plan JSON under `plugins/THERIANStructures/plans/` and the matching schematics under `plugins/THERIANStructures/schematics/`.
6. `therianstructures build <world> <plan.json>` validates the full plan and then executes the placements.

## Runtime safeguards

- Rejects any `schema_id` other than `therian:settlement-plan`, plan versions other than 2 and plans that fail planner QA. JSON input is limited to 2 MiB, with at most 25,000 unique road cells.
- Requires `site_radius` from 12 to 512 and independently rechecks every footprint and road cell against it; rejects overlapping building footprints and road paths that intersect building footprints.
- Requires one connected road route and a terrain elevation for each road point. Road coordinates must be exact integers within the Minecraft `int` range; adjacency checks use `long` arithmetic.
- Rejects missing schematics, unsupported formats, mismatched footprint dimensions and clipboard regions above 8,000 block positions. Schematic and plans directories must not be symlinks; schematic paths must resolve to regular files directly inside the schematics directory. Plan JSON, checkpoint YAML and schematic files are read through bounded no-follow file handles. Each schematic is parsed from the exact compressed byte array that passed the compressed-size and GZIP expansion checks, avoiding a second path open between validation and clipboard parsing. Compressed files are limited to 32 MiB; decompressed GZIP/NBT is limited to 8 MiB per file and 32 MiB across unique schematics in one settlement build.
- Computes paste bounds relative to the clipboard origin, using long arithmetic before conversion to Minecraft coordinates.
- Checks world height and WorldBorder before the first edit, then verifies the actual target-world surface Y and solid ground under every not-yet-started building footprint. Every road cell is also preflighted against live surface height, solid support and target-block obstruction; an already placed coarse-dirt cell is accepted only at the planned elevation.
- Places one building per tick and road cells in batches of 128 per tick. Each synchronous schematic paste is capped at 8,000 block positions; the current largest generated asset is 5,814 positions. Each unique schematic is loaded into a clipboard once per build request and reused for repeated placements.
- Verifies the complete Bukkit BlockData at every clipboard coordinate after paste, including air and block-state properties such as facing, axis, stair shape, door hinge and waterlogging; it also checks the non-air count. Block-entity payloads (container inventories or custom data) are not compared. Entity copying from schematics is disabled in both paste paths.
- Enforces the 8 MiB per-schematic and 32 MiB cumulative decompressed GZIP/NBT limits, plus the 32 MiB compressed file limit; reuses each clipboard once per build request. Checkpoints are validated with `SettlementProgressRecord` and written through `SettlementCheckpointFile` using exclusive temporary creation and atomic replacement. It persists the plan hash, world UUID, next building/road indexes and the in-progress building marker. The marker is preserved during preflight and an interrupted building is re-pasted and block-verified on resume; completed buildings are not treated as untouched terrain. Another incomplete plan is rejected. Empty, malformed or structurally invalid progress files fail closed instead of being treated as a fresh build.

## Planner-to-world coordinate contract

- Building `x,z` are footprint centers. Schematic region minimum is aligned to the centered footprint; clipboard origin offsets are accounted for separately.
- Building `y` is the planned ground base elevation. The complete footprint must have `min_height == max_height == y`; the planner and runtime reject uneven fixed-height foundations until controlled terraforming exists.
- Road elevation is the canonical ground block Y. The runtime places the road block one block above that surface. Every route starts one block north of its building entrance, uses contiguous four-neighbour cells without repeats, and ends on the public-square perimeter at clear_radius=9. The planner tries up to 16 deterministic access points across all four sides, reserves the plaza interior, and independently rejects any route that enters it. Water-crossing routes are disabled; `allow_bridges=true` and non-empty bridge cells are rejected until bridge decks and supports are implemented.
- Tree candidate cells and the surrounding 5x5 canopy-clearance window are not considered buildable for footprints or roads.
- Roads are land-only in the current runtime; no unsupported floating bridge planks are placed.
- Road grade is limited to a maximum one-block change between adjacent dry cells; the planner rejects configuration values outside 0 or 1 to match the Paper runtime.
- Planner coordinates and numeric settings must be actual integers. Floats, strings and booleans are rejected; `building_count` is limited to 1–40 and radius to 12–512 to match the runtime.

## WorldGen bundle identity contract

- The exporter writes `terrain.bundle.sha256`; the Paper plugin reads a bounded, non-symlink sidecar and verifies the bundle digest while reading through the same opened file descriptor used for size validation.
- The first world startup atomically pins the bundle digest in `therian-worldgen.bundle.sha256` inside the world folder. Later startups reject a different bundle, preventing mixed-version chunks in one world.
- The planner records the SHA-256 of both the source NPZ and exact `terrain.bundle`. The runtime workflow compares those hashes with the digest logged by Paper and the persisted world pin.

## Static verification snapshot — 2026-12-22

- All 15 structure IDs and footprint dimensions match across the structure catalog, `build_library.py`, and `FOOTPRINTS`; no mismatch was found.
- Checked the planner's strict integer inputs, 1–40 building cap, alternate plaza goals, road start/end/connectivity contract, land-only routing, tree-canopy clearance, full block-state verification, file/symlink policy, compressed and decompressed schematic limits, per-build clipboard reuse, disabled entity copying, WorldBorder checks and checkpoint resume safeguards. Existing limits remain 2 MiB per plan, 25,000 unique road cells and 8,000 block positions per schematic.
- Checked relative Markdown links in the settlement and Structures documentation; no missing targets were found.
- These are source-level checks only. They do not replace Python tests, Gradle compilation, or a Paper runtime.

## Acceptance checklist

The workflow `.github/workflows/world-generation-runtime.yml` now attempts to:

- generate the structure library and a terrain-aware settlement plan;
- assert the plan is schema version 2 and contains at least one accepted building;
- start an isolated Paper 1.21.11 server with THERIANWorldGen, THERIANStructures and WorldEdit;
- validate all generated schematics and verify the generated world surface/water samples;
- execute the settlement plan in the generated world;
- wait for the completion record and assert that every planned building emitted a successful block-by-block verification line.

A successful workflow run is required before runtime acceptance can be claimed. The workflow also checks the persisted bundle pin, the exact plan hash in the checkpoint, verified building count, unique road-cell count and saved Anvil region files after Paper shuts down. Latest workflow runs for `integration/repository-stabilization` are tracked in GitHub Actions. At the last check, jobs were queued but had no assigned runner (`runner_id: 0`, empty `runner_name`, `steps: []`). Earlier runs for the branch also failed before the first step. No Python unittest, Gradle/JUnit command or Paper runtime test has executed. Therefore compilation, automated tests and runtime acceptance remain **unconfirmed**.

## Remaining manual acceptance

Even after CI passes, inspect the generated settlement in-game for:

- foundation contact with actual terrain and absence of floating/buried floors;
- roof shape, doors, stairs/ladders and interior clearance;
- lighting, block-state orientation and visual consistency (the source-level BlockData verifier does not inspect block-entity NBT);
- road joins and transitions;
- player navigation and chunk/tick impact.

The first runtime does not terraform uneven plots, rotate schematics, build bridges, or roll back a partially pasted building. It does not place schematic entities or verify block-entity payloads such as container inventories. Use a disposable world and take a backup before production placement.
