#!/usr/bin/env python3
"""Cross-layer geometric audit for THERIAN draft map data.

This is a warning-oriented audit: it never approves, repairs, or moves map features.
Only the Python standard library is required.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

EPS = 1e-7
SETTLEMENT_TYPES = {"settlement", "independent_city", "city", "village", "town", "port"}


def point_on_segment(p, a, b, tol=EPS):
    cross = (p[0]-a[0])*(b[1]-a[1]) - (p[1]-a[1])*(b[0]-a[0])
    if abs(cross) > tol:
        return False
    return (min(a[0], b[0])-tol <= p[0] <= max(a[0], b[0])+tol and
            min(a[1], b[1])-tol <= p[1] <= max(a[1], b[1])+tol)


def point_in_ring(point, ring):
    """Return inside/boundary/outside using ray casting."""
    for a, b in zip(ring, ring[1:]):
        if point_on_segment(point, a, b):
            return "boundary"
    x, y = point
    inside = False
    for a, b in zip(ring, ring[1:]):
        x1, y1 = a
        x2, y2 = b
        if (y1 > y) != (y2 > y):
            cross_x = (x2-x1) * (y-y1) / (y2-y1) + x1
            if x < cross_x:
                inside = not inside
    return "inside" if inside else "outside"


def segment_intersection(a, b, c, d):
    def orient(p, q, r):
        return (q[0]-p[0])*(r[1]-p[1]) - (q[1]-p[1])*(r[0]-p[0])
    o1, o2, o3, o4 = orient(a,b,c), orient(a,b,d), orient(c,d,a), orient(c,d,b)
    return o1*o2 < -EPS and o3*o4 < -EPS


def polygon_ring(outline):
    geom = outline.get("geometry", outline)
    if geom.get("type") != "Polygon":
        raise ValueError("outline geometry must be Polygon")
    rings = geom.get("coordinates")
    if not rings or not rings[0]:
        raise ValueError("outline polygon has no exterior ring")
    return rings[0]


def line_parts(geometry):
    coords = geometry.get("coordinates", [])
    if geometry.get("type") == "LineString":
        return [coords]
    if geometry.get("type") == "MultiLineString":
        return coords
    return []


def audit_relationships(outline, atlas, tolerance=1.0):
    warnings, errors = [], []
    try:
        coast = polygon_ring(outline)
    except (TypeError, ValueError, AttributeError) as exc:
        return [f"outline: {exc}"], warnings
    features = atlas.get("features", []) if isinstance(atlas, dict) else []
    points = {}
    for feature in features:
        props = feature.get("properties") or {}
        geom = feature.get("geometry") or {}
        if geom.get("type") == "Point":
            coords = geom.get("coordinates", [])
            if isinstance(coords, list) and len(coords) >= 2:
                points[props.get("id")] = (coords[0], coords[1], props.get("type"), props.get("status"))

    for feature in features:
        props = feature.get("properties") or {}
        geom = feature.get("geometry") or {}
        fid, kind = props.get("id", "<missing>"), props.get("type")
        if kind in SETTLEMENT_TYPES and geom.get("type") == "Point":
            p = geom.get("coordinates", [])
            if len(p) >= 2:
                relation = point_in_ring(p[:2], coast)
                if relation == "outside":
                    warnings.append(f"{fid}: settlement point lies outside draft land outline")
                elif relation == "boundary":
                    warnings.append(f"{fid}: settlement point lies on coastline boundary; inspect manually")

        if kind == "river":
            parts = line_parts(geom)
            if not parts:
                warnings.append(f"{fid}: river geometry is not a line; relationship not checked")
            for part_index, part in enumerate(parts):
                if len(part) < 2:
                    continue
                for end_name, endpoint in (("start", part[0]), ("end", part[-1])):
                    relation = point_in_ring(endpoint, coast)
                    if relation == "inside":
                        warnings.append(f"{fid} part {part_index} {end_name}: river endpoint remains inland")
                    elif relation == "boundary":
                        warnings.append(f"{fid} part {part_index} {end_name}: endpoint touches coastline")
                crossings = sum(segment_intersection(a,b,c,d)
                                for a,b in zip(part, part[1:])
                                for c,d in zip(coast, coast[1:]))
                if crossings == 0:
                    warnings.append(f"{fid} part {part_index}: line has no proper coastline crossing")

        if kind in {"trade_route", "route"}:
            parts = line_parts(geom)
            for part_index, part in enumerate(parts):
                if len(part) < 2:
                    warnings.append(f"{fid} part {part_index}: route has fewer than two points")
                    continue
                for end_name, endpoint in (("start", part[0]), ("end", part[-1])):
                    matches = [pid for pid, (x,z,_,_) in points.items()
                               if (x-endpoint[0])**2 + (z-endpoint[1])**2 <= tolerance**2]
                    if not matches:
                        warnings.append(f"{fid} part {part_index} {end_name}: endpoint does not match a point feature by coordinates")
                    elif len(matches) > 1:
                        warnings.append(f"{fid} part {part_index} {end_name}: endpoint ambiguously matches {', '.join(sorted(matches))}")
    return errors, warnings


def compare_atlases(old, new):
    old_features = {f.get("properties", {}).get("id"): f for f in old.get("features", [])}
    new_features = {f.get("properties", {}).get("id"): f for f in new.get("features", [])}
    old_ids, new_ids = set(old_features), set(new_features)
    return {
        "removed_ids": sorted(old_ids-new_ids),
        "added_ids": sorted(new_ids-old_ids),
        "changed": sorted(fid for fid in old_ids & new_ids
                          if old_features[fid].get("geometry") != new_features[fid].get("geometry")
                          or old_features[fid].get("properties", {}).get("type") != new_features[fid].get("properties", {}).get("type")
                          or old_features[fid].get("properties", {}).get("status") != new_features[fid].get("properties", {}).get("status"))
    }


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main():
    if len(sys.argv) not in (3, 4, 5):
        print("Usage: python validate_map_relationships.py <outline.geojson> <atlas.geojson> [old-atlas.geojson] [tolerance]")
        return 2
    try:
        outline, atlas = load(sys.argv[1]), load(sys.argv[2])
        tolerance = float(sys.argv[4]) if len(sys.argv) == 5 else 1.0
        errors, warnings = audit_relationships(outline, atlas, tolerance)
        report = {"errors": errors, "warnings": warnings}
        if len(sys.argv) >= 4:
            report["atlas_comparison"] = compare_atlases(load(sys.argv[3]), atlas)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1 if errors else 0
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        print(f"Cannot audit map relationships: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
