# THERIAN — block-grid architectural sketchbook v0.1

**Status:** architectural concept sketches and dimensional standards; no buildings are placed in the world at this stage.  
**Purpose:** establish a consistent visual language and exact Minecraft-block geometry before the later building phase.

## 1. Shared architectural language

THERIAN uses restrained dark-fantasy medieval construction while retaining recognizable Minecraft block forms. Buildings must look assembled from real blocks, not smoothed 3D concept art.

### Construction rules
- All dimensions are integer block counts. Footprints are inclusive block dimensions.
- Structural walls are normally 1 block thick; important stone public buildings may use 2-block outer piers and corner masses.
- Main public doors: 3 blocks wide × 3 blocks high where the function requires a major entrance; ordinary doors remain 1 × 2.
- Main streets and public passages: at least 2 blocks clear width; civic approaches should be 5–7 blocks wide.
- Normal interior clear height: 3 blocks minimum; halls and guild spaces target 4–6.
- Roofs are designed by cross-section first. Stair orientation, half, shape, slab placement and eaves must be explicit.
- Every footprint includes the outermost eaves and projecting supports in its stated maximum dimensions.
- No decorative block may intrude into the clear player route.

## 2. Shared block families

Use the following vanilla Java Edition block families as the baseline. Exact block states are recorded by the structure generator during implementation.

| Role | Primary family | Secondary/detail family |
|---|---|---|
| Heavy foundations | stone_bricks, cracked_stone_bricks, cobblestone | andesite, mossy_stone_bricks |
| Timber frame | spruce_log, stripped_spruce_log | spruce_planks, spruce_trapdoor |
| Main timber walls | spruce_planks, dark_oak_planks | spruce_stairs, spruce_slab |
| Roofs | deepslate_tiles, deepslate_tile_stairs, deepslate_tile_slab | dark_oak_stairs/slabs for selected rural roofs |
| Public stone façades | stone_bricks, tuff_bricks | polished_andesite, chiseled_stone_bricks |
| Metal accents | iron_bars, chains, lantern | copper_grate only where appropriate |
| Glazing | glass_pane, tinted_glass | iron_bars as protective grilles |
| Terrain integration | cobblestone, coarse_dirt, gravel, rooted_dirt | mossy_cobblestone, stone buttons |

Do not use every family on every building. A building normally uses one dominant structural family, one roof family and one accent family.

## 3. Architectural archetypes

These are dimensional design targets, not approved settlement placements or completed structures.

### A. Rural house — 11 × 13 block maximum envelope
- Main footprint: 9 × 11; roof/eaves envelope: 11 × 13.
- Foundation: 1 block high, stepped to the terrain.
- Ground floor: 4 clear blocks; optional loft beneath roof.
- Roof: two primary slopes, 1-block eaves, 1-block ridge cap; avoid an oversized single roof.
- Palette: cobblestone/stone-brick foundation, spruce frame and walls, dark-oak or deepslate roof.
- Variation comes from gable direction, porch, chimney position and wall infill, not random palette changes.

### B. Kingdom civic hall — 19 × 25 block maximum envelope
- Main hall footprint: 15 × 21; envelope includes corner towers and roof overhangs.
- Public hall: 5 clear blocks high; side rooms 3–4.
- Façade rhythm: central entrance bay, two balanced side bays, vertical corner piers.
- Roof: main ridge plus lower side wings; separate roof masses over towers.
- Palette: stone_bricks/tuff_bricks, spruce or dark-oak structural accents, deepslate roof.
- Silhouette must read as a civic hall from a distance, not a plain rectangular box.

### C. Adventurers' guild — 23 × 29 block maximum envelope
- Main footprint: 19 × 25; envelope includes porch, rear service wing and eaves.
- Main hall: 7 × 11 clear floor area, 5 blocks clear height.
- Entrance porch: 5 blocks wide; doors 3 × 3.
- Secondary wing: records/dispatch and storage; no required underground rooms.
- Roof: central high gable with lower perpendicular wing; expose the roof intersection in the sketch before construction.
- Palette: stone-brick base, spruce frame, dark-oak details, deepslate roof, warm lantern light.

### D. Trading tower — 13 × 13 block maximum envelope
- Main shaft footprint: 9 × 9; outer corner buttresses and eaves fit within 13 × 13.
- Height target: 31 blocks to parapet, 38 to roof/final marker.
- Base: 2-block thick visual mass at corners; upper shaft steps back.
- Openings: narrow vertical windows; public counter/entrance at ground level.
- Roof: compact four-sided roof or crenellated parapet; choose one coherent silhouette, do not combine both indiscriminately.
- Palette: stone_bricks, andesite, spruce/dark-oak details, deepslate.

### E. Temple — 25 × 31 block maximum envelope
- Main footprint: 19 × 25; envelope includes stair approach and roof eaves.
- Nave: 7 blocks clear width, 6–7 clear height.
- Entrance: broad stair, 5-block-wide portico and 3 × 3 doorway.
- Roof: central ridge with two lower side masses; front gable and rear apse must be resolved in plan.
- Palette: stone_bricks/tuff_bricks, polished_andesite, restrained chiseled accents, deepslate roof.
- Landmark silhouette should be visible across the surrounding lowlands without requiring excessive height.

## 4. Dimensional sketch key

The companion SVG file world/architecture/block-grid-archetypes-v0.1.svg shows:
- plan envelopes on a 1-cell = 1-block grid;
- front elevations with integer floor and roof heights;
- a common scale within each view;
- a block palette key and the clear-route rule.

The SVG is a dimensional design sheet, not a rendered Minecraft build. Roof stairs and slabs must be validated with actual block states during the later implementation stage.

## 5. Construction gate for the later building phase

Before any building is generated:
1. Confirm the settlement site and terrain grade.
2. Freeze the building footprint and orientation on the block grid.
3. Produce plan, front elevation, side elevation and roof cross-section.
4. Verify all dimensions, eaves, door states and clear passages.
5. Calculate every fill volume; split commands below the 32,768-block vanilla limit.
6. Generate a test structure and inspect all four sides in Minecraft.
7. Only then place the structure in the main world.

## 6. Current boundary

This sketchbook establishes a coherent architectural system so that the world map can be designed with realistic settlement footprints and skyline needs. It does not authorize building placement yet. The next work remains the detailed geography, hydrology, natural regions and route corridors.
