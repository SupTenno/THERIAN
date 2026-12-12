# THERIAN — continent build status v1.5

## Implemented
- Re-traced the working 1200×1200 local X/Z continent outline from the original notebook sketch. Cardinal orientation is intentionally not assigned.
- Generated a new multi-scale height field with lowlands, rolling hills, broken central highlands, separate massifs, foothills and coastal transitions.
- Generated four main river systems with one tributary each. Main channels descend monotonically to separate coastal outlets; all main path points remain on land.
- Generated a real Java Edition Anvil save: 4,845 chunks, 12 region files, 14 sections per chunk (Y=-4..9), DataVersion 5023.
- Surface palette includes stone, soil, grass, sand, gravel, clay, water, and scattered oak/birch/spruce groves.
- Produced five ecological catchments, three provisional kingdom territories, a borderland buffer, an independent Adventurers' City enclave, provisional POIs and three trade-corridor routes.

## Structural validation passed
- All 4,845 chunk records have valid Anvil locations and zlib-compressed payloads.
- Chunk coordinates match their region coordinates.
- All chunks have the expected 14 sections, Y=-4..9.
- level.dat spawn is X=600, Y=102, Z=600.
- Water, grass, sand, gravel, clay, oak, birch and spruce palette entries are present.
- Main river water profiles were checked for downhill flow and main paths remain on the land mask.

## Not complete
1. The save currently contains a finite 128-block pre-generated ocean margin. Endless ocean-only generation beyond it still requires a Fabric ChunkGenerator implementation and build/test against the project's exact 26.3 mappings.
2. The save has not been opened in a Minecraft 26.3 client in this environment. NBT/Anvil structure was validated, not in-game rendering or movement.
3. First-person diagnostic renders are synthetic previews, not Minecraft screenshots or a substitute for a player walk-through.
4. Trade corridors are route proposals only; they are not yet placed as blocks. The central and coastal routes still need earthwork/grade refinement.
5. POIs are provisional coordinates only. No towns, village, temple, tower or mine structures have been built.
6. Ecological and political boundaries are working overlays, not final approved borders.
7. The source sketch's +350 and -350 marks remain uninterpreted.

## Coordinates and settings
- Authoring map: 1200×1200 blocks, local X/Z coordinates.
- Sea level: Y=63.
- Pre-generated world bounds: X=-96..1263, Z=151..1043.
- Ocean margin: 128 blocks beyond the traced coast.
- Spawn: X=600, Y=102, Z=600.
- Kingdoms: Western March, Northern Kingdom, Eastern Crown.
- Independent territory: Adventurers' City.

The v1.5 Anvil save is a real block world and an intermediate surface build, not a completed or Minecraft-client-verified release.
