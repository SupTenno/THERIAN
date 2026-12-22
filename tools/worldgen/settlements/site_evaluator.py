#!/usr/bin/env python3
"""Terrain-aware settlement site evaluation primitives.

This module evaluates terrain cells supplied by the owning World Generation Core
adapter. It defines no serialized terrain format and does not generate terrain.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import hypot
from typing import Mapping


@dataclass(frozen=True)
class TerrainCell:
    x: int
    z: int
    height: int
    biome: str
    water: bool = False
    river: bool = False
    flood_risk: bool = False
    buildable: bool = True
    water_surface_height: int | None = None


@dataclass(frozen=True)
class SiteRules:
    max_height_delta: int = 2
    max_adjacent_height_delta: int = 1
    min_water_clearance: int = 4
    max_water_distance: int | None = None
    allow_flood_risk: bool = False
    allowed_biomes: tuple[str, ...] = ()


@dataclass(frozen=True)
class SiteAssessment:
    accepted: bool
    reasons: tuple[str, ...]
    min_height: int | None
    max_height: int | None
    mean_height: float | None
    max_local_slope: float | None
    water_distance: float | None
    biome_counts: Mapping[str, int]
    checked_cells: int


def _distance_to_water(x: int, z: int, water_cells: list[TerrainCell]) -> float:
    if not water_cells:
        return float("inf")
    return min(hypot(cell.x - x, cell.z - z) for cell in water_cells)


def assess_footprint(
    center_x: int,
    center_z: int,
    width: int,
    depth: int,
    terrain: Mapping[tuple[int, int], TerrainCell],
    rules: SiteRules = SiteRules(),
) -> SiteAssessment:
    """Evaluate every cell in a rectangular building footprint.

    Width/depth are block counts. The footprint is centered on center_x/center_z;
    odd and even dimensions are handled without silently shrinking the area.
    Missing terrain is a hard rejection, never extrapolated from a nearest sample.
    """
    if width < 1 or depth < 1:
        raise ValueError("footprint width and depth must be positive")

    x0 = center_x - (width - 1) // 2
    z0 = center_z - (depth - 1) // 2
    coords = [(x, z) for x in range(x0, x0 + width) for z in range(z0, z0 + depth)]
    cells = [terrain.get(point) for point in coords]
    reasons: list[str] = []
    if any(cell is None for cell in cells):
        reasons.append("terrain_data_missing")
        valid = [cell for cell in cells if cell is not None]
        return SiteAssessment(False, tuple(reasons), None, None, None, None, None, {}, len(valid))

    actual = [cell for cell in cells if cell is not None]
    heights = [cell.height for cell in actual]
    min_h, max_h = min(heights), max(heights)
    delta = max_h - min_h
    if delta > rules.max_height_delta:
        reasons.append("height_variation_exceeded")
    max_slope = 0.0
    missing_neighbors = False
    for cell in actual:
        for neighbor_pos in (
            (cell.x - 1, cell.z),
            (cell.x + 1, cell.z),
            (cell.x, cell.z - 1),
            (cell.x, cell.z + 1),
        ):
            neighbor = terrain.get(neighbor_pos)
            if neighbor is None:
                missing_neighbors = True
                continue
            max_slope = max(max_slope, abs(cell.height - neighbor.height))
    if missing_neighbors:
        reasons.append("terrain_data_missing")
    if max_slope > rules.max_adjacent_height_delta:
        reasons.append("local_slope_exceeded")
    if any(not cell.buildable for cell in actual):
        reasons.append("not_buildable")
    if any(cell.river or cell.water for cell in actual):
        reasons.append("water_or_river_intersection")
    if not rules.allow_flood_risk and any(cell.flood_risk for cell in actual):
        reasons.append("flood_risk")
    if rules.allowed_biomes and any(cell.biome not in rules.allowed_biomes for cell in actual):
        reasons.append("biome_not_allowed")

    water_cells = [cell for cell in terrain.values() if cell.water or cell.river]
    # Clearance is measured from the nearest footprint cell, not its centre:
    # large buildings must not overlap the shoreline while passing this check.
    if water_cells:
        # The footprint is a complete axis-aligned rectangle. Distance from a
        # water cell to that rectangle is exactly its distance to the nearest
        # footprint cell, without scanning every footprint/water-cell pair.
        footprint_max_x = x0 + width - 1
        footprint_max_z = z0 + depth - 1
        water_distance = min(
            hypot(
                max(x0 - water.x, 0, water.x - footprint_max_x),
                max(z0 - water.z, 0, water.z - footprint_max_z),
            )
            for water in water_cells
        )
    else:
        water_distance = float("inf")
    if water_distance < rules.min_water_clearance:
        reasons.append("water_clearance_too_small")
    if rules.max_water_distance is not None and water_distance > rules.max_water_distance:
        reasons.append("water_too_far")

    counts: dict[str, int] = {}
    for cell in actual:
        counts[cell.biome] = counts.get(cell.biome, 0) + 1
    return SiteAssessment(
        accepted=not reasons,
        reasons=tuple(dict.fromkeys(reasons)),
        min_height=min_h,
        max_height=max_h,
        mean_height=sum(heights) / len(heights),
        max_local_slope=max_slope,
        water_distance=water_distance,
        biome_counts=counts,
        checked_cells=len(actual),
    )


