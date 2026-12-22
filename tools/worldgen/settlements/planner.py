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

from tools.worldgen.settlements.bridge_planner import RoadProfile, build_road_profile
from tools.worldgen.settlements.road_router import RoadRoute, RoadRules, find_road_route
from tools.worldgen.settlements.site_evaluator import (
    SiteRules, TerrainCell, assess_footprint,
)
from tools.worldgen.structures.plan_settlement import ARCHETYPES, FOOTPRINTS
from tools.worldgen.settlements.site_selector import SiteSelectionRules, rank_site_candidates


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
) -> tuple[RoadRoute | None, RoadProfile | None, str | None]:
    """Try several plaza entrances so one blocked edge does not reject a valid building."""
    route_found = False
    profile_missing = False
    outside_radius = False
    cx, cz = center
    plaza_radius = 9
    for goal in _plaza_goals(center, start, radius=plaza_radius):
        # Keep the plaza interior and every unselected perimeter cell reserved.
        # A road may enter only at the goal currently being attempted.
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
        # Treat the router as a boundary: every segment must be one cardinal
        # step, and the returned path must connect the requested endpoints.
        if (
            len(route.points) < 2
            or route.points[0] != start
            or route.points[-1] != goal
            or any(
                abs(first[0] - second[0]) + abs(first[1] - second[1]) != 1
                for first, second in zip(route.points, route.points[1:])
            )
        ):
            continue
        if any(math.hypot(px - center[0], pz - center[1]) > site_radius for px, pz in route.points):
            outside_radius = True
            continue
        # Do not trust a future router to honour blocked_cells.
        if set(route.points) & route_blocked:
            continue
        profile = build_road_profile(route, terrain)
        if profile is None:
            profile_missing = True
            continue
        return route, profile, None

    if not route_found:
        return None, None, "road_route_unavailable"
    if profile_missing:
        return None, None, "road_or_bridge_profile_unavailable"
    if outside_radius:
        return None, None, "road_route_outside_site_radius"
    return None, None, "road_route_unavailable"


def validate_site_bounds(site: Mapping, bounds: tuple[int, int, int, int]) -> None:
    """Reject windows that cannot cover the site, its roads, and water-search halo."""
    if len(bounds) != 4:
        raise ValueError("bounds must be (min_x, min_z, max_x_exclusive, max_z_exclusive)")
    min_x, min_z, max_x, max_z = (int(value) for value in bounds)
    if min_x >= max_x or min_z >= max_z:
        raise ValueError("terrain bounds must have positive width and depth")

    kind = site.get("type")
    if kind not in ARCHETYPES:
        raise ValueError(f"unsupported settlement type: {kind}")

    cx, cz = int(site["center"]["x"]), int(site["center"]["z"])
    radius = int(site.get("radius", 48))
    min_clearance = int(site.get("min_water_clearance", 5))
    max_water_distance = int(site.get("max_water_distance", 0))
    max_mill_water_distance = int(site.get("max_mill_water_distance", 24))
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



def select_site_center(site, bounds, terrain, *, selection_radius=24, candidate_step=8, min_spacing=64):
    """Select a deterministic site center without clipping the planner's full radius/halo."""
    if len(bounds) != 4:
        raise ValueError("bounds must be (min_x, min_z, max_x_exclusive, max_z_exclusive)")
    min_x, min_z, max_x, max_z = (int(v) for v in bounds)
    kind = site.get("type")
    if kind not in ARCHETYPES:
        raise ValueError(f"unsupported settlement type: {kind}")
    radius = int(site.get("radius", 48))
    min_clearance = int(site.get("min_water_clearance", 5))
    max_water_distance = int(site.get("max_water_distance", 0))
    max_mill_water_distance = int(site.get("max_mill_water_distance", 24))
    halo = max(min_clearance, max_water_distance,
               max_mill_water_distance if "watermill_riverside_a" in ARCHETYPES[kind] else 0)
    margin = radius + halo
    candidate_bounds = (min_x + margin, min_z + margin, max_x - margin, max_z - margin)
    if candidate_bounds[0] >= candidate_bounds[2] or candidate_bounds[1] >= candidate_bounds[3]:
        raise ValueError("no suitable automatic settlement center found inside the supplied terrain bounds")
    rules = SiteSelectionRules(
        radius=selection_radius, candidate_step=candidate_step,
        min_buildable_ratio=float(site.get("selection_min_buildable_ratio", 0.72)),
        max_height_delta=int(site.get("selection_max_height_delta", 5)),
        max_adjacent_height_delta=int(site.get("selection_max_adjacent_height_delta", 2)),
        max_flood_risk_ratio=float(site.get("selection_max_flood_risk_ratio", 0.10)),
        preferred_water_min=site.get("selection_preferred_water_min", 8.0),
        preferred_water_max=site.get("selection_preferred_water_max", 48.0),
        allowed_biomes=tuple(site.get("selection_allowed_biomes", ())),
    )
    ranked = rank_site_candidates(candidate_bounds, terrain, rules=rules,
                                  min_spacing=min_spacing, limit=1)
    if not ranked:
        raise ValueError("no suitable automatic settlement center found inside the supplied terrain bounds")
    item = ranked[0]
    return {
        "x": item.x, "z": item.z, "score": item.score,
        "buildable_ratio": round(item.buildable_ratio, 4),
        "flood_risk_ratio": round(item.flood_risk_ratio, 4),
        "water_distance": item.water_distance if math.isfinite(item.water_distance) else None,
        "min_height": item.min_height, "max_height": item.max_height,
        "biome_counts": dict(item.biome_counts), "selection_radius": selection_radius,
        "candidate_step": candidate_step, "required_site_radius": radius,
        "required_water_halo": halo,
    }


def plan_settlement(
    site: Mapping,
    terrain: Mapping[tuple[int, int], TerrainCell],
) -> dict:
    """Plan a settlement against the full supplied terrain window."""
    kind = site["type"]
    if kind not in ARCHETYPES:
        raise ValueError(f"unsupported settlement type: {kind}")
    cx, cz = int(site["center"]["x"]), int(site["center"]["z"])
    seed = int(site.get("seed", 0))
    radius = int(site.get("radius", 48))
    requested = int(site.get("building_count", len(ARCHETYPES[kind])))
    if requested < 1 or radius < 12:
        raise ValueError("building_count must be positive and radius must be at least 12")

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
                # The current Paper placement runtime only accepts flat footprints.
                # Keep site selection tolerant, but never emit a plan that runtime preflight rejects.
                max_height_delta=0,
                max_adjacent_height_delta=int(site.get("max_adjacent_height_delta", 1)),
                min_water_clearance=1 if mill else int(site.get("min_water_clearance", 5)),
                max_water_distance=(
                    int(site.get("max_mill_water_distance", 24)) if mill
                    else (int(site["max_water_distance"]) if "max_water_distance" in site else None)
                ),
                allowed_biomes=tuple(site.get("allowed_biomes", ())),
            )
            assessment = assess_footprint(x, z, width, depth, terrain, rules)
            if not assessment.accepted:
                if len(rejected) < 500:
                    rejected.append({"building_id": building_id, "x": x, "z": z,
                                     "reasons": list(assessment.reasons)})
                continue

            road_start = (x, z - (depth - 1) // 2 - 1)
            route, road_profile, route_failure = _route_to_public_square(
                road_start, (cx, cz), terrain,
                blocked_cells=occupied | cells,
                rules=RoadRules(
                    max_adjacent_height_delta=int(site.get("road_max_height_delta", 2)),
                    allow_bridges=bool(site.get("allow_bridges", True)),
                    max_bridge_span=int(site.get("max_bridge_span", 5)),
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
                "road_profile": [
                    {"x": point.x, "z": point.z, "y": point.y, "kind": point.kind}
                    for point in road_profile.points
                ],
                "bridge_segments": [
                    {
                        "start": list(bridge.start),
                        "end": list(bridge.end),
                        "deck_y": bridge.deck_y,
                        "support_points": [list(point) for point in bridge.support_points],
                    }
                    for bridge in road_profile.bridges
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
        "schema_version": 1,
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="JSON containing site and terrain NPZ window")
    parser.add_argument("--layers", type=Path, required=True, help="canonical natural-layer NPZ")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--origin-x", type=int, default=0)
    parser.add_argument("--origin-z", type=int, default=0)
    parser.add_argument("--sea-level", type=int, default=63)
    parser.add_argument("--auto-center", action="store_true", help="choose a suitable center from canonical terrain")
    parser.add_argument("--selection-radius", type=int, default=24)
    parser.add_argument("--candidate-step", type=int, default=8)
    parser.add_argument("--min-center-spacing", type=int, default=64)
    args = parser.parse_args()

    from tools.worldgen.settlements.terrain_bundle_adapter import load_canonical_terrain_cells

    config = json.loads(args.input.read_text(encoding="utf-8"))
    site = config["site"]
    bounds = tuple(config["bounds"])
    if not args.auto_center:
        validate_site_bounds(site, bounds)
    terrain = load_canonical_terrain_cells(
        args.layers, bounds=bounds, origin_x=args.origin_x,
        origin_z=args.origin_z, sea_level=args.sea_level,
    )
    selection = None
    if args.auto_center:
        selection = select_site_center(site, bounds, terrain,
            selection_radius=args.selection_radius, candidate_step=args.candidate_step,
            min_spacing=args.min_center_spacing)
        site = dict(site)
        site["center"] = {"x": selection["x"], "z": selection["z"]}
        validate_site_bounds(site, bounds)
    result = plan_settlement(site, terrain)
    if selection is not None:
        result["site_selection"] = selection
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Planned {result['qa']['placed']}/{result['qa']['requested']} buildings")


if __name__ == "__main__":
    main()
