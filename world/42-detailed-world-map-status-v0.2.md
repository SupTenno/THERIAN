# THERIAN — detailed world map status v0.2

**Branch:** world/detailed-world-atlas  
**Current map package:** THERIAN detailed surface v0.2  
**Scope:** geography, hydrology, natural regions, route corridors and architectural dimensional sketches. Buildings are intentionally deferred.

## Source and constraints applied

The source sketch is treated as one irregular continent, approximately 1200 × 1200 blocks, with a 100-block minor grid and 600-block major sectors. The orientation is local X/Z; compass directions are not assumed. The list legible in the sketch is retained: one Adventurers' City, three kingdoms, one trading tower, one temple and one village. Unreadable symbols and +350/−350 marks are not reinterpreted.

The map design follows the project principles: geography must create useful choices, landmarks must aid navigation, settlements must have room to expand, and layers remain separate sources of truth.

## Current prototype measurements

The generated v0.2 heightmap has:
- 1200 × 1200 horizontal blocks, one pixel per block;
- one connected land component after removal of a one-pixel raster artefact from the traced polygon;
- 492,589 land pixels/blocks in the rasterized mask;
- 81.38% of land below relative elevation 38;
- 3.07% of land at or above relative elevation 92;
- 58.54% of land passing the preliminary local-relief/buildability screen;
- three proposed river corridors whose carved sample profiles descend to coastal outlets.

These are static prototype measurements, not proof of a playable Minecraft world. The 58.54% buildability figure is a broad screening metric, not a claim that every settlement search area is approved.

## Files added to the repository

### Map data and generator
- world/maps/surface-atlas-v0.1.json — landforms, rivers, natural regions, settlement search polygons and route corridors.
- tools/worldgen/generate_detailed_surface_atlas.py — deterministic heightmap and preview generator.
- tools/worldgen/validate_detailed_surface_atlas.py — static geometry, height distribution, buildability and river-profile QA.
- world/41-detailed-surface-atlas-production-v0.1.md — generation and acceptance instructions.

### Architectural dimensional sketches
- world/architecture/block-grid-archetypes-v0.1.md
- world/architecture/block-grid-archetypes-v0.1.svg

The sketchbook defines block-grid envelope studies for a rural house, kingdom civic hall, Adventurers' Guild, trading tower and temple. It uses vanilla block families and integer dimensions. It is a design reference only; no buildings have been placed.

## External prototype package

The generated package THERIAN_detailed_surface_v0.2.zip contains:
- 16-bit 1200 × 1200 heightmap;
- elevation atlas preview;
- natural-region and route planning plate;
- metadata and static QA measurements.

The preview and metadata were generated from the same seed and parameter set as the repository generator. The package is a terrain-editor input/prototype, not a Minecraft save.

## Remaining map acceptance work

1. Run the repository generator and validator in a clean Python environment.
2. Inspect the generated raster preview and correct any visual artefacts.
3. Validate every river against the actual height field and confirm water-level continuity at the mouths.
4. Replace preliminary settlement search polygons with site candidates based on local slope, contiguous buildable area, river access and road approaches.
5. Refine biome polygons and transition widths; map planning families to actual target-version biome IDs.
6. Add vegetation density masks and surface material regions without hiding navigation landmarks.
7. Import the heightmap into the terrain editor, calibrate the sea level, paint water and biomes, export a test save and inspect it in the target Minecraft version.

## Building phase boundary

Do not place finished buildings until the detailed surface map has passed the above checks and its version is frozen. The architectural sketches are already prepared so that future settlement design uses accurate block proportions rather than improvising footprints after terrain generation.
