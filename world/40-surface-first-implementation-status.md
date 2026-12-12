# THERIAN — surface-first implementation status

**Branch:** `world/surface-first-rebuild`  
**Status:** implementation branch; terrain generator and static QA added, not yet executed or accepted in Minecraft.

## Added in this branch

| File | Purpose | Status |
|---|---|---|
| `world/39-surface-first-world-rebuild-v0.1.md` | Current production order and quality gates | Written |
| `tools/worldgen/generate_surface_first_heightmap.py` | Deterministic lowland-first 16-bit terrain prototype | Added; runtime not yet verified |
| `tools/worldgen/validate_surface_first_heightmap.py` | Checks dimensions, land/sea separation, connected land and elevation proportions | Added; runtime not yet verified |

## Generate

From the repository root, install the existing world-generation dependencies and run:

```bash
python -m pip install -r tools/worldgen/requirements.txt
python tools/worldgen/generate_surface_first_heightmap.py
python tools/worldgen/validate_surface_first_heightmap.py build/surface-first/therian-surface-first-heightmap-16bit.png
```

Outputs are written to `build/surface-first/`:
- `therian-surface-first-heightmap-16bit.png`
- `therian-surface-first-preview.png`
- `therian-surface-first-metadata.json`

## What this implementation changes

- Builds a broad lowland surface first, then adds rolling terrain.
- Uses two limited provisional mountain systems rather than four mandatory mountain belts.
- Does not use low-confidence sketch hachures as mountain-centre coordinates.
- Keeps the seabed and land as continuous solid terrain in the height field.
- Does not generate caves, mines, underground rooms, structures, rivers or biomes.
- Records land-height distribution so the preview can be judged against measurable lowland/highland proportions.

## Acceptance still required

1. Execute both scripts and resolve any runtime or QA failures.
2. Inspect the generated preview and heightmap; static thresholds do not prove good geography.
3. Check buildable connected areas at each planned settlement location.
4. Add surface hydrology and verify downhill flow.
5. Import into a terrain editor, export a Minecraft world and inspect it in the target Java version.
6. Only after those checks, begin placing finished buildings and roads.

A generated PNG is not a Minecraft world. This branch does not claim that a playable save has been created.
