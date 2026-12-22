#!/usr/bin/env python3
"""Audit trade-route crossings with mapped rivers and bridge candidates.

The check is diagnostic only: draft/proposed geometry is never promoted or edited.
Only Python's standard library is required.
"""
from __future__ import annotations
import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

ROUTE_TYPES = {"trade_route", "route"}
RIVER_TYPES = {"river"}
BRIDGE_TYPES = {"bridge"}
SETTLEMENT_TYPES = {"settlement", "independent_city", "city", "town", "village", "port", "warehouse"}


def line_parts(geometry: dict[str, Any]) -> list[list[list[float]]]:
    kind, coords = geometry.get("type"), geometry.get("coordinates", [])
    if kind == "LineString":
        return [coords]
    if kind == "MultiLineString":
        return coords
    return []


def orient(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])


def on_segment(p, a, b, eps=1e-8):
    return (abs(orient(a, b, p)) <= eps and
            min(a[0], b[0])-eps <= p[0] <= max(a[0], b[0])+eps and
            min(a[1], b[1])-eps <= p[1] <= max(a[1], b[1])+eps)


def segment_intersection_point(a, b, c, d):
    """Return a proper/touch intersection point; None for disjoint/overlap."""
    o1, o2, o3, o4 = orient(a,b,c), orient(a,b,d), orient(c,d,a), orient(c,d,b)
    if o1*o2 < 0 and o3*o4 < 0:
        dx1, dy1 = b[0]-a[0], b[1]-a[1]
        dx2, dy2 = d[0]-c[0], d[1]-c[1]
        den = dx1*dy2 - dy1*dx2
        t = ((c[0]-a[0])*dy2 - (c[1]-a[1])*dx2) / den
        return [a[0]+t*dx1, a[1]+t*dy1]
    touches = []
    for p, x, y in ((c,a,b),(d,a,b),(a,c,d),(b,c,d)):
        if on_segment(p,x,y):
            touches.append([p[0],p[1]])
    if not touches:
        return None
    # A shared endpoint is a crossing candidate; collinear overlap is not.
    unique = {(round(p[0],8),round(p[1],8)) for p in touches}
    if len(unique) > 1 and abs(o1) <= 1e-8 and abs(o2) <= 1e-8:
        return None
    return list(next(iter(unique)))


def distance(a, b):
    return math.hypot(a[0]-b[0], a[1]-b[1])



def point_segment_distance(point, start, end):
    dx, dy = end[0] - start[0], end[1] - start[1]
    length_sq = dx * dx + dy * dy
    if length_sq <= 1e-12:
        return distance(point, start)
    t = max(0.0, min(1.0, ((point[0] - start[0]) * dx +
                           (point[1] - start[1]) * dy) / length_sq))
    projection = [start[0] + t * dx, start[1] + t * dy]
    return distance(point, projection)


def bridge_geometry_distance(point, geometry):
    """Distance to legacy point marker or physical LineString span candidate."""
    kind = geometry.get("type")
    coords = geometry.get("coordinates", [])
    if kind == "Point" and isinstance(coords, list) and len(coords) >= 2:
        return distance(point, coords[:2])
    if kind == "LineString" and isinstance(coords, list) and len(coords) >= 2:
        segments = [(a, b) for a, b in zip(coords, coords[1:])
                    if distance(a, b) > 1e-8]
        if not segments:
            return None
        return min(point_segment_distance(point, a, b) for a, b in segments)
    return None



def validate_bridge_span_endpoints(geometry, land_mask):
    """Check LineString span endpoints against a supplied 2D land mask."""
    if not isinstance(land_mask, list) or not land_mask or not isinstance(land_mask[0], list):
        raise ValueError("land_mask must be a non-empty rectangular 2D list")
    width = len(land_mask[0])
    if width == 0 or any(not isinstance(row, list) or len(row) != width for row in land_mask):
        raise ValueError("land_mask must be a non-empty rectangular 2D list")
    if geometry.get("type") != "LineString":
        raise ValueError("bridge span geometry must be a LineString")
    coords = geometry.get("coordinates")
    if not isinstance(coords, list) or len(coords) < 2:
        raise ValueError("bridge span must contain at least two coordinates")
    endpoints = []
    height = len(land_mask)
    for name, point in (("start", coords[0]), ("end", coords[-1])):
        if (not isinstance(point, (list, tuple)) or len(point) < 2
                or not isinstance(point[0], (int, float))
                or not isinstance(point[1], (int, float))
                or not math.isfinite(point[0]) or not math.isfinite(point[1])):
            raise ValueError("bridge span endpoints must be finite coordinate pairs")
        x, z = int(round(point[0])), int(round(point[1]))
        in_bounds = 0 <= x < width and 0 <= z < height
        on_land = bool(land_mask[z][x]) if in_bounds else False
        endpoints.append({
            "endpoint": name,
            "coordinate": [point[0], point[1]],
            "grid_cell": [x, z],
            "in_bounds": in_bounds,
            "on_land": on_land,
        })
    return {
        "valid": all(item["in_bounds"] and item["on_land"] for item in endpoints),
        "endpoints": endpoints,
    }



def _line_endpoints(geometry):
    if geometry.get("type") != "LineString":
        raise ValueError("approach and bridge span geometries must be LineString")
    coords = geometry.get("coordinates")
    if not isinstance(coords, list) or len(coords) < 2:
        raise ValueError("LineString must contain at least two coordinates")
    return coords[0], coords[-1]


def _distance_to_lines(point, geometries):
    distances = []
    for geometry in geometries:
        for part in line_parts(geometry):
            for start, end in zip(part, part[1:]):
                distances.append(point_segment_distance(point, start, end))
    return min(distances) if distances else None


def _sample_walkable_path(coords, walkable):
    if not isinstance(walkable, list) or not walkable or not isinstance(walkable[0], list):
        raise ValueError("walkable must be a non-empty rectangular 2D list")
    width = len(walkable[0])
    if width == 0 or any(not isinstance(row, list) or len(row) != width for row in walkable):
        raise ValueError("walkable must be a non-empty rectangular 2D list")
    height = len(walkable)
    sampled = []
    for start, end in zip(coords, coords[1:]):
        if (len(start) < 2 or len(end) < 2 or
                not all(isinstance(v, (int, float)) and math.isfinite(v)
                        for v in (start[0], start[1], end[0], end[1]))):
            raise ValueError("approach coordinates must be finite numeric pairs")
        steps = max(1, int(math.ceil(distance(start, end) * 2)))
        for index in range(steps + 1):
            t = index / steps
            x = start[0] + (end[0] - start[0]) * t
            z = start[1] + (end[1] - start[1]) * t
            cell = [int(round(x)), int(round(z))]
            inside = 0 <= cell[0] < width and 0 <= cell[1] < height
            on_walkable = bool(walkable[cell[1]][cell[0]]) if inside else False
            sampled.append({"coordinate": [x, z], "cell": cell,
                            "in_bounds": inside, "walkable": on_walkable})
    unique = []
    seen = set()
    for item in sampled:
        key = tuple(item["cell"])
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


def validate_bridge_approaches(bridge, approaches, routes, walkable,
                               bridge_snap_tolerance=1.0,
                               route_snap_tolerance=1.0):
    """Validate two land approaches from a bridge span to referenced road geometry."""
    for name, value in (("bridge_snap_tolerance", bridge_snap_tolerance),
                        ("route_snap_tolerance", route_snap_tolerance)):
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError(name + " must be a finite non-negative number")
    if not isinstance(bridge, dict) or not isinstance(bridge.get("id"), str) or not bridge["id"]:
        raise ValueError("bridge must have a non-empty string id")
    if not isinstance(approaches, list) or not isinstance(routes, list):
        raise ValueError("approaches and routes must be lists")
    start, end = _line_endpoints(bridge.get("geometry", {}))
    for point in (start, end):
        if (not isinstance(point, (list, tuple)) or len(point) < 2
                or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in point[:2])):
            raise ValueError("bridge span endpoints must be finite numeric pairs")
    bridge_id = bridge["id"]
    route_index = {}
    duplicate_route_ids = set()
    for route in routes:
        if not isinstance(route, dict) or not isinstance(route.get("id"), str) or not route["id"]:
            raise ValueError("every route must have a non-empty string id")
        if route["id"] in route_index:
            duplicate_route_ids.add(route["id"])
        route_index[route["id"]] = route
    span_ends = {"start": start, "end": end}
    result = {"bridge_id": bridge_id, "approaches": [], "errors": [],
              "valid": False}
    if duplicate_route_ids:
        result["errors"].append("duplicate route IDs: " + ", ".join(sorted(duplicate_route_ids)))
    seen_banks = set()
    seen_approach_ids = set()
    for approach in approaches:
        if not isinstance(approach, dict):
            result["errors"].append("approach feature must be an object")
            continue
        props = approach.get("properties") or {}
        if not isinstance(props, dict):
            result["errors"].append("approach properties must be an object")
            continue
        geometry = approach.get("geometry") or {}
        approach_id = props.get("id", "<missing>")
        if props.get("bridge_id") != bridge_id:
            continue
        if not isinstance(approach_id, str) or not approach_id:
            result["errors"].append("approach must have a non-empty string id")
            approach_id = "<missing>"
        elif approach_id in seen_approach_ids:
            result["errors"].append("duplicate approach id: " + approach_id)
        seen_approach_ids.add(approach_id)
        bank = props.get("bank")
        route_id = props.get("route_id")
        entry = {"approach_id": approach_id, "bank": bank, "route_id": route_id,
                 "errors": []}
        if bank not in span_ends:
            entry["errors"].append("bank must be start or end")
        elif bank in seen_banks:
            entry["errors"].append("duplicate approach for bridge bank")
        else:
            seen_banks.add(bank)
        if route_id not in route_index:
            entry["errors"].append("referenced route does not exist")
            route_geometry = None
        elif route_id in duplicate_route_ids:
            entry["errors"].append("referenced route ID is duplicated")
            route_geometry = None
        else:
            route_geometry = route_index[route_id].get("geometry")
        try:
            approach_start, approach_end = _line_endpoints(geometry)
        except ValueError as exc:
            entry["errors"].append(str(exc))
            approach_start = approach_end = None
        if approach_start is not None and bank in span_ends:
            if distance(approach_start, span_ends[bank]) > bridge_snap_tolerance:
                entry["errors"].append("approach start is disconnected from bridge bank")
        if approach_end is not None and route_geometry is not None:
            route_distance = _distance_to_lines(approach_end, [route_geometry])
            if route_distance is None or route_distance > route_snap_tolerance:
                entry["errors"].append("approach end is disconnected from referenced route")
        if approach_start is not None and approach_end is not None:
            try:
                samples = _sample_walkable_path(geometry.get("coordinates", []), walkable)
                blocked = [item for item in samples if not item["in_bounds"] or not item["walkable"]]
                entry["sampled_cells"] = len(samples)
                entry["blocked_cells"] = len(blocked)
                if blocked:
                    entry["errors"].append("approach crosses non-walkable or out-of-bounds cells")
            except ValueError as exc:
                entry["errors"].append(str(exc))
        result["approaches"].append(entry)
        result["errors"].extend(f"{approach_id}: {error}" for error in entry["errors"])
    banks = {item.get("bank") for item in result["approaches"] if not item["errors"]}
    if seen_banks != {"start", "end"}:
        result["errors"].append("both bridge banks require an approach")
    result["valid"] = (not result["errors"] and banks == {"start", "end"}
                       and len(result["approaches"]) == 2)
    return result


def crossings(route_geometry, river_geometry):
    found = []
    for rpart in line_parts(route_geometry):
        for wpart in line_parts(river_geometry):
            for a,b in zip(rpart,rpart[1:]):
                for c,d in zip(wpart,wpart[1:]):
                    point = segment_intersection_point(a,b,c,d)
                    if point is not None and not any(distance(point, old) <= 1e-6 for old in found):
                        found.append(point)
    return found


def audit_trade_water_crossings(atlas: Any, bridge_tolerance: float = 8.0, settlement_tolerance: float = 1.0) -> dict[str, Any]:
    if not isinstance(atlas, dict) or atlas.get("type") != "FeatureCollection":
        raise ValueError("atlas must be a GeoJSON FeatureCollection")
    if type(bridge_tolerance) not in (int,float) or bridge_tolerance < 0:
        raise ValueError("bridge_tolerance must be a non-negative number")
    if type(settlement_tolerance) not in (int,float) or settlement_tolerance < 0:
        raise ValueError("settlement_tolerance must be a non-negative number")
    routes, rivers, bridges, settlements = [], [], [], []
    for feature in atlas.get("features", []):
        if not isinstance(feature, dict):
            continue
        props, geom = feature.get("properties") or {}, feature.get("geometry") or {}
        item = {"id": props.get("id","<missing>"), "status": props.get("status"), "geometry": geom,
                "route_id": props.get("route_id"), "river_id": props.get("river_id")}
        if props.get("type") in ROUTE_TYPES:
            routes.append(item)
        elif props.get("type") in RIVER_TYPES:
            rivers.append(item)
        elif props.get("type") in BRIDGE_TYPES and geom.get("type") in {"Point", "LineString"}:
            bridges.append({**item, "geometry": geom})
        elif props.get("type") in SETTLEMENT_TYPES and geom.get("type") == "Point":
            settlements.append({**item, "point": geom.get("coordinates",[])})
    report = {"crossings": [], "warnings": [], "bridge_dependencies": [], "shared_bridge_dependencies": [], "route_endpoint_dependencies": [], "summary": {"routes":len(routes),"rivers":len(rivers),"bridges":len(bridges),"settlements":len(settlements),"crossings":0,"unbridged":0,"shared_bridge_count":0,"unmatched_route_endpoints":0}}
    for route in routes:
        for river in rivers:
            for point in crossings(route["geometry"], river["geometry"]):
                eligible = []
                mismatched_refs = []
                for bridge in bridges:
                    bridge_distance = bridge_geometry_distance(point, bridge.get("geometry", {}))
                    if bridge_distance is None:
                        continue
                    declared_route = bridge.get("route_id")
                    declared_river = bridge.get("river_id")
                    if declared_route is not None and declared_route != route["id"]:
                        mismatched_refs.append(bridge["id"])
                        continue
                    if declared_river is not None and declared_river != river["id"]:
                        mismatched_refs.append(bridge["id"])
                        continue
                    eligible.append((bridge_distance, bridge))
                nearest = min(eligible, key=lambda pair: (pair[0], str(pair[1]["id"]))) if eligible else (None, None)
                matched = nearest[1] if nearest[0] is not None and nearest[0] <= bridge_tolerance else None
                entry = {"route_id":route["id"],"river_id":river["id"],"intersection":[round(point[0],3),round(point[1],3)],"bridge_id":matched["id"] if matched else None,"bridge_geometry_type":matched["geometry"].get("type") if matched else None,"route_status":route["status"],"river_status":river["status"]}
                if not matched and mismatched_refs:
                    entry["nearby_bridge_ref_mismatches"] = sorted(set(mismatched_refs))
                report["crossings"].append(entry)
                if not matched:
                    report["summary"]["unbridged"] += 1
                    report["warnings"].append(f"{route['id']} crosses {river['id']} near ({point[0]:.2f}, {point[1]:.2f}) without a bridge geometry within tolerance {bridge_tolerance} and matching route/river references")
                    if mismatched_refs:
                        report["warnings"].append(f"nearby bridge markers have mismatched route_id/river_id references: {', '.join(sorted(set(mismatched_refs)))}")
                elif matched.get("status") not in {"approved","implemented"}:
                    report["warnings"].append(f"{route['id']} / {river['id']} crossing uses {matched['id']} with non-approved status {matched.get('status')!r}")
                if route.get("status") in {"approved","implemented"} and river.get("status") in {"approved","implemented"} and (not matched or matched.get("status") not in {"approved","implemented"}):
                    report["warnings"].append(f"approved route/river crossing is not supported by an approved bridge")
    report["summary"]["crossings"] = len(report["crossings"])
    # Geometric endpoint-to-settlement links are diagnostic, not runtime travel links.
    for route in routes:
        for part_index, part in enumerate(line_parts(route["geometry"])):
            if len(part) < 2:
                continue
            for endpoint_name, endpoint in (("start", part[0]), ("end", part[-1])):
                candidates = sorted(
                    ((distance(endpoint, settlement["point"][:2]), settlement)
                     for settlement in settlements
                     if isinstance(settlement.get("point"), list) and len(settlement["point"]) >= 2),
                    key=lambda pair: (pair[0], str(pair[1]["id"]))
                )
                nearest = candidates[0] if candidates else (None, None)
                matched = nearest[1] if nearest[0] is not None and nearest[0] <= settlement_tolerance else None
                ambiguous = bool(matched and len(candidates) > 1 and abs(candidates[1][0] - nearest[0]) <= 1e-6)
                entry = {"route_id": route["id"], "part_index": part_index, "endpoint": endpoint_name,
                         "settlement_id": matched["id"] if matched else None,
                         "distance": round(nearest[0], 3) if nearest[0] is not None else None,
                         "settlement_status": matched.get("status") if matched else None, "ambiguous": ambiguous}
                report["route_endpoint_dependencies"].append(entry)
                if not matched:
                    report["summary"]["unmatched_route_endpoints"] += 1
                    report["warnings"].append("{} part {} {}: no settlement point within tolerance {}".format(route["id"], part_index, endpoint_name, settlement_tolerance))
                elif ambiguous:
                    report["warnings"].append("{} part {} {}: settlement match is ambiguous".format(route["id"], part_index, endpoint_name))
    bridge_index = {bridge["id"]: bridge for bridge in bridges}
    usage: dict[str, dict[str, Any]] = {}
    for crossing in report["crossings"]:
        bridge_id = crossing.get("bridge_id")
        if bridge_id is None:
            continue
        dependency = usage.setdefault(bridge_id, {
            "bridge_id": bridge_id,
            "bridge_status": bridge_index[bridge_id].get("status"),
            "bridge_geometry_type": bridge_index[bridge_id].get("geometry", {}).get("type"),
            "route_ids": set(),
            "river_ids": set(),
            "crossing_count": 0,
            "bridge_status_confirmed": bridge_index[bridge_id].get("status") in {"approved", "implemented"},
        })
        dependency["route_ids"].add(crossing["route_id"])
        dependency["river_ids"].add(crossing["river_id"])
        dependency["crossing_count"] += 1
    for dependency in usage.values():
        dependency["route_ids"] = sorted(dependency["route_ids"])
        dependency["river_ids"] = sorted(dependency["river_ids"])
        report["bridge_dependencies"].append(dependency)
        if len(dependency["route_ids"]) > 1:
            report["shared_bridge_dependencies"].append(dependency)
    report["bridge_dependencies"].sort(key=lambda item: item["bridge_id"])
    report["shared_bridge_dependencies"].sort(key=lambda item: item["bridge_id"])
    report["summary"]["shared_bridge_count"] = len(report["shared_bridge_dependencies"])
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("atlas")
    parser.add_argument("--bridge-tolerance", type=float, default=8.0)
    parser.add_argument("--settlement-tolerance", type=float, default=1.0)
    args = parser.parse_args()
    try:
        atlas = json.loads(Path(args.atlas).read_text(encoding="utf-8"))
        report = audit_trade_water_crossings(atlas, args.bridge_tolerance, args.settlement_tolerance)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        print(f"Cannot audit trade/water crossings: {exc}")
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
