#!/usr/bin/env python3
"""Export THERIAN's 1200x1200 heightmap into a Minecraft Java 26.3 save.

The source world must be a disposable, freshly-created Java 26.3 template.
It is copied to a new destination; existing destinations are never replaced.
This exporter writes solid terrain and ocean only. Hydrology and regional
biomes are deliberately separate passes and are not claimed as complete.
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import amulet
import numpy as np
from PIL import Image
from amulet.api.block import Block

DIMENSION = "minecraft:overworld"
JAVA_VERSION = ("java", (26, 3, 0))
WORLD_MIN_Y = -64
SEA_LEVEL_Y = 63
HEIGHT_SCALE = 0.55
OCEAN_MARGIN = 192
MAP_SIZE = 1200
TARGET_NAME = "THERIAN — Natural Continent"


def universal_block(level, name: str) -> int:
    namespace, base_name = name.split(":", 1)
    block = Block(namespace, base_name)
    universal, _, _ = level.translation_manager.get_version(
        *JAVA_VERSION
    ).block.to_universal(block)
    return level.block_palette.get_add_block(universal)


def load_source(heightmap_path: Path, outline_path: Path) -> tuple[np.ndarray, np.ndarray]:
    image = Image.open(heightmap_path)
    encoded = np.asarray(image)
    if encoded.shape != (MAP_SIZE, MAP_SIZE) or encoded.dtype != np.uint16:
        raise ValueError("Expected a 1200x1200 unsigned 16-bit heightmap")
    heights = -100.0 + encoded.astype(np.float32) / 65535.0 * 250.0
    outline = json.loads(outline_path.read_text(encoding="utf-8"))
    if outline.get("version") != "0.3":
        raise ValueError("Expected continent outline v0.3")
    return heights, encoded


def build_section(
    x0: int, z0: int, section_y: int,
    water_surface_y: np.ndarray, terrain_surface_y: np.ndarray,
    is_land: np.ndarray, inland_water: np.ndarray,
    ids: dict[str, int],
) -> np.ndarray:
    """Create one 16x16x16 universal block-ID section (x, y, z)."""
    y0 = section_y * 16
    blocks = np.full((16, 16, 16), ids["minecraft:air"], dtype=np.uint32)
    for local_y in range(16):
        world_y = y0 + local_y
        layer = blocks[:, local_y, :]
        if world_y == WORLD_MIN_Y:
            layer[:] = ids["minecraft:bedrock"]
            continue

        below_floor = world_y <= terrain_surface_y
        stone = below_floor & (world_y <= terrain_surface_y - 4)
        dirt = below_floor & (world_y > terrain_surface_y - 4) & (world_y < terrain_surface_y)
        top = below_floor & (world_y == terrain_surface_y)
        layer[stone] = ids["minecraft:stone"]
        layer[dirt] = ids["minecraft:dirt"]

        beach = top & is_land & (terrain_surface_y <= SEA_LEVEL_Y + 3) & ~inland_water
        rocky = top & is_land & (terrain_surface_y >= SEA_LEVEL_Y + 34) & ~inland_water
        grass = top & is_land & ~beach & ~rocky & ~inland_water
        layer[grass] = ids["minecraft:grass_block"]
        layer[beach] = ids["minecraft:sand"]
        layer[rocky] = ids["minecraft:stone"]
        # Inland channels and lake beds are sandy/gravelly rather than grass.
        layer[top & inland_water] = ids["minecraft:sand"]

        ocean_water = (~is_land) & (world_y > terrain_surface_y) & (world_y <= SEA_LEVEL_Y)
        inland_fill = inland_water & (world_y > terrain_surface_y) & (world_y <= water_surface_y)
        layer[ocean_water | inland_fill] = ids["minecraft:water"]
    return blocks

def export(template: Path, destination: Path, heightmap: Path, outline: Path,
           natural_layers: Path | None = None) -> dict:
    if not template.is_dir():
        raise FileNotFoundError(f"Template world folder not found: {template}")
    if not (template / "level.dat").is_file():
        raise ValueError("Template is not a Java world: level.dat is missing")
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite existing world: {destination}")

    heights, _ = load_source(heightmap, outline)
    natural = np.load(natural_layers) if natural_layers else None
    if natural is not None:
        for key in ("river_mask", "lake_mask", "filled_height", "biome_code", "tree_mask", "tree_species"):
            if key not in natural or natural[key].shape != (MAP_SIZE, MAP_SIZE):
                raise ValueError(f"Natural layer missing or invalid: {key}")
    outline_data = json.loads(outline.read_text(encoding="utf-8"))
    ring = outline_data["geometry"]["coordinates"][0]

    # Rasterize the exact source outline with the same Pillow convention as
    # the heightmap generator; the mask is also used to distinguish ocean.
    from PIL import ImageDraw
    mask_image = Image.new("L", (MAP_SIZE, MAP_SIZE), 0)
    points = [(int(round(x)), int(round(z))) for x, z in ring]
    ImageDraw.Draw(mask_image).polygon(points, fill=1)
    land = np.asarray(mask_image, dtype=np.uint8).astype(bool)

    shutil.copytree(template, destination)
    level = None
    try:
        level = amulet.load_level(str(destination))
        if level.level_wrapper.platform != "java":
            raise ValueError("Template world must be Java Edition")
        supported = level.translation_manager.version_numbers("java")
        if (26, 3, 0) not in supported:
            raise RuntimeError(
                "Installed Amulet translation data does not include Java 26.3"
            )

        # A template world may contain spawn chunks or previously explored
        # terrain. Remove every existing Overworld chunk so no vanilla terrain
        # can leak through around or beneath the authored continent.
        stale_chunks = list(level.all_chunk_coords(DIMENSION))
        for old_cx, old_cz in stale_chunks:
            level.delete_chunk(old_cx, old_cz, DIMENSION)

        ids = {
            name: universal_block(level, name)
            for name in (
                "minecraft:air", "minecraft:bedrock", "minecraft:stone",
                "minecraft:dirt", "minecraft:grass_block", "minecraft:sand",
                "minecraft:water", "minecraft:oak_log", "minecraft:oak_leaves",
                "minecraft:spruce_log", "minecraft:spruce_leaves",
                "minecraft:birch_log", "minecraft:birch_leaves",
            )
        }

        biome_names = {
            0: "minecraft:ocean", 1: "minecraft:taiga",
            2: "minecraft:windswept_hills", 3: "minecraft:forest",
            4: "minecraft:plains", 5: "minecraft:birch_forest",
            6: "minecraft:stony_peaks", 7: "minecraft:beach",
            8: "minecraft:river",
        }
        java_biome = level.translation_manager.get_version(*JAVA_VERSION).biome
        biome_ids = {
            code: level.biome_palette.get_add_biome(java_biome.to_universal(name))
            for code, name in biome_names.items()
        } if natural is not None else None

        # Create a full ocean buffer outside the 1200x1200 source map so the
        # player cannot see default terrain at the map edge.
        min_block = -OCEAN_MARGIN
        max_block = MAP_SIZE + OCEAN_MARGIN - 1
        min_chunk = min_block // 16
        max_chunk = max_block // 16
        total = (max_chunk - min_chunk + 1) ** 2
        completed = 0

        for cz in range(min_chunk, max_chunk + 1):
            for cx in range(min_chunk, max_chunk + 1):
                x0, z0 = cx * 16, cz * 16
                xs = np.arange(x0, x0 + 16)
                zs = np.arange(z0, z0 + 16)
                inside = (
                    (xs[:, None] >= 0) & (xs[:, None] < MAP_SIZE)
                    & (zs[None, :] >= 0) & (zs[None, :] < MAP_SIZE)
                )
                local_heights = np.full((16, 16), -98.0, dtype=np.float32)
                local_land = np.zeros((16, 16), dtype=bool)
                local_river = np.zeros((16, 16), dtype=bool)
                local_lake = np.zeros((16, 16), dtype=bool)
                local_filled = np.zeros((16, 16), dtype=np.float32)
                local_biome = np.zeros((16, 16), dtype=np.uint8)
                local_trees = np.zeros((16, 16), dtype=bool)
                local_species = np.zeros((16, 16), dtype=np.uint8)
                if np.any(inside):
                    ix = np.clip(xs, 0, MAP_SIZE - 1)
                    iz = np.clip(zs, 0, MAP_SIZE - 1)
                    # Source rasters are indexed [z, x]; chunk-local arrays
                    # are [x, z], so transpose after sampling.
                    sampled = heights[np.ix_(iz, ix)].T
                    sampled_land = land[np.ix_(iz, ix)].T
                    local_heights[inside] = sampled[inside]
                    local_land[inside] = sampled_land[inside]
                    if natural is not None:
                        for key, target in (("river_mask",local_river),("lake_mask",local_lake),
                                            ("filled_height",local_filled),("biome_code",local_biome),
                                            ("tree_mask",local_trees),("tree_species",local_species)):
                            sample = natural[key][np.ix_(iz, ix)].T
                            target[inside] = sample[inside]

                surface_y = SEA_LEVEL_Y + np.rint(local_heights * HEIGHT_SCALE).astype(np.int16)
                surface_y = np.maximum(surface_y, SEA_LEVEL_Y + 1, where=local_land,
                                       out=surface_y)
                inland_water = local_land & (local_river | local_lake)
                terrain_surface_y = surface_y.copy()
                water_surface_y = surface_y.copy()
                if np.any(local_river):
                    terrain_surface_y[local_river] -= 3
                    water_surface_y[local_river] -= 1
                if np.any(local_lake):
                    lake_surface = SEA_LEVEL_Y + np.rint(local_filled * HEIGHT_SCALE).astype(np.int16)
                    water_surface_y[local_lake] = np.maximum(
                        lake_surface[local_lake], terrain_surface_y[local_lake] + 1
                    )
                surface_y = np.where(inland_water, water_surface_y, terrain_surface_y)
                level.create_chunk(cx, cz, DIMENSION)
                chunk = level.get_chunk(cx, cz, DIMENSION)

                min_section = WORLD_MIN_Y // 16
                max_surface = int(max(surface_y.max(), SEA_LEVEL_Y)) + 8
                max_section = max_surface // 16
                for sy in range(min_section, max_section + 1):
                    section = build_section(
                        x0, z0, sy, water_surface_y, terrain_surface_y,
                        local_land, inland_water, ids
                    )
                    y0 = sy * 16
                    chunk.blocks[:, y0:y0 + 16, :] = section

                if natural is not None:
                    tree_blocks = {
                        1: (ids["minecraft:spruce_log"], ids["minecraft:spruce_leaves"]),
                        2: (ids["minecraft:oak_log"], ids["minecraft:oak_leaves"]),
                        3: (ids["minecraft:birch_log"], ids["minecraft:birch_leaves"]),
                    }
                    for lx, lz in zip(*np.nonzero(local_trees)):
                        species = int(local_species[lx,lz])
                        if species not in tree_blocks:
                            continue
                        log_id, leaves_id = tree_blocks[species]
                        wx, wz = x0 + int(lx), z0 + int(lz)
                        base_y = int(terrain_surface_y[lx,lz]) + 1
                        tree_height = 4 + ((wx * 73856093 ^ wz * 19349663 ^ 20261212) % 3)
                        for dy in range(tree_height):
                            ty = base_y + dy
                            if WORLD_MIN_Y <= ty < 320:
                                chunk.blocks[int(lx),ty,int(lz)] = log_id
                        for dy in range(tree_height-2, tree_height+2):
                            radius = 1 if dy >= tree_height else 2
                            ty = base_y + dy
                            if not WORLD_MIN_Y <= ty < 320:
                                continue
                            for dx in range(-radius,radius+1):
                                for dz in range(-radius,radius+1):
                                    if abs(dx)+abs(dz) > radius*2:
                                        continue
                                    tx,tz=int(lx)+dx,int(lz)+dz
                                    if 0 <= tx < 16 and 0 <= tz < 16:
                                        if chunk.blocks[tx,ty,tz] == ids["minecraft:air"]:
                                            chunk.blocks[tx,ty,tz] = leaves_id
                    chunk.biomes.convert_to_3d()
                    # Modern Java stores biome samples on a 4x4x4 quart grid.
                    for biome_sy in range(WORLD_MIN_Y // 16, max_section + 1):
                        quart = chunk.biomes.get_section(biome_sy)
                        for qx in range(4):
                            for qz in range(4):
                                patch = local_biome[qx*4:qx*4+4, qz*4:qz*4+4]
                                code = int(np.bincount(patch.ravel(), minlength=9).argmax())
                                if not np.any(local_land[qx*4:qx*4+4, qz*4:qz*4+4]):
                                    code = 0
                                quart[qx, :, qz] = biome_ids[code]
                # Mark the handcrafted terrain as fully generated so the
                # vanilla generator does not replace the authored columns.
                chunk.status.value = "full"
                chunk.changed = True
                completed += 1

            if cz % 8 == 0:
                print(f"Chunks written: {completed}/{total}", flush=True)
                level.save()

        level.save()
        result = {
            "world": str(destination),
            "minecraft_target": "Java Edition 26.3",
            "source_outline": "v0.3",
            "source_heightmap": str(heightmap),
            "natural_layers": str(natural_layers) if natural_layers else None,
            "seed": 20261212,
            "map_extent_blocks": [MAP_SIZE, MAP_SIZE],
            "ocean_buffer_blocks": OCEAN_MARGIN,
            "sea_level_y": SEA_LEVEL_Y,
            "world_min_y": WORLD_MIN_Y,
            "height_scale": HEIGHT_SCALE,
            "chunks_written": completed,
            "tree_candidates_written": int(natural["tree_mask"].sum()) if natural is not None else 0,
            "stale_overworld_chunks_removed": len(stale_chunks),
            "hydrology_layers_exported": natural is not None,
            "regional_biome_layers_exported": natural is not None,
            "vegetation_layers_exported": natural is not None,
            "hydrology_complete": False,
            "regional_biomes_complete": False,
            "vegetation_complete": False,
            "first_person_verified": False,
        }
        (destination / "therian-world-export-report.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return result
    finally:
        if level is not None:
            level.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template-world", type=Path, required=True)
    parser.add_argument("--output-world", type=Path, required=True)
    parser.add_argument("--heightmap", type=Path, required=True)
    parser.add_argument(
        "--outline", type=Path,
        default=Path("world/maps/continent-outline-v0.3.geojson"),
    )
    parser.add_argument("--natural-layers", type=Path)
    args = parser.parse_args()
    result = export(
        args.template_world.resolve(), args.output_world.resolve(),
        args.heightmap.resolve(), args.outline.resolve(),
        args.natural_layers.resolve() if args.natural_layers else None,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
