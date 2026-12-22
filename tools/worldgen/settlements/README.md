# THERIAN Settlements Generation — foundation

Status: isolated settlement-generation prototype. It evaluates terrain, plans building footprints and A* road corridors, and emits JSON coordinates. Paper structure placement and in-client acceptance are not implemented.

## Ownership boundary

This package owns settlement-site evaluation, settlement layout, building metadata,
roads, and settlement QA. It does not generate heightmaps, hydrology, biome maps,
global coordinates, or modify Paper ChunkGenerator.

The package defines no serialized terrain format and no alternative coordinate
system. The current adapter calls the Core exporter's `build_cells` helper and
uses the exporter's LOCAL_XZ/world-origin convention. This is a Python integration
point, not a separately versioned interchange contract; changes to the Core helper
must be coordinated with its owner.

## Deterministic site candidate ranking

`site_selector.py` adds a first-pass candidate ranking layer over the same canonical `TerrainCell` mapping. It scans a bounded area with a fixed step, rejects incomplete windows, excessive slope/height variation, too little buildable land and excessive flood-screening ratio, then ranks candidates by buildable area, local grade, flood-screening ratio and configurable water proximity. Equal scores are resolved by X/Z order; minimum spacing prevents returning clusters of nearly identical centers.

This is a terrain suitability heuristic, not a final settlement-placement decision. It does not yet understand climate semantics, resource inventories, kingdom borders, transport network costs or cultural architecture. Biome restrictions are exact caller-supplied IDs; current `code:N` values must not be interpreted as named climates.

Tests:

```bash
python -m unittest tools.worldgen.settlements.tests.test_site_selector -v
```

## Automatic center selection

`planner.py` supports an optional `--auto-center` mode. The default remains the explicit center in the input JSON. Automatic mode ranks candidates from the supplied canonical terrain window, after reserving the full settlement radius and water-search halo; the ranking routine additionally requires a complete selection-radius window.

Example input: `world-generation/settlements/examples/auto-center-riverside-village-site.json`. It uses a larger bounded window than the fixed-center example so the selector can evaluate complete candidate areas. The runtime CI invokes this example after canonical natural layers are generated and checks that the selected center and settlement QA are present in the output.

This remains bounded heuristic screening, not global geography placement or lore approval.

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

`bridge_planner.py` now derives a conservative road elevation profile from the same
terrain cells. Dry road points sit one block above the canonical ground Y. A water
run is accepted only when water-surface elevations are present, both banks are
buildable and close in height, and a deck can maintain the configured water
clearance without an unsupported steep approach. It emits deck Y and support-point
markers. These are planning annotations, not bridge structures or block placement.

Run tests:

```bash
python -m unittest tools.worldgen.settlements.tests.test_road_router -v
```

## Known limitations

- Adapter currently calls Core's Python `build_cells` helper; it materializes only the requested area as Python objects, but Core's NumPy cell encoding still processes the full NPZ raster.
- Archetypes and footprints are reused from the existing structure catalog; regional zoning, settlement ranking, and distinct layout rules per archetype are not implemented yet.
- A* accounts for dry-terrain grade cost and marks bounded water crossings. Bridge profile planning emits deck elevation/support markers, but bridge structures, road block palettes, actual block placement and controlled terraforming are not implemented.
- No automatic schematic placement in Paper.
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

### Automatic center selection

planner.py can optionally choose a settlement center from a bounded canonical terrain window instead of using the fixed center in the input JSON:

```bash
python -m tools.worldgen.settlements.planner \
  --input world-generation/settlements/examples/riverside-village-site.json \
  --layers build/natural-layers/therian-natural-layers.npz \
  --output build/settlements/auto-riverside-village-plan.json \
  --origin-x 0 --origin-z 0 --sea-level 63 \
  --auto-center --selection-radius 24 --candidate-step 8 --min-center-spacing 64
```

The selector ranks only complete candidate windows and uses the same TerrainCell mapping as the planner. It insets candidate-center bounds by the complete settlement radius plus the planner's water-search halo; a selected center therefore cannot make the existing site window silently clip the settlement or its configured water search. The selected center and screening metrics are recorded under site_selection in the resulting plan. The fixed-center path remains the default and retains early bounds validation.

This remains a first-pass heuristic: the selector does not model regional climate, resource access, ownership, travel-network cost or lore suitability. A flat test window can rank deterministically but is not evidence that a real generated location is appropriate. The planner still performs detailed building-footprint and road checks after a center is selected.

Run the planner tests, including automatic-center selection:

```bash
python -m unittest tools.worldgen.settlements.tests.test_planner -v
```


`planner.py` composes the Core adapter, footprint evaluator and A* road router.
It reuses the structure catalog's `ARCHETYPES` and `FOOTPRINTS`; it does not
duplicate building IDs or dimensions. The planner checks every block cell of
each footprint, reserves accepted footprints, and connects each building's
north-facing entrance to the public-square perimeter using terrain-aware routes. Building footprints and road paths are constrained to the configured site radius. The CLI rejects terrain windows that do not cover the complete site radius and the relevant water-search halo.
It returns a JSON placement plan, including terrain QA and bridge-cell markers.
For each building entrance, the planner tries up to 16 deterministic access
points distributed across all four sides of the public-square perimeter. If the
nearest entrance is unreachable or its road/bridge profile cannot be built, it
tries another side before rejecting the building. Every accepted route must
remain inside the settlement radius and avoid reserved building cells.
It does not instantiate schematics or modify a Minecraft world.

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
