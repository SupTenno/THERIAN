# Minecraft buildable-terrain generation

**Status:** implementation specification; this is not a claim that the feature is already implemented.

## Goal

Generate a real Minecraft Java Edition 1.21.11 world whose terrain is natural to explore and deliberately prepared for later RPG construction. The output must be a Minecraft world, not only a heightmap, atlas image, GeoJSON file, or terrain preview.

The generation pipeline must help future builders and Codex place towns, villages, castles, roads, bridges, dungeons, farms, ports, and landmarks without arbitrary large-scale terraforming.

## Fixed platform constraints

- Minecraft Java Edition 1.21.11.
- Paper 1.21.11.
- Java 21.
- No required Fabric, Forge, NeoForge, or other client mods.
- Server-side Paper plugins and vanilla-compatible resource packs only.
- Do not reintroduce an exporter targeting Minecraft 26.3.
- Do not claim a world is accepted until it has been opened and visually checked in Minecraft 1.21.11 on a separate Paper test server.

## Core design rule

**Do not flatten the whole world.** Keep natural terrain as the default. Create a separate, explicit construction-planning layer that identifies suitable locations and, only where approved, applies small, controlled terrain adjustments.

Every planned construction site must retain:
- a stable ID;
- intended use (capital, town, village, castle, port, farm, outpost, dungeon entrance, road junction, etc.);
- polygon or footprint in world block coordinates;
- target build elevation;
- slope and elevation range before adjustment;
- water/river/coast proximity;
- access and route connectivity;
- adjustment volume estimate;
- confidence/status (candidate, reviewed, approved, rejected);
- source and rationale.

A candidate must never silently become an approved settlement location.

## Minecraft-scale terrain requirements

- State and validate the mapping between one raster cell and Minecraft blocks. The current local prototype is intended to use one cell per block; this must remain explicit in metadata.
- Use the actual Minecraft vertical range for 1.21.11 and keep sea level, bedrock, surface, and water columns inside it.
- Terrain must be continuous across chunk borders. Generation must be deterministic for a fixed seed and input bundle.
- Trees, vegetation, and other features must not write outside their owning chunk or create chunk-order-dependent results.
- Ocean and map-edge behavior must be intentional. Do not let clamped edge heights create accidental vertical walls or repeated coast strips.
- Biomes must agree with the actual surface, elevation, water, and regional climate layers.
- Rivers must occupy carved/graded channels that connect downstream and meet lakes or coast consistently; a river biome alone is not a river.
- Lakes and ocean water must have valid water surfaces and seabeds.
- Underground generation must be treated as its own stage. A solid stone fill is not a cave system, mine, or dungeon.
- Avoid placing surface trees in reserved construction footprints, road corridors, river buffers, or chunk-edge positions where the current tree implementation cannot safely write leaves.

## Buildability analysis

Calculate candidate areas from terrain and natural layers before generating structures.

At minimum measure:
- local slope and slope variation;
- usable contiguous area;
- height range across the footprint;
- distance to coast, river, lake, and other water;
- flood/lowland risk;
- terrain type and biome;
- access to a traversable route;
- distance from other planned settlements;
- estimated grading/cut-and-fill volume.

Use different thresholds for different building types. A port should be near navigable water; a castle may use a defensible ridge or plateau; a large city needs broad connected buildable land and reliable water; a village can tolerate more uneven terrain.

Do not select a site from a single low-slope pixel. Validate the entire footprint and a surrounding buffer. Reject footprints crossing water, cliffs, map edges, protected natural features, or incompatible biome transitions.

The current footprint analyzer also records rejection reasons per site type (for example, non-land cells, freshwater intersection, excessive slope/relief, unsuitable water distance, or collision with a reserved candidate buffer). Its search report distinguishes the number of sampled centres, the evaluated shortlist, and whether a per-type candidate cap stopped the search. The default cap is a maximum of 20 candidates per type, not a requested or guaranteed count; the report must preserve this distinction. A missing suitable site remains a valid result and must not be fabricated.

## Controlled grading

For approved sites only:
1. derive a target elevation from the existing terrain;
2. minimize cut-and-fill volume;
3. preserve drainage direction and do not dam rivers;
4. create natural transition slopes around the platform;
5. avoid vertical cliff walls unless the design explicitly calls for retaining walls;
6. record every changed cell and the original elevation;
7. produce before/after previews and a grading report.

Never silently modify the source heightmap. Keep original terrain, adjusted terrain, and site metadata as separate versioned outputs.

## Minecraft world output

The final deliverable must be a real Java Edition 1.21.11 world folder with the required dimension data and region/chunk files, loadable by a separate Paper 1.21.11 server.

The pipeline must provide:
- deterministic generation config and seed;
- exact source revision and tool versions;
- terrain bundle schema/version;
- world folder output separate from source data;
- spawn validation;
- chunk/region validation;
- surface, water, biome, and structure validation;
- a test-server startup log;
- screenshots or a documented in-game visual inspection;
- a reproducible command sequence.

A terrain bundle is an intermediate input to the Minecraft generator, not the final world.

## Required architecture

Keep the following stages separate and testable:
1. Source audit: approved coastlines, regions, elevation references, water data, and confidence labels.
2. Terrain synthesis: heightmap and bathymetry at Minecraft block resolution.
3. Hydrology: drainage, rivers, lakes, channels, and coast outlets.
4. Natural layers: biomes, vegetation candidates, protected features.
5. Buildability analysis: footprints, suitability scores, routes, and constraints.
6. Controlled grading: approved platforms and corridors only.
7. Minecraft generation/export: actual 1.21.11 chunks and world data.
8. Validation: automated checks plus in-game inspection.

The Paper plugin must consume a versioned, validated data format. Do not mix slow raster analysis, file conversion, or expensive planning calculations into synchronous chunk-generation callbacks.

## Immediate audit findings to address

The current prototype has useful components, but it is not yet a complete Minecraft world generator:
- the surface-first script produces a 16-bit heightmap prototype;
- natural-layer processing derives rivers, lakes, biome codes, and tree candidates;
- the terrain bundle is an intermediate binary raster;
- the Paper ChunkGenerator currently fills terrain and places simple surface trees;
- cave, decoration, and structure generation are currently disabled;
- a separate candidate-only footprint analyzer exists, with per-type rejection reasons and explicit search-limit diagnostics; its GeoJSON output is indexed by the world manifest but is not part of the terrain bundle and is not consumed by the Paper plugin;
- an isolated Paper 1.21.11 runtime smoke test passes for spawn, ocean, river and lake samples; this is not a full-world or visual acceptance test;
- tree canopies are restricted to chunk-local positions with a two-block margin, which can leave sparse strips along chunk borders and needs visual review or a cross-chunk-safe placement design;
- the generator does not yet create roads, bridges, settlements, caves, dungeons, or other finished structures;
- the current local 1200 × 1200 raster is one regional prototype, not the seven-continent world;
- an in-game accepted world has not yet been demonstrated.

These are explicit gaps, not features to be described as complete.

## Acceptance tests

A change is not complete until:
- Python unit tests cover build-site scoring, footprint boundaries, slope limits, water exclusion, deterministic output, stable IDs, grading estimates, and rejection cases.
- Terrain-bundle validation rejects invalid dimensions, unsupported schema versions, invalid coordinates, and inconsistent cell data.
- Java tests cover bundle parsing, out-of-bounds samples, chunk-border continuity, water columns, and approved build-site data.
- The plugin builds against Paper API 1.21.11 and passes an isolated Paper 1.21.11 startup smoke test.
- A generated world opens on Paper 1.21.11 and can be joined with an ordinary vanilla client.
- Key areas are visually inspected for terrain seams, floating water, exposed stone, tree clipping, unsuitable settlement pads, and broken routes.
- The generation can be repeated from the documented seed and inputs.

## Work order

1. Audit the current generator and bundle format before changing it.
2. Fix correctness defects in the existing Minecraft chunk generator.
3. Define and implement buildability masks and stable site records.
4. Integrate approved site grading into the Minecraft terrain data without flattening unapproved terrain.
5. Add route corridors and structure anchors as separate data layers.
6. Extend surface and underground generation in independent stages.
7. Produce and inspect a real 1.21.11 Minecraft world.
8. Update world-generation/STATUS.md only with results actually reproduced in CI or inspected in-game.

Do not solve all stages in one large rewrite. Deliver small, tested vertical slices and preserve the source maps and previous generator outputs.