# THERIAN — route and river QA v1.6

## Trade routes placed in the Anvil world

The three corridor proposals from `THERIAN_trade_corridors_v1.5.geojson` are now represented by blocks in the v1.6 world:
- central wheel track: gravel;
- shoulders: coarse dirt;
- nominal total width: approximately 3 blocks;
- tree placement is suppressed on the route footprint.

Raster checks:
- 1,104 unique route centreline cells;
- approximately 4,183 route-footprint cells including shoulders;
- no overlap with the river-water raster on the sampled route cells.

The roads intentionally follow local terrain instead of being forcibly graded to a fixed slope. This avoids large artificial embankments and cuts, but can leave stair-step climbs. A Minecraft-client traversal test is still required before accepting the routes.

## Tributary correction

Each tributary is now trimmed at its first contact with its main river. Its centreline water profile is interpolated monotonically down to the main-channel junction.

Validation:
- RIVER-01 tributary: 63 centreline points; 0 uphill transitions.
- RIVER-02 tributary: 99 centreline points; 0 uphill transitions.
- RIVER-03 tributary: 31 centreline points; 0 uphill transitions.
- RIVER-04 tributary: 49 centreline points; 0 uphill transitions.

The main-river profiles remain monotonically descending to their coastal outlets. These are raster/profile checks, not an in-game fluid simulation test.

## Save validation

- 4,845 chunk records across 12 Anvil region files.
- All chunk payloads decompressed successfully.
- Chunk coordinates agree with their containing region files.
- 2,839 chunks contain a gravel palette entry; 1,618 contain coarse dirt. These counts include natural terrain, so they are not road-only counts.

## Remaining acceptance tests

1. Walk all three routes in Minecraft 26.3.
2. Inspect road continuity, stair transitions, edges and vegetation clearance at player height.
3. Check each tributary visually for banks, water level, junction shape and downstream flow.
4. Test river crossings and bridges if route geometry changes.
5. Do not place settlements until geography and routes are accepted.
