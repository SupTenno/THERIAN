# THERIAN settlement runtime — acceptance record

**Implementation branch:** `integration/settlement-runtime-v2` (integration candidate; not merged)  
**Current PR chain:** #40 → #61 → #62 → #64 → #65 → #67 → #70 → #73 → #79 → #81 → #84 → #87 → #90. See [branch reconciliation](BRANCH_RECONCILIATION.md) for ownership and dependencies.  
**Acceptance:** Draft; automated and in-game checks remain pending.  
**Plan contract:** integration baseline schema v2; proposed schema v3 with mandatory `site_radius` in PR #115  
**Target runtime:** Paper 1.21.11, Java 21, WorldEdit Bukkit 7.3.19

## Runtime path

1. The canonical terrain pipeline exports the natural-layer NPZ.
2. `tools.worldgen.settlements.planner` is the sole canonical plan producer for this runtime; it evaluates footprints and roads against canonical terrain cells. The older `tools/worldgen/structures/plan_settlement.py` is retained for compatibility tests and supplies shared archetype/footprint constants only.
3. The current integration baseline writes schema version 2 JSON. The pending PR #115 upgrades the producer and Paper consumer together to schema version 3 and adds the required `site_radius` field; do not mix a v3 producer with a v2 runtime.
4. `build_library.py` creates the Sponge v2 `.schem` files referenced by building IDs.
5. The operator places the plan JSON under `plugins/THERIANStructures/plans/` and the matching schematics under `plugins/THERIANStructures/schematics/`.
6. `therianstructures build <world> <plan.json>` validates the full plan and then executes the placements.

## Runtime safeguards

- Current integration baseline rejects plan versions other than 2 and plans that fail planner QA. PR #115 changes the accepted version to 3 and independently checks the required integer `site_radius` against every road point and the farthest building-footprint corner. Its planner-side router contract also rechecks dry-cell buildability, adjacent dry-road grade, bridge-span limits and dry endpoints; wet route cells (`water`/`river`) must exactly match unique bridge markers, rejecting omitted, duplicate or dry-cell markers. JSON input is limited to 2 MiB, with at most 25,000 unique road cells.
- Rejects overlapping building footprints and road paths that intersect building footprints.
- Requires one connected road route and a terrain elevation for each road point. Road coordinates must be exact integers within the Minecraft `int` range; adjacency checks use `long` arithmetic.
- Rejects missing schematics, unsupported formats, mismatched footprint dimensions and clipboard regions above 8,000 block positions. Schematic paths must resolve to regular files directly inside the schematics directory; symlinks are rejected and reads do not follow links. Compressed files are limited to 32 MiB; decompressed GZIP/NBT is limited to 8 MiB per file and 32 MiB across unique schematics in one settlement build.
- Computes paste bounds relative to the clipboard origin, using long arithmetic before conversion to Minecraft coordinates.
- Checks world height and WorldBorder before the first edit, then verifies the actual target-world surface Y and solid ground under every not-yet-started building footprint. Every road cell is also preflighted against live surface height, solid support and target-block obstruction; an already placed coarse-dirt cell is accepted only at the planned elevation.
- Places one building per tick and road cells in batches of 128 per tick. Each synchronous schematic paste is capped at 8,000 block positions; the current largest generated asset is 5,814 positions. Each unique schematic is loaded into a clipboard once per build request and reused for repeated placements.
- Verifies the complete Bukkit BlockData at every clipboard coordinate after paste, including air and block-state properties such as facing, axis, stair shape, door hinge and waterlogging; it also checks the non-air count. Block-entity payloads (container inventories or custom data) are not compared. Entity copying from schematics is disabled in both paste paths.
- Persists the plan hash, world UUID, next building/road indexes and the in-progress building marker using atomic file replacement. The marker is preserved during preflight and an interrupted building is re-pasted and block-verified on resume; completed buildings are not treated as untouched terrain. Another incomplete plan is rejected. Empty, malformed or structurally invalid progress files fail closed instead of being treated as a fresh build.

## Planner-to-world coordinate contract

- Building `x,z` are footprint centers. Schematic region minimum is aligned to the centered footprint; clipboard origin offsets are accounted for separately.
- Building `y` is the planned ground base elevation. The complete footprint must have `min_height == max_height == y`; the planner and runtime reject uneven fixed-height foundations until controlled terraforming exists.
- Road elevation is the canonical ground block Y. The runtime places the road block one block above that surface. Every route starts one block north of its building entrance, uses contiguous four-neighbour cells without repeats, and ends on the public-square perimeter at clear_radius=9. The planner tries up to 16 deterministic access points across the four sides. Water-crossing routes are disabled; plans containing bridge cells are rejected until bridge decks and supports are implemented. Pending PR #115 additionally checks each route point against the schema v3 site radius.
- Tree candidate cells and the surrounding 5x5 canopy-clearance window are not considered buildable for footprints or roads.
- Roads are land-only in the current runtime; no unsupported floating bridge planks are placed.
- Road grade is limited to a maximum one-block change between adjacent dry cells; the planner rejects configuration values outside 0 or 1 to match the Paper runtime.
- Planner coordinates and numeric settings must be actual integers. Floats, strings and booleans are rejected; building_count is limited to 1–40 to match the runtime.

## Static verification snapshot — 2026-12-22

- All 15 structure IDs and footprint dimensions match across the structure catalog, `build_library.py`, and `FOOTPRINTS`; no mismatch was found.
- Checked the planner's strict integer inputs, 1–40 building cap, alternate plaza goals, road start/end/connectivity contract, land-only routing, tree-canopy clearance, full block-state verification, file/symlink policy, compressed and decompressed schematic limits, per-build clipboard reuse, disabled entity copying, WorldBorder checks and checkpoint resume safeguards. Existing limits remain 2 MiB per plan, 25,000 unique road cells and 8,000 block positions per schematic.
- Checked relative Markdown links in the settlement and Structures documentation; no missing targets were found.
- Rechecked the 15 generator specs against all 15 catalog entries and the legacy `FOOTPRINTS` map: IDs are unique, footprints/dimensions/floor counts agree, and the largest generated volume remains 5,814 positions (below the 8,000-position cap).
- Follow-up branches add strict planner metadata and A* validation (#96), Paper plaza validation (#101), schema v3 site-radius and full router-contract enforcement (#115), explicit checkpoint recovery validation (#102), the chapel bell support, chapel-candle preservation, townhouse/townhall staircase collision/headroom, and supported interior lighting and shared supported storage barrels across all 15 structures, plus clear-facing access and floor support for tavern smokers, the blacksmith blast furnace, the mill grindstone and tower chests and clear porch-to-interior entrance corridors and both door halves in all 15 structures, including facade-window/door collision fixes in `tavern_village_a`, `watermill_riverside_a` and `watchtower_border_a` (#103), and empty-plan QA correction (#129). These are pending Draft PRs, not yet part of the integration branch. PRs #110 and #116 are closed as superseded; #129 replaces #116 on the current #115 head.
- Source-level checks only; they do not replace Python tests, Gradle compilation, Paper import, or in-game inspection.

## Acceptance checklist

The workflow `.github/workflows/world-generation-runtime.yml` currently asserts schema v2 on the integration baseline. PR #115 updates the same workflow to assert schema v3 and the example `site_radius` of 48. After #115 is integrated, the workflow and runtime must move together. It attempts to:

- generate the structure library and a terrain-aware settlement plan;
- assert the plan schema version and site radius match the runtime contract and that at least one building is accepted;
- start an isolated Paper 1.21.11 server with THERIANWorldGen, THERIANStructures and WorldEdit;
- validate all generated schematics and verify the generated world surface/water samples;
- execute the settlement plan in the generated world;
- wait for the completion record and assert that every planned building emitted a successful block-by-block verification line.

A successful workflow run is required before runtime acceptance can be claimed. The follow-up PR runs are recorded in `docs/BRANCH_RECONCILIATION.md`: #96 (`51117587067`, `51117587070`), #101 (`51117796992`), #102 (`51131516671`, `51131516761`), #103 (`51143857250`, previous head `a36529e0`, job `157946336670` stopped before the first step; head `10f5fb25` had no workflow run; current head `03d3ae5d` run `51145211446`, job `157951019880`, stopped before the first step), #106 (`51143996624`, current docs head `9e14b922`, job `157946810051` stopped before the first step), #115 (`51137764067`, `51137764084`), current #129 (`51138217850`, `51138217893`), and superseded #116 (`51134653096`, `51134653135`). The latest #115 jobs (`157925035709`, `157925057786`), #129 jobs (`157926611518`, `157926612821`), #103 previous-head job (`157953125420`) and #106 current-head job (`157946810051`) returned `steps=null`; earlier #115 job `157914818752` also had an empty step list. The #116 jobs also returned `steps=null`. The current documentation head for #106 has workflow run `51143996624`; its job stopped before the first step. PR #110 runs (`51133063851`, `51133063685`) belong to the superseded branch and are not part of the active stack. The workflows therefore failed before test steps ran. No Python unittest, Gradle/JUnit command or Paper runtime test has executed. Compilation, automated tests and runtime acceptance remain **unconfirmed**.

## Remaining manual acceptance

Even after CI passes, inspect the generated settlement in-game for:

- foundation contact with actual terrain and absence of floating/buried floors;
- roof shape, doors, stairs/ladders and interior clearance;
- lighting, block-state orientation and visual consistency (the source-level BlockData verifier does not inspect block-entity NBT);
- road joins and transitions;
- player navigation and chunk/tick impact.

The first runtime does not terraform uneven plots, rotate schematics, build bridges, or roll back a partially pasted building. It does not place schematic entities or verify block-entity payloads such as container inventories. Use a disposable world and take a backup before production placement.
