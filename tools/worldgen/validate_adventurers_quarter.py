#!/usr/bin/env python3
"""Validate THERIAN quarter footprints, routes and interaction references."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path


BOUND_KEYS = ("x_min", "z_min", "x_max", "z_max")


def _bounds(value, label, errors):
    if not isinstance(value, dict):
        errors.append(f"{label}: expected an object")
        return None
    result = {}
    for key in BOUND_KEYS:
        coordinate = value.get(key)
        if (isinstance(coordinate, bool) or not isinstance(coordinate, (int, float))
                or not math.isfinite(coordinate)):
            errors.append(f"{label}: {key} must be a finite number")
            return None
        result[key] = coordinate
    if result["x_min"] > result["x_max"] or result["z_min"] > result["z_max"]:
        errors.append(f"{label}: inverted bounds")
        return None
    return result


def intersects(a,b):
    return not (a["x_max"] < b["x_min"] or b["x_max"] < a["x_min"]
                or a["z_max"] < b["z_min"] or b["z_max"] < a["z_min"])


def inside(a,b):
    return (a["x_min"] >= b["x_min"] and a["z_min"] >= b["z_min"]
            and a["x_max"] <= b["x_max"] and a["z_max"] <= b["z_max"])


def point_inside_building(point, fp):
    x,z = point
    return fp["x_min"] < x < fp["x_max"] and fp["z_min"] < z < fp["z_max"]


def segment_crosses_interior(a,b,fp):
    x1,z1 = a
    x2,z2 = b
    if x1 == x2:
        x = x1
        lo,hi = sorted((z1,z2))
        return fp["x_min"] < x < fp["x_max"] and max(lo,fp["z_min"]) < min(hi,fp["z_max"])
    if z1 == z2:
        z = z1
        lo,hi = sorted((x1,x2))
        return fp["z_min"] < z < fp["z_max"] and max(lo,fp["x_min"]) < min(hi,fp["x_max"])
    return True


def _point(value, label, errors):
    if (not isinstance(value, (list, tuple)) or len(value) < 2
            or any(isinstance(v, bool) or not isinstance(v, (int, float))
                   or not math.isfinite(v) for v in value[:2])):
        errors.append(f"{label}: waypoint must contain two finite numeric coordinates")
        return None
    return value[0], value[1]


def validate(data):
    errors=[]
    if not isinstance(data, dict):
        return ["quarter document root must be an object"]
    bounds = _bounds(data.get("quarter_bounds"), "quarter_bounds", errors)
    buildings = data.get("buildings")
    if not isinstance(buildings, list):
        errors.append("buildings must be an array")
        buildings = []

    ids=set()
    valid_buildings=[]
    for index, building in enumerate(buildings):
        label=f"building[{index}]"
        if not isinstance(building, dict):
            errors.append(f"{label}: expected an object")
            continue
        building_id=building.get("id")
        if not isinstance(building_id, str) or not building_id.strip():
            errors.append(f"{label}: missing non-empty id")
            building_id=f"<invalid-{index}>"
        elif building_id in ids:
            errors.append(f"duplicate building id: {building_id}")
        ids.add(building_id)
        footprint=_bounds(building.get("footprint"), f"{building_id}: footprint", errors)
        if footprint is None:
            continue
        valid_buildings.append((building_id, footprint))
        if bounds is not None and not inside(footprint,bounds):
            errors.append(f"{building_id}: footprint outside quarter bounds")

    for index,(a_id,a_fp) in enumerate(valid_buildings):
        for b_id,b_fp in valid_buildings[index+1:]:
            if intersects(a_fp,b_fp):
                errors.append(f"{a_id} overlaps {b_id}")

    routes=data.get("public_routes",[])
    if not isinstance(routes,list):
        errors.append("public_routes must be an array")
        routes=[]
    for index, route in enumerate(routes):
        label=f"public_route[{index}]"
        if not isinstance(route,dict):
            errors.append(f"{label}: expected an object")
            continue
        route_id=route.get("id")
        route_label=route_id if isinstance(route_id,str) and route_id else label
        width=route.get("clear_width",0)
        if isinstance(width,bool) or not isinstance(width,(int,float)) or not math.isfinite(width) or width<2:
            errors.append(f"{route_label}: route width must be a finite number of at least 2 blocks")
        points=route.get("waypoints",[])
        if not isinstance(points,list):
            errors.append(f"{route_label}: waypoints must be an array")
            continue
        if len(points)<2:
            errors.append(f"{route_label}: needs at least two waypoints")
            continue
        valid_points=[]
        for point_index, point in enumerate(points):
            parsed=_point(point,f"{route_label}: waypoint[{point_index}]",errors)
            if parsed is None:
                continue
            valid_points.append(parsed)
            if bounds is not None and not (bounds["x_min"]<=parsed[0]<=bounds["x_max"] and bounds["z_min"]<=parsed[1]<=bounds["z_max"]):
                errors.append(f"{route_label}: waypoint outside quarter")
        for a,b in zip(valid_points,valid_points[1:]):
            if a[0]!=b[0] and a[1]!=b[1]:
                errors.append(f"{route_label}: diagonal segment {a}->{b}")
                continue
            for building_id,fp in valid_buildings:
                if segment_crosses_interior(a,b,fp):
                    errors.append(f"{route_label}: segment {a}->{b} crosses {building_id}")

    points=data.get("interaction_points",[])
    if not isinstance(points,list):
        errors.append("interaction_points must be an array")
        points=[]
    for index, poi in enumerate(points):
        label=f"interaction_point[{index}]"
        if not isinstance(poi,dict):
            errors.append(f"{label}: expected an object")
            continue
        if poi.get("building") not in ids:
            errors.append(f"{poi.get('id',label)}: unknown building {poi.get('building')}")
    return errors


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("input",nargs="?",default="world/maps/adventurers-quarter-v0.1.json")
    args=parser.parse_args()
    try:
        data=json.loads(Path(args.input).read_text(encoding="utf-8"))
    except (OSError,UnicodeError,json.JSONDecodeError) as exc:
        print(f"FAIL: cannot read quarter JSON: {exc}")
        raise SystemExit(1)
    errors=validate(data)
    if errors:
        for error in errors:
            print("FAIL:",error)
        raise SystemExit(1)
    print("PASS: quarter bounds, building footprints, route geometry and interaction references")


if __name__=="__main__":
    main()
