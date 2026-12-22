#!/usr/bin/env python3
"""Deterministic site candidate ranking over canonical World Generation Core cells.

This module does not generate terrain or define a terrain interchange format.
Callers must supply a complete bounded window from the existing Core adapter.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import hypot, isfinite
from typing import Mapping

import numpy as np
from scipy.spatial import cKDTree

from .site_evaluator import TerrainCell


@dataclass(frozen=True)
class SiteSelectionRules:
    radius: int = 24
    candidate_step: int = 8
    min_buildable_ratio: float = 0.72
    max_height_delta: int = 5
    max_adjacent_height_delta: int = 2
    max_flood_risk_ratio: float = 0.10
    preferred_water_min: float | None = 8.0
    preferred_water_max: float | None = 48.0
    allowed_biomes: tuple[str, ...] = ()


@dataclass(frozen=True)
class SiteCandidate:
    x: int
    z: int
    score: float
    buildable_ratio: float
    flood_risk_ratio: float
    water_distance: float
    min_height: int
    max_height: int
    biome_counts: dict[str, int]


def _validate_rules(rules: SiteSelectionRules) -> None:
    if rules.radius < 4 or rules.candidate_step < 1:
        raise ValueError("site radius must be at least 4 and candidate_step positive")
    if not 0.0 <= rules.min_buildable_ratio <= 1.0:
        raise ValueError("min_buildable_ratio must be between 0 and 1")
    if not 0.0 <= rules.max_flood_risk_ratio <= 1.0:
        raise ValueError("max_flood_risk_ratio must be between 0 and 1")
    if rules.max_height_delta < 0 or rules.max_adjacent_height_delta < 0:
        raise ValueError("height limits cannot be negative")
    for value in (rules.preferred_water_min, rules.preferred_water_max):
        if value is not None and (not isfinite(value) or value < 0):
            raise ValueError("preferred water distances must be finite and non-negative")
    if (rules.preferred_water_min is not None and rules.preferred_water_max is not None
            and rules.preferred_water_min > rules.preferred_water_max):
        raise ValueError("preferred water distance range is inverted")


def evaluate_site_candidate(
    center: tuple[int, int],
    terrain: Mapping[tuple[int, int], TerrainCell],
    rules: SiteSelectionRules = SiteSelectionRules(),
    *,
    _water_tree: cKDTree | None = None,
) -> SiteCandidate | None:
    """Return a scored candidate or None when the site is unsuitable/incomplete."""
    _validate_rules(rules)
    cx, cz = center
    area = [
        (x, z)
        for x in range(cx - rules.radius, cx + rules.radius + 1)
        for z in range(cz - rules.radius, cz + rules.radius + 1)
        if hypot(x - cx, z - cz) <= rules.radius
    ]
    cells = [terrain.get(point) for point in area]
    if not cells or any(cell is None for cell in cells):
        return None
    complete = [cell for cell in cells if cell is not None]
    land = [cell for cell in complete if cell.buildable and not cell.water and not cell.river]
    if not land:
        return None

    buildable_ratio = len(land) / len(complete)
    if buildable_ratio < rules.min_buildable_ratio:
        return None

    heights = [cell.height for cell in land]
    min_height, max_height = min(heights), max(heights)
    if max_height - min_height > rules.max_height_delta:
        return None

    max_step = 0
    for cell in land:
        for neighbour_pos in ((cell.x + 1, cell.z), (cell.x, cell.z + 1)):
            neighbour = terrain.get(neighbour_pos)
            if neighbour is not None and neighbour.buildable and not neighbour.water and not neighbour.river:
                max_step = max(max_step, abs(cell.height - neighbour.height))
    if max_step > rules.max_adjacent_height_delta:
        return None

    flood_count = sum(1 for cell in land if cell.flood_risk)
    flood_ratio = flood_count / len(land)
    if flood_ratio > rules.max_flood_risk_ratio:
        return None

    water_tree = _water_tree
    if water_tree is None:
        wet = [cell for cell in terrain.values() if cell.water or cell.river]
        if wet:
            water_tree = cKDTree(np.asarray([(cell.x, cell.z) for cell in wet], dtype=np.float64))
    if water_tree is not None:
        land_points = np.asarray([(cell.x, cell.z) for cell in land], dtype=np.float64)
        distances, _ = water_tree.query(land_points, k=1)
        water_distance = float(np.min(distances))
    else:
        water_distance = float("inf")

    if rules.allowed_biomes and any(cell.biome not in rules.allowed_biomes for cell in land):
        return None

    slope_score = 1.0 - min(1.0, max_step / max(1, rules.max_adjacent_height_delta + 1))
    flood_score = 1.0 - flood_ratio
    water_score = 0.5
    if rules.preferred_water_min is not None and rules.preferred_water_max is not None:
        if rules.preferred_water_min <= water_distance <= rules.preferred_water_max:
            water_score = 1.0
        elif water_distance < rules.preferred_water_min:
            water_score = max(0.0, water_distance / max(1.0, rules.preferred_water_min))
        elif isfinite(water_distance):
            water_score = max(0.0, 1.0 - (
                (water_distance - rules.preferred_water_max)
                / max(1.0, rules.preferred_water_max)
            ))
        else:
            water_score = 0.25

    score = (
        buildable_ratio * 40.0
        + slope_score * 25.0
        + flood_score * 25.0
        + water_score * 10.0
    )
    biome_counts: dict[str, int] = {}
    for cell in land:
        biome_counts[cell.biome] = biome_counts.get(cell.biome, 0) + 1
    return SiteCandidate(
        x=cx, z=cz, score=round(score, 4),
        buildable_ratio=buildable_ratio,
        flood_risk_ratio=flood_ratio,
        water_distance=water_distance,
        min_height=min_height,
        max_height=max_height,
        biome_counts=biome_counts,
    )


def rank_site_candidates(
    bounds: tuple[int, int, int, int],
    terrain: Mapping[tuple[int, int], TerrainCell],
    *,
    rules: SiteSelectionRules = SiteSelectionRules(),
    min_spacing: int = 64,
    limit: int = 10,
) -> list[SiteCandidate]:
    """Rank spaced candidates in bounds; max X/Z are exclusive."""
    _validate_rules(rules)
    if len(bounds) != 4:
        raise ValueError("bounds must be (min_x, min_z, max_x_exclusive, max_z_exclusive)")
    min_x, min_z, max_x, max_z = bounds
    if min_x >= max_x or min_z >= max_z:
        raise ValueError("bounds must have positive width and depth")
    if min_spacing < 0 or limit < 1:
        raise ValueError("min_spacing cannot be negative and limit must be positive")

    wet = [cell for cell in terrain.values() if cell.water or cell.river]
    water_tree = (
        cKDTree(np.asarray([(cell.x, cell.z) for cell in wet], dtype=np.float64))
        if wet else None
    )
    candidates: list[SiteCandidate] = []
    for x in range(min_x + rules.radius, max_x - rules.radius, rules.candidate_step):
        for z in range(min_z + rules.radius, max_z - rules.radius, rules.candidate_step):
            candidate = evaluate_site_candidate((x, z), terrain, rules, _water_tree=water_tree)
            if candidate is not None:
                candidates.append(candidate)

    candidates.sort(key=lambda item: (-item.score, item.x, item.z))
    selected: list[SiteCandidate] = []
    for candidate in candidates:
        if any(hypot(candidate.x - other.x, candidate.z - other.z) < min_spacing
               for other in selected):
            continue
        selected.append(candidate)
        if len(selected) >= limit:
            break
    return selected
