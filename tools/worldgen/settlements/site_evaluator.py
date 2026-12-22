#!/usr/bin/env python3
"""Terrain-aware settlement site evaluation.

This module consumes a normalized terrain snapshot. It does not generate terrain
and does not mutate Minecraft worlds. Coordinates are absolute world X/Z values.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import hypot
from typing import Any, Mapping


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


@dataclass(frozen=True)
class SiteRules:
    max_height_delta: int = 2
    max_slope: float = 0.18
    min_water_clearance: int = 4
    max_water_distance: int = 96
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
    for cell in actual:
        for neighbor_pos in ((cell.x + 1, cell.z), (cell.x, cell.z + 1)):
            neighbor = terrain.get(neighbor_pos)
            if neighbor is not None:
                max_slope = max(max_slope, abs(cell.height - neighbor.height))
    if max_slope > rules.max_slope * 16:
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
    water_distance = _distance_to_water(center_x, center_z, water_cells)
    if water_distance < rules.min_water_clearance:
        reasons.append("water_clearance_too_small")
    if water_distance > rules.max_water_distance:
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


def terrain_from_snapshot(snapshot: Mapping[str, Any]) -> dict[tuple[int, int], TerrainCell]:
    """Load the documented normalized JSON snapshot format.

    This is an adapter fixture format, not a claim that the current binary
    THERIAN terrain bundle already exposes these fields.
    """
    if snapshot.get("schema") != "therian.terrain.snapshot.v1":
        raise ValueError("unsupported terrain snapshot schema")
    result: dict[tuple[int, int], TerrainCell] = {}
    for raw in snapshot.get("cells", []):
        cell = TerrainCell(
            x=int(raw["x"]), z=int(raw["z"]), height=int(raw["height"]),
            biome=str(raw.get("biome", "unknown")),
            water=bool(raw.get("water", False)),
            river=bool(raw.get("river", False)),
            flood_risk=bool(raw.get("flood_risk", False)),
            buildable=bool(raw.get("buildable", True)),
        )
        key = (cell.x, cell.z)
        if key in result:
            raise ValueError(f"duplicate terrain coordinate: {key}")
        result[key] = cell
    if not result:
        raise ValueError("terrain snapshot contains no cells")
    return result
