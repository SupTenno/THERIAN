# THERIAN Paper WorldGen

This module turns the generated local terrain raster into real Minecraft chunks
through the public Paper 1.21.11 `ChunkGenerator` and `BiomeProvider` APIs.

## Build the terrain bundle

From the repository root, with Python 3.12 and dependencies installed:

```bash
python -m pip install -r tools/worldgen/requirements.txt
python tools/worldgen/generate_surface_first_heightmap.py --seed 20261212
python tools/worldgen/validate_surface_first_heightmap.py build/surface-first/therian-surface-first-heightmap-16bit.png
python tools/worldgen/build_natural_layers.py
python tools/worldgen/build_spatial_annotations.py
python tools/ci/validate_spatial_annotations.py
python tools/worldgen/export_terrain_bundle.py
```

The result is `build/worldgen/terrain.bundle`, a mandatory
`terrain.bundle.sha256` sidecar, and a JSON manifest containing the bundle
SHA-256, dimensions, origin, spawn candidate and feature counts. The sidecar
format is one line: `<64 lowercase hex chars><two spaces>terrain.bundle`,
newline-terminated, with a hard 256-byte limit.

## Build the plugin

Requires Java 21 and Gradle 8.14.3:

```bash
gradle --no-daemon -p plugins/therian-worldgen clean test build
```

Copy the JAR and bundle to a clean Paper 1.21.11 server:

```text
plugins/
  therian-worldgen-0.1.0-SNAPSHOT.jar
  THERIANWorldGen/
    terrain.bundle
    terrain.bundle.sha256
```

The bundle and sidecar must be named exactly `terrain.bundle` and
`terrain.bundle.sha256` inside the plugin data folder. The plugin rejects
missing, malformed, oversized or symlink sidecars and verifies the digest while
reading the bundle through the same opened file descriptor. Do not generate or
replace either file while the server is running.

When a world first selects this generator, WorldGen writes
`therian-worldgen.bundle.sha256` in that world's folder. The pin is published
from a flushed temporary file with exclusive hard-link creation. Every later
startup must use the same bundle digest; a changed bundle is rejected to prevent
mixed-generation chunks after restart. The filesystem must support hard links.
Keep the world pin with the world backup; do not edit or delete it for an
existing world.

## Configure a dedicated world

Add this to the server's `bukkit.yml`:

```yaml
worlds:
  therian:
    generator: THERIANWorldGen
```

Set `level-name=therian` in `server.properties`, then start the server.
Use a new world folder. Do not point this generator at an existing production
world: already-generated chunks are not retroactively replaced.

The map is a local X/Z raster with origin (0, 0), not a global coordinate
decision for the seven-continent setting. Outside the 1200x1200 raster, the
generator creates a continuous deep-ocean floor and water.

## What is generated

- Solid stone terrain from the 16-bit height surface.
- Ocean floor and water columns to sea level.
- Carved river channels with water surfaces following the filled drainage
  profile; lake basins are filled to their derived water level.
- Five regional biome groups plus highland, beach and freshwater biomes.
- Deterministic, simple tree forms from the tree-candidate layer.
- A reproducible, dry, tree-free spawn candidate chosen from low-slope terrain.

Vanilla noise, surface, caves, decorations and structures are disabled for this
world so they cannot overwrite the generated terrain. The plugin does not
generate cities, roads, bridges, dungeons, NPCs or gameplay content.

## Verification and limitations

Run `/therianworldgen verify` as console or an operator. It checks the world's
vertical range, safe two-block spawn clearance, bedrock foundation, surface and
subsurface samples, representative ocean/river/lake water columns, a tree and
canopy sample, and a grid of chunk-boundary points. It reports chunk-access
timings. GitHub Actions runs this check on a temporary Paper 1.21.11 server and
compares the plan's bundle digest with both the loaded bundle log and the
world's persistent bundle pin.

This is the first real chunk-generation stage for one local continent prototype.
It is not yet the final seven-continent world and has not received human visual
acceptance. Review coastlines, river widths, slopes, tree appearance and spawn
surroundings in Minecraft before promoting the result.
