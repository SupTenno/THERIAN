# THERIAN Settlements Generation — foundation

Status: first isolated engineering increment; not yet integrated with the live terrain bundle or Paper placement.

## Ownership boundary

This package owns settlement-site evaluation, settlement layout, building metadata,
roads, and settlement QA. It does not generate heightmaps, hydrology, biome maps,
global coordinates, or modify Paper ChunkGenerator.

The current repository does not yet expose a documented machine-readable contract
under `world-generation/schema/`. Until the terrain owner publishes that contract,
this package uses the explicitly provisional normalized fixture
`therian.terrain.snapshot.v1`. It must be replaced by an adapter to the canonical
terrain bundle once its public fields and coordinate semantics are agreed. Do not
silently treat this fixture as the production bundle format.

## First implemented component

`site_evaluator.py` evaluates every terrain cell under a rectangular building
footprint. It rejects missing cells, excessive height variation, excessive local
slope, water/river intersections, flood-risk cells, non-buildable cells, and
disallowed biomes. It reports reasons instead of silently moving a building or
inventing terrain values.

Run tests from repository root:

```bash
python -m unittest tools.worldgen.settlements.tests.test_site_evaluator -v
```

## Known limitations

- No production terrain-bundle adapter yet.
- No settlement archetype planner yet.
- No terrain-cost road routing, bridge placement, or controlled terraforming.
- No automatic schematic placement in Paper.
- No permanent Minecraft save or in-client visual acceptance.
- Slope currently uses neighboring height differences in block units; the
  threshold is a normalized configuration that needs calibration against the
  canonical terrain contract before production use.
