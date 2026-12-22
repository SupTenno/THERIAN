#!/usr/bin/env python3
"""Validate derived THERIAN settlement and route annotations against source layers."""
from __future__ import annotations

import json
import sys
import io
import hashlib
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "build/natural-layers/spatial-annotations.geojson"
LAYERS = ROOT / "build/natural-layers/therian-natural-layers.npz"
ATLAS = ROOT / "world/maps/world-atlas-v0.2.geojson"
HEIGHTMAP = ROOT / "build/surface-first/therian-surface-first-heightmap-16bit.png"
SIZE = 1200
REGION_IDS = (
    "REG-NORTH-FORESTS",
    "REG-EAST-HIGHLANDS",
    "REG-WEST-VALLEYS",
    "REG-CENTRAL-PLAINS",
    "REG-SOUTH-COAST",
)
LAND_POINT_ANNOTATIONS = {
    "settlement_opportunity",
    "future_kingdom_centre",
    "underground_dungeon_site_candidate",
    "exploration_zone_anchor",
    "bridge_or_ford_site_candidate",
}

def rounded_xz(point):
    """Return integer X/Z for a finite coordinate pair, otherwise None."""
    if not isinstance(point, (list, tuple)) or len(point) < 2:
        return None
    x, z = point[0], point[1]
    if any(isinstance(value, bool) or not isinstance(value, (int, float))
           or not math.isfinite(value) for value in (x, z)):
        return None
    return int(round(x)), int(round(z))


def validate_output_provenance(metadata, heightmap_sha256: str, atlas_sha256: str, layers_sha256: str, layer_metadata) -> list[str]:
    """Reject annotations generated from stale or mismatched source snapshots."""
    errors: list[str] = []
    expected = {"source_heightmap_sha256": heightmap_sha256, "source_atlas_sha256": atlas_sha256, "source_layers_sha256": layers_sha256}
    for key, digest in expected.items():
        if metadata.get(key) != digest:
            errors.append(f"Spatial annotations have stale or missing provenance: {key}")
    for key in ("source_heightmap_sha256", "source_atlas_sha256"):
        if layer_metadata.get(key) != expected[key]:
            errors.append(f"Natural layers have stale or missing provenance: {key}")
    return errors


def validate_route_completeness(expected_routes, route_checks, features) -> list[str]:
    """Require one explicit A* outcome and one endpoint-matched path per source route."""
    errors: list[str] = []
    expected_route_ids = list(expected_routes)
    if len(expected_route_ids) != len(set(expected_route_ids)):
        errors.append("Source atlas contains duplicate required trade route IDs")
    check_ids = [route.get("id") for route in route_checks]
    if len(check_ids) != len(set(check_ids)):
        errors.append("Route report contains duplicate source route IDs")
    expected = set(expected_route_ids)
    actual = set(check_ids)
    for route_id in sorted(expected - actual):
        errors.append(f"{route_id}: source route has no A* result record")
    for route_id in sorted(actual - expected):
        errors.append(f"{route_id}: route result has no matching source route")

    candidates: dict[str, list[dict]] = {}
    suffix = "-REVISED-CANDIDATE"
    for feature in features:
        props = feature.get("properties", {})
        if props.get("annotation") != "slope_aware_trade_route_option":
            continue
        feature_id = props.get("id", "")
        if feature_id.endswith(suffix):
            source_id = feature_id[:-len(suffix)]
            candidates.setdefault(source_id, []).append(feature)
        else:
            errors.append(f"{feature_id}: revised route ID does not identify its source")

    for route in route_checks:
        route_id = route.get("id")
        if route_id not in expected:
            continue
        status = route.get("status")
        matching = candidates.get(route_id, [])
        if status == "success":
            if route.get("failure_reason") is not None:
                errors.append(f"{route_id}: successful route has a failure reason")
            if len(matching) != 1:
                errors.append(f"{route_id}: successful route must have exactly one derived path; found {len(matching)}")
            elif route_id in expected_routes:
                coordinates = matching[0].get("geometry", {}).get("coordinates", [])
                source_endpoints = expected_routes[route_id]
                if len(coordinates) < 2:
                    errors.append(f"{route_id}: derived route has fewer than two coordinates")
                elif coordinates[0][:2] != source_endpoints[0] or coordinates[-1][:2] != source_endpoints[1]:
                    errors.append(f"{route_id}: derived route endpoints do not match the source route")
        elif status == "failed":
            reason = route.get("failure_reason")
            if not reason:
                errors.append(f"{route_id}: failed route has no failure reason")
            else:
                errors.append(f"{route_id}: required source route could not be routed ({reason})")
            if matching:
                errors.append(f"{route_id}: failed route unexpectedly has a derived path")
        else:
            errors.append(f"{route_id}: invalid or missing route status {status!r}")
            if matching:
                errors.append(f"{route_id}: route has a derived path without a successful status")

    for route_id in sorted(set(candidates) - expected):
        errors.append(f"{route_id}: derived path has no matching source route")
    return errors


def main() -> int:
    if not OUTPUT.is_file() or not LAYERS.is_file() or not ATLAS.is_file() or not HEIGHTMAP.is_file():
        print("Spatial annotations or source layers are missing")
        return 1

    heightmap_bytes = HEIGHTMAP.read_bytes()
    atlas_bytes = ATLAS.read_bytes()
    layers_bytes = LAYERS.read_bytes()
    with np.load(io.BytesIO(layers_bytes), allow_pickle=False) as archive:
        required = ("land", "region_id", "source_heightmap_sha256", "source_atlas_sha256")
        missing = [key for key in required if key not in archive.files]
        if missing:
            print(f"Natural layers are missing required arrays: {missing}")
            return 1
        land = archive["land"]
        region_id = archive["region_id"]
        layer_metadata = {
            "source_heightmap_sha256": str(archive["source_heightmap_sha256"].item()) if archive["source_heightmap_sha256"].shape == () else None,
            "source_atlas_sha256": str(archive["source_atlas_sha256"].item()) if archive["source_atlas_sha256"].shape == () else None,
        }
    if land.shape != (SIZE, SIZE) or land.dtype != np.bool_:
        print("Natural-layer land mask must be 1200x1200 boolean")
        return 1
    if region_id.shape != (SIZE, SIZE) or not np.issubdtype(region_id.dtype, np.integer):
        print("Natural-layer region_id must be a 1200x1200 integer array")
        return 1
    if np.any(region_id < 0) or np.any(region_id >= len(REGION_IDS)):
        print("Natural-layer region_id contains unknown region codes")
        return 1
    document = json.loads(OUTPUT.read_text(encoding="utf-8"))
    metadata = document.get("metadata", {})
    if metadata.get("coordinate_system") != "LOCAL_XZ_1200":
        print("Unexpected spatial annotation coordinate system")
        return 1
    if metadata.get("game_origin_not_set") is not True:
        print("Annotations must not silently claim an approved game origin")
        return 1
    if metadata.get("no_structures_generated") is not True:
        print("Planning annotations must not claim that structures were generated")
        return 1

    features = document.get("features", [])
    errors: list[str] = validate_output_provenance(
        metadata,
        hashlib.sha256(heightmap_bytes).hexdigest(),
        hashlib.sha256(atlas_bytes).hexdigest(),
        hashlib.sha256(layers_bytes).hexdigest(),
        layer_metadata,
    )
    settlement_regions: set[str] = set()
    natural_boundaries = {
        f.get("properties", {}).get("id")
        for f in features
        if f.get("properties", {}).get("annotation") == "natural_boundary_reference"
    }
    if natural_boundaries != set(REGION_IDS):
        errors.append("Natural-region annotations do not match the five region IDs")

    for feature in features:
        props = feature.get("properties", {})
        annotation = props.get("annotation")
        geometry = feature.get("geometry", {})
        if props.get("construction") is True or props.get("buildings") is True:
            errors.append(f"{props.get('id')}: planning annotation must not claim construction")
            continue

        if geometry.get("type") == "Point" and annotation in LAND_POINT_ANNOTATIONS:
            point = rounded_xz(geometry.get("coordinates"))
            if point is None:
                errors.append(f"{props.get('id')}: point has malformed or non-finite X/Z coordinates")
                continue
            x, z = point
            if not (0 <= x < SIZE and 0 <= z < SIZE):
                errors.append(f"{props.get('id')}: point is outside the 1200x1200 map")
                continue
            if not land[z, x]:
                errors.append(f"{props.get('id')}: land candidate is located in water")
            if annotation == "settlement_opportunity":
                rid = props.get("region_id")
                if rid not in REGION_IDS:
                    errors.append(f"{props.get('id')}: unknown region ID {rid!r}")
                elif region_id[z, x] != REGION_IDS.index(rid):
                    errors.append(f"{props.get('id')}: settlement does not match its region raster")
                else:
                    settlement_regions.add(rid)

        if annotation == "slope_aware_trade_route_option":
            coordinates = geometry.get("coordinates", [])
            if not isinstance(coordinates, list):
                errors.append(f"{props.get('id')}: route coordinates must be an array")
                continue
            parsed_coordinates = []
            for point in coordinates:
                parsed = rounded_xz(point)
                if parsed is None:
                    errors.append(f"{props.get('id')}: malformed or non-finite route point")
                    break
                parsed_coordinates.append(parsed)
                x, z = parsed
                if not (0 <= x < SIZE and 0 <= z < SIZE and land[z, x]):
                    errors.append(f"{props.get('id')}: revised route leaves land or map bounds")
                    break
            for (x1, z1), (x2, z2) in zip(parsed_coordinates, parsed_coordinates[1:]):
                dx, dz = x2 - x1, z2 - z1
                if max(abs(dx), abs(dz)) > 1 or (dx == 0 and dz == 0):
                    errors.append(f"{props.get('id')}: route contains a non-adjacent step")
                    break
                if dx != 0 and dz != 0:
                    if not land[z1, x2] or not land[z2, x1]:
                        errors.append(f"{props.get('id')}: diagonal route cuts an impassable corner")
                        break

    missing_settlements = set(REGION_IDS) - settlement_regions
    if missing_settlements:
        errors.append(f"Regions without settlement candidates: {sorted(missing_settlements)}")

    route_checks = metadata.get("route_checks", [])
    atlas = json.loads(atlas_bytes)
    expected_routes = {}
    for source_feature in atlas.get("features", []):
        source_props = source_feature.get("properties", {})
        if source_props.get("type") != "trade_route" or source_props.get("status") not in {"proposed", "approved"}:
            continue
        source_id = source_props.get("id")
        source_geometry = source_feature.get("geometry")
        source_coordinates = source_geometry.get("coordinates") if isinstance(source_geometry, dict) else None
        if (not source_id or not isinstance(source_coordinates, list)
                or len(source_coordinates) < 2):
            errors.append(f"{source_id or '<unnamed route>'}: source route has no ID or valid endpoints")
            continue
        if source_id in expected_routes:
            errors.append(f"{source_id}: source atlas contains a duplicate trade route ID")
            continue
        start = rounded_xz(source_coordinates[0])
        end = rounded_xz(source_coordinates[-1])
        if start is None or end is None:
            errors.append(f"{source_id}: source route endpoints must be finite numeric X/Z pairs")
            continue
        expected_routes[source_id] = [list(start), list(end)]
    if not expected_routes:
        errors.append("Source atlas contains no required trade routes")
    errors.extend(validate_route_completeness(expected_routes, route_checks, features))
    for route in route_checks:
        if route.get("in_bounds_sample_share", 0) < 0.99:
            errors.append(f"{route.get('id')}: source route leaves the map bounds")

    if errors:
        print("\n".join(errors))
        print(f"Spatial annotation QA failed: {len(errors)} issue(s).")
        return 1

    print(
        f"Spatial annotation QA passed: {len(features)} features, "
        f"{len(settlement_regions)} settlement regions, "
        f"{len(route_checks)} source routes."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
