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

The result is `build/worldgen/terrain.bundle`, the required `terrain.bundle.sha256`
sidecar, and a JSON manifest containing its SHA-256, dimensions, origin, spawn
candidate and feature counts. The Paper plugin verifies the sidecar before loading
the bundle; do not copy the bundle without its matching checksum file. The sidecar is capped at 256 bytes, opened through a non-symlink file descriptor, and decoded as strict UTF-8.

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
`terrain.bundle.sha256` inside the plugin data folder. The sidecar must contain
the matching SHA-256 and bundle filename. Do not generate or replace either file
while the server is running.

The exported bundle must contain at least one ocean column, river, lake and
runtime-safe tree candidate because `/therianworldgen verify` checks all four
feature types. The exporter rejects a missing lake before writing the bundle. It also rejects face-adjacent river/lake water columns that do not share at least one water block, preventing a dry break at the transition. Lake cells must also meet the same 2.5-block depression-depth threshold used by natural-layer extraction.

The bundle must provide at least eight vertical blocks between `minY` and
exclusive `maxY`. Every terrain surface must remain at least five blocks above
`minY`, leaving the bottom five blocks for the bedrock/stone foundation and
room for a water block above a wet surface. The Paper generator also clamps
terrain below the exclusive world ceiling so at least one air block remains.

When a world first selects this generator, the plugin stores
`therian-worldgen.bundle.sha256` in that world's folder. The pin is written to
a temporary file in the world folder, flushed with `force(true)`, and published
using exclusive hard-link creation. A crash cannot expose a partially written
final pin, and competing initializers cannot silently replace the winning
digest. Existing pins are read through a bounded non-symlink file descriptor.
The filesystem must support hard links; otherwise WorldGen fails closed.
If the bundle digest changes, the plugin refuses to provide the generator for
that world. Use a new world folder for a different terrain bundle; do not
delete or rewrite the pin for a world that already contains generated chunks.
Include the pin file in world backups.

Bundle pin validation also rejects unsafe `region`, `entities` and `poi`
storage paths on every generator selection, including worlds that already
have a matching pin. A symlink or non-directory at any of these paths is
refused before the generator is returned. When no pin exists, existing files
in any of these storage directories cause the world to be rejected; empty
storage directories are allowed for a new world. The world folder itself and the pin file are
also required to be non-symlink paths.

The pin is part of the world backup contract. A restored world is accepted only
when its copied pin matches the exact terrain bundle digest; a different bundle
is refused even if the region files and pin were copied together.

World folder names are validated as a single direct-child path component before
any directory is created. Absolute paths, blank names, nested paths and
parent-directory traversal are rejected.

The Java tests also simulate a restart between the surface and bedrock stages:
they preserve the intermediate chunk blocks in an in-memory test fixture,
recreate the generator from the same bundle, resume bedrock generation, and
compare the final block map with an uninterrupted generation pass. This tests
the plugin's stage-resume behavior, but does not replace a real Paper restart
and region-file persistence test. A separate concurrency test invokes all
three custom generation callbacks on the same generator instance from four
workers with isolated chunk buffers and compares their complete outputs.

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
- A controlled 1–4 layer bedrock floor, replacing Paper's prefilled vanilla
  bottom bedrock region; the remaining part of the five-block foundation band
  is solid stone, with no air gap above the bedrock.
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

On Windows 11, the repository also contains `tools/worldgen/run-paper-acceptance.ps1`.
From the repository root, after installing Python 3.12, Java 21 and Gradle 8.14.3,
review the Minecraft EULA and run PowerShell with:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\tools\worldgen\run-paper-acceptance.ps1 -AcceptMinecraftEula
```

The script creates an isolated QA server under `build/paper-worldgen-acceptance-*`,
verifies downloaded Paper and WorldEdit files by SHA-256, runs Python and Gradle
checks, starts Paper, executes the structure and WorldGen acceptance commands,
then stops the server and preserves the test world and log. It does not modify an
existing Minecraft world. This local script has not yet been executed on a Windows
host; its first real run is still required before treating the local path as verified.


Run `/therianworldgen verify` from the console or as an operator. It checks
the two-block-safe spawn column, the final 1–4 layer bedrock profile, world-height
compatibility, complete representative ocean/river/lake water columns, a safely
placed tree (trunk and matching foliage),
and shoreline validation for dry land adjacent to ocean, rivers and lakes.
The exporter rejects any shoreline bank below its neighboring water surface,
checks that the supplied `depression_depth` raster equals
`max(filled_height - height, 0)` within an absolute floating-point tolerance,
and reports depression-cell count and maximum depth in bundle metadata.
This prevents the depression signal used by lake extraction and QA from
silently disagreeing with the terrain and filled-height rasters. The exporter
also rejects any river-mask cell farther than two raster cells from its nearest
river centreline, preventing detached water patches from inheriting an
unrelated river's surface profile. The runtime acceptance pipeline requires
zero submerged dry-bank pairs. It also rejects a
connected lake component whose exported water blocks contain more than one
surface level; separate lakes may still have different levels. River centreline
levels are checked against the D8 parent graph: the exported block-level water
surface may stay flat or descend downstream, but must never step upward.
The acceptance command also checks a 9x9 grid distributed across the complete
source raster. Grid points check the surface, three filler layers, stone
foundation and biome mapping. Around every grid point it checks both sides of
the nearest X/Z chunk boundaries. Surface
materials, water columns and biome mappings are compared with the source bundle.
The command reports the number of checked points/chunks, total elapsed time,
average and maximum time spent accessing each distinct chunk during the check. These timings are diagnostic only: chunks already loaded by server startup or earlier operations are warm and are not a cold-generation benchmark.

GitHub Actions runs this acceptance check on a temporary Paper 1.21.11 server
and publishes the stopped test-world save plus server log as the
`therian-paper-1.21.11-worldgen-acceptance` artifact. The artifact is a QA
snapshot, not a production world or a substitute for visual inspection in the
Minecraft client.

This is the first real chunk-generation stage for one local continent prototype.
It is not yet the final seven-continent world and has not received human visual
acceptance. Review coastlines, river widths, slopes, tree appearance and spawn
surroundings in Minecraft before promoting the result.

### Защита существующих миров без bundle pin

При первом создании pin плагин теперь проверяет папку `region`. Если pin отсутствует, а в ней уже есть файлы регионов, загрузка отклоняется: это может быть мир, ранее созданный другой версией terrain bundle. Пустая папка `region` допускается для нового мира. Символическая ссылка или объект неправильного типа на месте каталога регионов также отклоняются. Это предотвращает молчаливое продолжение старого мира с новой картой; автоматическая миграция старых миров не выполняется.

Добавлены тесты для нового мира с пустым каталогом регионов, старого мира с существующим region-файлом и небезопасного symlink-каталога.
New world pins are written to a temporary file in the world folder and
flushed through the file channel. The completed file is published with an
exclusive hard-link creation, so a competing initializer cannot replace an
existing pin with a different digest or expose a partial pin. The filesystem
must support hard links; otherwise WorldGen fails closed. Temporary files are
cleaned up after normal completion or failure.

The pin is part of the world backup contract. A restore is accepted only when
the copied pin matches the exact terrain bundle digest; a different bundle is
refused even if the region files and pin were copied together.

Chunk-boundary QA uses overflow-safe integer arithmetic at the supported
coordinate limits. If the nearest upper boundary cannot fit in an integer,
the verifier selects the lower boundary; it also omits an unrepresentable
left-side sample at `Integer.MIN_VALUE` rather than wrapping to the opposite
end of the coordinate range.


Before pinning a world, `getDefaultWorldGenerator` validates the generator
ID and the world name, loads and verifies the terrain bundle, then calls
`TerrainBundlePathSafety.createDirectChildDirectory(worldFolder)`. It does not
use recursive `Files.createDirectories` on the server world path. The helper
requires an existing, non-symlink world container and creates only the one
direct-child directory. Tests cover the plugin integration, symlinked parents,
regular-file targets and concurrent creation.


The Java checksum-sidecar reader accepts only one matching SHA-256 filename
line and rejects sidecars larger than 256 bytes before parsing. Regression
tests cover oversized files and appended lines, in addition to missing,
malformed, mismatched-filename and symbolic-link sidecars.


The terrain bundle is a surface-world format. The Paper generator explicitly
accepts only `World.Environment.NORMAL`; Nether, End and custom-dimension worlds are rejected
from every generation, height, biome and spawn callback. Use a separate
world-generation format and plugin contract if those dimensions are ever added.
