#!/usr/bin/env python3
"""Terrain-aware settlement road routing over in-memory World Generation Core cells.

No terrain serialization, coordinate transform, or Minecraft API is defined here.
The caller supplies the authoritative terrain window and absolute X/Z coordinates.
"""
from __future__ import annotations

from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import count
from math import inf, isfinite
from typing import Mapping

from .site_evaluator import TerrainCell


@dataclass(frozen=True)
class RoadRules:
    max_adjacent_height_delta: int = 2
    allow_bridges: bool = True
    max_bridge_span: int = 5
    slope_cost_per_block: float = 2.0
    water_cell_cost: float = 4.0


@dataclass(frozen=True)
class RoadRoute:
    points: tuple[tuple[int, int], ...]
    bridge_cells: tuple[tuple[int, int], ...]
    total_cost: float


def find_road_route(
    start: tuple[int, int],
    goal: tuple[int, int],
    terrain: Mapping[tuple[int, int], TerrainCell],
    *,
    blocked_cells: set[tuple[int, int]] | None = None,
    rules: RoadRules = RoadRules(),
) -> RoadRoute | None:
    """Find a deterministic 4-neighbour route; unknown terrain is impassable.

    A bridge is represented as a run of water/river cells. The planner only
    marks bridge cells; it does not create a schematic or mutate the world.
    """
    if rules.max_adjacent_height_delta < 0 or rules.max_bridge_span < 0:
        raise ValueError("road limits cannot be negative")
    if (not isfinite(rules.slope_cost_per_block) or not isfinite(rules.water_cell_cost)
            or rules.slope_cost_per_block < 0 or rules.water_cell_cost < 0):
        raise ValueError("road costs must be finite and non-negative")
    if start not in terrain or goal not in terrain:
        return None
    blocked = blocked_cells or set()
    if start in blocked or goal in blocked:
        return None
    for endpoint in (start, goal):
        cell = terrain[endpoint]
        if not cell.buildable or cell.water or cell.river:
            return None

    serial = count()
    start_state = (start[0], start[1], 0)
    frontier: list[tuple[float, int, tuple[int, int, int]]] = []
    heappush(frontier, (0.0, next(serial), start_state))
    costs = {start_state: 0.0}
    previous: dict[tuple[int, int, int], tuple[int, int, int] | None] = {start_state: None}
    final_state = None
    directions = ((0, -1), (-1, 0), (1, 0), (0, 1))

    while frontier:
        _, _, state = heappop(frontier)
        x, z, water_run = state
        current_cost = costs[state]
        if (x, z) == goal:
            final_state = state
            break
        current = terrain[(x, z)]
        current_wet = current.water or current.river
        for dx, dz in directions:
            nxt = (x + dx, z + dz)
            if nxt not in terrain or nxt in blocked:
                continue
            cell = terrain[nxt]
            wet = cell.water or cell.river
            height_delta = abs(cell.height - current.height)
            # Core stores river/lake bed elevation for wet cells. A bank-to-bed
            # difference is not a road grade; bridge deck design is separate.
            if not wet and not current_wet and height_delta > rules.max_adjacent_height_delta:
                continue
            if not wet and not cell.buildable:
                continue
            next_water_run = water_run + 1 if wet else 0
            if wet and (not rules.allow_bridges or next_water_run > rules.max_bridge_span):
                continue
            step_cost = 1.0
            if not wet and not current_wet:
                step_cost += height_delta * rules.slope_cost_per_block
            if wet:
                step_cost += rules.water_cell_cost
            next_state = (nxt[0], nxt[1], next_water_run)
            new_cost = current_cost + step_cost
            if new_cost >= costs.get(next_state, inf):
                continue
            costs[next_state] = new_cost
            previous[next_state] = state
            heuristic = abs(goal[0] - nxt[0]) + abs(goal[1] - nxt[1])
            heappush(frontier, (new_cost + heuristic, next(serial), next_state))

    if final_state is None:
        return None
    states = []
    state = final_state
    while state is not None:
        states.append(state)
        state = previous[state]
    states.reverse()
    points = tuple((x, z) for x, z, _ in states)
    bridges = tuple(
        point for point in points
        if terrain[point].water or terrain[point].river
    )
    return RoadRoute(points, bridges, costs[final_state])
