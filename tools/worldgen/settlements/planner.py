#!/usr/bin/env python3
"""Terrain-aware settlement planner using Core terrain cells and existing structure catalog.

Outputs deterministic coordinates and road paths only. It does not place blocks.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import re
from pathlib import Path
from typing import Mapping

from tools.worldgen.settlements.road_router import RoadRoute, RoadRules, find_road_route
from tools.worldgen.settlements.site_evaluator import (
    SiteRules, TerrainCell, assess_footprint,
)
from tools.worldgen.structures.plan_settlement import ARCHETYPES, FOOTPRINTS


_SAFE_SITE_ID = re.compile(r"[a-z0-9_]{3,80}")


def _require_site_id(site: Mapping) -> str:
    """Match the identifier contract enforced by the Paper runtime."""
    value = site.get("id")
    if not isinstance(value, str) or _SAFE_SITE_ID.fullmatch(value) is None:
        raise ValueError("site.id must contain 3–80 lowercase letters, digits or underscores")
    return value


def _require_allowed_biomes(site: Mapping) -> tuple[str, ...]:
    """Accept only an array of non-empty biome identifiers, never a string's characters."""
    value = site.get("allowed_biomes", ())
    if not isinstance(value, (list, tuple)) or any(
        not isinstance(biome, str) or not biome.strip() for biome in value
    ):
        raise ValueError("allowed_biomes must be an array of non-empty strings")
    return tuple(value)


def _require_int(value, label: str) -> int:
    """Require an actual JSON integer; never truncate floats or accept booleans."""
    if type(value) is not int:
        raise ValueError(f"{label} must be an integer")
    return value



def _footprint_cells(x: int, z: int, width: int, depth: int) -> set[tuple[int, int]]:
    x0 = x - (width - 1) // 2
    z0 = z - (depth - 1) // 2
    return {
        (px, pz)
        for px in range(x0, x0 + width)
        for pz in range(z0, z0 + depth)
    }


def _intersects(a: set[tuple[int, int]], b: set[tuple[int, int]], margin: int = 2) -> bool:
    if not a or not b:
        return False
    ax = [p[0] for p in a]; az = [p[1] for p in a]
    bx = [p[0] for p in b]; bz = [p[1] for p in b]
    return not (
        max(ax) + margin < min(bx) or max(bx) + margin < min(ax)
        or max(az) + margin < min(bz) or max(bz) + margin < min(az)
    )


def _plaza_goals(
    center: tuple[int, int],
    start: tuple[int, int],
    radius: int = 9,
    limit: int = 16,
) -> tuple[tuple[int, int], ...]:
    """Return deterministic access points around all plaza sides, nearest sides first."""
    if radius < 1 or limit < 1:
        raise ValueError("plaza radius and goal limit must be positive")
    cx, cz = center
    sides = [
        [(x, cz - radius) for x in range(cx - radius, cx + radius + 1)],
        [(x, cz + radius) for x in range(cx - radius, cx + radius + 1)],
        [(cx - radius, z) for z in range(cz - radius + 1, cz + radius)],
        [(cx + radius, z) for z in range(cz - radius + 1, cz + radius)],
    ]

    def distance(point: tuple[int, int]) -> int:
        return abs(point[0] - start[0]) + abs(point[1] - start[1])

    for side in sides:
        side.sort(key=lambda point: (distance(point), point))
    sides.sort(key=lambda side: (distance(side[0]), side[0]))

    result: list[tuple[int, int]] = []
    depth = 0
    while len(result) < limit and any(depth < len(side) for side in sides):
        for side in sides:
            if depth < len(side):
                result.append(side[depth])
                if len(result) >= limit:
                    break
        depth += 1
    return tuple(result)


def _plaza_goal(center: tuple[int, int], start: tuple[int, int], radius: int = 9):
    """Backward-compatible nearest plaza access point."""
    return _plaza_goals(center, start, radius=radius, limit=1)[0]


def _route_matches_contract(
    route: RoadRoute,
    start: tuple[int, int],
    goal: tuple[int, int],
    terrain: Mapping[tuple[int, int], TerrainCell],
    blocked_cells: set[tuple[int, int]],
    rules: RoadRules,
) -> bool:
    """Reject malformed router output before exporting it to the Paper runtime."""
    points = getattr(route, "points", None)
    if not isinstance(points, (tuple, list)) or len(points) < 2:
        return False

    normalized = []
    for point in points:
        if not isinstance(point, (tuple, list)) or len(point) != 2:
            return False
        x, z = point
        if type(x) is not int or type(z) is not int:
            return False
        cell = (x, z)
        if cell not in terrain or cell in blocked_cells:
            return False
        if normalized and abs(cell[0] - normalized[-1][0]) + abs(cell[1] - normalized[-1][1]) != 1:
            return False
        normalized.append(cell)

    if normalized[0] != start or normalized[-1] != goal:
        return False
    if len(normalized) != len(set(normalized)):
        return False

    wet_cells = set()
    water_run = 0
    previous_cell = None
    for cell in normalized:
        terrain_cell = terrain[cell]
        wet = terrain_cell.water or terrain_cell.river
        if wet:
            wet_cells.add(cell)
            water_run += 1
            if not rules.allow_bridges or water_run > rules.max_bridge_span:
                return False
        else:
            water_run = 0
            if not terrain_cell.buildable:
                return False
        if previous_cell is not None:
            previous_terrain = terrain[previous_cell]
            previous_wet = previous_terrain.water or previous_terrain.river
            if not wet and not previous_wet and abs(terrain_cell.height - previous_terrain.height) > rules.max_adjacent_height_delta:
                return False
        previous_cell = cell

    if terrain[normalized[0]].water or terrain[normalized[0]].river:
        return False
    if terrain[normalized[-1]].water or terrain[normalized[-1]].river:
        return False

    bridge_cells = getattr(route, "bridge_cells", ())
    if not isinstance(bridge_cells, (tuple, list)):
        return False
    normalized_bridges = []
    for point in bridge_cells:
        if not isinstance(point, (tuple, list)) or len(point) != 2:
            return False
        if type(point[0]) is not int or type(point[1]) is not int:
            return False
        cell = (point[0], point[1])
        if cell not in normalized:
            return False
        normalized_bridges.append(cell)
    if len(normalized_bridges) != len(set(normalized_bridges)):
        return False

    # Bridge markers must describe every wet route cell and no dry cell.
    # Otherwise a malformed router could hide a water crossing by omitting
    # bridge metadata, and the planner would export an unsupported land road.
    if set(normalized_bridges) != wet_cells:
        return False
    if not rules.allow_bridges and wet_cells:
        return False
    return True


def _route_to_public_square(
    start: tuple[int, int],
    center: tuple[int, int],
    terrain: Mapping[tuple[int, int], TerrainCell],
    *,
    blocked_cells: set[tuple[int, int]],
    rules: RoadRules,
    site_radius: int,
) -> tuple[RoadRoute | None, str | None]:
    """Try several plaza access points so one blocked edge does not reject a valid building."""
    route_found = False
    outside_radius = False
    cx, cz = center
    plaza_radius = 9
    for goal in _plaza_goals(center, start, radius=plaza_radius):
        # Roads must approach the public square from outside. Without this
        # reservation A* can cross the plaza interior and leave through a
        # different edge before reaching its selected perimeter goal.
        route_blocked = set(blocked_cells)
        route_blocked.update(
            (px, pz)
            for px in range(cx - plaza_radius, cx + plaza_radius + 1)
            for pz in range(cz - plaza_radius, cz + plaza_radius + 1)
            if (px, pz) != goal
        )
        route = find_road_route(
            start, goal, terrain, blocked_cells=route_blocked, rules=rules,
        )
        if route is None:
            continue
        route_found = True
        # The router is a separate component. Validate its complete result here:
        # endpoints, coordinate types, terrain coverage/buildability,
        # 4-neighbour continuity, grade, water-run length and exact bridge markers.
        if not _route_matches_contract(
            route, start, goal, terrain, route_blocked, rules,
        ):
            continue
        if any(math.hypot(px - center[0], pz - center[1]) > site_radius
               for px, pz in route.points):
            outside_radius = True
            continue
        return route, None

    if not route_found:
        return None, "road_route_unavailable"
    if outside_radius:
        return None, "road_route_outside_site_radius"
    return None, "road_route_unavailable"


def validate_site_bounds(site: Mapping, bounds: tuple[int, int, int, int]) -> None:
    """Reject windows that cannot cover the site, its roads, and water-search halo."""
    if not isinstance(site, Mapping):
        raise ValueError("settlement site must be an object")
    _require_site_id(site)
    _require_allowed_biomes(site)
    if not isinstance(bounds, (tuple, list)) or len(bounds) != 4:
        raise ValueError("bounds must be (min_x, min_z, max_x_exclusive, max_z_exclusive)")
    min_x, min_z, max_x, max_z = (
        _require_int(value, f"bounds[{index}]") for index, value in enumerate(bounds)
    )
    if min_x >= max_x or min_z >= max_z:
        raise ValueError("terrain bounds must have positive width and depth")

    kind = site.get("type")
    if not isinstance(kind, str) or kind not in ARCHETYPES:
        raise ValueError(f"unsupported settlement type: {kind}")

    center = site.get("center")
    if not isinstance(center, Mapping):
        raise ValueError("center must be an object with integer x and z")
    cx = _require_int(center.get("x"), "center.x")
    cz = _require_int(center.get("z"), "center.z")
    radius = _require_int(site.get("radius", 48), "radius")
    min_clearance = _require_int(site.get("min_water_clearance", 5), "min_water_clearance")
    max_water_distance = _require_int(site.get("max_water_distance", 0), "max_water_distance")
    max_mill_water_distance = _require_int(site.get("max_mill_water_distance", 24), "max_mill_water_distance")
    if radius < 1 or min_clearance < 0 or max_water_distance < 0 or max_mill_water_distance < 0:
        raise ValueError("site radius and water distances must be non-negative")
    halo = max(
        min_clearance,
        max_water_distance,
        max_mill_water_distance if "watermill_riverside_a" in ARCHETYPES[kind] else 0,
    )
    required = (cx - radius - halo, cz - radius - halo,
                cx + radius + halo + 1, cz + radius + halo + 1)
    if (min_x > required[0] or min_z > required[1]
            or max_x < required[2] or max_z < required[3]):
        raise ValueError(
            "terrain bounds do not cover the settlement radius and water-search halo; "
            f"required at least {required}"
        )


def plan_settlement(
    site: Mapping,
    terrain: Mapping[tuple[int, int], TerrainCell],
) -> dict:
    """Plan a settlement against the full supplied terrain window."""
    if not isinstance(site, Mapping):
        raise ValueError("settlement site must be an object")
    site_id = _require_site_id(site)
    allowed_biomes = _require_allowed_biomes(site)
    kind = site.get("type")
    if not isinstance(kind, str) or kind not in ARCHETYPES:
        raise ValueError(f"unsupported settlement type: {kind}")
    center = site.get("center")
    if not isinstance(center, Mapping):
        raise ValueError("center must be an object with integer x and z")
    cx = _require_int(center.get("x"), "center.x")
    cz = _require_int(center.get("z"), "center.z")
    seed = _require_int(site.get("seed", 0), "seed")
    radius = _require_int(site.get("radius", 48), "radius")
    requested = _require_int(site.get("building_count", len(ARCHETYPES[kind])), "building_count")
    road_max_height_delta = _require_int(site.get("road_max_height_delta", 1), "road_max_height_delta")
    min_water_clearance = _require_int(site.get("min_water_clearance", 5), "min_water_clearance")
    max_adjacent_height_delta = _require_int(site.get("max_adjacent_height_delta", 1), "max_adjacent_height_delta")
    max_mill_water_distance = _require_int(site.get("max_mill_water_distance", 24), "max_mill_water_distance")
    max_water_distance = (
        _require_int(site["max_water_distance"], "max_water_distance")
        if "max_water_distance" in site else None
    )
    if requested < 1 or requested > 40 or radius < 12:
        raise ValueError("building_count must be from 1 to 40 and radius must be at least 12")
    if min_water_clearance < 0 or max_adjacent_height_delta < 0 or max_mill_water_distance < 0:
        raise ValueError("water clearance and adjacent height delta must be non-negative")
    if max_water_distance is not None and max_water_distance < 0:
        raise ValueError("max_water_distance must be non-negative")
    if road_max_height_delta not in (0, 1):
        raise ValueError("road_max_height_delta must be 0 or 1 for the current Paper road runtime")

    rng = random.Random(seed)
    building_ids = list(ARCHETYPES[kind])
    rng.shuffle(building_ids)
    building_ids = (building_ids * math.ceil(requested / len(building_ids)))[:requested]

    candidates = []
    step = 4
    for x in range(cx - radius, cx + radius + 1, step):
        for z in range(cz - radius, cz + radius + 1, step):
            distance = math.hypot(x - cx, z - cz)
            if 14 <= distance <= radius:
                candidates.append((x, z))
    rng.shuffle(candidates)

    placed = []
    occupied: set[tuple[int, int]] = set()
    reserved_roads: set[tuple[int, int]] = set()
    rejected: list[dict] = []
    for index, building_id in enumerate(building_ids, 1):
        width, depth = FOOTPRINTS[building_id]
        chosen = None
        for x, z in candidates:
            cells = _footprint_cells(x, z, width, depth)
            if any(math.hypot(px - cx, pz - cz) > radius for px, pz in cells):
                if len(rejected) < 500:
                    rejected.append({"building_id": building_id, "x": x, "z": z,
                                     "reasons": ["footprint_outside_site_radius"]})
                continue
            if _intersects(cells, occupied, margin=3) or cells & reserved_roads:
                continue
            if any(abs(px - cx) <= 9 and abs(pz - cz) <= 9 for px, pz in cells):
                continue

            mill = building_id == "watermill_riverside_a"
            rules = SiteRules(
                # The current Paper runtime places a fixed-height schematic and
                # does not terraform. Every block under its foundation must share
                # one Y level; a mean-height compromise would float or bury it.
                max_height_delta=0,
                max_adjacent_height_delta=max_adjacent_height_delta,
                min_water_clearance=1 if mill else min_water_clearance,
                max_water_distance=max_mill_water_distance if mill else max_water_distance,
                allowed_biomes=allowed_biomes,
            )
            assessment = assess_footprint(x, z, width, depth, terrain, rules)
            if not assessment.accepted:
                if len(rejected) < 500:
                    rejected.append({"building_id": building_id, "x": x, "z": z,
                                     "reasons": list(assessment.reasons)})
                continue

            road_start = (x, z - (depth - 1) // 2 - 1)
            route, route_failure = _route_to_public_square(
                road_start, (cx, cz), terrain,
                blocked_cells=occupied | cells,
                rules=RoadRules(
                    max_adjacent_height_delta=road_max_height_delta,
                    # The current Paper runtime has no bridge supports or
                    # deck engineering. Reject water crossings instead of
                    # emitting a visually plausible but unsupported plank strip.
                    allow_bridges=False,
                ),
                site_radius=radius,
            )
            if route is None:
                if len(rejected) < 500:
                    rejected.append({"building_id": building_id, "x": x, "z": z,
                                     "reasons": [route_failure or "road_route_unavailable"]})
                continue
            chosen = {
                "id": f"{building_id}_{index:02d}",
                "building_id": building_id,
                "x": x, "z": z,
                "y": round(assessment.mean_height),
                "width": width, "length": depth,
                "rotation": 0,
                "biome_counts": dict(assessment.biome_counts),
                "terrain": {
                    "min_height": assessment.min_height,
                    "max_height": assessment.max_height,
                    "max_adjacent_height_delta": assessment.max_local_slope,
                    "water_distance": assessment.water_distance,
                },
                "road_connection": [list(p) for p in route.points],
                "road_elevations": [
                    [px, pz, terrain[(px, pz)].water_surface
                     if terrain[(px, pz)].water or terrain[(px, pz)].river
                     else terrain[(px, pz)].height]
                    for px, pz in route.points
                ],
                "bridge_cells": [list(p) for p in route.bridge_cells],
            }
            occupied.update(cells)
            reserved_roads.update(route.points)
            placed.append(chosen)
            break
        if chosen is None:
            rejected.append({"building_id": building_id, "reasons": ["no_valid_candidate"]})

    has_placements = bool(placed)

    return {
        "schema_version": 3,
        "generator": "tools/worldgen/settlements/planner.py",
        "site_id": site_id,
        "type": kind,
        "center": {"x": cx, "z": cz},
        "site_radius": radius,
        "public_square": {"x": cx, "z": cz, "clear_radius": 9},
        "placements": placed,
        "rejected_candidates": rejected,
        "roads": {
            "method": "terrain_aware_a_star_to_public_square",
            "connections": len(placed),
            "bridge_cells": sum(len(p["bridge_cells"]) for p in placed),
        },
        "qa": {
            "requested": requested,
            "placed": len(placed),
            "all_footprints_inside_terrain": has_placements and all(
                all(point in terrain for point in _footprint_cells(p["x"], p["z"], p["width"], p["length"]))
                for p in placed
            ),
            "all_footprints_inside_site_radius": has_placements and all(
                all(math.hypot(px - cx, pz - cz) <= radius
                    for px, pz in _footprint_cells(p["x"], p["z"], p["width"], p["length"]))
                for p in placed
            ),
            "all_placements_non_overlapping": has_placements and all(
                not _intersects(
                    _footprint_cells(a["x"], a["z"], a["width"], a["length"]),
                    _footprint_cells(b["x"], b["z"], b["width"], b["length"]), margin=2
                )
                for i, a in enumerate(placed) for b in placed[i + 1:]
            ),
            "roads_avoid_building_footprints": has_placements and all(
                not (
                    set(tuple(point) for point in building["road_connection"])
                    & _footprint_cells(other["x"], other["z"], other["width"], other["length"])
                )
                for building in placed for other in placed
            ),
            "all_roads_inside_site_radius": has_placements and all(
                math.hypot(point[0] - cx, point[1] - cz) <= radius
                for building in placed for point in building["road_connection"]
            ),
            "needs_world_runtime_validation": True,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="JSON containing site and terrain NPZ window")
    parser.add_argument("--layers", type=Path, required=True, help="canonical natural-layer NPZ")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--origin-x", type=int, default=0)
    parser.add_argument("--origin-z", type=int, default=0)
    parser.add_argument("--sea-level", type=int, default=63)
    args = parser.parse_args()

    from tools.worldgen.settlements.terrain_bundle_adapter import load_canonical_terrain_cells

    config = json.loads(args.input.read_text(encoding="utf-8"))
    site = config["site"]
    bounds = tuple(config["bounds"])
    validate_site_bounds(site, bounds)
    terrain = load_canonical_terrain_cells(
        args.layers, bounds=bounds, origin_x=args.origin_x,
        origin_z=args.origin_z, sea_level=args.sea_level,
    )
    result = plan_settlement(site, terrain)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Planned {result['qa']['placed']}/{result['qa']['requested']} buildings")


if __name__ == "__main__":
    main()
