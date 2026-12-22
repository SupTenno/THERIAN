#!/usr/bin/env python3
"""Compare draft river LineStrings with a draft continent coastline polygon.

This is a geometric cross-check only. It does not prove a river mouth, sea,
drainage direction, or a valid coastline.
"""
from __future__ import annotations
import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any


def point(value: Any):
    if (not isinstance(value, list) or len(value) != 2
            or any(isinstance(v, bool) or not isinstance(v, (int, float))
                   or not math.isfinite(v) for v in value)):
        return None
    return float(value[0]), float(value[1])


def distance(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def point_segment_distance(p, a, b):
    dx, dz = b[0] - a[0], b[1] - a[1]
    denom = dx * dx + dz * dz
    t = 0.0 if denom == 0 else max(0.0, min(1.0,
        ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / denom))
    return distance(p, (a[0] + t * dx, a[1] + t * dz))


def point_on_boundary(p, ring, eps=1e-6):
    return any(point_segment_distance(p, ring[i], ring[i + 1]) <= eps
               for i in range(len(ring) - 1))


def point_in_polygon(p, ring):
    inside = False
    for i in range(len(ring) - 1):
        a, b = ring[i], ring[i + 1]
        if ((a[1] > p[1]) != (b[1] > p[1])
                and p[0] < (b[0] - a[0]) * (p[1] - a[1]) /
                (b[1] - a[1]) + a[0]):
            inside = not inside
    return inside


def segment_intersection(a, b, c, d, eps=1e-9):
    rx, rz = b[0] - a[0], b[1] - a[1]
    sx, sz = d[0] - c[0], d[1] - c[1]
    den = rx * sz - rz * sx
    qx, qz = c[0] - a[0], c[1] - a[1]
    if abs(den) <= eps:
        if abs(qx * rz - qz * rx) > eps:
            return None
        axis = 0 if abs(rx) >= abs(rz) else 1
        lo = max(min(a[axis], b[axis]), min(c[axis], d[axis]))
        hi = min(max(a[axis], b[axis]), max(c[axis], d[axis]))
        if hi < lo - eps:
            return None
        value = (lo + hi) / 2
        t = ((value - a[0]) / rx if axis == 0 and abs(rx) > eps else
             (value - a[1]) / rz if axis == 1 and abs(rz) > eps else 0)
        return (a[0] + t * rx, a[1] + t * rz)
    t = (qx * sz - qz * sx) / den
    u = (qx * rz - qz * rx) / den
    if -eps <= t <= 1 + eps and -eps <= u <= 1 + eps:
        return a[0] + t * rx, a[1] + t * rz
    return None


def analyze(hydrology: Any, outline: Any, near_coast_tolerance: float = 2.0):
    result = {"errors": [], "warnings": [], "evaluated": False,
              "summary": {"rivers": 0, "outside_vertices": 0,
                          "coastline_intersections": 0, "near_coast_endpoints": 0},
              "rivers": []}
    if (isinstance(near_coast_tolerance, bool)
            or not isinstance(near_coast_tolerance, (int, float))
            or not math.isfinite(near_coast_tolerance) or near_coast_tolerance < 0):
        result["errors"].append("near_coast_tolerance must be finite and non-negative")
        return result
    if not isinstance(hydrology, dict) or hydrology.get("type") != "FeatureCollection" or not isinstance(hydrology.get("features"), list):
        result["errors"].append("hydrology: expected FeatureCollection")
        return result
    if not isinstance(outline, dict) or not isinstance(outline.get("geometry"), dict) or outline["geometry"].get("type") != "Polygon":
        result["errors"].append("outline.geometry: expected Polygon")
        return result
    rings = outline["geometry"].get("coordinates")
    if not isinstance(rings, list) or len(rings) != 1 or not isinstance(rings[0], list) or len(rings[0]) < 4:
        result["errors"].append("outline.geometry: expected one closed exterior ring")
        return result
    ring = [point(p) for p in rings[0]]
    if any(p is None for p in ring) or ring[0] != ring[-1]:
        result["errors"].append("outline.geometry: invalid coordinates or unclosed exterior ring")
        return result
    if any(distance(ring[i], ring[i + 1]) <= 1e-9 for i in range(len(ring) - 1)):
        result["errors"].append("outline.geometry: zero-length boundary segment")
        return result
    if outline.get("status") not in ("draft", "proposed", "approved"):
        result["warnings"].append("outline has no recognized lifecycle status")

    for index, p in enumerate(ring):
        if not (0 <= p[0] <= 1200 and 0 <= p[1] <= 1200):
            result["errors"].append(f"outline.geometry: coordinate {index} outside LOCAL_XZ_1200")
    edge_count = len(ring) - 1
    for i in range(edge_count):
        for j in range(i + 1, edge_count):
            if j == i + 1 or (i == 0 and j == edge_count - 1):
                continue
            hit = segment_intersection(ring[i], ring[i + 1], ring[j], ring[j + 1])
            if hit is not None:
                result["errors"].append(
                    f"outline.geometry: non-adjacent boundary segments {i} and {j} intersect"
                )
    if result["errors"]:
        return result

    seen = set()
    for index, feature in enumerate(hydrology["features"]):
        if not isinstance(feature, dict) or not isinstance(feature.get("properties"), dict):
            result["errors"].append(f"hydrology.features[{index}]: invalid feature")
            continue
        props = feature["properties"]
        if props.get("type") != "river":
            continue
        fid = props.get("id")
        if not isinstance(fid, str) or not fid:
            result["errors"].append(f"hydrology.features[{index}]: river requires id")
            continue
        if fid in seen:
            result["errors"].append(f"duplicate river id {fid!r}")
            continue
        seen.add(fid)
        geom = feature.get("geometry")
        if not isinstance(geom, dict) or geom.get("type") != "LineString" or not isinstance(geom.get("coordinates"), list) or len(geom["coordinates"]) < 2:
            result["errors"].append(f"river {fid}: expected LineString")
            continue
        coords = [point(p) for p in geom["coordinates"]]
        if any(p is None for p in coords):
            result["errors"].append(f"river {fid}: invalid coordinate")
            continue
        if any(distance(coords[i], coords[i + 1]) <= 1e-9 for i in range(len(coords) - 1)):
            result["errors"].append(f"river {fid}: zero-length segment")
            continue

        states = []
        for p in coords:
            on = point_on_boundary(p, ring)
            states.append("boundary" if on else "land" if point_in_polygon(p, ring) else "outside")
        intersections = []
        for i in range(len(coords) - 1):
            for j in range(len(ring) - 1):
                hit = segment_intersection(coords[i], coords[i + 1], ring[j], ring[j + 1])
                if hit is not None and not any(distance(hit, old["point"]) <= 1e-6 for old in intersections):
                    intersections.append({"point": [round(hit[0], 6), round(hit[1], 6)],
                                           "river_segment": i, "coast_segment": j})
        nearest = []
        for label, p in (("start", coords[0]), ("end", coords[-1])):
            d = min(point_segment_distance(p, ring[i], ring[i + 1]) for i in range(len(ring) - 1))
            if d <= near_coast_tolerance:
                nearest.append({"endpoint": label, "state": states[0 if label == "start" else -1],
                                "distance": round(d, 6)})
        outside_indices = [i for i, state in enumerate(states) if state == "outside"]
        result["summary"]["outside_vertices"] += len(outside_indices)
        result["summary"]["coastline_intersections"] += len(intersections)
        result["summary"]["near_coast_endpoints"] += len(nearest)
        result["rivers"].append({
            "river_id": fid, "status": props.get("status"),
            "vertex_count": len(coords), "land_vertices": states.count("land"),
            "outside_vertices": len(outside_indices), "boundary_vertices": states.count("boundary"),
            "outside_vertex_indices": outside_indices,
            "start_state": states[0], "end_state": states[-1],
            "coastline_intersections": intersections,
            "near_coast_endpoints": nearest,
        })
    result["summary"]["rivers"] = len(result["rivers"])
    if outline.get("status") != "approved":
        result["warnings"].append("coastline outline is not approved; all results are draft-only")
    if any(item["status"] != "approved" for item in result["rivers"]):
        result["warnings"].append("one or more river features are not approved")
    result["evaluated"] = True
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("hydrology_geojson")
    parser.add_argument("outline_geojson")
    parser.add_argument("--near-coast-tolerance", type=float, default=2.0)
    args = parser.parse_args()
    try:
        hydro = json.loads(Path(args.hydrology_geojson).read_text(encoding="utf-8"))
        outline = json.loads(Path(args.outline_geojson).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"cannot read input: {exc}", file=sys.stderr)
        return 2
    result = analyze(hydro, outline, args.near_coast_tolerance)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
