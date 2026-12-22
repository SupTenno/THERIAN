# World-generation schema

This directory contains the versioned exchange contract used to join terrain and
planning outputs without conflating geographic candidates with generated blocks.

## Current contract

- `world-manifest-1.0.0.schema.json` — JSON Schema Draft 2020-12 for the
  deterministic manifest produced by `tools/worldgen/build_world_manifest.py`.
- The manifest records `world_id`, `continent_id`, generation seed, the
  local-raster to Minecraft X/Z transform, the vertical reference, region IDs,
  QA results, and SHA-256 digests for all required source and derived artifacts.
- `tools/worldgen/validate_world_manifest.py` validates the manifest and
  verifies that every referenced artifact exists and still matches its digest.

## Coordinate contract

- Raster column index maps to local +X.
- Raster row index maps to local +Z.
- A local cell `(x, z)` maps to Minecraft block coordinates
  `(origin_x + x, origin_z + z)`.
- Y is always a Minecraft vertical block coordinate. Heightmap values remain
  relative to the manifest's `sea_level_y` until converted by the exporter.
- Current origin and continent identifiers are explicitly provisional. They
  must not be interpreted as approved global lore geography or as a final
  seven-continent placement.

## Compatibility

Schema versions are immutable contracts. A breaking field or semantic change
requires a new schema version and an explicit migration/compatibility policy.
Unknown versions must be rejected rather than silently interpreted.

The manifest is an index and provenance contract; it does not replace the
binary Paper terrain bundle, GeoJSON geometry, or NPZ natural-layer arrays.
Planning outputs retain `candidate_only` status and are not build instructions.
