#!/usr/bin/env python3
"""Adapter from THERIAN's canonical natural-layer NPZ to settlement cells.

The NPZ field names and cell encoding are owned by tools/worldgen/build_natural_layers.py
and tools/worldgen/export_terrain_bundle.py. This adapter delegates cell encoding to
export_terrain_bundle.build_cells instead of duplicating its flags or elevation rules.
"""
from __future__ import annotations

from pathlib import Path
from typing import Mapping

import numpy as np

from tools.worldgen.export_terrain_bundle import (
    FLAG_LAND, FLAG_RIVER, FLAG_WATER, build_cells,
)
from .site_evaluator import TerrainCell


def load_canonical_terrain_cells(
    layers_path: Path,
    *,
    origin_x: int = 0,
    origin_z: int = 0,
    bounds: tuple[int, int, int, int],
    sea_level: int = 63,
) -> dict[tuple[int, int], TerrainCell]:
    """Load in-memory settlement cells from the existing natural-layer NPZ.

    Coordinates are the same LOCAL_XZ plus world_origin convention used by the
    existing terrain bundle exporter. No new serialized format is introduced.
    Biomes are exposed as stable numeric labels ("code:N") until the owning
    WorldGen Core publishes a shared biome-name mapping.
    """
    with np.load(layers_path, allow_pickle=False) as layers:
        encoded, masks = build_cells(layers, sea_level=sea_level)
        height, width = encoded.shape
        result: dict[tuple[int, int], TerrainCell] = {}
        for z in range(height):
            for x in range(width):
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
                    flood_risk=False,  # Not represented in the canonical bundle v1.
                    buildable=bool(flags & FLAG_LAND) and not water,
                )
    return result
