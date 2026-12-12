#!/usr/bin/env python3
"""Validate THERIAN Adventurers Quarter layout JSON without Minecraft runtime."""
import json
from pathlib import Path
import argparse

def intersects(a, b):
    return not (a["x_max"] < b["x_min"] or b["x_max"] < a["x_min"]
                or a["z_max"] < b["z_min"] or b["z_max"] < a["z_min"])

def inside(inner, outer):
    return (inner["x_min"] >= outer["x_min"] and inner["z_min"] >= outer["z_min"]
            and inner["x_max"] <= outer["x_max"] and inner["z_max"] <= outer["z_max"])

def validate(data):
    errors = []
    bounds = data["quarter_bounds"]
    buildings = data["buildings"]
    ids = {b["id"] for b in buildings}
    if len(ids) != len(buildings):
        errors.append("duplicate building id")
    for b in buildings:
        fp = b["footprint"]
        if not inside(fp, bounds):
            errors.append(f'{b["id"]}: footprint outside quarter bounds')
        if fp["x_min"] > fp["x_max"] or fp["z_min"] > fp["z_max"]:
            errors.append(f'{b["id"]}: inverted footprint bounds')
    for i, a in enumerate(buildings):
        for b in buildings[i+1:]:
            if intersects(a["footprint"], b["footprint"]):
                errors.append(f'{a["id"]} overlaps {b["id"]}')
    for route in data.get("public_routes", []):
        if route.get("clear_width", 0) < 2:
            errors.append(f'{route["id"]}: route narrower than 2 blocks')
        waypoints = route.get("waypoints", [])
        if len(waypoints) < 2:
            errors.append(f'{route["id"]}: route needs at least two waypoints')
        for point in waypoints:
            x, z = point
            if not (bounds["x_min"] <= x <= bounds["x_max"]
                    and bounds["z_min"] <= z <= bounds["z_max"]):
                errors.append(f'{route["id"]}: waypoint outside quarter')
    for poi in data.get("interaction_points", []):
        if poi.get("building") not in ids:
            errors.append(f'{poi["id"]}: unknown building {poi.get("building")}')
    return errors

def main():
    p = argparse.ArgumentParser()
    p.add_argument("input", nargs="?", default="world/maps/adventurers-quarter-v0.1.json")
    args = p.parse_args()
    data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    errors = validate(data)
    if errors:
        for error in errors:
            print("FAIL:", error)
        raise SystemExit(1)
    print("PASS: bounds, building footprints, route endpoints and interaction references")

if __name__ == "__main__":
    main()
