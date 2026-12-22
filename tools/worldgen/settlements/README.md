# THERIAN Settlements Generation — foundation

Status: terrain-aware settlement planner with a Paper/WorldEdit placement runtime in Draft integration. It evaluates terrain, plans building footprints and A* road corridors, and emits version-2 JSON plans. Automated Paper runtime acceptance and in-client visual acceptance remain pending.

## Ownership boundary

This package owns settlement-site evaluation, settlement layout, building metadata,
roads, and settlement QA. It does not generate heightmaps, hydrology, biome maps,
global coordinates, or modify Paper ChunkGenerator.

The package defines no serialized terrain format and no alternative coordinate
system. The current adapter calls the Core exporter's `build_cells` helper and
uses the exporter's LOCAL_XZ/world-origin convention. This is a Python integration
point, not a separately versioned interchange contract; changes to the Core helper
must be coordinated with its owner.

## First implemented component

`site_evaluator.py` evaluates every terrain cell under a rectangular building
footprint. It rejects missing cells, any height variation across fixed-height building foundations, excessive
adjacent-cell height steps, water/river intersections, flood-risk cells,
non-buildable cells (including tree candidates and their two-block canopy clearance), and disallowed biomes. It reports reasons instead of
silently moving a building or inventing terrain values.

Water-clearance checks require the supplied terrain window to include the
surrounding area out to the configured maximum water distance. A cropped window
that omits nearby water can produce a false acceptance; callers must include
a sufficient halo and reject incomplete windows.

Run tests from repository root:

```bash
python -m unittest tools.worldgen.settlements.tests.test_site_evaluator -v
```

## Terrain-aware road routing

`road_router.py` adds deterministic four-neighbour A* routing over the same
in-memory `TerrainCell` values. Missing terrain and blocked building footprints
are impassable and steep adjacent height steps are rejected. The generic router
can mark short water/river runs as bridge cells, but the settlement planner now
disables bridges because the Paper runtime has no supported deck/support system.
Routes that require crossing water are rejected rather than exported as floating planks.

Run tests:

```bash
python -m unittest tools.worldgen.settlements.tests.test_road_router -v
```

## Known limitations

- Adapter currently calls Core's Python `build_cells` helper; it materializes only the requested area as Python objects, but Core's NumPy cell encoding still processes the full NPZ raster.
- Archetypes and footprints are reused from the existing structure catalog; regional zoning, settlement ranking, and distinct layout rules per archetype are not implemented yet.
- A* accounts for dry-terrain grade cost and marks bounded water crossings. Bridge deck engineering, bridge supports/railings, road block palettes, and controlled terraforming are not implemented. Settlement plans therefore use land-only roads. Until terraforming exists, fixed-height building footprints must be perfectly level.
- The Paper placement runtime consumes schema version 2 and places schematics/roads; it additionally rejects any plan whose building base Y differs from the footprint's minimum or maximum terrain Y. See `plugins/therian-structures/README.md` for the command and operational limits.
- No permanent Minecraft save or in-client visual acceptance.
- The adjacent-cell height-step threshold is a preliminary rule, not a calibrated production threshold.

## Adapter to the existing World Generation Core layers

`terrain_bundle_adapter.py` now reads the existing `therian-natural-layers.npz`
and delegates cell encoding to `tools.worldgen.export_terrain_bundle.build_cells`.
It therefore reuses the existing ground/water/river/biome flags, sea-level offset,
and LOCAL_XZ + world-origin convention rather than inventing another interchange
format. It requires a bounded world-coordinate window (max X/Z exclusive) and
materializes only that region as Python objects. The Core helper still encodes
the full raster in a NumPy array before slicing, so this reduces Python-object
overhead but does not yet avoid full-raster array processing or memory.

Important limits of bundle v1:
- The bundle does not contain an explicit flood-risk field. The adapter derives
  a conservative screening heuristic from priority-flood depression depth and
  proximity/elevation relative to the nearest ocean, river or lake surface.
  The current heuristic flags depressions of at least 2 blocks and low ground
  within 8 blocks of water when it is no more than 2 blocks above that surface.
  This is not a hydrological flood simulation; an unflagged cell is not a
  guarantee of flood safety and still needs regional review.
- Biome codes are exposed as `code:N` because the shared numeric-to-name mapping
  is not yet published as a Python contract.
- Buildability here means land, not water, and outside the 5x5 clearance window around every generated tree candidate. Slope and footprint checks
  remain the evaluator's responsibility; richer buildability annotations are
  not silently inferred.
- The adapter depends on the current `build_cells` helper in the core exporter.
  If the owning team changes its inputs or semantics, update this adapter only
  after agreeing the contract with that owner.

The requested bounds must include the building footprints, road corridors and
the complete water-search halo. The adapter rejects bounds that extend beyond the canonical raster instead of silently clipping them. The CLI also verifies that the requested window covers the complete settlement radius and water-search halo before loading it.

Run adapter tests:

```bash
python -m unittest tools.worldgen.settlements.tests.test_terrain_bundle_adapter -v
```


## Integrated terrain-aware settlement planner

The canonical plan producer consumed by THERIANStructures is
`tools/worldgen/settlements/planner.py`. The older
`tools/worldgen/structures/plan_settlement.py` remains in place for its
existing compatibility tests and supplies the shared `ARCHETYPES` and
`FOOTPRINTS` constants; its JSON output is not consumed by the Paper runtime.
Do not generate one settlement through both planners and combine their plans.

`planner.py` composes the Core adapter, footprint evaluator and A* road router.
It reuses the structure catalog's `ARCHETYPES` and `FOOTPRINTS`; it does not
duplicate building IDs or dimensions. The planner checks every block cell of
each footprint, reserves accepted footprints, and connects each building's
north-facing entrance to the public-square perimeter using terrain-aware routes. For each building, the planner tries up to 16 deterministic access points distributed across all four sides of the square; an unreachable or blocked side does not immediately reject an otherwise placeable building. Building footprints and road paths are constrained to the configured site radius. The CLI rejects terrain windows that do not cover the complete site radius and the relevant water-search halo.
It returns a version-2 JSON placement plan, including terrain QA, bridge-cell markers, and a surface Y value for every road point. Road points use canonical ground elevations. Water-crossing routes are rejected until a supported bridge design exists. Coordinate bounds, center coordinates and numeric planning settings must be actual integers; fractional numbers, strings and booleans are rejected instead of being truncated or coerced. `building_count` is limited to 1–40 to match the Paper runtime.
It does not instantiate schematics or modify a Minecraft world.

The checked-in bounded example is
`world-generation/settlements/examples/riverside-village-site.json`. It is a
planning input, not an approved lore settlement location.

Run all settlement tests from the repository root:

```bash
python -m unittest discover -s tools/worldgen/settlements/tests -v
```

The planner CLI requires the matching `THERIAN1` bundle as well as the
natural-layer NPZ. It reads `terrain.bundle.json`, verifies the binary header,
bundle SHA-256 and source-layer SHA-256, and takes the world origin from that
manifest; origin flags are not accepted as independent defaults. The input file
must declare `coordinate_contract_version: 1` and
`coordinate_system: "MINECRAFT_BLOCK_XZ"`. Site centers and bounds are world
block coordinates, while raster cells remain `LOCAL_XZ` inside the adapter.

Example:

```bash
python -m tools.worldgen.settlements.planner \
  --input world-generation/settlements/examples/riverside-village-site.json \
  --layers build/natural-layers/therian-natural-layers.npz \
  --bundle build/worldgen/terrain.bundle \
  --output build/settlements/riverside-village-plan.json
```

The generated schema-v2 plan carries the coordinate contract version, world
coordinate system, terrain origin and resolution, origin status and source bundle
fingerprint. The Paper runtime checks those values against the matching
THERIANWorldGen world marker before placing any blocks.

The main WorldGen runtime workflow installs the pinned project requirements,
runs this test directory, and executes the planner against the generated canonical
natural-layer raster and matching terrain bundle before building and starting the
Paper test server.

The bounds must cover the full settlement radius, every building footprint,
road corridors and the configured water-distance halo. Do not treat a cropped
window as evidence that omitted terrain contains no water.
