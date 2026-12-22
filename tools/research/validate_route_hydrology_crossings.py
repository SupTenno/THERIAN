#!/usr/bin/env python3
"""Audit RouteSegment crossings with river features in a draft GeoJSON atlas.

This is a geometric diagnostic only. A nearby bridge feature is reported as a
candidate reference, never as proof that the river crossing is engineered or
travelable.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any


def point(value: Any) -> tuple[float, float] | None:
    if (not isinstance(value, (list, tuple)) or len(value) != 2 or
        isinstance(value[0], bool) or not isinstance(value[0], (int, float)) or
        isinstance(value[1], bool) or not isinstance(value[1], (int, float)) or
        not math.isfinite(value[0]) or not math.isfinite(value[1]) or
        not 0 <= value[0] <= 1200 or not 0 <= value[1] <= 1200):
        return None
    return float(value[0]), float(value[1])


def cross(a, b, c) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def distance(a, b) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def intersection(a, b, c, d):
    """Return one representative intersection point, or None."""
    rx, rz = b[0] - a[0], b[1] - a[1]
    sx, sz = d[0] - c[0], d[1] - c[1]
    denominator = rx * sz - rz * sx
    qx, qz = c[0] - a[0], c[1] - a[1]
    eps = 1e-9
    if abs(denominator) <= eps:
        if abs(qx * rz - qz * rx) > eps:
            return None
        axis = 0 if abs(rx) >= abs(rz) else 1
        lo = max(min(a[axis], b[axis]), min(c[axis], d[axis]))
        hi = min(max(a[axis], b[axis]), max(c[axis], d[axis]))
        if hi < lo - eps:
            return None
        value = (lo + hi) / 2
        if abs(rx) >= abs(rz):
            ratio = 0 if abs(rx) <= eps else (value - a[0]) / rx
        else:
            ratio = 0 if abs(rz) <= eps else (value - a[1]) / rz
        return a[0] + ratio * rx, a[1] + ratio * rz
    t = (qx * sz - qz * sx) / denominator
    u = (qx * rz - qz * rx) / denominator
    if -eps <= t <= 1 + eps and -eps <= u <= 1 + eps:
        return a[0] + t * rx, a[1] + t * rz
    return None


def line_coordinates(geometry: Any) -> list[tuple[float, float]] | None:
    if not isinstance(geometry, dict) or geometry.get("type") != "LineString":
        return None
    raw = geometry.get("coordinates")
    if not isinstance(raw, list) or len(raw) < 2:
        return None
    points = [point(item) for item in raw]
    if any(item is None for item in points):
        return None
    return points


def analyze(data: Any) -> dict[str, Any]:
    result = {"errors": [], "warnings": [], "evaluated": False,
              "crossings": [], "summary": {"route_segments": 0, "rivers": 0,
              "crossing_count": 0, "unmatched_crossings": 0}}
    if not isinstance(data, dict):
        result["errors"].append("root: expected an object")
        return result
    atlas = data if data.get("type") == "FeatureCollection" else data.get("atlas")
    tolerance = data.get("bridge_candidate_tolerance", 8.0)
    if data.get("type") == "FeatureCollection":
        segments = [
            {"id": feature.get("properties", {}).get("id"),
             "coordinates": feature.get("geometry", {}).get("coordinates")}
            for feature in data.get("features", [])
            if isinstance(feature, dict) and isinstance(feature.get("properties"), dict)
            and feature["properties"].get("type") == "trade_route"
        ]
    else:
        segments = data.get("route_segments")
    if not isinstance(segments, list):
        result["errors"].append("route_segments: expected an array")
        return result
    if not isinstance(atlas, dict) or atlas.get("type") != "FeatureCollection" or not isinstance(atlas.get("features"), list):
        result["errors"].append("atlas: expected a GeoJSON FeatureCollection")
        return result
    if (isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)) or
        not math.isfinite(tolerance) or tolerance < 0):
        result["errors"].append("bridge_candidate_tolerance: expected a finite non-negative number")
        return result

    route_index = {}
    seen_route_ids: set[str] = set()
    for i, item in enumerate(segments):
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]:
            result["errors"].append(f"route_segments[{i}]: expected object with non-empty id")
            continue
        if item["id"] in seen_route_ids:
            result["errors"].append(f"route_segments[{i}]: duplicate id {item['id']!r}")
            continue
        seen_route_ids.add(item["id"])
        geometry = {"type": "LineString", "coordinates": item.get("coordinates")}
        points = line_coordinates(geometry)
        if points is None:
            result["errors"].append(f"route segment {item['id']}: invalid LOCAL_XZ_1200 LineString")
            continue
        if any(distance(points[j], points[j + 1]) <= 1e-9 for j in range(len(points) - 1)):
            result["errors"].append(f"route segment {item['id']}: zero-length consecutive coordinates")
            continue
        route_index[item["id"]] = points

    rivers, bridges = [], []
    seen_feature_ids: set[str] = set()
    for i, feature in enumerate(atlas["features"]):
        if not isinstance(feature, dict):
            result["errors"].append(f"atlas.features[{i}]: expected object")
            continue
        props = feature.get("properties")
        geom = feature.get("geometry")
        if not isinstance(props, dict) or not isinstance(props.get("id"), str) or not props["id"]:
            result["errors"].append(f"atlas.features[{i}]: missing non-empty properties.id")
            continue
        if props["id"] in seen_feature_ids:
            result["errors"].append(f"atlas.features[{i}]: duplicate feature id {props['id']!r}")
            continue
        seen_feature_ids.add(props["id"])
        if props.get("type") == "river":
            points = line_coordinates(geom)
            if points is None:
                result["errors"].append(f"river {props['id']}: expected valid LineString in LOCAL_XZ_1200")
            elif any(distance(points[j], points[j + 1]) <= 1e-9 for j in range(len(points) - 1)):
                result["errors"].append(f"river {props['id']}: zero-length consecutive coordinates")
            else:
                rivers.append((props["id"], props.get("status"), points))
        elif props.get("type") in {"bridge", "ford"} and isinstance(geom, dict) and geom.get("type") == "Point":
            p = point(geom.get("coordinates"))
            if p is None:
                result["errors"].append(f"crossing aid {props['id']}: invalid LOCAL_XZ_1200 Point")
            else:
                bridges.append((props["id"], props.get("type"), props.get("status"), p))

    result["summary"]["route_segments"] = len(route_index)
    result["summary"]["rivers"] = len(rivers)
    for route_id, route_points in sorted(route_index.items()):
        for river_id, river_status, river_points in rivers:
            for route_part in range(len(route_points) - 1):
                for river_part in range(len(river_points) - 1):
                    hit = intersection(route_points[route_part], route_points[route_part + 1],
                                       river_points[river_part], river_points[river_part + 1])
                    if hit is None:
                        continue
                    nearby = sorted(
                        ((distance(hit, bridge_point), bridge_id, kind, status)
                         for bridge_id, kind, status, bridge_point in bridges),
                        key=lambda item: (item[0], item[1])
                    )
                    candidates = [
                        {"id": bridge_id, "type": kind, "status": status, "distance": round(dist, 6)}
                        for dist, bridge_id, kind, status in nearby if dist <= tolerance
                    ]
                    existing = next((
                        item for item in result["crossings"]
                        if item["route_segment_id"] == route_id and item["river_id"] == river_id
                        and distance(tuple(item["intersection"]), hit) <= 1e-6
                    ), None)
                    if existing is not None:
                        if route_part not in existing["route_part_indices"]:
                            existing["route_part_indices"].append(route_part)
                        if river_part not in existing["river_part_indices"]:
                            existing["river_part_indices"].append(river_part)
                    else:
                        result["crossings"].append({
                            "route_segment_id": route_id, "river_id": river_id,
                            "river_status": river_status,
                            "route_part_indices": [route_part],
                            "river_part_indices": [river_part],
                            "intersection": [round(hit[0], 6), round(hit[1], 6)],
                            "nearby_bridge_candidates": candidates,
                            "approved_bridge_candidate_nearby": any(
                                candidate["status"] == "approved" for candidate in candidates
                            ),
                        })
    result["summary"]["crossing_count"] = len(result["crossings"])
    result["summary"]["unmatched_crossings"] = sum(
        1 for item in result["crossings"] if not item["nearby_bridge_candidates"]
    )
    if not rivers:
        result["warnings"].append("atlas contains no river features; no route-river crossing comparison was possible")
    if not bridges:
        result["warnings"].append("atlas contains no bridge/ford point features; crossing aids were not evaluated")
    if any(status != "approved" for _, status, _ in rivers):
        result["warnings"].append("one or more river features are not approved; crossings are draft diagnostics")
    if any(status != "approved" for _, _, status, _ in bridges):
        result["warnings"].append("one or more bridge/ford features are not approved; nearby features are candidates only")
    result["evaluated"] = True
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_json", help="GeoJSON FeatureCollection or JSON with route_segments and atlas FeatureCollection")
    args = parser.parse_args()
    try:
        data = json.loads(Path(args.input_json).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"cannot read input: {exc}", file=sys.stderr)
        return 2
    result = analyze(data)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
