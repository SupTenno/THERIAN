#!/usr/bin/env python3
"""Adapter from THERIAN's canonical natural-layer NPZ to bounded settlement cells.

The NPZ field names and cell encoding are owned by WorldGen. This adapter
reuses export_terrain_bundle.build_cells and never defines a second cell format.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

from tools.worldgen.export_terrain_bundle import (
    FLAG_LAND, FLAG_RIVER, FLAG_WATER, build_cells,
)
from .site_evaluator import FloodStatus, TerrainCell

COORDINATE_CONTRACT_VERSION = 1
INT32_MIN = -(2**31)
INT32_MAX = 2**31 - 1


def _validate_bounds(bounds: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    if len(bounds) != 4:
        raise ValueError("terrain bounds must contain min_x, min_z, max_x, max_z")
    min_x, min_z, max_x, max_z = (int(value) for value in bounds)
    if min_x >= max_x or min_z >= max_z:
        raise ValueError("terrain bounds must have positive width and depth")
    if any(value < INT32_MIN or value > INT32_MAX
           for value in (min_x, min_z, max_x - 1, max_z - 1)):
        raise ValueError("terrain bounds exceed signed 32-bit Minecraft coordinates")
    return min_x, min_z, max_x, max_z


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def describe_terrain_source(
    layers_path: Path,
    *,
    bounds: tuple[int, int, int, int],
    origin_x: int = 0,
    origin_z: int = 0,
) -> dict:
    """Return a stable fingerprint and coordinate declaration for this exact NPZ."""
    min_x, min_z, max_x, max_z = _validate_bounds(bounds)
    if not INT32_MIN <= origin_x <= INT32_MAX or not INT32_MIN <= origin_z <= INT32_MAX:
        raise ValueError("terrain origin exceeds signed 32-bit coordinates")
    with np.load(layers_path, allow_pickle=False) as layers:
        if "land" not in layers:
            raise ValueError("natural layers are missing the required land array")
        height, width = layers["land"].shape
    world_max_x = origin_x + width
    world_max_z = origin_z + height
    if world_max_x - 1 > INT32_MAX or world_max_z - 1 > INT32_MAX:
        raise ValueError("terrain raster exceeds signed 32-bit world coordinates")
    if min_x < origin_x or min_z < origin_z or max_x > world_max_x or max_z > world_max_z:
        raise ValueError("requested bounds are not fully covered by the source terrain raster")
    return {
        "format": "therian-natural-layers-npz",
        "sha256": _sha256_file(layers_path),
        "coordinate_contract_version": COORDINATE_CONTRACT_VERSION,
        "raster_coordinate_system": "LOCAL_XZ",
        "world_coordinate_system": "MINECRAFT_BLOCK_XZ",
        "origin_status": "local_generation_origin_only",
        "origin_x": origin_x,
        "origin_z": origin_z,
        "resolution": [width, height],
        "requested_world_bounds": [min_x, min_z, max_x, max_z],
    }


def load_canonical_terrain_cells(
    layers_path: Path,
    *,
    bounds: tuple[int, int, int, int],
    origin_x: int = 0,
    origin_z: int = 0,
    sea_level: int = 63,
) -> dict[tuple[int, int], TerrainCell]:
    """Load a fully covered world-coordinate window; never silently clip bounds.

    bounds is (min_world_x, min_world_z, max_world_x_exclusive,
    max_world_z_exclusive). Flood status is UNKNOWN because bundle v1 has
    no flood-risk evidence.
    """
    min_x, min_z, max_x, max_z = _validate_bounds(bounds)
    if not INT32_MIN <= origin_x <= INT32_MAX or not INT32_MIN <= origin_z <= INT32_MAX:
        raise ValueError("terrain origin exceeds signed 32-bit coordinates")

    with np.load(layers_path, allow_pickle=False) as layers:
        encoded, _ = build_cells(layers, sea_level=sea_level)
        height, width = encoded.shape
        world_max_x = origin_x + width
        world_max_z = origin_z + height
        if world_max_x - 1 > INT32_MAX or world_max_z - 1 > INT32_MAX:
            raise ValueError("terrain raster exceeds signed 32-bit world coordinates")
        if min_x < origin_x or min_z < origin_z or max_x > world_max_x or max_z > world_max_z:
            raise ValueError("requested bounds are not fully covered by the source terrain raster")

        x0, z0 = min_x - origin_x, min_z - origin_z
        x1, z1 = max_x - origin_x, max_z - origin_z
        result: dict[tuple[int, int], TerrainCell] = {}
        for z in range(z0, z1):
            for x in range(x0, x1):
                flags = int(encoded["flags"][z, x])
                world_x, world_z = origin_x + x, origin_z + z
                water = bool(flags & FLAG_WATER)
                result[(world_x, world_z)] = TerrainCell(
                    x=world_x,
                    z=world_z,
                    height=sea_level + int(encoded["ground"][z, x]),
                    biome=f"code:{int(encoded['biome'][z, x])}",
                    water=water,
                    river=bool(flags & FLAG_RIVER),
                    flood_status=FloodStatus.UNKNOWN,
                    buildable=bool(flags & FLAG_LAND) and not water,
                )
    return result
