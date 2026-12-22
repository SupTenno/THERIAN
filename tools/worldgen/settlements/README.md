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
- Bundle v1 contains no flood-risk evidence. Adapter cells use
  `FloodStatus.UNKNOWN`; unknown is not treated as safe and blocks placement
  by default. An explicit site-level override permits only provisional
  placement and leaves the plan marked as requiring flood review.
- Requested terrain windows must be fully inside the source raster. The adapter
  now rejects incomplete/out-of-bounds windows instead of silently clipping them.
- The adapter can emit a source descriptor with the exact NPZ SHA-256, dimensions,
  coordinate-contract version, origin and requested world bounds. The fingerprint
  is computed by streaming the file and does not load a second copy into memory.
- Biome codes are exposed as `code:N` because the shared numeric-to-name mapping
  is not yet published as a Python contract.
- Buildability here means land and not water only. Slope and footprint checks
  remain the evaluator's responsibility; richer buildability annotations are
  not silently inferred.
- The adapter depends on the current `build_cells` helper in the core exporter.
  If the owning team changes its inputs or semantics, update this adapter only
  after agreeing the contract with that owner.

The requested bounds must include the building footprints, road corridors and
the complete water-search halo. The adapter rejects bounds that are not fully covered by the raster; it never
silently clips a requested planning window.

Run adapter tests:

```bash
python -m unittest tools.worldgen.settlements.tests.test_terrain_bundle_adapter -v
```


## Integrated terrain-aware settlement planner

`planner.py` composes the Core adapter, footprint evaluator and A* road router.
It reuses the structure catalog's `ARCHETYPES` and `FOOTPRINTS`; it does not
duplicate building IDs or dimensions. The planner checks every block cell of
each footprint, reserves accepted footprints, and connects each building's
north-facing entrance to the public-square perimeter using terrain-aware routes. Building footprints are constrained to the configured site radius.
It returns a schema-version-3 JSON placement plan, including terrain QA,
bridge-cell markers and a tri-state flood assessment. Unknown flood status
blocks placement by default.
It does not instantiate schematics or modify a Minecraft world.

The CLI input must declare the coordinate contract and use Minecraft block coordinates
for its requested site centre and bounds. The generated plan is converted back to
LOCAL_XZ and keeps the corresponding world coordinates for traceability. It also
stores the exact natural-layer NPZ SHA-256 and raster origin/dimensions. A logical
target-world key is recommended; it is not a substitute for runtime world UUID
verification.

Example input format:

```json
{
  "coordinate_contract_version": 1,
  "coordinate_system": "MINECRAFT_BLOCK_XZ",
  "site": {
    "id": "riverside_village_01",
    "target_world_key": "continent_01",
    "type": "village",
    "center": {"x": 600, "z": 600},
    "seed": 20261222,
    "building_count": 8,
    "radius": 48,
    "min_water_clearance": 5
  },
  "bounds": [520, 520, 680, 680]
}
```

Validate an exported plan against schema v3, the coordinate contract and the exact NPZ fingerprint:

```bash
python tools/worldgen/settlements/validate_settlement_plan.py --plan build/settlement-plan.json --layers build/natural-layers/therian-natural-layers.npz --target-world-key continent_01
```

The validator is a preflight only. It does not authorize or perform Paper block placement.

Run planner tests:

```bash
python -m unittest tools.worldgen.settlements.tests.test_planner -v
```

The bounds must cover the full settlement radius, every building footprint,
road corridors and the configured water-distance halo. Do not treat a cropped
window as evidence that omitted terrain contains no water.
