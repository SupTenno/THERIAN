"""Shared validation for the five stable natural-region atlas features."""
from __future__ import annotations
from typing import Any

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
        if not isinstance(rings, list) or not rings or not isinstance(rings[0], list) or len(rings[0]) < 4:
            raise ValueError(f"{identifier}: invalid exterior ring")
        if rings[0][0] != rings[0][-1]:
            raise ValueError(f"{identifier}: exterior ring is not closed")
        found[identifier] = feature
    missing = set(REGION_IDS) - set(found)
    if missing:
        raise ValueError(f"Missing natural region IDs: {sorted(missing)}")
    return found
