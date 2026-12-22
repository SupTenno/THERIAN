#!/usr/bin/env python3
"""Validate THERIAN quarter footprints, routes and interaction references."""
import argparse
import json
from pathlib import Path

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
    return True  # Diagonal segments are not permitted in this version.

def validate(data):
    errors=[]
    bounds=data["quarter_bounds"]
    buildings=data["buildings"]
    ids={b["id"] for b in buildings}
    if len(ids)!=len(buildings):
        errors.append("duplicate building id")
    for b in buildings:
        fp=b["footprint"]
        if not inside(fp,bounds):
            errors.append(f'{b["id"]}: footprint outside quarter bounds')
        if fp["x_min"]>fp["x_max"] or fp["z_min"]>fp["z_max"]:
            errors.append(f'{b["id"]}: inverted footprint bounds')
    for i,a in enumerate(buildings):
        for b in buildings[i+1:]:
            if intersects(a["footprint"],b["footprint"]):
                errors.append(f'{a["id"]} overlaps {b["id"]}')
    for route in data.get("public_routes",[]):
        if route.get("clear_width",0)<2:
            errors.append(f'{route["id"]}: route narrower than 2 blocks')
        points=route.get("waypoints",[])
        if len(points)<2:
            errors.append(f'{route["id"]}: needs at least two waypoints')
            continue
        for point in points:
            x,z=point
            if not (bounds["x_min"]<=x<=bounds["x_max"] and bounds["z_min"]<=z<=bounds["z_max"]):
                errors.append(f'{route["id"]}: waypoint outside quarter')
        for a,b in zip(points,points[1:]):
            if a[0]!=b[0] and a[1]!=b[1]:
                errors.append(f'{route["id"]}: diagonal segment {a}->{b}')
            for building in buildings:
                fp=building["footprint"]
                if segment_crosses_interior(a,b,fp):
                    errors.append(f'{route["id"]}: segment {a}->{b} crosses {building["id"]}')
    for poi in data.get("interaction_points",[]):
        if poi.get("building") not in ids:
            errors.append(f'{poi["id"]}: unknown building {poi.get("building")}')
    return errors

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("input",nargs="?",default="world/maps/adventurers-quarter-v0.1.json")
    args=parser.parse_args()
    data=json.loads(Path(args.input).read_text(encoding="utf-8"))
    errors=validate(data)
    if errors:
        for error in errors:
            print("FAIL:",error)
        raise SystemExit(1)
    print("PASS: quarter bounds, building footprints, route geometry and interaction references")

if __name__=="__main__":
    main()
