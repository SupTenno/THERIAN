#!/usr/bin/env python3
"""Audit exact endpoint connectivity in a draft hydrology GeoJSON layer.

Near endpoints are reported as candidates only. No coordinate snapping or
hydrological flow direction is inferred.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any


def valid_point(value: Any) -> tuple[float, float] | None:
    if (not isinstance(value, list) or len(value) != 2
            or any(isinstance(v, bool) or not isinstance(v, (int, float))
                   or not math.isfinite(v) or not 0 <= v <= 1200 for v in value)):
        return None
    return float(value[0]), float(value[1])


def distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def point_segment_distance(p, a, b):
    dx, dz = b[0] - a[0], b[1] - a[1]
    denom = dx * dx + dz * dz
    t = 0.0 if denom == 0 else max(0.0, min(1.0,
        ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / denom))
    return distance(p, (a[0] + t * dx, a[1] + t * dz))


def line_distance(p, points):
    return min(point_segment_distance(p, points[i], points[i + 1])
               for i in range(len(points) - 1))


def analyze(data: Any, near_tolerance: float = 25.0) -> dict[str, Any]:
    result = {
        "errors": [], "warnings": [], "evaluated": False,
        "summary": {"lines": 0, "exact_junctions": 0, "components": 0,
                    "isolated_lines": 0, "cycles": 0, "near_endpoint_candidates": 0},
        "junctions": [], "components": [], "near_endpoint_candidates": [],
    }
    if (isinstance(near_tolerance, bool) or not isinstance(near_tolerance, (int, float))
            or not math.isfinite(near_tolerance) or near_tolerance < 0):
        result["errors"].append("near_tolerance: expected a finite non-negative number")
        return result
    if not isinstance(data, dict) or data.get("type") != "FeatureCollection" or not isinstance(data.get("features"), list):
        result["errors"].append("root: expected GeoJSON FeatureCollection")
        return result

    lines = {}
    seen = set()
    for index, feature in enumerate(data["features"]):
        if not isinstance(feature, dict) or not isinstance(feature.get("properties"), dict):
            result["errors"].append(f"features[{index}]: expected feature properties")
            continue
        props, geom = feature["properties"], feature.get("geometry")
        if props.get("type") != "river":
            continue
        fid = props.get("id")
        if not isinstance(fid, str) or not fid:
            result["errors"].append(f"features[{index}]: river requires non-empty properties.id")
            continue
        if fid in seen:
            result["errors"].append(f"features[{index}]: duplicate river id {fid!r}")
            continue
        seen.add(fid)
        if not isinstance(geom, dict) or geom.get("type") != "LineString" or not isinstance(geom.get("coordinates"), list) or len(geom["coordinates"]) < 2:
            result["errors"].append(f"river {fid}: expected LineString with at least two coordinates")
            continue
        points = [valid_point(p) for p in geom["coordinates"]]
        if any(p is None for p in points):
            result["errors"].append(f"river {fid}: invalid LOCAL_XZ_1200 coordinate")
            continue
        if any(distance(points[i], points[i + 1]) <= 1e-9 for i in range(len(points) - 1)):
            result["errors"].append(f"river {fid}: zero-length consecutive coordinates")
            continue
        lines[fid] = {"points": points, "status": props.get("status")}

    result["summary"]["lines"] = len(lines)
    endpoint_index = {}
    for fid, item in lines.items():
        for label, p in (("start", item["points"][0]), ("end", item["points"][-1])):
            endpoint_index.setdefault(p, []).append({"river_id": fid, "endpoint": label})

    adjacency = {fid: set() for fid in lines}
    for p, owners in endpoint_index.items():
        unique = sorted({owner["river_id"] for owner in owners})
        if len(unique) > 1:
            result["junctions"].append({
                "coordinate": [p[0], p[1]], "degree": len(unique),
                "endpoints": owners,
            })
            for fid in unique:
                adjacency[fid].update(other for other in unique if other != fid)

    visited = set()
    cycles = 0
    for root in sorted(adjacency):
        if root in visited:
            continue
        stack, component, parent = [root], [], {}
        edge_count = 0
        while stack:
            node = stack.pop()
            if node in visited:
                continue
            visited.add(node)
            component.append(node)
            for nxt in adjacency[node]:
                edge_count += 1
                if nxt not in visited:
                    parent[nxt] = node
                    stack.append(nxt)
        edge_count //= 2
        has_cycle = edge_count >= len(component) and bool(component)
        if has_cycle:
            cycles += 1
        result["components"].append({
            "river_ids": sorted(component), "line_count": len(component),
            "has_cycle": has_cycle,
        })

    endpoints = [
        (fid, label, item["points"][0 if label == "start" else -1])
        for fid, item in lines.items() for label in ("start", "end")
    ]
    for i, (fid, label, p) in enumerate(endpoints):
        for other_id, points in lines.items():
            if other_id == fid:
                continue
            d = line_distance(p, points["points"])
            other_endpoints = {points["points"][0], points["points"][-1]}
            exact_shared_endpoint = d <= 1e-9 and p in other_endpoints
            if d <= near_tolerance and not exact_shared_endpoint:
                result["near_endpoint_candidates"].append({
                    "river_id": fid, "endpoint": label,
                    "coordinate": [p[0], p[1]], "near_river_id": other_id,
                    "distance": round(d, 6),
                })

    result["summary"].update({
        "exact_junctions": len(result["junctions"]),
        "components": len(result["components"]),
        "isolated_lines": sum(1 for item in result["components"] if item["line_count"] == 1),
        "cycles": cycles,
        "near_endpoint_candidates": len(result["near_endpoint_candidates"]),
    })
    if any(item["status"] != "approved" for item in lines.values()):
        result["warnings"].append("one or more river lines are not approved; connectivity is draft-only")
    if result["near_endpoint_candidates"]:
        result["warnings"].append("near endpoints are candidates only; no automatic snapping or connection was performed")
    result["evaluated"] = True
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_geojson")
    parser.add_argument("--near-tolerance", type=float, default=25.0)
    args = parser.parse_args()
    try:
        data = json.loads(Path(args.input_geojson).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"cannot read input: {exc}", file=sys.stderr)
        return 2
    result = analyze(data, args.near_tolerance)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
