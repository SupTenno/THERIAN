#!/usr/bin/env python3
"""Terrain-aware settlement planner using Core terrain cells and existing structure catalog.

Outputs deterministic coordinates and road paths only. It does not place blocks.
"""
from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path
from typing import Mapping

from tools.worldgen.settlements.road_router import RoadRoute, RoadRules, find_road_route
from tools.worldgen.coordinate_contract import load_bundle_coordinate_manifest
from tools.worldgen.settlements.site_evaluator import (
    SiteRules, TerrainCell, assess_footprint,
)
from tools.worldgen.structures.plan_settlement import ARCHETYPES, FOOTPRINTS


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
    for goal in _plaza_goals(center, start):
        route = find_road_route(
            start, goal, terrain, blocked_cells=blocked_cells, rules=rules,
        )
        if route is None:
            continue
        route_found = True
        if any(math.hypot(px - center[0], pz - center[1]) > site_radius
               for px, pz in route.points):
            outside_radius = True
            continue
        if set(route.points) & blocked_cells:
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
                allowed_biomes=tuple(site.get("allowed_biomes", ())),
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

    return {
        "schema_version": 2,
        "generator": "tools/worldgen/settlements/planner.py",
        "site_id": str(site["id"]),
        "type": kind,
        "center": {"x": cx, "z": cz},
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
            "all_footprints_inside_terrain": all(
                all(point in terrain for point in _footprint_cells(p["x"], p["z"], p["width"], p["length"]))
                for p in placed
            ),
            "all_footprints_inside_site_radius": all(
                all(math.hypot(px - cx, pz - cz) <= radius
                    for px, pz in _footprint_cells(p["x"], p["z"], p["width"], p["length"]))
                for p in placed
            ),
            "all_placements_non_overlapping": all(
                not _intersects(
                    _footprint_cells(a["x"], a["z"], a["width"], a["length"]),
                    _footprint_cells(b["x"], b["z"], b["width"], b["length"]), margin=2
                )
                for i, a in enumerate(placed) for b in placed[i + 1:]
            ),
            "roads_avoid_building_footprints": all(
                not (
                    set(tuple(point) for point in building["road_connection"])
                    & _footprint_cells(other["x"], other["z"], other["width"], other["length"])
                )
                for building in placed for other in placed
            ),
            "all_roads_inside_site_radius": all(
                math.hypot(point[0] - cx, point[1] - cz) <= radius
                for building in placed for point in building["road_connection"]
            ),
            "needs_world_runtime_validation": True,
        },
    }


def validate_coordinate_input(config: Mapping, contract: Mapping) -> None:
    """Require world-block site coordinates to match the exact bundle raster."""
    if not isinstance(config, Mapping):
        raise ValueError("settlement input must be an object")
    version = _require_int(config.get("coordinate_contract_version"), "coordinate_contract_version")
    if version != 1:
        raise ValueError("coordinate_contract_version must be 1")
    if config.get("coordinate_system") != "MINECRAFT_BLOCK_XZ":
        raise ValueError("settlement input coordinate_system must be MINECRAFT_BLOCK_XZ")

    bounds = config.get("bounds")
    if not isinstance(bounds, (tuple, list)) or len(bounds) != 4:
        raise ValueError("bounds must be [min_world_x, min_world_z, max_world_x_exclusive, max_world_z_exclusive]")
    min_x, min_z, max_x, max_z = (
        _require_int(value, f"bounds[{index}]") for index, value in enumerate(bounds)
    )
    origin_x = _require_int(contract.get("origin_x"), "bundle origin_x")
    origin_z = _require_int(contract.get("origin_z"), "bundle origin_z")
    width = _require_int(contract.get("width"), "bundle width")
    height = _require_int(contract.get("height"), "bundle height")
    raster_max_x = origin_x + width
    raster_max_z = origin_z + height
    if (min_x < origin_x or min_z < origin_z
            or max_x > raster_max_x or max_z > raster_max_z):
        raise ValueError(
            "site bounds are outside the terrain bundle world-coordinate raster; "
            f"bundle bounds are [{origin_x}, {origin_z}, {raster_max_x}, {raster_max_z}]"
        )

    site = config.get("site")
    if not isinstance(site, Mapping):
        raise ValueError("site must be an object")
    center = site.get("center")
    if not isinstance(center, Mapping):
        raise ValueError("site.center must be an object")
    center_x = _require_int(center.get("x"), "site.center.x")
    center_z = _require_int(center.get("z"), "site.center.z")
    if not (min_x <= center_x < max_x and min_z <= center_z < max_z):
        raise ValueError("site.center must be inside the declared world-coordinate bounds")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="JSON containing site and terrain NPZ window")
    parser.add_argument("--layers", type=Path, required=True, help="canonical natural-layer NPZ")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, required=True,
                        help="THERIAN1 bundle whose manifest controls origin and fingerprints")
    parser.add_argument("--sea-level", type=int, default=63)
    args = parser.parse_args()

    from tools.worldgen.settlements.terrain_bundle_adapter import load_canonical_terrain_cells

    config = json.loads(args.input.read_text(encoding="utf-8"))
    contract = load_bundle_coordinate_manifest(args.bundle, args.layers)
    validate_coordinate_input(config, contract)
    site = config["site"]
    bounds = tuple(config["bounds"])
    validate_site_bounds(site, bounds)
    terrain = load_canonical_terrain_cells(
        args.layers, bounds=bounds, origin_x=contract["origin_x"],
        origin_z=contract["origin_z"], sea_level=args.sea_level,
    )
    result = plan_settlement(site, terrain)
    result.update({
        "coordinate_contract_version": contract["coordinate_contract_version"],
        "coordinate_system": contract["coordinate_system"],
        "origin_status": contract["origin_status"],
        "terrain_origin": {"x": contract["origin_x"], "z": contract["origin_z"]},
        "terrain_resolution": {"width": contract["width"], "height": contract["height"]},
        "source_bundle_sha256": contract["source_bundle_sha256"],
    })
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Planned {result['qa']['placed']}/{result['qa']['requested']} buildings")


if __name__ == "__main__":
    main()
