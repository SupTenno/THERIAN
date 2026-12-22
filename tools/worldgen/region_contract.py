"""Shared validation for the five stable natural-region atlas features."""
from __future__ import annotations

import math
from typing import Any

GRID_SIZE = 1200
REGION_SPECS = (
    ("REG-NORTH-FORESTS", "Северные леса", "minecraft:taiga"),
    ("REG-EAST-HIGHLANDS", "Восточные нагорья", "minecraft:windswept_hills"),
    ("REG-WEST-VALLEYS", "Западные долины", "minecraft:forest"),
    ("REG-CENTRAL-PLAINS", "Центральные равнины", "minecraft:plains"),
    ("REG-SOUTH-COAST", "Южные прибрежные леса", "minecraft:birch_forest"),
)
REGION_IDS = tuple(spec[0] for spec in REGION_SPECS)


def region_features_by_id(atlas: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if not isinstance(atlas, dict) or atlas.get("type") != "FeatureCollection":
        raise ValueError("Atlas must be a GeoJSON FeatureCollection")
    features = atlas.get("features")
    if not isinstance(features, list):
        raise ValueError("Atlas features must be an array")

    found: dict[str, dict[str, Any]] = {}
    for index, feature in enumerate(features):
        if not isinstance(feature, dict):
            raise ValueError(f"Atlas feature[{index}] must be an object")
        props = feature.get("properties")
        if not isinstance(props, dict) or props.get("type") != "natural_region":
            continue
        identifier = props.get("id")
        if not isinstance(identifier, str) or not identifier:
            raise ValueError(f"Natural region feature[{index}] has no stable ID")
        if identifier not in REGION_IDS:
            raise ValueError(f"Unknown natural region ID: {identifier}")
        if identifier in found:
            raise ValueError(f"Duplicate natural region ID: {identifier}")

        geometry = feature.get("geometry")
        if not isinstance(geometry, dict) or geometry.get("type") != "Polygon":
            raise ValueError(f"{identifier}: geometry must be Polygon")
        rings = geometry.get("coordinates")
        if not isinstance(rings, list) or len(rings) != 1:
            raise ValueError(f"{identifier}: exactly one exterior ring is supported")
        ring = rings[0]
        if not isinstance(ring, list) or len(ring) < 4:
            raise ValueError(f"{identifier}: invalid exterior ring")

        points: list[tuple[float, float]] = []
        for point_index, point in enumerate(ring):
            if not isinstance(point, (list, tuple)) or len(point) != 2:
                raise ValueError(f"{identifier}: point[{point_index}] must be an X/Z pair")
            x, z = point
            if (isinstance(x, bool) or isinstance(z, bool)
                    or not isinstance(x, (int, float)) or not isinstance(z, (int, float))
                    or not math.isfinite(x) or not math.isfinite(z)):
                raise ValueError(f"{identifier}: point[{point_index}] must contain finite numbers")
            if not (0 <= x < GRID_SIZE and 0 <= z < GRID_SIZE):
                raise ValueError(f"{identifier}: point[{point_index}] is outside the {GRID_SIZE}x{GRID_SIZE} grid")
            points.append((float(x), float(z)))

        if points[0] != points[-1]:
            raise ValueError(f"{identifier}: exterior ring is not closed")
        if len(set(points[:-1])) < 3:
            raise ValueError(f"{identifier}: exterior ring needs at least three distinct vertices")
        signed_area = sum(
            x1 * z2 - x2 * z1
            for (x1, z1), (x2, z2) in zip(points, points[1:])
        ) / 2.0
        if abs(signed_area) < 1e-9:
            raise ValueError(f"{identifier}: exterior ring has zero area")

        found[identifier] = feature

    missing = set(REGION_IDS) - set(found)
    if missing:
        raise ValueError(f"Missing natural region IDs: {sorted(missing)}")
    return found
