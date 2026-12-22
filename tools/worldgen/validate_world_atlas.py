#!/usr/bin/env python3
"""Validate THERIAN's conceptual world atlas and export a lightweight SVG preview.

Usage:
  python tools/worldgen/validate_world_atlas.py world/maps/world-atlas-v0.1.geojson
  python tools/worldgen/validate_world_atlas.py world/maps/world-atlas-v0.1.geojson --svg build/world-atlas.svg

This tool validates data structure and local-coordinate bounds. It does not
validate game balance, Minecraft terrain, polygon topology, or world generation.
"""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path

MIN_COORD = 0
MAX_COORD = 1200

def walk_positions(value):
    if not isinstance(value, list):
        return
    if (len(value) >= 2 and all(
            isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
            for v in value[:2]
    )):
        yield value[0], value[1]
        return
    for child in value:
        yield from walk_positions(child)


def validate(data):
    errors, warnings = [], []
    if not isinstance(data, dict):
        return ["Root must be a JSON object"], warnings
    if data.get("type") != "FeatureCollection":
        errors.append("Root type must be FeatureCollection")
    features = data.get("features")
    if not isinstance(features, list):
        errors.append("features must be an array")
        features = []
    seen = set()
    for index, feature in enumerate(features):
        if not isinstance(feature, dict):
            errors.append(f"Feature {index}: must be an object")
            continue
        props = feature.get("properties")
        if not isinstance(props, dict):
            errors.append(f"Feature {index}: properties must be an object")
            props = {}
        fid = props.get("id")
        if not isinstance(fid, str) or not fid.strip():
            errors.append(f"Feature {index}: missing non-empty properties.id")
            fid = str(index)
        elif fid in seen:
            errors.append(f"Feature {index}: duplicate id {fid}")
        else:
            seen.add(fid)
        geometry = feature.get("geometry")
        if not isinstance(geometry, dict):
            errors.append(f"{fid}: geometry must be an object")
            continue
        kind = geometry.get("type")
        if kind not in {"Point", "LineString", "Polygon", "MultiLineString", "MultiPolygon"}:
            errors.append(f"{fid}: unsupported geometry type")
        positions = list(walk_positions(geometry.get("coordinates")))
        if not positions:
            errors.append(f"{fid}: no valid finite coordinate pairs")
        for x, z in positions:
            if not (MIN_COORD <= x <= MAX_COORD and MIN_COORD <= z <= MAX_COORD):
                errors.append(f"{fid}: coordinate outside local 0..1200 bounds: {(x, z)}")
        if props.get("status") in {"approved", "implemented"}:
            warnings.append(f"{fid}: approved/implemented status requires external evidence")
    return errors, warnings

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("atlas", type=Path)
    parser.add_argument("--svg", type=Path)
    args = parser.parse_args()
    data = json.loads(args.atlas.read_text(encoding="utf-8"))
    errors, warnings = validate(data)
    features = data.get("features", []) if isinstance(data, dict) and isinstance(data.get("features"), list) else []
    print(f"Features: {len(features)}")
    print(f"Unique IDs: {len(seen)}")
    print(f"Errors: {len(errors)}")
    for item in errors:
        print("ERROR:", item)
    for item in warnings:
        print("WARNING:", item)
    if args.svg and not errors:
        parts = [
            '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="1200" viewBox="0 0 1200 1200">',
            '<rect width="1200" height="1200" fill="#d9eaf0"/>',
            '<defs><pattern id="g" width="100" height="100" patternUnits="userSpaceOnUse"><path d="M100 0H0V100" fill="none" stroke="#9eb3bb" stroke-width="1"/></pattern></defs>',
            '<rect width="1200" height="1200" fill="url(#g)"/>'
        ]
        for feature in features:
            geom = feature.get("geometry") or {}
            props = feature.get("properties") or {}
            coords = geom.get("coordinates")
            kind = geom.get("type")
            if kind == "Point":
                x, z = coords[:2]
                parts.append(f'<circle cx="{x}" cy="{z}" r="7" fill="#8b4d37"><title>{props.get("name", "")}</title></circle>')
            elif kind == "LineString":
                points = " ".join(f"{x},{z}" for x,z,*_ in coords)
                parts.append(f'<polyline points="{points}" fill="none" stroke="#327da0" stroke-width="4"><title>{props.get("name", "")}</title></polyline>')
            elif kind == "Polygon":
                ring = coords[0]
                points = " ".join(f"{x},{z}" for x,z,*_ in ring)
                parts.append(f'<polygon points="{points}" fill="#8fae82" fill-opacity=".22" stroke="#455c48" stroke-width="2"><title>{props.get("name", "")}</title></polygon>')
        parts.append('</svg>')
        args.svg.parent.mkdir(parents=True, exist_ok=True)
        args.svg.write_text("\n".join(parts), encoding="utf-8")
        print(f"SVG written: {args.svg}")
    raise SystemExit(1 if errors else 0)

if __name__ == "__main__":
    main()
