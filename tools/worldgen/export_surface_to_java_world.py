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
    surface_y: np.ndarray, is_land: np.ndarray,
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

        below_surface = world_y <= surface_y
        if not np.any(below_surface):
            if world_y <= SEA_LEVEL_Y:
                ocean_floor = ~is_land & (world_y <= surface_y)
                layer[ocean_floor] = ids["minecraft:stone"]
                water = ~is_land & ~ocean_floor & (world_y <= SEA_LEVEL_Y)
                layer[water] = ids["minecraft:water"]
            continue

        stone = below_surface & (world_y <= surface_y - 4)
        top = below_surface & (world_y == surface_y)
        # Expose rock on high terrain instead of incorrectly painting mountain
        # summits as sand. Beaches are defined by low elevation, not by height.
        beach = top & is_land & (surface_y <= SEA_LEVEL_Y + 3)
        rocky = top & is_land & (surface_y >= SEA_LEVEL_Y + 34)
        grass = top & is_land & ~beach & ~rocky
        dirt = (
            below_surface & (world_y > surface_y - 4)
            & (world_y < surface_y) & is_land & ~rocky
        )
        layer[stone] = ids["minecraft:stone"]
        layer[dirt] = ids["minecraft:dirt"]
        layer[grass] = ids["minecraft:grass_block"]
        layer[beach] = ids["minecraft:sand"]
        layer[rocky] = ids["minecraft:stone"]

        water = (~is_land) & (world_y > surface_y) & (world_y <= SEA_LEVEL_Y)
        layer[water] = ids["minecraft:water"]
    return blocks


def export(template: Path, destination: Path, heightmap: Path, outline: Path) -> dict:
    if not template.is_dir():
        raise FileNotFoundError(f"Template world folder not found: {template}")
    if not (template / "level.dat").is_file():
        raise ValueError("Template is not a Java world: level.dat is missing")
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite existing world: {destination}")

    heights, _ = load_source(heightmap, outline)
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
                "minecraft:water",
            )
        }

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
                if np.any(inside):
                    ix = np.clip(xs, 0, MAP_SIZE - 1)
                    iz = np.clip(zs, 0, MAP_SIZE - 1)
                    sampled = heights[np.ix_(ix, iz)]
                    sampled_land = land[np.ix_(ix, iz)]
                    local_heights[inside] = sampled[inside]
                    local_land[inside] = sampled_land[inside]

                surface_y = SEA_LEVEL_Y + np.rint(local_heights * HEIGHT_SCALE).astype(np.int16)
                surface_y = np.maximum(surface_y, SEA_LEVEL_Y + 1, where=local_land,
                                       out=surface_y)
                level.create_chunk(cx, cz, DIMENSION)
                chunk = level.get_chunk(cx, cz, DIMENSION)

                min_section = WORLD_MIN_Y // 16
                max_surface = int(max(surface_y.max(), SEA_LEVEL_Y))
                max_section = max_surface // 16
                for sy in range(min_section, max_section + 1):
                    section = build_section(x0, z0, sy, surface_y, local_land, ids)
                    y0 = sy * 16
                    chunk.blocks[:, y0:y0 + 16, :] = section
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
            "seed": 20261212,
            "map_extent_blocks": [MAP_SIZE, MAP_SIZE],
            "ocean_buffer_blocks": OCEAN_MARGIN,
            "sea_level_y": SEA_LEVEL_Y,
            "world_min_y": WORLD_MIN_Y,
            "height_scale": HEIGHT_SCALE,
            "chunks_written": completed,
            "stale_overworld_chunks_removed": len(stale_chunks),
            "hydrology_complete": False,
            "regional_biomes_complete": False,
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
    args = parser.parse_args()
    result = export(
        args.template_world.resolve(), args.output_world.resolve(),
        args.heightmap.resolve(), args.outline.resolve(),
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
