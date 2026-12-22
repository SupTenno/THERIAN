# THERIAN Settlements Generation — foundation

Status: first isolated engineering increment; not yet integrated with the canonical terrain bundle or Paper placement.

## Ownership boundary

This package owns settlement-site evaluation, settlement layout, building metadata,
roads, and settlement QA. It does not generate heightmaps, hydrology, biome maps,
global coordinates, or modify Paper ChunkGenerator.

The package defines no serialized terrain format and no alternative coordinate
system. The future integration adapter must be implemented against the canonical
World Generation Core contract after its owner publishes the authoritative schema,
field meanings, vertical datum, coordinate origin, and water/buildability semantics.
Until then, callers may supply in-memory terrain cells to unit-test the evaluator;
this is not a production interchange format.

## First implemented component

`site_evaluator.py` evaluates every terrain cell under a rectangular building
footprint. It rejects missing cells, excessive height variation, excessive
adjacent-cell height steps, water/river intersections, flood-risk cells,
non-buildable cells, and disallowed biomes. It reports reasons instead of
silently moving a building or inventing terrain values.

Water-clearance checks require the supplied terrain window to include the
relevant surrounding water features. The production adapter must request a
sufficiently wide window from World Generation Core and must not infer that
water is absent merely because it was omitted from a cropped sample.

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

- No production terrain-bundle adapter: waiting for the canonical World Generation Core contract.
- No settlement archetype planner yet.
- No terrain-cost road routing, bridge placement, or controlled terraforming.
- No automatic schematic placement in Paper.
- No permanent Minecraft save or in-client visual acceptance.
- The adjacent-cell height-step threshold is a preliminary rule, not a calibrated production threshold.
