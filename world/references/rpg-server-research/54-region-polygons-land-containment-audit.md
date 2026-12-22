# Atlas region polygons × draft continent outline v0.3

**Status:** geometric consistency audit. Both source layers remain draft/proposed.

Inputs:
- `world/maps/continent-outline-v0.3.geojson`, SHA `1380173348002827c30a88c40aba992d0952ede4`;
- `world/maps/world-atlas-v0.2.geojson`, SHA `9cd3b31ac9a8010ad62fbee3e987a223e2ec9740`.

## Results

| Feature | Type | Vertices outside outline | Boundary intersections | Classification |
|---|---|---:|---:|---|
| REG-NORTH-FORESTS | natural_region | 2 | 4 | crosses_outline |
| REG-EAST-HIGHLANDS | natural_region | 2 | 4 | crosses_outline |
| REG-WEST-VALLEYS | natural_region | 0 | 0 | within_outline |
| REG-CENTRAL-PLAINS | natural_region | 1 | 2 | crosses_outline |
| REG-SOUTH-COAST | natural_region | 0 | 2 | crosses_outline |
| KINGDOM-01 | political_region | 2 | 4 | crosses_outline |
| KINGDOM-02 | political_region | 2 | 4 | crosses_outline |
| KINGDOM-03 | political_region | 2 | 4 | crosses_outline |

Summary: 8 polygons, 1 within outline, 7 intersect/cross the outline, 0 fully disjoint polygons, 11 exterior vertices outside, 24 unique boundary intersection points.

## Important distinction

`REG-SOUTH-COAST` has no vertices outside the outline, but its polygon edges intersect the outline twice. Vertex-only validation would incorrectly label it as fully contained. The validator therefore checks both vertices and segment intersections.

`REG-WEST-VALLEYS` is the only polygon with all exterior vertices inside and no detected boundary intersection.

## Limits

- The continent outline is `draft`; it is not an authoritative coastline.
- All region polygons are `proposed`.
- The audit compares exterior rings only; holes are not subtracted from containment.
- This does not prove political borders, terrain suitability, ownership or legal boundaries.
- No coordinates or source geometries were modified.

Tool: `tools/research/validate_regions_land_containment.py`, with 9 tests including repository atlas integration and invalid-ring cases. Region exterior rings are rejected when open, self-intersecting or containing zero-length edges.
