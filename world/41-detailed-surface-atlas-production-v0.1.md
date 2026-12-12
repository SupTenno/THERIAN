# THERIAN — detailed surface atlas production notes v0.1

**Branch:** world/detailed-world-atlas  
**Status:** layered map draft and generators added; output must still be executed, visually reviewed and tested in Minecraft before acceptance.

## Source interpretation

The map uses the user's original sketch analysis and existing project documentation:
- one irregular, horizontally elongated continent surrounded by water;
- approximate 1200 × 1200 block envelope;
- 100 × 100 minor grid and 600 × 600 major sectors;
- one Adventurers' City, three kingdoms, one trading tower, one temple and one village are legible in the source list;
- several interior marks and the +350/−350 labels remain unresolved and are not converted into fixed geography.

The local X/Z orientation is intentionally not labelled north/south/east/west because the source drawing does not confirm compass orientation.

## Layer source of truth

world/maps/surface-atlas-v0.1.json is the working atlas layer. It contains:
1. Landform regions and provisional relative elevation bands.
2. Three proposed river corridors, each ending at a coast outlet.
3. Natural-region / vegetation families with density and terrain context.
4. Search areas, not fixed plots, for the legible settlement types.
5. Provisional route corridors connecting lowlands, river crossings and passes.

All proposed locations remain draft until terrain profiles and buildable areas are checked. The atlas does not claim that ambiguous sketch lines are rivers.

## Terrain generation

Run from the repository root:

```bash
python -m pip install -r tools/worldgen/requirements.txt
python tools/worldgen/generate_detailed_surface_atlas.py
python tools/worldgen/validate_detailed_surface_atlas.py build/detailed-surface/therian-detailed-heightmap-16bit.png
```

Expected outputs:
- build/detailed-surface/therian-detailed-heightmap-16bit.png
- build/detailed-surface/therian-detailed-surface-atlas.png
- build/detailed-surface/therian-detailed-surface-metadata.json

One image pixel represents one horizontal Minecraft block. The heightmap encodes relative heights from −100 to +150; it is not a direct Minecraft Y coordinate mapping. Set the sea-level mapping explicitly in the terrain editor and verify a test export.

## Terrain design intent

- Broad connected lowlands and plains are the default.
- Two limited mountain systems form recognizable skylines, with foothills and a pass corridor.
- The coast transitions into a shallow shelf and then deeper ocean.
- Three river corridors are carved as narrow descending channels and kept as a separate hydrology layer.
- The initial subsurface is continuous solid terrain; caves, mines, rooms and underground structures are excluded.
- No building structures are placed in this phase.

## Natural-region plan

The six vegetation families are planning zones, not final Minecraft biome IDs. Final biome painting must use the actual target-version biome registry and should blend at boundaries:
- western mixed woodland;
- northern conifer forest;
- central forest/meadow mosaic;
- eastern rocky woodland;
- southern coastal forest and wetland;
- exposed alpine rock only on high ridges.

Tree density must preserve sightlines, roads, future settlement plots and natural clearings. Do not carpet every region uniformly with trees.

## Architecture sketchbook created

- world/architecture/block-grid-archetypes-v0.1.md
- world/architecture/block-grid-archetypes-v0.1.svg

The sketches define block-grid envelopes and silhouette studies for a rural house, kingdom civic hall, Adventurers' Guild, trading tower and temple. They are deliberately separate from the world-generation stage: no building is placed until the geography and settlement sites are accepted.

## Acceptance gate before buildings

1. Execute the detailed terrain generator and static validator.
2. Review the atlas preview at full resolution, including the 100-block grid.
3. Verify the coastline and the one-landmass mask against the original sketch.
4. Check river longitudinal profiles and ensure every river exits to ocean.
5. Calculate contiguous buildable areas and slopes inside every settlement search area.
6. Finalize natural-region transitions and vegetation density.
7. Import the heightmap into the terrain editor, assign water and biomes, export a test Minecraft save, and inspect it in the target game version.
8. Freeze the detailed map version. Only then begin settlement plans and finished buildings.

A PNG, JSON atlas or heightmap is not a Minecraft save. A save is not called ready until opened and inspected in Minecraft.
