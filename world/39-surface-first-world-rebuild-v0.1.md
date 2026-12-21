# THERIAN — surface-first world rebuild v0.1

**Status:** legacy local-continent prototype specification. It does not supersede the seven-continent world concept and must not be treated as the global production specification.
**Branch:** `world/surface-first-rebuild`
**Prototype target:** Minecraft Java, one local continent region, approximately 1200 × 1200 blocks. The full THERIAN world consists of seven continents.

## 1. Non-negotiable production order

1. Build the ocean and the complete continuous land mass.
2. Establish a readable, varied surface with a real coastline, lowlands, plains, valleys, forests, hills and a limited number of distinct mountain systems.
3. Validate the terrain as a playable surface and make sure there is enough connected, gently sloped land for roads and settlements.
4. Build actual settlements, roads, bridges and landmarks directly on that terrain.
5. Add optional underground gameplay only as a separate, later task with an explicit gameplay purpose.

Do not spend the first world-building pass on caves, mines, underground rooms, hollow interiors, decorative underground geology or massive arbitrary stone fills. The initial deliverable is the surface world.

## 2. Geography and terrain composition

The map must read as one coherent continent surrounded by ocean, not as a generic mountain map.

Required surface roles:
- broad connected lowlands and plains suitable for settlement and travel;
- rolling foothills that transition gradually into higher terrain;
- valleys and natural corridors that can carry rivers and roads;
- several forest regions with different density and silhouettes;
- a small number of geographically justified mountain groups or ridges;
- varied coastlines, beaches, cliffs, headlands and sheltered bays;
- a shallow coastal shelf that descends into the ocean.

Mountain coverage must remain subordinate to the lowland and rolling-terrain area. Do not convert every ambiguous hachure mark from the source sketch into a mountain centre. Those marks have low confidence and are not approved mountain coordinates. A mountain system must have a clear geographic role, coherent shape, foothills and traversable passes; isolated Gaussian bumps and repeated rounded peaks are not acceptable.

The existing four-mountain-belt description in terrain stage 01 is not an approved requirement and must not drive the next heightmap.

## 3. Water and underground scope

- The ocean must surround the entire landmass and have a continuous water surface at the chosen sea level.
- The seabed must be a continuous solid terrain surface beneath the water.
- The landmass must also have a continuous solid ground mass beneath its surface.
- No hollow underground volume is required for this stage.
- No caves, mines, underground chambers, tunnels or underground structures are to be generated in this stage.
- Do not fill arbitrary deep volumes with decorative layers merely to simulate geology. Keep the implementation simple, solid and reliable.

Rivers and lakes belong to the surface geography. Their routes must be derived from the height field and must flow downhill to a lake or the sea.

## 4. Settlement-first usability

Terrain is not accepted merely because its preview looks attractive. It must support the actual world:
- each planned settlement area needs a sufficiently large connected buildable zone;
- avoid placing major towns on steep slopes, narrow ridges or isolated plateaus;
- preserve natural approaches and room for roads, plazas, walls and future expansion;
- road corridors must avoid unreasonable gradients and unnecessary switchbacks;
- rivers should create meaningful bridge and ford locations rather than arbitrarily cutting through every settlement footprint.

The Adventurers' City remains an independent city, not a capital by default. Previously recorded settlement names and concepts remain provisional until their locations are checked against the new terrain.

## 5. Construction quality gate

Every building placed in the world must be designed on an integer block grid before generation. Its plan must define:
- exact footprint dimensions and orientation;
- floor and roof heights;
- wall thickness and openings;
- roof cross-section, stair directions, slabs and eaves;
- entrances and at least two-block clear player passages;
- materials and structural rhythm;
- how it joins roads, neighboring plots and terrain.

Do not generate box-shaped placeholder buildings, empty footprints, perimeter-only city plans or decorative markers as substitutes for finished architecture. A district is only counted as built when its actual structures and streets exist in the world data.

## 6. Technical implementation and validation

The terrain generator must be deterministic for a fixed seed and must export both:
- a 16-bit heightmap suitable for an external terrain editor; and
- a readable preview with the coastline, elevation bands and major landforms visible.

Before calling a terrain export complete, validate:
- exact 1200 × 1200 extent;
- one connected landmass;
- ocean water around all sides;
- no unintended inland ocean holes or disconnected land fragments;
- continuous solid terrain under water and land;
- surface height distribution, including the proportion of lowlands, rolling terrain and highlands;
- maximum slope and connected buildable areas for each planned settlement;
- river flow direction and outlet connectivity once hydrology is added.

An image preview and a heightmap are intermediate assets, not a Minecraft save. A Minecraft world is not called playable until its save data is opened and inspected in the target game version. Keep these statuses separate in release notes.

## 7. Explicitly retired assumptions

The following must not be carried forward automatically:
- four mandatory mountain belts;
- treating every ambiguous hachure symbol as a mountain;
- prioritizing detailed underwater ridges before the surface is usable;
- underground caves, mines, rooms or hollow complexes in the first terrain pass;
- city skeletons made from walls, roads and empty rectangular plots;
- treating a generated preview as proof that a Minecraft world works.

Earlier drafts remain in history for traceability, but this specification controls the next surface-first implementation where they conflict.
