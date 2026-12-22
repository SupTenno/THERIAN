#!/usr/bin/env python3
"""Export validated THERIAN terrain layers to the Paper world-generator bundle.

The bundle is a small, versioned, big-endian binary file. It is not a Minecraft
save: Paper's public ChunkGenerator API turns it into real chunks at world load.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt

MAGIC = b"THERIAN1"
FORMAT_VERSION = 1
NO_WATER = np.iinfo(np.int16).min
FLAG_LAND = 1
FLAG_WATER = 2
FLAG_RIVER = 4
FLAG_LAKE = 8
FLAG_TREE = 16
BIOME_COUNT = 9
MAX_CELLS = 16_000_000
INT32_MIN = -(2 ** 31)
INT32_MAX = 2 ** 31 - 1
HEADER = struct.Struct(">8sIIiiiiiii")
CELL = np.dtype([
    ("ground", ">i2"),
    ("water", ">i2"),
    ("biome", "u1"),
    ("flags", "u1"),
    ("tree_species", "u1"),
    ("reserved", "u1"),
], align=False)


def _require_array(data, key, shape, dtype_kind=None):
    if key not in data:
        raise ValueError(f"Missing natural-layer array: {key}")
    value = np.asarray(data[key])
    if value.shape != shape:
        raise ValueError(f"{key} has shape {value.shape}, expected {shape}")
    if dtype_kind and value.dtype.kind not in dtype_kind:
        raise ValueError(f"{key} has unsupported dtype {value.dtype}")
    return value

def _require_binary_mask(data, key, shape):
    value = _require_array(data, key, shape, "biu")
    if np.any((value != 0) & (value != 1)):
        raise ValueError(f"{key} mask must contain only 0 or 1")
    return value.astype(bool)


def choose_spawn(height, land, river, lake, trees):
    """Choose a reproducible, low-slope, dry, tree-free spawn candidate."""
    gx, gz = np.gradient(height)
    slope = np.hypot(gx, gz) * 0.55
    fresh_distance = distance_transform_edt(~(river | lake))
    tree_distance = distance_transform_edt(~trees) if trees.any() else np.full(height.shape, np.inf)
    yy, xx = np.indices(height.shape)
    cx, cz = (height.shape[1] - 1) / 2, (height.shape[0] - 1) / 2

    candidates = (
        land & ~river & ~lake & ~trees
        & (height >= 8.0) & (height <= 45.0)
        & (slope <= 0.08) & (tree_distance >= 4.0)
        & (fresh_distance >= 8.0) & (fresh_distance <= 120.0)
    )
    if not candidates.any():
        candidates = land & ~river & ~lake & ~trees & (slope <= 0.12) & (tree_distance >= 4.0) & (fresh_distance >= 4.0)
    if not candidates.any():
        raise ValueError("No safe spawn candidate found; terrain must be reviewed")

    score = (
        np.abs(height - 25.0) / 18.0
        + slope * 35.0
        + np.abs(fresh_distance - 42.0) / 90.0
        + np.hypot(xx - cx, yy - cz) / max(height.shape) * 0.15
    )
    score[~candidates] = np.inf
    z, x = np.unravel_index(int(np.argmin(score)), score.shape)
    return int(x), int(z), float(slope[z, x]), float(fresh_distance[z, x])


def validate_bundle_header(width, height, sea_level, min_y, max_y, origin_x, origin_z):
    values = {
        "width": width, "height": height, "sea_level": sea_level,
        "min_y": min_y, "max_y": max_y, "origin_x": origin_x, "origin_z": origin_z,
    }
    for name, value in values.items():
        if not isinstance(value, (int, np.integer)) or not INT32_MIN <= int(value) <= INT32_MAX:
            raise ValueError(f"{name} must fit a signed 32-bit integer")
    if width < 16 or height < 16 or width * height > MAX_CELLS:
        raise ValueError(f"Terrain dimensions exceed Java loader limits: {width}x{height}")
    if not min_y < sea_level < max_y or max_y - min_y > 1024:
        raise ValueError("Vertical range must satisfy min_y < sea_level < max_y and span at most 1024")
    if origin_x + width - 1 > INT32_MAX or origin_x + width - 1 < INT32_MIN:
        raise ValueError("Terrain X coordinates exceed signed 32-bit world coordinates")
    if origin_z + height - 1 > INT32_MAX or origin_z + height - 1 < INT32_MIN:
        raise ValueError("Terrain Z coordinates exceed signed 32-bit world coordinates")


def build_cells(data, sea_level=63, min_y=-64, max_y=320):
    land_values = np.asarray(data["land"])
    if land_values.ndim != 2 or min(land_values.shape) < 16:
        raise ValueError("land mask must be a two-dimensional raster of at least 16x16")
    shape = land_values.shape
    height_px, width_px = shape
    if width_px < 16 or height_px < 16 or width_px * height_px > MAX_CELLS:
        raise ValueError(f"Terrain dimensions exceed Java loader limits: {width_px}x{height_px}")
    if not all(isinstance(value, (int, np.integer)) for value in (sea_level, min_y, max_y)):
        raise ValueError("Vertical range values must be integers")
    if not INT32_MIN <= sea_level <= INT32_MAX or not INT32_MIN <= min_y <= INT32_MAX or not INT32_MIN <= max_y <= INT32_MAX:
        raise ValueError("Vertical range values must fit signed 32-bit integers")
    if not min_y < sea_level < max_y or max_y - min_y > 1024:
        raise ValueError("Vertical range must satisfy min_y < sea_level < max_y and span at most 1024")
    land = _require_binary_mask(data, "land", shape)
    height = _require_array(data, "height", shape, "fiu").astype(np.float32)
    filled = _require_array(data, "filled_height", shape, "fiu").astype(np.float32)
    river = _require_binary_mask(data, "river_mask", shape)
    lake = _require_binary_mask(data, "lake_mask", shape)
    biome_values = _require_array(data, "biome_code", shape, "iu")
    trees = _require_binary_mask(data, "tree_mask", shape)
    species_values = _require_array(data, "tree_species", shape, "iu")
    centerline = _require_binary_mask(data, "river_centerline", shape)
    accumulation_values = _require_array(data, "flow_accumulation", shape, "iu")

    if np.any(biome_values < 0) or np.any(biome_values >= BIOME_COUNT):
        raise ValueError("Unknown biome code in natural layer")
    if np.any(species_values < 0) or np.any(species_values > 3):
        raise ValueError("Unknown tree species code")
    if np.any((species_values != 0) != trees):
        raise ValueError("Tree species must be present exactly for tree candidates")
    if np.any(accumulation_values < 0) or np.any(accumulation_values > np.iinfo(np.uint32).max):
        raise ValueError("Flow accumulation cannot be represented as uint32")

    biome = biome_values.astype(np.uint8)
    species = species_values.astype(np.uint8)
    accumulation = accumulation_values.astype(np.uint32)

    if land[0].any() or land[-1].any() or land[:, 0].any() or land[:, -1].any():
        raise ValueError("Continent outline must leave an ocean border on all four raster edges")
    if np.any(river & ~land) or np.any(lake & ~land) or np.any(trees & ~land):
        raise ValueError("River, lake and tree masks must be contained by land")
    if np.any(river & lake) or np.any((river | lake) & trees):
        raise ValueError("Water and tree masks overlap")
    if not np.isfinite(height).all() or not np.isfinite(filled).all():
        raise ValueError("Terrain contains NaN or infinite elevations")
    if not centerline.any() or np.any(accumulation[centerline] == 0):
        raise ValueError("River centreline is missing valid drainage accumulation")

    # River surfaces follow the filled drainage profile. Carve a shallow bed
    # beneath that surface; lakes retain their original basin floor.
    nearest = distance_transform_edt(~centerline, return_distances=False, return_indices=True)
    river_surface = filled[nearest[0], nearest[1]]
    river_accumulation = accumulation[nearest[0], nearest[1]]
    channel_depth = np.where(river_accumulation >= 18000, 3.0, 2.0)
    ground = np.rint(height).astype(np.int32)
    water = np.full(shape, NO_WATER, dtype=np.int32)

    ocean = ~land
    water[ocean] = 0
    water[river] = np.rint(river_surface[river]).astype(np.int32)
    water[lake] = np.rint(filled[lake]).astype(np.int32)
    ground[river] = np.minimum(
        ground[river],
        np.floor(river_surface[river] - channel_depth[river]).astype(np.int32),
    )

    # A water column must contain at least one full water block above its bed.
    wet = ocean | river | lake
    ground[wet] = np.minimum(ground[wet], water[wet] - 1)
    ground_y = sea_level + ground
    water_y = sea_level + water[wet]
    if np.any(ground_y < min_y + 1) or np.any(ground_y >= max_y - 1):
        raise ValueError("Terrain ground lies outside the configured Minecraft height range")
    if np.any(water_y < min_y + 1) or np.any(water_y >= max_y):
        raise ValueError("Water surface lies outside the configured Minecraft height range")
    if np.any(ground < np.iinfo(np.int16).min + 1) or np.any(ground > np.iinfo(np.int16).max):
        raise ValueError("Ground elevation cannot be represented as int16")
    if np.any(water[wet] > np.iinfo(np.int16).max):
        raise ValueError("Water elevation cannot be represented as int16")

    flags = np.zeros(shape, dtype=np.uint8)
    flags[land] |= FLAG_LAND
    flags[wet] |= FLAG_WATER
    flags[river] |= FLAG_RIVER
    flags[lake] |= FLAG_LAKE
    flags[trees] |= FLAG_TREE

    cells = np.zeros(shape, dtype=CELL)
    cells["ground"] = ground.astype(np.int16)
    cells["water"] = water.astype(np.int16)
    cells["biome"] = biome
    cells["flags"] = flags
    cells["tree_species"] = species
    return cells, {
        "land": land, "river": river, "lake": lake, "trees": trees,
        "height": height, "filled": filled,
    }


def export_bundle(layers_path: Path, output_path: Path, sea_level=63,
                  min_y=-64, max_y=320, origin_x=0, origin_z=0):
    with np.load(layers_path, allow_pickle=False) as data:
        cells, masks = build_cells(data, sea_level, min_y, max_y)
        spawn_x, spawn_z, spawn_slope, spawn_water_distance = choose_spawn(
            masks["height"], masks["land"], masks["river"], masks["lake"], masks["trees"]
        )

    height, width = cells.shape
    validate_bundle_header(width, height, sea_level, min_y, max_y, origin_x, origin_z)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    header = HEADER.pack(
        MAGIC, width, height, sea_level, min_y, max_y,
        origin_x, origin_z, spawn_x, spawn_z,
    )
    with output_path.open("wb") as stream:
        stream.write(header)
        stream.write(cells.tobytes(order="C"))

    digest = hashlib.sha256(output_path.read_bytes()).hexdigest()
    if "\n" in output_path.name or "\r" in output_path.name:
        raise ValueError("Terrain bundle filename cannot contain line breaks")
    checksum_path = output_path.with_suffix(output_path.suffix + ".sha256")
    checksum_path.write_text(f"{digest}  {output_path.name}\n", encoding="ascii")
    metadata = {
        "format": "THERIAN terrain bundle",
        "format_version": FORMAT_VERSION,
        "file": output_path.name,
        "sha256": digest,
        "resolution": [width, height],
        "coordinate_system": "LOCAL_XZ",
        "world_origin": [origin_x, origin_z],
        "world_origin_status": "local_generation_origin_not_global_lore_coordinates",
        "sea_level_y": sea_level,
        "world_height": {"min_y": min_y, "max_y_exclusive": max_y},
        "spawn": {
            "x": origin_x + spawn_x, "z": origin_z + spawn_z,
            "status": "algorithmic_safe_spawn_candidate_not_lore_approved",
            "slope": round(spawn_slope, 5),
            "freshwater_distance_blocks": round(spawn_water_distance, 2),
        },
        "cell_bytes": CELL.itemsize,
        "land_cells": int(masks["land"].sum()),
        "ocean_cells": int((~masks["land"]).sum()),
        "river_cells": int(masks["river"].sum()),
        "lake_cells": int(masks["lake"].sum()),
        "tree_candidates": int(masks["trees"].sum()),
        "limitations": [
            "This is input data for a Paper ChunkGenerator, not a Minecraft save.",
            "Settlement, road, bridge and dungeon annotations are not structures.",
            "The 1200x1200 source remains one local continent prototype, not the seven-continent global map.",
            "Visual acceptance in Minecraft 1.21.11 is still required.",
        ],
    }
    metadata_path = output_path.with_suffix(output_path.suffix + ".json")
    metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layers", type=Path, default=Path("build/natural-layers/therian-natural-layers.npz"))
    parser.add_argument("--output", type=Path, default=Path("build/worldgen/terrain.bundle"))
    parser.add_argument("--sea-level", type=int, default=63)
    parser.add_argument("--min-y", type=int, default=-64)
    parser.add_argument("--max-y", type=int, default=320)
    parser.add_argument("--origin-x", type=int, default=0)
    parser.add_argument("--origin-z", type=int, default=0)
    args = parser.parse_args()
    metadata = export_bundle(args.layers, args.output, args.sea_level, args.min_y,
                             args.max_y, args.origin_x, args.origin_z)
    print(json.dumps(metadata, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
