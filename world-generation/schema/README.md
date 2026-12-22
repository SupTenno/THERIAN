# World-generation schema

The schema directory contains versioned exchange contracts for THERIAN world
generation. Schema versions are immutable: breaking changes require a new
version and an explicit migration policy.

## Geography model 1.0.0

`world-geography-1.0.0.schema.json` defines the canonical package shape for
continent, region, water-feature, site-candidate, route-candidate and object-
placement records. It fixes stable IDs, local X/Z geometry, status transitions,
and the rule that route/object annotations do not themselves place blocks.

This is the target exchange model for future integration. The current pipeline
does not yet emit a complete document conforming to this schema; its existing
GeoJSON/NPZ files remain separate artifacts referenced by the manifest.

## Manifest 1.0.0

`world-manifest-1.0.0.schema.json` describes the deterministic index produced
by `tools/worldgen/build_world_manifest.py`. It joins the existing outputs:

- source heightmap and its seed/encoding metadata;
- natural-layer archive and hydrology QA report;
- derived rivers;
- spatial annotations and candidate settlement/route data;
- buildability footprints;
- Paper terrain bundle and its metadata sidecar.

The manifest records stable world/continent identifiers, the raster-to-world
coordinate transform, Minecraft vertical reference, region identifiers,
quality flags, and SHA-256 digests for all referenced artifacts.

Run:

```bash
python tools/worldgen/build_world_manifest.py
python tools/worldgen/validate_world_manifest.py
```

The validator applies the published Draft 2020-12 JSON Schema, runs additional
cross-field checks, rejects unsafe artifact paths, checks that all required
artifacts exist, and verifies their SHA-256 digests.

## Coordinate contract

- Raster column index maps to local +X.
- Raster row index maps to local +Z.
- A local cell `(x, z)` maps to Minecraft block coordinates
  `(origin_x + x, origin_z + z)`.
- Y is a Minecraft vertical block coordinate. Heightmap values remain relative
  to the manifest's `sea_level_y` until converted by the exporter.
- The current origin and continent identifiers are provisional. They are not
  approved global lore geography or the final placement of the seven
  continents.

## Scope and limitations

The manifest is an index and provenance contract. It does not replace the
binary Paper terrain bundle, GeoJSON geometry, or NPZ natural-layer arrays.
Planning outputs remain `candidate_only`; they are not instructions to build
structures or modify terrain.

The current manifest unifies references and coordinate metadata, but the
individual raster and planning layers are not yet packed into one binary
runtime format. Consumers must read the artifact appropriate to their task.
