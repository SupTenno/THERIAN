# THERIAN Settlements Generation — foundation

Status: integrated planning and Paper runtime placement path. Python evaluates canonical terrain, plans building footprints and A* road corridors; THERIANStructures consumes the versioned JSON plan and places verified schematics in Paper 1.21.11. Human visual acceptance is still pending.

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
footprint. It rejects missing cells, excessive height variation, excessive
adjacent-cell height steps, water/river intersections, flood-risk cells,
non-buildable cells, and disallowed biomes. It reports reasons instead of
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
are impassable; steep adjacent height steps are rejected; short water/river runs
can be returned as bridge cells when bridge policy allows them. The output is a
coordinate path and bridge-cell list, not a Minecraft road or bridge schematic.

Run tests:

```bash
python -m unittest tools.worldgen.settlements.tests.test_road_router -v
```

## Known limitations

- Adapter currently calls Core's Python `build_cells` helper; it materializes only the requested area as Python objects, but Core's NumPy cell encoding still processes the full NPZ raster.
- Archetypes and footprints are reused from the existing structure catalog; regional zoning, settlement ranking, and distinct layout rules per archetype are not implemented yet.
- A* accounts for dry-terrain grade cost and marks bounded water crossings. Bridge deck elevation, bridge structures, road block palettes, and controlled terraforming are not implemented.
- Bridge supports/decks and controlled terraforming are not implemented; canonical plans reject water crossings.
- Human in-client visual acceptance of the generated settlement and road appearance is still required.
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
- Buildability here means land and not water only. Slope and footprint checks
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

`planner.py` composes the Core adapter, footprint evaluator and A* road router.
It reuses the structure catalog's `ARCHETYPES` and `FOOTPRINTS`; it does not
duplicate building IDs or dimensions. The planner checks every block cell of
each footprint, reserves accepted footprints, and connects each building's
north-facing entrance to the public-square perimeter using terrain-aware routes.
For each building it tries up to 16 deterministic access points distributed
across all four sides of the square. Building footprints and road paths are
constrained to the configured site radius. The CLI rejects terrain windows that
do not cover the complete site radius and the relevant water-search halo.

The canonical output is `schema_id=therian:settlement-plan`,
`schema_version=2`. It includes the validated `site_radius`, terrain QA,
canonical ground elevation for every road cell, bridge-cell markers (currently
required to be empty), and SHA-256
provenance for both the source NPZ and exact Paper `terrain.bundle`. The Paper
runtime checks the same bundle digest before accepting the plan. Coordinates,
bounds and numeric settings must be actual JSON integers; floats, strings and
booleans are rejected. `site.id` must match the runtime's 3–80 character
lowercase identifier rule, and `allowed_biomes` must be an array of non-empty
strings. Router output is independently checked for endpoints, terrain coverage,
four-neighbour continuity, duplicate cells, reserved cells and bridge
compatibility before it enters the plan. `building_count` is limited to 1–40
and `site_radius` to 12–512 blocks to match the runtime. Building foundations
require a flat footprint, and the planner rejects non-zero `max_height_delta`.
It also rejects `allow_bridges=true` until Paper bridge placement is implemented.

The planner does not itself modify a Minecraft world. The separate
`THERIANStructures` Paper plugin consumes the canonical plan, pastes and
verifies every schematic block, lays the supported road material, and writes a
restart-safe progress checkpoint. The integration workflow runs both plugins
on Paper 1.21.11; its successful completion is not yet established because
GitHub Actions currently fails before runner assignment. Human visual acceptance
remains required.

The checked-in bounded example is
`world-generation/settlements/examples/riverside-village-site.json`. It is a
planning input, not an approved lore settlement location.

Run all settlement tests from the repository root:

```bash
python -m unittest discover -s tools/worldgen/settlements/tests -v
```

The main WorldGen runtime workflow installs the pinned project requirements,
runs this test directory, and executes the planner against the generated canonical
natural-layer raster before building and starting the Paper test server.

The bounds must cover the full settlement radius, every building footprint,
road corridors and the configured water-distance halo. Do not treat a cropped
window as evidence that omitted terrain contains no water.
