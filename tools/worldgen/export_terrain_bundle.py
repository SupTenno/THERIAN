#!/usr/bin/env python3
"""Export validated THERIAN terrain layers to the Paper world-generator bundle.

The bundle is a small, versioned, big-endian binary file. It is not a Minecraft
save: Paper's public ChunkGenerator API turns it into real chunks at world load.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import tempfile
from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt, label

MAGIC = b"THERIAN1"
FORMAT_VERSION = 1
NO_WATER = np.iinfo(np.int16).min
FLAG_LAND = 1
FLAG_WATER = 2
FLAG_RIVER = 4
FLAG_LAKE = 8
FLAG_TREE = 16
BIOME_COUNT = 9
MAX_CELLS = 16_000_000  # Must match WorldGenData.MAX_CELLS in the Paper plugin.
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


def _require_mask(data, key, shape):
    value = _require_array(data, key, shape, "biu")
    if np.any((value != 0) & (value != 1)):
        raise ValueError(f"{key} must contain only binary 0/1 values")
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


def validate_river_lake_water_transitions(
    river: np.ndarray,
    lake: np.ndarray,
    ground: np.ndarray,
    water: np.ndarray,
) -> dict:
    """Require every face-adjacent river/lake pair to share a water block."""
    arrays = (river, lake, ground, water)
    if any(array.ndim != 2 for array in arrays) or any(
        array.shape != river.shape for array in arrays
    ) or not river.size:
        raise ValueError("River/lake transition inputs must be matching non-empty 2D arrays")
    if any(array.dtype.kind != "b" for array in (river, lake)):
        raise ValueError("River and lake masks must use boolean dtypes")
    if ground.dtype.kind not in "iu" or water.dtype.kind not in "iu":
        raise ValueError("River/lake ground and water levels must use integer dtypes")
    if np.any(river & lake):
        raise ValueError("River and lake masks must not overlap")

    pair_count = 0
    disconnected_count = 0
    max_level_difference = 0
    for first, second in (
        ((slice(None, -1), slice(None)), (slice(1, None), slice(None))),
        ((slice(None), slice(None, -1)), (slice(None), slice(1, None))),
    ):
        forward = river[first] & lake[second]
        reverse = lake[first] & river[second]
        for pairs in (forward, reverse):
            if not np.any(pairs):
                continue
            first_ground = ground[first][pairs]
            second_ground = ground[second][pairs]
            first_water = water[first][pairs]
            second_water = water[second][pairs]
            pair_count += int(pairs.sum())
            shared_water_top = np.minimum(first_water, second_water)
            shared_ground_top = np.maximum(first_ground, second_ground)
            disconnected_count += int(np.count_nonzero(shared_water_top <= shared_ground_top))
            max_level_difference = max(
                max_level_difference,
                int(np.max(np.abs(first_water.astype(np.int64) - second_water.astype(np.int64)))),
            )

    return {
        "river_lake_boundary_pairs": pair_count,
        "river_lake_connected_pairs": pair_count - disconnected_count,
        "river_lake_disconnected_pairs": disconnected_count,
        "river_lake_max_surface_step": max_level_difference,
        "river_lake_water_columns_connected": disconnected_count == 0,
    }


def validate_river_mask_support(
    river: np.ndarray,
    centerline: np.ndarray,
    max_distance: float = 2.0,
) -> dict:
    """Require every exported river-mask cell to be supported by a nearby centreline."""
    if (river.ndim != 2 or centerline.ndim != 2 or river.shape != centerline.shape
            or not river.size):
        raise ValueError("River support inputs must be matching non-empty 2D arrays")
    if river.dtype.kind != "b" or centerline.dtype.kind != "b":
        raise ValueError("River support masks must use boolean dtypes")
    if not np.any(centerline):
        raise ValueError("River centreline is empty")
    if (isinstance(max_distance, (bool, np.bool_))
            or not isinstance(max_distance, (int, float, np.integer, np.floating))
            or not np.isfinite(max_distance) or max_distance <= 0):
        raise ValueError("Maximum river support distance must be finite and positive")

    distances = distance_transform_edt(~centerline)
    river_distances = distances[river]
    unsupported = int(np.count_nonzero(river_distances > max_distance))
    return {
        "river_mask_supported_by_centerline": unsupported == 0,
        "river_mask_cells_checked": int(river.sum()),
        "river_mask_unsupported_cells": unsupported,
        "river_mask_max_centerline_distance": (
            float(river_distances.max()) if river_distances.size else 0.0
        ),
    }


def validate_lake_surface_levels(lake: np.ndarray, water: np.ndarray) -> dict:
    """Require one exported water level per four-connected lake component."""
    if (lake.ndim != 2 or water.ndim != 2 or lake.shape != water.shape
            or not lake.size):
        raise ValueError("Lake surface inputs must be matching non-empty 2D arrays")
    if lake.dtype.kind != "b":
        raise ValueError("Lake mask must use a boolean dtype")
    if water.dtype.kind not in "iu":
        raise ValueError("Lake water levels must use an integer dtype")

    structure = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], dtype=np.uint8)
    labels, component_count = label(lake, structure=structure)
    if component_count == 0:
        return {
            "lake_surface_components": 0,
            "lake_surface_nonflat_components": 0,
            "lake_surface_max_internal_step": 0,
            "lake_surfaces_level": True,
        }

    levels = water[lake].astype(np.int64)
    component_ids = labels[lake]
    minimum = np.full(component_count + 1, np.iinfo(np.int64).max, dtype=np.int64)
    maximum = np.full(component_count + 1, np.iinfo(np.int64).min, dtype=np.int64)
    np.minimum.at(minimum, component_ids, levels)
    np.maximum.at(maximum, component_ids, levels)
    steps = maximum[1:] - minimum[1:]
    nonflat = int(np.count_nonzero(steps != 0))
    return {
        "lake_surface_components": int(component_count),
        "lake_surface_nonflat_components": nonflat,
        "lake_surface_max_internal_step": int(steps.max(initial=0)),
        "lake_surfaces_level": nonflat == 0,
    }


def validate_dry_land_shorelines(
    land: np.ndarray,
    river: np.ndarray,
    lake: np.ndarray,
    ground: np.ndarray,
    water: np.ndarray,
) -> dict:
    """Check that dry land beside any water body rises to its water surface."""
    arrays = (land, river, lake, ground, water)
    if any(array.ndim != 2 for array in arrays) or any(
        array.shape != land.shape for array in arrays
    ) or not land.size:
        raise ValueError("Shoreline inputs must be matching non-empty 2D arrays")
    if any(array.dtype.kind != "b" for array in (land, river, lake)):
        raise ValueError("Shoreline masks must use boolean dtypes")
    if ground.dtype.kind not in "iu" or water.dtype.kind not in "iu":
        raise ValueError("Shoreline elevations must use integer dtypes")
    if np.any(river & ~land) or np.any(lake & ~land) or np.any(river & lake):
        raise ValueError("River and lake shoreline masks must be disjoint subsets of land")

    dry_land = land & ~river & ~lake
    water_masks = {
        "ocean": ~land,
        "river": river,
        "lake": lake,
    }
    boundary_pairs = {name: 0 for name in water_masks}
    submerged_bank_pairs = {name: 0 for name in water_masks}
    minimum_bank_clearance = {name: None for name in water_masks}

    for dry_slice, wet_slice in (
        ((slice(None, -1), slice(None)), (slice(1, None), slice(None))),
        ((slice(1, None), slice(None)), (slice(None, -1), slice(None))),
        ((slice(None), slice(None, -1)), (slice(None), slice(1, None))),
        ((slice(None), slice(1, None)), (slice(None), slice(None, -1))),
    ):
        dry = dry_land[dry_slice]
        if not np.any(dry):
            continue
        bank_y = ground[dry_slice][dry].astype(np.int64)
        for name, mask in water_masks.items():
            pairs = dry & mask[wet_slice]
            if not np.any(pairs):
                continue
            bank = ground[dry_slice][pairs].astype(np.int64)
            waterline = water[wet_slice][pairs].astype(np.int64)
            clearance = bank - waterline
            boundary_pairs[name] += int(pairs.sum())
            submerged_bank_pairs[name] += int(np.count_nonzero(clearance < 0))
            current_min = int(clearance.min())
            previous_min = minimum_bank_clearance[name]
            minimum_bank_clearance[name] = (
                current_min if previous_min is None else min(previous_min, current_min)
            )

    violations = sum(submerged_bank_pairs.values())
    return {
        "shoreline_boundary_pairs": sum(boundary_pairs.values()),
        "shoreline_submerged_bank_pairs": violations,
        "shoreline_dry_land_above_water": violations == 0,
        "shoreline_ocean_boundary_pairs": boundary_pairs["ocean"],
        "shoreline_ocean_submerged_banks": submerged_bank_pairs["ocean"],
        "shoreline_river_boundary_pairs": boundary_pairs["river"],
        "shoreline_river_submerged_banks": submerged_bank_pairs["river"],
        "shoreline_lake_boundary_pairs": boundary_pairs["lake"],
        "shoreline_lake_submerged_banks": submerged_bank_pairs["lake"],
        "shoreline_min_ocean_bank_clearance": minimum_bank_clearance["ocean"],
        "shoreline_min_river_bank_clearance": minimum_bank_clearance["river"],
        "shoreline_min_lake_bank_clearance": minimum_bank_clearance["lake"],
    }


def build_cells(data, sea_level=63, min_y=-64, max_y=320):
    int32 = np.iinfo(np.int32)
    if any(value < int32.min or value > int32.max for value in (sea_level, min_y, max_y)):
        raise ValueError("World height settings must fit signed int32 bundle fields")
    if min_y >= sea_level or sea_level >= max_y or max_y - min_y < 8 or max_y - min_y > 1024:
        raise ValueError("Invalid world vertical range for THERIAN1 bundle; at least eight blocks are required")
    if "land" not in data:
        raise ValueError("Missing natural-layer array: land")
    land_raw = np.asarray(data["land"])
    if land_raw.ndim != 2 or min(land_raw.shape) < 16:
        raise ValueError("land mask must be a two-dimensional raster of at least 16x16")
    if land_raw.dtype.kind not in "biu" or np.any((land_raw != 0) & (land_raw != 1)):
        raise ValueError("land mask must contain only binary 0/1 values")
    land = land_raw.astype(bool)
    if land.size > MAX_CELLS:
        raise ValueError(f"Terrain raster exceeds the {MAX_CELLS}-cell THERIAN1 bundle limit")
    shape = land.shape
    height_raw = _require_array(data, "height", shape, "fiu")
    filled_raw = _require_array(data, "filled_height", shape, "fiu")
    depression_raw = _require_array(data, "depression_depth", shape, "fiu")
    int16_min = np.iinfo(np.int16).min + 1  # Reserve NO_WATER for the water sentinel.
    int16_max = np.iinfo(np.int16).max
    if (not np.isfinite(height_raw).all() or not np.isfinite(filled_raw).all()
            or not np.isfinite(depression_raw).all()):
        raise ValueError("Terrain elevations and depression depths must be finite")
    if np.any(depression_raw < 0):
        raise ValueError("Depression depth cannot be negative")
    expected_depression = np.maximum(filled_raw.astype(np.float64) - height_raw, 0.0)
    if not np.allclose(depression_raw, expected_depression, rtol=0.0, atol=1e-4):
        raise ValueError("Depression depth does not match filled_height minus height")
    if (np.any(height_raw < int16_min) or np.any(height_raw > int16_max)
            or np.any(filled_raw < int16_min) or np.any(filled_raw > int16_max)):
        raise ValueError("Terrain elevations cannot be represented as int16")
    height = height_raw.astype(np.float32)
    filled = filled_raw.astype(np.float32)
    if np.any(filled_raw[land] + 1e-5 < height_raw[land]):
        raise ValueError("Filled drainage elevation cannot be below terrain height on land")
    river = _require_mask(data, "river_mask", shape)
    lake = _require_mask(data, "lake_mask", shape)
    if np.any(filled_raw[lake] - height_raw[lake] < 2.5):
        raise ValueError("Lake cells must meet the 2.5-block minimum depression depth")
    biome_raw = _require_array(data, "biome_code", shape, "iu")
    if np.any((biome_raw < 0) | (biome_raw >= BIOME_COUNT)):
        raise ValueError("Unknown biome code in natural layer")
    biome = biome_raw.astype(np.uint8)
    if np.any(biome[land] == 0) or np.any(biome[~land] != 0):
        raise ValueError("Biome code must be non-ocean on land and ocean on ocean cells")
    trees = _require_mask(data, "tree_mask", shape)
    species_raw = _require_array(data, "tree_species", shape, "iu")
    if np.any((species_raw < 0) | (species_raw > 3)):
        raise ValueError("Unknown tree species code")
    species = species_raw.astype(np.uint8)
    centerline = _require_mask(data, "river_centerline", shape)
    accumulation_raw = _require_array(data, "flow_accumulation", shape, "iu")
    if np.any(accumulation_raw < 0) or np.any(accumulation_raw > np.iinfo(np.uint32).max):
        raise ValueError("Flow accumulation cannot be represented as uint32")
    accumulation = accumulation_raw.astype(np.uint32)

    if land[0].any() or land[-1].any() or land[:, 0].any() or land[:, -1].any():
        raise ValueError("Continent outline must leave an ocean border on all four raster edges")
    if np.any(river & ~land) or np.any(lake & ~land) or np.any(trees & ~land):
        raise ValueError("River, lake and tree masks must be contained by land")
    if np.any(river & lake) or np.any((river | lake) & trees):
        raise ValueError("Water and tree masks overlap")
    if not lake.any():
        raise ValueError("Terrain bundle requires at least one lake for runtime acceptance")
    if np.any(trees & (species == 0)):
        raise ValueError("Every tree candidate must have a valid nonzero species code")
    if np.any(~trees & (species != 0)):
        raise ValueError("Tree species codes must be zero outside tree candidates")
    if np.any(centerline & ~land):
        raise ValueError("River centreline must be contained by land")
    if np.any(centerline & ~river):
        raise ValueError("River centreline must be contained by the river mask")
    if not centerline.any() or np.any(accumulation[centerline] == 0):
        raise ValueError("River centreline is missing valid drainage accumulation")

    river_mask_support_qa = validate_river_mask_support(river, centerline)
    if not river_mask_support_qa["river_mask_supported_by_centerline"]:
        raise ValueError("River mask contains cells more than two blocks from every centreline cell")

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
    ground_y = sea_level + ground.astype(np.int64)
    water_y = sea_level + water[wet].astype(np.int64)
    if np.any(ground_y < min_y + 5) or np.any(ground_y >= max_y - 1):
        raise ValueError("Terrain ground intersects the five-block bedrock foundation or exceeds the configured Minecraft height range")
    if np.any(water_y < min_y + 1) or np.any(water_y >= max_y):
        raise ValueError("Water surface lies outside the configured Minecraft height range")
    if np.any(ground < np.iinfo(np.int16).min + 1) or np.any(ground > np.iinfo(np.int16).max):
        raise ValueError("Ground elevation cannot be represented as int16")
    if np.any(water[wet] < int16_min) or np.any(water[wet] > int16_max):
        raise ValueError("Water elevation cannot be represented as int16")

    lake_surface_qa = validate_lake_surface_levels(lake, water)
    if not lake_surface_qa["lake_surfaces_level"]:
        raise ValueError("A connected lake component contains multiple water surface levels")

    river_lake_transition_qa = validate_river_lake_water_transitions(
        river, lake, ground, water
    )
    shoreline_qa = validate_dry_land_shorelines(
        land, river, lake, ground, water
    )
    if not shoreline_qa["shoreline_dry_land_above_water"]:
        raise ValueError(
            "Dry land shoreline is below an adjacent ocean, river or lake water surface"
        )
    if not river_lake_transition_qa["river_lake_water_columns_connected"]:
        raise ValueError(
            "River/lake boundary contains adjacent water columns with no shared water block"
        )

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
        "river_mask_support_qa": river_mask_support_qa,
        "depression_depth_qa": {
            "depression_depth_consistent": True,
            "depression_depth_cells": int(np.count_nonzero(depression_raw > 0)),
            "depression_depth_max_blocks": float(np.max(depression_raw)),
        },
        "river_lake_transition_qa": river_lake_transition_qa,
        "lake_surface_qa": lake_surface_qa,
        "shoreline_qa": shoreline_qa,
    }


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _atomic_write_text(path: Path, content: str, encoding: str) -> None:
    if path.is_symlink():
        raise ValueError(f"Refusing to replace symbolic-link output: {path}")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding=encoding, newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o644)
        if temporary.is_symlink() or not temporary.is_file():
            raise ValueError(f"Temporary output changed to an unsafe file: {temporary}")
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _atomic_write_bundle(path: Path, header: bytes, cells: np.ndarray) -> None:
    if path.is_symlink():
        raise ValueError(f"Refusing to replace symbolic-link output: {path}")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(header)
            cells.tofile(stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o644)
        if temporary.is_symlink() or not temporary.is_file():
            raise ValueError(f"Temporary output changed to an unsafe file: {temporary}")
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def export_bundle(layers_path: Path, output_path: Path, sea_level=63,
                  min_y=-64, max_y=320, origin_x=0, origin_z=0):
    with np.load(layers_path, allow_pickle=False) as data:
        cells, masks = build_cells(data, sea_level, min_y, max_y)
        spawn_x, spawn_z, spawn_slope, spawn_water_distance = choose_spawn(
            masks["height"], masks["land"], masks["river"], masks["lake"], masks["trees"]
        )
        spawn_ground_y = sea_level + int(np.rint(masks["height"][spawn_z, spawn_x]))
        if spawn_ground_y + 2 >= max_y:
            raise ValueError("Spawn candidate does not leave two blocks of player clearance")

    height, width = cells.shape
    int32 = np.iinfo(np.int32)
    if (origin_x < int32.min or origin_x > int32.max
            or origin_z < int32.min or origin_z > int32.max
            or origin_x + width - 1 > int32.max
            or origin_z + height - 1 > int32.max):
        raise ValueError("Terrain raster coordinates exceed signed int32 bundle range")

    tree_z, tree_x = np.nonzero(masks["trees"])
    if tree_x.size == 0:
        raise ValueError("Terrain bundle requires at least one runtime-safe tree candidate")
    world_tree_x = origin_x + tree_x
    world_tree_z = origin_z + tree_z
    tree_ground_y = sea_level + np.rint(masks["height"][tree_z, tree_x]).astype(np.int64)
    tree_chunk_safe = (
        (np.mod(world_tree_x, 16) >= 2) & (np.mod(world_tree_x, 16) <= 13)
        & (np.mod(world_tree_z, 16) >= 2) & (np.mod(world_tree_z, 16) <= 13)
        & (tree_ground_y + 8 < max_y)
    )
    runtime_safe_tree_candidates = int(tree_chunk_safe.sum())
    if runtime_safe_tree_candidates == 0:
        raise ValueError(
            "No tree candidate fits Paper chunk-local canopy bounds and world height"
        )

    requested_output = Path(output_path).expanduser()
    if requested_output.is_symlink():
        raise ValueError("Terrain bundle output must not be a symbolic link")
    output_path = requested_output.resolve()
    if output_path.exists() and not output_path.is_file():
        raise ValueError("Terrain bundle output exists and is not a regular file")
    checksum_path = output_path.with_suffix(output_path.suffix + ".sha256")
    metadata_path = output_path.with_suffix(output_path.suffix + ".json")
    if checksum_path.is_symlink() or metadata_path.is_symlink():
        raise ValueError("Terrain bundle sidecar outputs must not be symbolic links")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    header = HEADER.pack(
        MAGIC, width, height, sea_level, min_y, max_y,
        origin_x, origin_z, spawn_x, spawn_z,
    )
    _atomic_write_bundle(output_path, header, cells)

    digest = _sha256_file(output_path)
    _atomic_write_text(checksum_path, f"{digest}  {output_path.name}\n", "utf-8")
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
        **masks["river_lake_transition_qa"],
        **masks["lake_surface_qa"],
        **masks["shoreline_qa"],
        **masks["depression_depth_qa"],
        **masks["river_mask_support_qa"],
        "tree_candidates": int(masks["trees"].sum()),
        "runtime_safe_tree_candidates": runtime_safe_tree_candidates,
        "limitations": [
            "This is input data for a Paper ChunkGenerator, not a Minecraft save.",
            "Settlement, road, bridge and dungeon annotations are not structures.",
            "The 1200x1200 source remains one local continent prototype, not the seven-continent global map.",
            "Visual acceptance in Minecraft 1.21.11 is still required.",
        ],
    }
    _atomic_write_text(metadata_path, json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", "utf-8")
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
