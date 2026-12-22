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

from tools.worldgen.settlements.road_router import RoadRules, find_road_route
from tools.worldgen.settlements.site_evaluator import (
    FloodStatus, SiteRules, TerrainCell, assess_footprint,
)
from tools.worldgen.settlements.terrain_bundle_adapter import COORDINATE_CONTRACT_VERSION
from tools.worldgen.structures.plan_settlement import ARCHETYPES, FOOTPRINTS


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


def _plaza_goal(center: tuple[int, int], start: tuple[int, int], radius: int = 9):
    cx, cz = center
    candidates = []
    for x in range(cx - radius, cx + radius + 1):
        candidates.extend(((x, cz - radius), (x, cz + radius)))
    for z in range(cz - radius + 1, cz + radius):
        candidates.extend(((cx - radius, z), (cx + radius, z)))
    return min(candidates, key=lambda p: (abs(p[0] - start[0]) + abs(p[1] - start[1]), p))


def plan_settlement(
    site: Mapping,
    terrain: Mapping[tuple[int, int], TerrainCell],
    *,
    source_metadata: Mapping | None = None,
) -> dict:
    """Plan a settlement against the full supplied terrain window."""
    kind = site["type"]
    if source_metadata is not None:
        if source_metadata.get("coordinate_contract_version") != COORDINATE_CONTRACT_VERSION:
            raise ValueError("unsupported terrain coordinate contract version")
        if source_metadata.get("world_coordinate_system") != "MINECRAFT_BLOCK_XZ":
            raise ValueError("terrain source must declare MINECRAFT_BLOCK_XZ world coordinates")
        if source_metadata.get("raster_coordinate_system") != "LOCAL_XZ":
            raise ValueError("terrain source must declare LOCAL_XZ raster coordinates")
        if source_metadata.get("format") != "therian-natural-layers-npz":
            raise ValueError("unsupported settlement terrain source format")
        digest = source_metadata.get("sha256", "")
        if len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
            raise ValueError("terrain source must provide a lowercase SHA-256 fingerprint")
        resolution = source_metadata.get("resolution")
        if not isinstance(resolution, list) or len(resolution) != 2 or any(int(v) <= 0 for v in resolution):
            raise ValueError("terrain source must provide positive raster dimensions")
        if source_metadata.get("origin_status") not in ("local_generation_origin_only", "approved_world_origin"):
            raise ValueError("terrain source must declare its origin approval status")
        if "origin_x" not in source_metadata or "origin_z" not in source_metadata:
            raise ValueError("terrain source must provide both origin coordinates")
        requested_bounds = source_metadata.get("requested_world_bounds")
        if not isinstance(requested_bounds, list) or len(requested_bounds) != 4:
            raise ValueError("terrain source must provide requested world bounds")
    origin_x = int(source_metadata.get("origin_x", 0)) if source_metadata else 0
    origin_z = int(source_metadata.get("origin_z", 0)) if source_metadata else 0
    if kind not in ARCHETYPES:
        raise ValueError(f"unsupported settlement type: {kind}")
    cx, cz = int(site["center"]["x"]), int(site["center"]["z"])
    seed = int(site.get("seed", 0))
    radius = int(site.get("radius", 48))
    requested = int(site.get("building_count", len(ARCHETYPES[kind])))
    if source_metadata is not None:
        width, height = (int(value) for value in source_metadata["resolution"])
        if not (0 <= cx - origin_x < width and 0 <= cz - origin_z < height):
            raise ValueError("settlement center is outside the source terrain raster")
        min_x, min_z, max_x, max_z = (int(value) for value in requested_bounds)
        if min_x < origin_x or min_z < origin_z or max_x > origin_x + width or max_z > origin_z + height:
            raise ValueError("requested terrain window exceeds source raster dimensions")
        if not (min_x <= cx < max_x and min_z <= cz < max_z):
            raise ValueError("settlement center is outside the requested terrain window")
        if (cx, cz) not in terrain:
            raise ValueError("settlement center is missing from the loaded terrain window")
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
                max_height_delta=int(site.get("max_height_delta", 2)),
                max_adjacent_height_delta=int(site.get("max_adjacent_height_delta", 1)),
                min_water_clearance=1 if mill else int(site.get("min_water_clearance", 5)),
                max_water_distance=(
                    int(site.get("max_mill_water_distance", 24)) if mill
                    else (int(site["max_water_distance"]) if "max_water_distance" in site else None)
                ),
                allowed_biomes=tuple(site.get("allowed_biomes", ())),
                allow_flood_risk=bool(site.get("allow_flood_risk", False)),
                allow_unknown_flood_status=bool(site.get("allow_unknown_flood_status", False)),
            )
            assessment = assess_footprint(x, z, width, depth, terrain, rules)
            if not assessment.accepted:
                if len(rejected) < 500:
                    rejected.append({"building_id": building_id, "x": x, "z": z,
                                     "reasons": list(assessment.reasons)})
                continue

            road_start = (x, z - (depth - 1) // 2 - 1)
            road_goal = _plaza_goal((cx, cz), road_start)
            route = find_road_route(
                road_start, road_goal, terrain,
                blocked_cells=occupied | cells,
                rules=RoadRules(
                    max_adjacent_height_delta=int(site.get("road_max_height_delta", 2)),
                    allow_bridges=bool(site.get("allow_bridges", True)),
                    max_bridge_span=int(site.get("max_bridge_span", 5)),
                ),
            )
            if route is None:
                if len(rejected) < 500:
                    rejected.append({"building_id": building_id, "x": x, "z": z,
                                     "reasons": ["road_route_unavailable"]})
                continue
            if set(route.points) & (occupied | cells):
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
                    "flood_status": assessment.flood_status.value,
                },
                "road_connection": [list(p) for p in route.points],
                "bridge_cells": [list(p) for p in route.bridge_cells],
            }
            occupied.update(cells)
            reserved_roads.update(route.points)
            placed.append(chosen)
            break
        if chosen is None:
            rejected.append({"building_id": building_id, "reasons": ["no_valid_candidate"]})

    # The planner evaluates Minecraft block coordinates internally, but the
    # interchange plan uses raster-local coordinates and preserves world values.
    local_placements = []
    for placement in placed:
        item = dict(placement)
        item["world_x"], item["world_z"] = placement["x"], placement["z"]
        item["x"], item["z"] = placement["x"] - origin_x, placement["z"] - origin_z
        item["road_connection_world"] = [list(point) for point in placement["road_connection"]]
        item["road_connection"] = [[x - origin_x, z - origin_z]
                                   for x, z in placement["road_connection"]]
        item["bridge_cells_world"] = [list(point) for point in placement["bridge_cells"]]
        item["bridge_cells"] = [[x - origin_x, z - origin_z]
                                for x, z in placement["bridge_cells"]]
        local_placements.append(item)

    local_rejections = []
    for rejection in rejected:
        item = dict(rejection)
        if "x" in item and "z" in item:
            item["world_x"], item["world_z"] = item["x"], item["z"]
            item["x"], item["z"] = item["x"] - origin_x, item["z"] - origin_z
        local_rejections.append(item)

    return {
        "schema_version": 3,
        "plan_status": "candidate_only",
        "coordinate_contract_version": COORDINATE_CONTRACT_VERSION,
        "coordinate_system": "LOCAL_XZ",
        "source_terrain": dict(source_metadata) if source_metadata is not None else None,
        "target_world_key": site.get("target_world_key"),
        "generator": "tools/worldgen/settlements/planner.py",
        "site_id": str(site["id"]),
        "type": kind,
        "center": {"x": cx - origin_x, "z": cz - origin_z},
        "center_world": {"x": cx, "z": cz},
        "public_square": {"x": cx - origin_x, "z": cz - origin_z, "clear_radius": 9},
        "public_square_world": {"x": cx, "z": cz, "clear_radius": 9},
        "placements": local_placements,
        "rejected_candidates": local_rejections,
        "roads": {
            "method": "terrain_aware_a_star_to_public_square",
            "connections": len(placed),
            "bridge_cells": sum(len(p["bridge_cells"]) for p in placed),
        },
        "flood_risk_assessment": {
            "status": (
                FloodStatus.AT_RISK.value if any(c.flood_status is FloodStatus.AT_RISK for c in terrain.values())
                else FloodStatus.UNKNOWN.value if any(c.flood_status is FloodStatus.UNKNOWN for c in terrain.values())
                else FloodStatus.SCREENED.value
            ),
            "unknown_cells": sum(c.flood_status is FloodStatus.UNKNOWN for c in terrain.values()),
            "at_risk_cells": sum(c.flood_status is FloodStatus.AT_RISK for c in terrain.values()),
            "screened_cells": sum(c.flood_status is FloodStatus.SCREENED for c in terrain.values()),
            "unknown_policy_allows_placement": bool(site.get("allow_unknown_flood_status", False)),
            "risk_policy_allows_placement": bool(site.get("allow_flood_risk", False)),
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
            "all_placements_flood_screened": bool(placed) and all(
                p["terrain"]["flood_status"] == FloodStatus.SCREENED.value for p in placed
            ),
            "requires_flood_review": any(
                c.flood_status in (FloodStatus.UNKNOWN, FloodStatus.AT_RISK)
                for c in terrain.values()
            ),
            "source_fingerprint_present": source_metadata is not None,
            "target_world_key_present": bool(site.get("target_world_key")),
            "runtime_placement_enabled": False,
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

    from tools.worldgen.settlements.terrain_bundle_adapter import (
        describe_terrain_source, load_canonical_terrain_cells,
    )

    config = json.loads(args.input.read_text(encoding="utf-8"))
    if config.get("coordinate_contract_version") != COORDINATE_CONTRACT_VERSION:
        raise ValueError("input must declare coordinate_contract_version=1")
    if config.get("coordinate_system") != "MINECRAFT_BLOCK_XZ":
        raise ValueError("input coordinate_system must be MINECRAFT_BLOCK_XZ")
    site = config["site"]
    bounds = tuple(config["bounds"])
    source_metadata = describe_terrain_source(
        args.layers, bounds=bounds, origin_x=args.origin_x, origin_z=args.origin_z,
    )
    terrain = load_canonical_terrain_cells(
        args.layers, bounds=bounds, origin_x=args.origin_x,
        origin_z=args.origin_z, sea_level=args.sea_level,
    )
    verified_source = describe_terrain_source(
        args.layers, bounds=bounds, origin_x=args.origin_x, origin_z=args.origin_z,
    )
    if verified_source["sha256"] != source_metadata["sha256"]:
        raise RuntimeError("natural-layer NPZ changed while settlement terrain was being loaded")
    result = plan_settlement(site, terrain, source_metadata=source_metadata)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Planned {result['qa']['placed']}/{result['qa']['requested']} buildings")


if __name__ == "__main__":
    main()
