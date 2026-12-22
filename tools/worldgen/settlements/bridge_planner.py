#!/usr/bin/env python3
"""Derive buildable road elevations and conservative bridge deck markers.

This is a planning layer only. It does not place road or bridge blocks.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from .road_router import RoadRoute
from .site_evaluator import TerrainCell


@dataclass(frozen=True)
class BridgeRules:
    water_clearance: int = 2
    max_bank_height_difference: int = 1
    max_deck_raise_above_bank: int = 1
    support_spacing: int = 3


@dataclass(frozen=True)
class RoadSurfacePoint:
    x: int
    z: int
    y: int
    kind: str


@dataclass(frozen=True)
class BridgeSegment:
    start: tuple[int, int]
    end: tuple[int, int]
    deck_y: int
    support_points: tuple[tuple[int, int, int], ...]


@dataclass(frozen=True)
class RoadProfile:
    points: tuple[RoadSurfacePoint, ...]
    bridges: tuple[BridgeSegment, ...]


def build_road_profile(
    route: RoadRoute,
    terrain: Mapping[tuple[int, int], TerrainCell],
    rules: BridgeRules = BridgeRules(),
) -> RoadProfile | None:
    """Return a road elevation profile or None when a crossing is not buildable."""
    if (rules.water_clearance < 1 or rules.max_bank_height_difference < 0
            or rules.max_deck_raise_above_bank < 0 or rules.support_spacing < 1):
        raise ValueError("bridge rules contain invalid negative/zero limits")
    if len(route.points) < 2:
        return None
    if any(point not in terrain for point in route.points):
        return None

    points: list[RoadSurfacePoint | None] = [None] * len(route.points)
    bridges: list[BridgeSegment] = []
    index = 0
    while index < len(route.points):
        point = route.points[index]
        cell = terrain[point]
        wet = cell.water or cell.river
        if not wet:
            if not cell.buildable:
                return None
            points[index] = RoadSurfacePoint(point[0], point[1], cell.height + 1, "road")
            index += 1
            continue

        start_index = index
        while index < len(route.points):
            current = terrain[route.points[index]]
            if not (current.water or current.river):
                break
            index += 1
        end_index = index - 1
        if start_index == 0 or index >= len(route.points):
            return None

        bank_before = terrain[route.points[start_index - 1]]
        bank_after = terrain[route.points[index]]
        if not bank_before.buildable or not bank_after.buildable:
            return None
        bank_before_y = bank_before.height + 1
        bank_after_y = bank_after.height + 1
        if abs(bank_before_y - bank_after_y) > rules.max_bank_height_difference:
            return None

        water_cells = [terrain[route.points[pos]] for pos in range(start_index, end_index + 1)]
        if any(cell.water_surface_height is None for cell in water_cells):
            return None
        required_deck_y = max(
            int(cell.water_surface_height) + rules.water_clearance
            for cell in water_cells
        )
        deck_y = max(required_deck_y, bank_before_y, bank_after_y)
        if (deck_y - bank_before_y > rules.max_deck_raise_above_bank
                or deck_y - bank_after_y > rules.max_deck_raise_above_bank):
            return None

        for pos in range(start_index, end_index + 1):
            x, z = route.points[pos]
            points[pos] = RoadSurfacePoint(x, z, deck_y, "bridge_deck")

        support_points = []
        for pos in range(start_index, end_index + 1):
            if (pos - start_index) % rules.support_spacing == 0 or pos == end_index:
                x, z = route.points[pos]
                bed_y = terrain[(x, z)].height
                support_points.append((x, z, bed_y + 1))
        bridges.append(BridgeSegment(
            start=route.points[start_index - 1],
            end=route.points[index],
            deck_y=deck_y,
            support_points=tuple(support_points),
        ))

    if any(point is None for point in points):
        return None
    return RoadProfile(tuple(point for point in points if point is not None), tuple(bridges))
