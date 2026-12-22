#!/usr/bin/env python3
"""Validate a THERIAN settlement plan against schema v3 and coordinate contract v1."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Mapping

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
PLAN_SCHEMA_VERSION = 3
COORDINATE_CONTRACT_VERSION = 1


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_coordinate_pair(
    errors: list[str],
    item: Mapping,
    local_key: str,
    world_key: str,
    origin_x: int,
    origin_z: int,
    label: str,
) -> None:
    local = item.get(local_key)
    world = item.get(world_key)
    if not (isinstance(local, list) and len(local) == 2
            and all(_is_int(value) for value in local)):
        errors.append(f"{label}: {local_key} must be an integer [x, z] pair")
        return
    if not (isinstance(world, list) and len(world) == 2
            and all(_is_int(value) for value in world)):
        errors.append(f"{label}: {world_key} must be an integer [x, z] pair")
        return
    if world != [local[0] + origin_x, local[1] + origin_z]:
        errors.append(f"{label}: {world_key} does not match local coordinates plus origin")


def validate_plan(
    plan: Mapping,
    *,
    expected_source_sha256: str | None = None,
    expected_target_world_key: str | None = None,
) -> list[str]:
    errors: list[str] = []
    if not isinstance(plan, Mapping):
        return ["settlement plan root must be an object"]
    if plan.get("schema_version") != PLAN_SCHEMA_VERSION:
        errors.append(f"schema_version must be {PLAN_SCHEMA_VERSION}")
    if plan.get("plan_status") != "candidate_only":
        errors.append("plan_status must remain candidate_only until runtime acceptance")
    if plan.get("coordinate_contract_version") != COORDINATE_CONTRACT_VERSION:
        errors.append(f"coordinate_contract_version must be {COORDINATE_CONTRACT_VERSION}")
    if plan.get("coordinate_system") != "LOCAL_XZ":
        errors.append("coordinate_system must be LOCAL_XZ")

    source = plan.get("source_terrain")
    if not isinstance(source, Mapping):
        errors.append("source_terrain metadata is required")
        return errors
    if source.get("format") != "therian-natural-layers-npz":
        errors.append("source_terrain format is unsupported")
    digest = source.get("sha256")
    if not isinstance(digest, str) or not SHA256_RE.fullmatch(digest):
        errors.append("source_terrain sha256 must be 64 lowercase hexadecimal characters")
    elif expected_source_sha256 is not None and digest != expected_source_sha256:
        errors.append("source_terrain sha256 does not match the expected source file")
    if source.get("coordinate_contract_version") != COORDINATE_CONTRACT_VERSION:
        errors.append("source_terrain coordinate contract version mismatch")
    if source.get("raster_coordinate_system") != "LOCAL_XZ":
        errors.append("source_terrain raster coordinate system must be LOCAL_XZ")
    if source.get("world_coordinate_system") != "MINECRAFT_BLOCK_XZ":
        errors.append("source_terrain world coordinate system must be MINECRAFT_BLOCK_XZ")
    if source.get("origin_status") not in ("local_generation_origin_only", "approved_world_origin"):
        errors.append("source_terrain origin_status is missing or invalid")

    origin_x, origin_z = source.get("origin_x"), source.get("origin_z")
    if not (_is_int(origin_x) and _is_int(origin_z)):
        errors.append("source_terrain origin_x and origin_z must be integers")
        return errors
    resolution = source.get("resolution")
    if not (isinstance(resolution, list) and len(resolution) == 2
            and all(_is_int(value) and value > 0 for value in resolution)):
        errors.append("source_terrain resolution must contain positive width and height")
        return errors
    width, height = resolution
    bounds = source.get("requested_world_bounds")
    if not (isinstance(bounds, list) and len(bounds) == 4
            and all(_is_int(value) for value in bounds)):
        errors.append("source_terrain requested_world_bounds must contain four integers")
        return errors
    min_x, min_z, max_x, max_z = bounds
    if not (origin_x <= min_x < max_x <= origin_x + width
            and origin_z <= min_z < max_z <= origin_z + height):
        errors.append("source_terrain requested bounds exceed raster dimensions")

    center = plan.get("center")
    center_world = plan.get("center_world")
    if not (isinstance(center, Mapping) and _is_int(center.get("x")) and _is_int(center.get("z"))):
        errors.append("center must contain integer LOCAL_XZ coordinates")
    elif not (isinstance(center_world, Mapping)
              and _is_int(center_world.get("x")) and _is_int(center_world.get("z"))):
        errors.append("center_world must contain integer MINECRAFT_BLOCK_XZ coordinates")
    else:
        local_x, local_z = center["x"], center["z"]
        world_x, world_z = center_world["x"], center_world["z"]
        if [world_x, world_z] != [local_x + origin_x, local_z + origin_z]:
            errors.append("center_world does not match center plus source origin")
        if not (0 <= local_x < width and 0 <= local_z < height):
            errors.append("settlement center is outside source raster")
        if not (min_x <= world_x < max_x and min_z <= world_z < max_z):
            errors.append("settlement center is outside requested source window")

    public_square = plan.get("public_square")
    public_square_world = plan.get("public_square_world")
    if not (isinstance(public_square, Mapping)
            and _is_int(public_square.get("x")) and _is_int(public_square.get("z"))):
        errors.append("public_square must contain integer LOCAL_XZ coordinates")
    elif not (isinstance(public_square_world, Mapping)
              and _is_int(public_square_world.get("x")) and _is_int(public_square_world.get("z"))):
        errors.append("public_square_world must contain integer MINECRAFT_BLOCK_XZ coordinates")
    elif [public_square_world["x"], public_square_world["z"]] != [
        public_square["x"] + origin_x, public_square["z"] + origin_z
    ]:
        errors.append("public_square_world does not match public_square plus source origin")

    target_key = plan.get("target_world_key")
    if target_key is not None and (not isinstance(target_key, str) or not target_key.strip()):
        errors.append("target_world_key must be null or a non-empty string")
    if expected_target_world_key is not None and target_key != expected_target_world_key:
        errors.append("target_world_key does not match the expected target")

    placements = plan.get("placements")
    if not isinstance(placements, list):
        errors.append("placements must be an array")
        placements = []
    seen_ids: set[str] = set()
    for index, placement in enumerate(placements):
        label = f"placements[{index}]"
        if not isinstance(placement, Mapping):
            errors.append(f"{label} must be an object")
            continue
        placement_id = placement.get("id")
        if not isinstance(placement_id, str) or not placement_id:
            errors.append(f"{label} id must be a non-empty string")
        elif placement_id in seen_ids:
            errors.append(f"duplicate placement id: {placement_id}")
        else:
            seen_ids.add(placement_id)
        x, z = placement.get("x"), placement.get("z")
        world_x, world_z = placement.get("world_x"), placement.get("world_z")
        if not all(_is_int(value) for value in (x, z, world_x, world_z)):
            errors.append(f"{label} coordinates must be integers")
        else:
            if not (0 <= x < width and 0 <= z < height):
                errors.append(f"{label} is outside source raster")
            if [world_x, world_z] != [x + origin_x, z + origin_z]:
                errors.append(f"{label} world coordinates do not match local coordinates plus origin")
        if not all(_is_int(placement.get(key)) and placement[key] > 0
                   for key in ("width", "length")):
            errors.append(f"{label} width and length must be positive integers")
        terrain = placement.get("terrain")
        if not isinstance(terrain, Mapping) or terrain.get("flood_status") not in (
            "unknown", "screened", "at_risk"
        ):
            errors.append(f"{label} must declare a valid flood_status")
        for local_key, world_key in (
            ("road_connection", "road_connection_world"),
            ("bridge_cells", "bridge_cells_world"),
        ):
            local_points, world_points = placement.get(local_key), placement.get(world_key)
            if not isinstance(local_points, list) or not isinstance(world_points, list):
                errors.append(f"{label} {local_key}/{world_key} must be arrays")
                continue
            if len(local_points) != len(world_points):
                errors.append(f"{label} {local_key}/{world_key} lengths differ")
                continue
            for point_index, (local_point, world_point) in enumerate(zip(local_points, world_points)):
                _validate_coordinate_pair(
                    errors,
                    {local_key: local_point, world_key: world_point},
                    local_key, world_key, origin_x, origin_z,
                    f"{label} route[{point_index}]",
                )

    rejected = plan.get("rejected_candidates")
    if not isinstance(rejected, list):
        errors.append("rejected_candidates must be an array")
    else:
        for index, item in enumerate(rejected):
            if not isinstance(item, Mapping) or "world_x" not in item:
                continue
            x, z = item.get("x"), item.get("z")
            if not (_is_int(x) and _is_int(z)
                    and item.get("world_x") == x + origin_x
                    and item.get("world_z") == z + origin_z):
                errors.append(f"rejected_candidates[{index}] world coordinates do not match local coordinates plus origin")

    roads = plan.get("roads")
    qa = plan.get("qa")
    if not isinstance(roads, Mapping) or roads.get("connections") != len(placements):
        errors.append("roads.connections must equal the number of placements")
    if not isinstance(qa, Mapping):
        errors.append("qa must be an object")
    else:
        if qa.get("placed") != len(placements):
            errors.append("qa.placed must equal the number of placements")
        if qa.get("runtime_placement_enabled") is not False:
            errors.append("runtime placement must remain disabled until Paper acceptance")
        if qa.get("source_fingerprint_present") is not True:
            errors.append("qa must confirm that a source fingerprint is present")
        unknown = 0
        at_risk = 0
        flood = plan.get("flood_risk_assessment")
        if not isinstance(flood, Mapping):
            errors.append("flood_risk_assessment must be an object")
        else:
            for key in ("unknown_cells", "at_risk_cells", "screened_cells"):
                value = flood.get(key)
                if not _is_int(value) or value < 0:
                    errors.append(f"flood_risk_assessment.{key} must be a non-negative integer")
            unknown = flood.get("unknown_cells", 0)
            at_risk = flood.get("at_risk_cells", 0)
            if flood.get("status") not in ("unknown", "screened", "at_risk"):
                errors.append("flood_risk_assessment.status is invalid")
        if (not _is_int(unknown) or not _is_int(at_risk)):
            unknown, at_risk = 0, 0
        if (unknown > 0 or at_risk > 0) and qa.get("requires_flood_review") is not True:
            errors.append("unknown or at-risk terrain must require flood review")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--layers", type=Path)
    parser.add_argument("--target-world-key")
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    expected_digest = None
    if args.layers:
        digest = hashlib.sha256()
        with args.layers.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        expected_digest = digest.hexdigest()
    errors = validate_plan(
        plan,
        expected_source_sha256=expected_digest,
        expected_target_world_key=args.target_world_key,
    )
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    print("THERIAN settlement plan schema v3 and coordinate contract v1 are valid.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
