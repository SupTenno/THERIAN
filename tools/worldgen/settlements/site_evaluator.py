#!/usr/bin/env python3
"""Terrain-aware settlement site evaluation primitives.

This module evaluates terrain cells supplied by the owning World Generation Core
adapter. It defines no serialized terrain format and does not generate terrain.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import hypot
from typing import Mapping


class FloodStatus(str, Enum):
    """Evidence state for flood exposure; UNKNOWN is not equivalent to SAFE."""

    UNKNOWN = "unknown"
    SCREENED = "screened"
    AT_RISK = "at_risk"


@dataclass(frozen=True)
class TerrainCell:
    x: int
    z: int
    height: int
    biome: str
    water: bool = False
    river: bool = False
    flood_status: FloodStatus = FloodStatus.UNKNOWN
    buildable: bool = True


@dataclass(frozen=True)
class SiteRules:
    max_height_delta: int = 2
    max_adjacent_height_delta: int = 1
    min_water_clearance: int = 4
    max_water_distance: int | None = None
    allow_flood_risk: bool = False
    allow_unknown_flood_status: bool = False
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
    flood_status: FloodStatus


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
    """Evaluate every terrain cell under a rectangular building footprint.

    Width/depth are block counts. The footprint is centered on center_x/center_z;
    odd and even dimensions are handled without silently shrinking the area.
    Missing terrain and unknown flood status are hard rejections by default.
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
        return SiteAssessment(
            False, tuple(reasons), None, None, None, None, None, {}, len(valid),
            FloodStatus.UNKNOWN,
        )

    actual = [cell for cell in cells if cell is not None]
    heights = [cell.height for cell in actual]
    min_h, max_h = min(heights), max(heights)
    if max_h - min_h > rules.max_height_delta:
        reasons.append("height_variation_exceeded")

    max_slope = 0.0
    for cell in actual:
        for neighbor_pos in ((cell.x + 1, cell.z), (cell.x, cell.z + 1)):
            neighbor = terrain.get(neighbor_pos)
            if neighbor is not None:
                max_slope = max(max_slope, abs(cell.height - neighbor.height))
    if max_slope > rules.max_adjacent_height_delta:
        reasons.append("local_slope_exceeded")
    if any(not cell.buildable for cell in actual):
        reasons.append("not_buildable")
    if any(cell.river or cell.water for cell in actual):
        reasons.append("water_or_river_intersection")

    statuses = {cell.flood_status for cell in actual}
    if FloodStatus.AT_RISK in statuses:
        flood_status = FloodStatus.AT_RISK
        if not rules.allow_flood_risk:
            reasons.append("flood_risk")
    elif FloodStatus.UNKNOWN in statuses:
        flood_status = FloodStatus.UNKNOWN
        if not rules.allow_unknown_flood_status:
            reasons.append("flood_risk_unknown")
    else:
        flood_status = FloodStatus.SCREENED

    if rules.allowed_biomes and any(cell.biome not in rules.allowed_biomes for cell in actual):
        reasons.append("biome_not_allowed")

    water_cells = [cell for cell in terrain.values() if cell.water or cell.river]
    # Clearance is measured from the nearest footprint cell, not its centre.
    if water_cells:
        water_distance = min(
            hypot(water.x - x, water.z - z)
            for x, z in coords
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
        flood_status=flood_status,
    )
