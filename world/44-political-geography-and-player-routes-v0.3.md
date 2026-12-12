# THERIAN — political geography and player-route study v0.3

**Status:** working design atlas; not a Minecraft save and not approved for building placement.

## Source constraints
Based on `world/09-source-sketch-analysis.md`, `world/08-terrain-skeleton-draft.md`, and `world/24-player-first-world-design-principles.md`:
- Preserve one irregular horizontal continent, approx. 1200×1200.
- Keep 100-block grid and 600-block major sectors.
- The legible list contains three kingdoms, one Adventurers' City, one trading tower, one temple and one village.
- Do not turn illegible labels or +350/−350 marks into invented facts.
- Do not assume compass orientation from the source sketch.

## Working political regions
The map now has three large realm territories and two non-kingdom regions:
1. **Западная Марка** — western river basin, mixed woodland, broad lowland, meadows, wetlands and crossings.
2. **Северное Королевство** — north-central plateau, conifer forest, broken stone ridge, saddles and interior valley.
3. **Восточная Корона** — eastern foothills, rocky woodland, separate massif, coves and coastal route.
4. **Город авантюристов** — independent free territory, with hinterland and approach routes; not a capital of any kingdom.
5. **Пограничье** — sparse buffer/marchland for expeditions and contested borders.

Names are working names, not established lore. Boundaries must be adjusted to validated watersheds, rivers and mountain passes; do not use arbitrary straight borders across terrain.

## Terrain v0.3 design adjustment
The previous v0.2 heightmap produced an overly dominant ridge and a route crossing a high summit. v0.3 is a lowland-first revision:
- 90.4% of land lies below relative height 38.
- 99th percentile is about 66.9; maximum about 72.1.
- Two limited highland groups remain, but the central pass is lowered.
- Broad rolling lowlands and coast remain the default.
- River corridors are carved into the surface; their water blocks and floodplains still need Minecraft import work.

## Player-eye route study
Four routes are profiled against the revised heightmap:
- Western Road: relief about 18.6 blocks over the sampled route.
- Northern Pass: relief about 23.5 blocks.
- Central Valley: relief about 13.1 blocks.
- Eastern Track: relief about 19.5 blocks.

These are sampled height profiles, not first-person screenshots. River-channel cuts can create sharp local drops and must be widened/graded into natural banks before the terrain is accepted.

## Acceptance before building
1. Finish coast, rivers, floodplains and watershed checks.
2. Add natural-region polygons and forest density/clearing masks.
3. Add walkable terrain grades, trail corridors and view corridors.
4. Test all four routes in Minecraft at eye height; check near/mid/far views.
5. Confirm each kingdom has a contiguous usable territory and enough buildable land.
6. Generate the external ocean chunk region so the sea continues in every direction beyond the authoring atlas.
7. Export and inspect the complete bare continent in Minecraft.
8. Freeze geography before creating cities and buildings.

## Important
The 1200×1200 atlas is only the authoring area for the continent. It is not a world boundary. Infinite-seeming ocean requires an external deterministic ocean chunk generator; see `world/42-infinite-ocean-generation-spec.md`.
