# THERIAN WorldGen coordinate contract

**Status:** integration contract / implementation gate. This document does not approve any map origin or change terrain data.

## Purpose

Define one explicit coordinate contract for the existing terrain bundle, spatial annotations, settlement plans, and Paper placement. Prevent a local raster coordinate from being silently interpreted as a global/game coordinate.

## Canonical coordinate spaces

### 1. Raster-local coordinates

- Identifier: `LOCAL_XZ`.
- Axes: X increases east/right across the raster; Z increases south/down in raster indexing.
- Integer values address raster cells, not block centres.
- Valid bounds are `0 <= x < width` and `0 <= z < height`.
- For a cell centre in block coordinates, use `(origin_x + x + 0.5, origin_z + z + 0.5)`.

### 2. Minecraft world block coordinates

- Identifier: `MINECRAFT_BLOCK_XZ`.
- Integer X/Z address Minecraft block columns.
- The only valid conversion from raster-local cell `(x,z)` is:
  `world_x = origin_x + x`, `world_z = origin_z + z`.
- The inverse conversion is:
  `local_x = world_x - origin_x`, `local_z = world_z - origin_z`.
- All additions/subtractions must be checked for signed 32-bit overflow before use.
- No global lore/geographic coordinate system is implied by this conversion.

### 3. Raster metadata / origin status

- A bundle origin is a placement offset, not proof that the continent has an approved global map position.
- Until an approved world origin is recorded, metadata must state `origin_status=local_generation_origin_only`.
- A pipeline must not merge, compare, or route coordinates from different coordinate spaces without explicit conversion and matching origin metadata.

## Required bundle metadata (next format revision)

The current `THERIAN1` binary header remains unchanged and remains the runtime source for terrain cells. Its existing `origin_x` and `origin_z` fields retain their current meaning.

A companion JSON manifest must declare:
- `coordinate_contract_version: 1`
- `raster_coordinate_system: LOCAL_XZ`
- `world_coordinate_system: MINECRAFT_BLOCK_XZ`
- `origin_x`, `origin_z`
- `origin_status: local_generation_origin_only | approved_world_origin`
- `resolution: [width, height]`
- `cell_addressing: integer_block_columns`
- `source_bundle_sha256`

The manifest must be generated from the exact binary bundle and validated against its header. A missing or mismatching field is a hard error for downstream integration, not an implicit default.

## Required spatial-annotation metadata

Spatial annotations must declare `coordinate_system=LOCAL_XZ`, `coordinate_contract_version=1`, raster dimensions, and the exact source terrain/layer fingerprint. They must not claim to be in Minecraft world coordinates while the global origin is unapproved.

## Settlement plan contract

A settlement input must carry:
- the coordinate contract version and coordinate system;
- source bundle SHA-256 (or a precisely documented terrain-layer fingerprint before bundle export);
- `origin_x` and `origin_z`;
- raster width/height;
- site centre and all samples in one declared coordinate space.

The planner must reject mixed coordinate systems, mismatched origin/dimensions, stale fingerprints, non-finite terrain values, and out-of-raster samples. It must not silently use an arbitrary nearest sample when no sample lies within an explicitly bounded sampling radius.

The implemented settlement plan schema v3 stays in `LOCAL_XZ`. Its `x/z` values are local raster coordinates; `world_x/world_z` preserve the source Minecraft block coordinates. The same dual representation is used for site centre, placements, roads, bridge cells, and rejected candidates. The plan carries the exact natural-layer NPZ SHA-256, raster dimensions, origin, requested world bounds, and `target_world_key`. It remains `candidate_only`; `runtime_placement_enabled=false` until a Paper consumer validates the loaded world identity and bundle fingerprint.

## Runtime placement gate

Before any schematic paste:
1. Validate the plan schema and contract version.
2. Validate that plan source fingerprint matches the loaded terrain bundle manifest.
3. Convert its local coordinates using the loaded bundle origin with checked arithmetic.
4. Validate complete X/Y/Z bounds, world border, and target world identity.
5. Require an explicit administrator confirmation for destructive/large pastes.
6. Log site ID, schematic ID, coordinate conversion, source fingerprint, and placement result.

The current manual `/therianstructures paste <id> <x> <y> <z>` command is an administrative primitive, not the automatic plan adapter. Do not describe it as integrated placement.

## Compatibility and migration

- Do not silently change the existing `THERIAN1` header or its cell layout.
- Existing consumers without the new manifest remain legacy readers and cannot consume settlement plans automatically.
- Any binary-format evolution requires a new explicit format version, a reader compatibility test, and exporter/loader agreement.
- The local 1200x1200 prototype is not the global seven-continent atlas.
- No origin, political boundary, settlement location, route, or lore coordinate is approved by this document.

## Acceptance tests

A conforming implementation must prove:
- origin 0,0 and nonzero positive/negative origins round-trip correctly;
- X/Z edges map correctly, with no off-by-one errors;
- integer overflow is rejected;
- dimension, origin, coordinate-system, and fingerprint mismatch are rejected;
- out-of-bounds sites and missing/too-distant terrain samples are rejected;
- plans cannot be pasted into a world with a different bundle fingerprint;
- legacy THERIAN1 readers still parse the unchanged binary header and cell layout.

## Explicit non-goals

This contract does not change terrain generation, hydrology, biome selection, settlement layout, building balance, global geography, or Paper block-generation behaviour. Those remain separate concerns.
