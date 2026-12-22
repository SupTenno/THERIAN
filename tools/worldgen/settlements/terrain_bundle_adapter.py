#!/usr/bin/env python3
"""Adapter from THERIAN's canonical natural-layer NPZ to bounded settlement cells.

The NPZ field names and cell encoding are owned by the World Generation Core.
This adapter delegates cell encoding to export_terrain_bundle.build_cells.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt, maximum_filter

from tools.worldgen.export_terrain_bundle import (
    FLAG_LAND, FLAG_RIVER, FLAG_TREE, FLAG_WATER, build_cells,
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

        # Bundle v1 has no explicit floodplain layer. Derive a conservative
        # screening heuristic from Core hydrology: deep filled depressions, or
        # low ground close to the nearest ocean/river/lake water surface.
        wet = (encoded["flags"] & FLAG_WATER) != 0
        distance_to_water, nearest_water = distance_transform_edt(
            ~wet, return_indices=True
        )
        nearest_water_y = sea_level + encoded["water"][
            nearest_water[0], nearest_water[1]
        ].astype(np.float32)
        ground_y = sea_level + encoded["ground"].astype(np.float32)
        source_height = np.asarray(layers["height"], dtype=np.float32)
        filled_height = np.asarray(layers["filled_height"], dtype=np.float32)
        depression_depth = np.maximum(0.0, filled_height - source_height)
        flood_risk_mask = (
            (depression_depth >= 2.0)
            | ((distance_to_water <= 8.0) & (ground_y <= nearest_water_y + 2.0))
        )

        x0, z0 = min_x - origin_x, min_z - origin_z
        x1, z1 = max_x - origin_x, max_z - origin_z
        if x0 < 0 or z0 < 0 or x1 > width or z1 > height:
            raise ValueError(
                "requested terrain bounds extend outside the canonical raster; "
                "refusing a clipped window that could hide nearby water or roads"
            )

        # The Paper generator can extend a tree canopy two blocks from its
        # candidate cell (including diagonal corners). Reserve a 5x5 square so
        # building footprints and roads cannot intersect generated leaves.
        tree_clearance = maximum_filter(trees.astype(np.uint8), size=5, mode="constant", cval=0) > 0

        result: dict[tuple[int, int], TerrainCell] = {}
        for z in range(z0, z1):
            for x in range(x0, x1):
                flags = int(encoded["flags"][z, x])
                world_x, world_z = origin_x + x, origin_z + z
                water = bool(flags & FLAG_WATER)
                tree = bool(flags & FLAG_TREE)
                result[(world_x, world_z)] = TerrainCell(
                    x=world_x,
                    z=world_z,
                    height=sea_level + int(encoded["ground"][z, x]),
                    biome=f"code:{int(encoded['biome'][z, x])}",
                    water=water,
                    river=bool(flags & FLAG_RIVER),
                    flood_risk=bool(flood_risk_mask[z, x]),
                    buildable=bool(flags & FLAG_LAND) and not water and not tree_clearance[z, x],
                    water_surface=(sea_level + int(encoded["water"][z, x])) if water else None,
                )
    return result
