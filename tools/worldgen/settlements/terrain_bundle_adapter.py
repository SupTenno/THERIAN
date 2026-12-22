#!/usr/bin/env python3
"""Adapter from THERIAN's canonical natural-layer NPZ to bounded settlement cells.

The NPZ field names and cell encoding are owned by the World Generation Core.
This adapter delegates cell encoding to export_terrain_bundle.build_cells.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from tools.worldgen.export_terrain_bundle import (
    FLAG_LAND, FLAG_RIVER, FLAG_WATER, build_cells,
)
from .site_evaluator import TerrainCell


def load_canonical_terrain_cells(
    layers_path: Path,
    *,
    bounds: tuple[int, int, int, int],
    origin_x: int = 0,
    origin_z: int = 0,
    sea_level: int = 63,
) -> dict[tuple[int, int], TerrainCell]:
    """Load a bounded in-memory window using the canonical Core cell semantics.

    bounds is (min_world_x, min_world_z, max_world_x_exclusive,
    max_world_z_exclusive). Requiring a bounded window avoids materializing
    the entire 1200x1200 raster as millions of Python objects.
    """
    min_x, min_z, max_x, max_z = bounds
    if min_x >= max_x or min_z >= max_z:
        raise ValueError("terrain bounds must have positive width and depth")

    with np.load(layers_path, allow_pickle=False) as layers:
        encoded, _ = build_cells(layers, sea_level=sea_level)
        height, width = encoded.shape
        x0, z0 = min_x - origin_x, min_z - origin_z
        x1, z1 = max_x - origin_x, max_z - origin_z
        if x0 < 0 or z0 < 0 or x1 > width or z1 > height:
            raise ValueError(
                "requested terrain bounds extend outside the canonical raster; "
                "refusing a clipped window that could hide nearby water or roads"
            )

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
                    flood_risk=False,  # Bundle v1 has no flood-risk field.
                    buildable=bool(flags & FLAG_LAND) and not water,
                )
    return result
